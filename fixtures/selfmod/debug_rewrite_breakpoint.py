#!/usr/bin/env python3
"""topic-06 调试器改写断点验收脚本。

有 gdb 时：engine.debugger 会反复启动 gdb 会话，在 selfmod_apply_patch 入口与
finish 返回后各抓一次同一槽 VA 的 80 字节片，解码核对 gen0=冻片正文 A、
gen1=跟播正文 B，且差异只在编码块 [37,80)。
无 gdb 时：驱动优雅降级为运行时台账核对，本脚本仍以 0 退出（断点符号与 gdb
脚本 samples/tools/rewrite_breakpoint.gdb 已随样本提供，Docker 镜像内可真踩）。

退出码：0 核对通过（含无 gdb 降级）；3 断点/台账核对失败。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def main() -> int:
    from engine.debugger import gdb_available, run_rewrite_breakpoint

    out = run_rewrite_breakpoint("alpha", sessions=2)
    print("gdb_present:", gdb_available(), "ok:", out.get("ok"),
          "degraded:", out.get("degraded"), "hits:", out.get("hit_count"))
    for line in out.get("lines", []):
        print("  ", line)
    for s in out.get("sessions", []):
        print("   session", s["session"], "hit:", s["hit"],
              "entry:", s["entry_body"], "exit:", s["exit_body"],
              "entry_match:", s["entry_matches_freeze"],
              "exit_match:", s["exit_matches_follow"],
              "same_va:", s["same_va"], "rewrite_in_enc_block:",
              s["rewrite_only_in_enc_block"])
    if not out.get("ok"):
        print("DEBUG_BREAKPOINT_CHECK_FAILED")
        return 3
    print("DEBUG_BREAKPOINT_CHECK_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
