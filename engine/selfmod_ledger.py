"""topic-06 自改指令区台账。

目标样本 alpha 在运行中改写自身解码指令区：同一虚拟地址（g_decode_slot 所在的
独占页）先后出现两代指令片 gen0 / gen1，中间夹着 PATCH 事件。本模块只做一件事：
把动态迹里的 SLICE / PATCH / GEN_BODY / GEN_KEY 记录整理成台账，并按两种还原
纪律给出“唯一依据片”：

- selfmod_freeze_first（首触冻片）：第一次命中该地址时的指令片冻成唯一依据，
  之后的补丁只记事件，绝不改正文；
- selfmod_follow_live（跟直播补丁）：始终取最后一次补丁后的直播片，旧片不得进交付。

引擎侧不从期望文件倒推正文，而是直接对所选 SLICE 字节按记录里的编码参数解码，
再与迹内目标自己执行该片后写下的 GEN_BODY 对读；两者不一致即为“迹与还原打架”。
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.paths import EXPECTED_DIR

MANIFEST_NAME = "selfmod_arms.json"

_SLICE_RE = re.compile(
    r"^SLICE\s+gen=(?P<gen>\d+)\s+role=(?P<role>\S+)\s+va=(?P<va>\S+)\s+"
    r"off=(?P<off>\d+)\s+key=(?P<key>\d+)\s+len=(?P<n>\d+)\s+bytes=(?P<hx>[0-9a-fA-F]+)\s*$"
)
_PATCH_RE = re.compile(
    r"^PATCH\s+seq=(?P<seq>\d+)\s+va=(?P<va>\S+)\s+gen=(?P<frm>\d+)->(?P<to>\d+)\s+"
    r"kind=(?P<kind>\S+)\s+before=(?P<before>[0-9a-fA-F]*)\s+after=(?P<after>[0-9a-fA-F]*)\s*$"
)
_GEN_BODY_RE = re.compile(r"^GEN_BODY\s+gen=(?P<gen>\d+)\s+text=(?P<text>.*)$")
_GEN_KEY_RE = re.compile(r"^GEN_KEY\s+gen=(?P<gen>\d+)\s+kp=(?P<kp>\S+)\s*$")


def load_arm_manifest() -> dict:
    path = EXPECTED_DIR / MANIFEST_NAME
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def labels() -> Dict[str, str]:
    m = load_arm_manifest()
    arms = m.get("arms") or {}
    return {arm: (spec or {}).get("label", arm) for arm, spec in arms.items()}


def decode_slice_bytes(slice_hex: str, enc_off: int, key: int, body_len: int) -> str:
    """按槽编码规则从指令片字节中解出正文（与样本内机器码循环同一规则）。"""
    blob = bytes.fromhex(slice_hex)
    chunk = blob[enc_off : enc_off + body_len]
    return bytes((b ^ key) for b in chunk).decode("ascii", errors="strict")


def _slice_fingerprint(slice_hex: str) -> dict:
    blob = bytes.fromhex(slice_hex)
    return {
        "slice_len": len(blob),
        "slice_sha8": hashlib.sha256(blob).hexdigest()[:8],
    }


def parse_trace_file(trace_path: str | Path) -> dict:
    """解析一条动态迹为自改台账。非自改样本返回 selfmod=False 的空台账。"""
    path = Path(trace_path)
    gens: Dict[int, dict] = {}
    patches: List[dict] = []
    if not path.is_file():
        return {"selfmod": False, "trace_path": str(path), "generations": [], "patches": [],
                "patch_count": 0, "consistent": True, "conflicts": [], "va": None}

    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        m = _SLICE_RE.match(line)
        if m:
            g = int(m.group("gen"))
            hx = m.group("hx")
            info = _slice_fingerprint(hx)
            gens[g] = {
                "gen": g,
                "role": m.group("role"),
                "va": m.group("va"),
                "enc_off": int(m.group("off")),
                "key": int(m.group("key")),
                "body_len": int(m.group("n")),
                "slice_hex": hx,
                **info,
                "reported_body": None,
                "reported_keypoints": [],
                "decoded_body": None,
                "consistent": True,
            }
            continue
        m = _PATCH_RE.match(line)
        if m:
            before = m.group("before")
            after = m.group("after")
            diffs = [
                i for i, (a, b) in enumerate(zip(bytes.fromhex(before), bytes.fromhex(after)))
                if a != b
            ] if before and after and len(before) == len(after) else []
            patches.append(
                {
                    "seq": int(m.group("seq")),
                    "va": m.group("va"),
                    "from_gen": int(m.group("frm")),
                    "to_gen": int(m.group("to")),
                    "kind": m.group("kind"),
                    "before_hex": before,
                    "after_hex": after,
                    "diff_offsets": diffs,
                }
            )
            continue
        m = _GEN_BODY_RE.match(line)
        if m:
            g = int(m.group("gen"))
            if g in gens:
                gens[g]["reported_body"] = m.group("text")
            continue
        m = _GEN_KEY_RE.match(line)
        if m:
            g = int(m.group("gen"))
            if g in gens:
                gens[g]["reported_keypoints"].append(m.group("kp"))
            continue

    conflicts: List[str] = []
    for g, rec in gens.items():
        try:
            rec["decoded_body"] = decode_slice_bytes(
                rec["slice_hex"], rec["enc_off"], rec["key"], rec["body_len"]
            )
        except Exception as exc:  # noqa: BLE001
            rec["decoded_body"] = None
            rec["consistent"] = False
            conflicts.append(f"gen{g} 指令片解码失败：{exc}")
            continue
        if rec["reported_body"] is not None and rec["reported_body"] != rec["decoded_body"]:
            rec["consistent"] = False
            conflicts.append(
                f"gen{g} 迹内 GEN_BODY={rec['reported_body']!r} 与 SLICE 解码={rec['decoded_body']!r} 不一致"
            )

    ordered = [gens[g] for g in sorted(gens)]
    va = ordered[0]["va"] if ordered else None
    same_va = len({g["va"] for g in ordered}) <= 1
    if ordered and not same_va:
        conflicts.append("同一自改窗口出现多个虚拟地址，台账口径异常")

    return {
        "selfmod": bool(ordered),
        "trace_path": str(path),
        "va": va,
        "generations": ordered,
        "patches": patches,
        "patch_count": len(patches),
        "consistent": not conflicts,
        "conflicts": conflicts,
    }


def ledger_from_bundle(bundle: dict) -> Optional[dict]:
    """从动态/还原/关键点 bundle 中取台账：优先自带，其次 dynamic，最后按 trace_path 解析。"""
    led = bundle.get("ledger")
    if isinstance(led, dict) and led.get("selfmod") is not None:
        return led
    dyn = bundle.get("dynamic")
    if isinstance(dyn, dict):
        led = dyn.get("ledger")
        if isinstance(led, dict) and led.get("selfmod") is not None:
            return led
        tp = dyn.get("trace_path")
        if tp:
            return parse_trace_file(tp)
    tp = bundle.get("trace_path")
    if tp:
        return parse_trace_file(tp)
    return None


def _pick_generation(ledger: dict, arm: str) -> Optional[dict]:
    gens = ledger.get("generations") or []
    if not gens:
        return None
    if arm == "selfmod_freeze_first":
        for g in gens:
            if g.get("role") == "first_hit":
                return g
        return gens[0]
    if arm == "selfmod_follow_live":
        for g in reversed(gens):
            if g.get("role") == "latest":
                return g
        return gens[-1]
    return None


def authority_for_arm(ledger: dict, arm: str) -> Optional[dict]:
    """返回某裁决臂所选的唯一依据片与正文；证据不完整时 available=False。"""
    manifest = load_arm_manifest()
    arm_spec = (manifest.get("arms") or {}).get(arm) or {}
    gen = _pick_generation(ledger, arm)
    if gen is None:
        return {"arm": arm, "available": False, "reason": "台账中没有任何指令片世代"}

    body = gen.get("decoded_body") or gen.get("reported_body") or ""
    keys = list(gen.get("reported_keypoints") or [])
    manifest_keys = list(arm_spec.get("keypoints") or [])
    if not keys:
        keys = manifest_keys
    key_conflict = [k for k in keys if k not in manifest_keys] if manifest_keys else []

    available = bool(body) and gen.get("consistent", True)
    reason = ""
    if not body:
        available = False
        reason = f"所选 gen{gen.get('gen')} 片没有可解码正文（窗口可能被中途截断）"
    elif not gen.get("consistent", True):
        available = False
        reason = "所选片解码与迹内执行结果不一致"

    return {
        "arm": arm,
        "label": arm_spec.get("label") or labels().get(arm, arm),
        "available": available,
        "reason": reason,
        "generation": gen.get("gen"),
        "role": gen.get("role"),
        "va": gen.get("va"),
        "body": body,
        "keypoints": keys,
        "manifest_keypoints": manifest_keys,
        "keypoint_conflict": key_conflict,
        "slice_sha8": gen.get("slice_sha8"),
        "slice_len": gen.get("slice_len"),
        "enc_off": gen.get("enc_off"),
        "key": gen.get("key"),
        "consistent": bool(gen.get("consistent", True)),
        "discipline": arm_spec.get("discipline", ""),
    }


def build_arm_contrast(ledger: dict) -> dict:
    """冻片档 vs 跟播档的逐维对照（失败对照页与对外结论共用这一份口径）。"""
    fz = authority_for_arm(ledger, "selfmod_freeze_first")
    fl = authority_for_arm(ledger, "selfmod_follow_live")
    bodies_differ = bool(fz and fl and fz.get("body") and fl.get("body") and fz["body"] != fl["body"])
    both_ok = bool(fz and fl and fz.get("available") and fl.get("available"))
    consistent = bool(ledger.get("consistent")) and not (
        (fz or {}).get("keypoint_conflict") or (fl or {}).get("keypoint_conflict")
    )

    def fp(a: Optional[dict]) -> str:
        if not a:
            return "（无）"
        return f"{a.get('slice_len')}B · sha256:{a.get('slice_sha8')}"

    rows = [
        ["裁决纪律",
         "第一次命中该地址的指令片冻成唯一依据；之后补丁只记事件，不得改正文",
         "始终跟最新一次补丁后的直播片；旧片不得再进交付"],
        ["依据世代",
         f"gen{fz.get('generation')}（{fz.get('role')}）" if fz else "（缺）",
         f"gen{fl.get('generation')}（{fl.get('role')}）" if fl else "（缺）"],
        ["同一虚拟地址", (fz or {}).get("va") or "（缺）", (fl or {}).get("va") or "（缺）"],
        ["指令片指纹", fp(fz), fp(fl)],
        ["补丁事件",
         f"{ledger.get('patch_count', 0)} 次 PATCH；事件留痕，冻片正文不被改写",
         f"{ledger.get('patch_count', 0)} 次 PATCH；最后一片成为交付依据，旧片剔除"],
        ["交付正文", (fz or {}).get("body") or "（空交付）", (fl or {}).get("body") or "（空交付）"],
        ["关键点", "、".join((fz or {}).get("keypoints") or []) or "（无）",
         "、".join((fl or {}).get("keypoints") or []) or "（无）"],
        ["两版正文关系",
         "互斥：同一自改窗口内两版正文不能同时成立" if bodies_differ else "两版正文未拉开差异（异常）",
         "切换裁决臂并重跑后，交付落到本档所选片"],
        ["迹-还原一致性",
         "一致（SLICE 解码 = GEN_BODY）" if consistent else "打架，整笔判错",
         "一致（SLICE 解码 = GEN_BODY）" if consistent else "打架，整笔判错"],
    ]
    return {
        "headers": ["对照维度", "首触冻片档 selfmod_freeze_first", "跟直播补丁档 selfmod_follow_live"],
        "rows": rows,
        "freeze": fz,
        "follow": fl,
        "bodies_differ": bodies_differ,
        "both_available": both_ok,
        "consistent": consistent,
        "ok": both_ok and bodies_differ and consistent,
        "conflicts": list(ledger.get("conflicts") or []),
    }
