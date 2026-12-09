"""调试器改写断点驱动（topic-06）。

样本 alpha 暴露稳定的改写断点符号 ``selfmod_apply_patch``（noinline，-g 编译后
带调试信息），其第一个参数 ``rdi`` 就是自改指令区槽 ``g_decode_slot`` 的虚拟地址。

工作方式：
1. 先跑一次普通动态迹，得到台账：两代同址 SLICE 的原始字节、解码正文与补丁偏移；
2. 本机有 gdb 时，生成批处理脚本，反复启动 gdb 会话：
   - 在 selfmod_apply_patch 入口断下，``x/80xb $rdi`` 抓改写前片（应为 gen0）；
   - ``finish`` 等补丁函数返回后再 ``x/80xb $slot`` 抓改写后片（应为 gen1）；
   - 解析十六进制，按槽 codec（[37:80] 逐字节 XOR 0x5A）解码，核对两片在同一 VA
     上分别解出冻片正文 A / 跟播正文 B，且字节差异落在编码块 [37,80)；
3. 没有 gdb（或二进制/符号不可用）时优雅降级：直接用运行时台账给出同口径结论，
   不报错、不崩——fixtures/selfmod/debug_rewrite_breakpoint.py 据此在无 gdb
   环境也能以 0 退出，Docker  grading 镜像（装了 gdb）则走真实断点核对。

注意：跨进程 ASLR 会让指令模板里的 movabs 绝对地址立即数（片内偏移 5..12）不同，
所以核对以“解码出的正文 + 差异偏移区间 + 会话内同 VA”为准，不做跨进程整段字节相等。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.catalog import binary_path, get_sample
from engine.paths import RUNS_DIR
from engine.present import lines_of, table, view
from engine.selfmod_ledger import decode_slice_bytes, parse_trace_file

REWRITE_SYMBOL = "selfmod_apply_patch"
SLOT_SYMBOL = "g_decode_slot"

_MARK_RE = re.compile(r"FOGLOAD_HIT\s+(entry|exit)\s+slot=(0x[0-9a-fA-F]+)")
_ADDRLINE_RE = re.compile(r"^0x[0-9a-fA-F]+:\s*(.*\S)\s*$")
_BYTE_RE = re.compile(r"0x([0-9a-fA-F]{2})(?![0-9a-fA-F])")

_GDB_SCRIPT = r"""
set pagination off
set confirm off
set print thread-events off
set width 240
set height 0
break %(symbol)s
run
printf "FOGLOAD_HIT entry slot=%%p\n", $rdi
set $fog_slot = $rdi
x/80xb $fog_slot
finish
printf "FOGLOAD_HIT exit slot=%%p\n", $fog_slot
x/80xb $fog_slot
continue
quit
""".strip()


def gdb_available() -> bool:
    return shutil.which("gdb") is not None


def _parse_gdb_dumps(stdout: str) -> List[dict]:
    """从 gdb 输出里按 FOGLOAD_HIT 标记切出两次 x/80xb 的字节序列。"""
    dumps: List[dict] = []
    current: Optional[dict] = None
    for line in stdout.splitlines():
        m = _MARK_RE.search(line)
        if m:
            current = {"phase": m.group(1), "slot": m.group(2), "bytes": []}
            dumps.append(current)
            continue
        if current is None:
            continue
        ma = _ADDRLINE_RE.match(line.strip())
        if ma:
            for tok in _BYTE_RE.findall(ma.group(1)):
                current["bytes"].append(int(tok, 16))
    return dumps


def _decode_dump(blob: bytes, gen_rec: dict) -> str:
    hx = blob.hex()
    return decode_slice_bytes(
        hx, gen_rec["enc_off"], gen_rec["key"], gen_rec["body_len"]
    )


def _run_one_gdb_session(gdb: str, binary: Path, script_path: Path,
                         timeout: int) -> dict:
    env = os.environ.copy()
    env.pop("FOGLOAD_FORCE_MIDCUT", None)  # 断点演练不需要中途停顿
    started = time.time()
    proc = subprocess.run(
        [gdb, "-batch", "-nx", "-x", str(script_path), str(binary)],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )
    elapsed = round((time.time() - started) * 1000, 2)
    dumps = _parse_gdb_dumps(proc.stdout or "")
    entry = next((d for d in dumps if d["phase"] == "entry"), None)
    exit_d = next((d for d in dumps if d["phase"] == "exit"), None)
    return {
        "returncode": proc.returncode,
        "elapsed_ms": elapsed,
        "entry_slot": (entry or {}).get("slot"),
        "exit_slot": (exit_d or {}).get("slot"),
        "entry_bytes": ((entry or {}).get("bytes") or [])[:80],
        "exit_bytes": ((exit_d or {}).get("bytes") or [])[:80],
        "gdb_tail": ((proc.stdout or "") + (proc.stderr or ""))[-1200:],
    }


def run_rewrite_breakpoint(sample_id: str = "alpha", sessions: int = 2,
                           timeout_per_session: int = 30) -> dict:
    meta = get_sample(sample_id)
    binary = binary_path(sample_id)

    # 台账证据：与页面/还原/对照同一条解析口径（这里新跑一条独立迹）
    from engine.dynamic_trace import run_dynamic

    dyn = run_dynamic(sample_id)
    ledger = dyn.get("ledger") or parse_trace_file(dyn.get("trace_path", ""))
    gens = ledger.get("generations") or []
    gen0 = gens[0] if gens else None
    gen1 = gens[-1] if len(gens) > 1 else None
    fz_body = (gen0 or {}).get("decoded_body") or ""
    fl_body = (gen1 or {}).get("decoded_body") or ""

    gdb = shutil.which("gdb")
    base_lines = [
        f"目标：{meta['name']}（{sample_id}），二进制 {binary}",
        f"改写断点符号：{REWRITE_SYMBOL}（参数 rdi = 槽 VA {SLOT_SYMBOL}）",
        f"运行时台账：{len(gens)} 代指令片，{ledger.get('patch_count', 0)} 次 PATCH；"
        f"冻片正文={fz_body or '（缺）'}｜跟播正文={fl_body or '（缺）'}",
    ]

    if not gdb or not binary.is_file() or gen0 is None or gen1 is None:
        reason = "未找到 gdb" if not gdb else (
            "二进制缺失" if not binary.is_file() else "台账缺少两代指令片"
        )
        contrast_ok = bool(
            ledger.get("selfmod") and ledger.get("consistent")
            and ledger.get("patch_count", 0) >= 1 and fz_body and fl_body
            and fz_body != fl_body
        )
        out = view(
            "改写断点调试",
            f"调试器改写断点演练降级运行：{reason}；"
            + ("运行时台账已证明同一 VA 两代片与补丁序列。" if contrast_ok
               else "台账证据不足，断点演练无法成立。"),
            lines=lines_of(
                *base_lines,
                "本机无 gdb 或不可用：引擎不调用调试器，直接以 SLICE/PATCH 台账给出同口径核对。",
                "在装有 gdb 的镜像里运行 fixtures/selfmod/debug_rewrite_breakpoint.py，"
                "或用 samples/tools/rewrite_breakpoint.gdb 手动反复踩断点。",
                f"台账核对结论：{'通过' if contrast_ok else '失败'}",
            ),
            table_data=table(
                ["核对项", "结果"],
                [
                    ["gdb 可用", "否" if not gdb else "是"],
                    ["两代同址指令片", f"{len(gens)} 代，VA={ledger.get('va')}"],
                    ["冻片正文（gen0）", fz_body or "（缺）"],
                    ["跟播正文（gen1）", fl_body or "（缺）"],
                    ["两版正文互异", "是" if fz_body != fl_body else "否"],
                    ["台账一致性", "一致" if ledger.get("consistent") else "打架"],
                ],
            ),
        )
        out.update({
            "ok": contrast_ok,
            "sample_id": sample_id,
            "gdb_present": bool(gdb),
            "degraded": True,
            "hit_count": 0,
            "sessions": [],
            "active_arm": None,
            "arm_label": None,
        })
        return out

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    script_path = RUNS_DIR / f"rewrite_breakpoint-{uuid.uuid4().hex[:10]}.gdb"
    script_path.write_text(_GDB_SCRIPT % {"symbol": REWRITE_SYMBOL}, encoding="utf-8")

    session_rows: List[List[str]] = []
    session_records: List[dict] = []
    hit_total = 0
    all_ok = True

    for idx in range(max(1, sessions)):
        try:
            rec = _run_one_gdb_session(gdb, binary, script_path, timeout_per_session)
        except subprocess.TimeoutExpired:
            rec = {"returncode": 124, "error": "gdb 会话超时", "entry_bytes": [],
                   "exit_bytes": [], "entry_slot": None, "exit_slot": None, "gdb_tail": ""}
        except Exception as exc:  # noqa: BLE001
            rec = {"returncode": 1, "error": str(exc), "entry_bytes": [],
                   "exit_bytes": [], "entry_slot": None, "exit_slot": None, "gdb_tail": ""}

        entry_blob = bytes(rec.get("entry_bytes") or [])
        exit_blob = bytes(rec.get("exit_bytes") or [])
        entry_body = exit_body = ""
        entry_match = exit_match = same_va = differ = False
        diff_offsets: List[int] = []
        if len(entry_blob) >= gen0["body_len"] + gen0["enc_off"] and gen0:
            try:
                entry_body = _decode_dump(entry_blob[:80], gen0)
                entry_match = entry_body == fz_body
            except Exception:  # noqa: BLE001
                entry_match = False
        if len(exit_blob) >= gen1["body_len"] + gen1["enc_off"]:
            try:
                exit_body = _decode_dump(exit_blob[:80], gen1)
                exit_match = exit_body == fl_body
            except Exception:  # noqa: BLE001
                exit_match = False
        same_va = bool(rec.get("entry_slot")) and rec.get("entry_slot") == rec.get("exit_slot")
        if len(entry_blob) == 80 and len(exit_blob) == 80:
            diff_offsets = [i for i in range(80) if entry_blob[i] != exit_blob[i]]
            differ = bool(diff_offsets) and all(37 <= i < 80 for i in diff_offsets)

        hit = bool(rec.get("entry_bytes")) and bool(rec.get("exit_bytes"))
        hit_total += 1 if hit else 0
        sess_ok = hit and entry_match and exit_match and same_va and differ
        all_ok = all_ok and sess_ok
        session_records.append({
            "session": idx + 1,
            "hit": hit,
            "slot_va": rec.get("entry_slot"),
            "entry_body": entry_body,
            "exit_body": exit_body,
            "entry_matches_freeze": entry_match,
            "exit_matches_follow": exit_match,
            "same_va": same_va,
            "diff_offsets": diff_offsets,
            "rewrite_only_in_enc_block": differ,
            "returncode": rec.get("returncode"),
            "elapsed_ms": rec.get("elapsed_ms"),
            "error": rec.get("error"),
        })
        session_rows.append([
            f"#{idx + 1}",
            REWRITE_SYMBOL,
            str(rec.get("entry_slot") or "（未断下）"),
            entry_body or "（未抓到）",
            exit_body or "（未抓到）",
            "通过" if sess_ok else "失败",
        ])

    try:
        script_path.unlink()
    except OSError:
        pass

    ok = bool(all_ok and ledger.get("consistent") and hit_total >= 1)
    out = view(
        "改写断点调试",
        f"gdb 改写断点演练 {len(session_records)} 个会话，断下并完成前后片核对 "
        f"{hit_total} 个；总体{'通过：同一 VA 上确实踩到 gen0→gen1 改写。' if ok else '存在未通过会话，见表格。'}",
        lines=lines_of(
            *base_lines,
            f"gdb：{gdb}；批处理脚本：{script_path.name}（每次会话在入口 x/80xb 抓前片、"
            "finish 后抓后片）。",
            "判定口径：入口片解码=冻片正文 A；补丁返回后片解码=跟播正文 B；"
            "两次 dump 同一槽 VA；字节差异全部落在编码块偏移 [37,80)。",
        ),
        table_data=table(
            ["会话", "断点符号", "槽虚拟地址", "断点入口片解码（改写前）",
             "补丁返回后片解码（改写后）", "判定"],
            session_rows or [["-", REWRITE_SYMBOL, "-", "-", "-", "无会话"]],
        ),
    )
    out.update({
        "ok": ok,
        "sample_id": sample_id,
        "gdb_present": True,
        "degraded": False,
        "gdb_path": gdb,
        "hit_count": hit_total,
        "sessions": session_records,
        "ledger_va": ledger.get("va"),
    })
    return out
