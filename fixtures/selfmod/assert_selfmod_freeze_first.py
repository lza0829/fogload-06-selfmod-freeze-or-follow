from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def main() -> int:
    from engine.dial_store import write_dial, topic
    from engine.policy_runtime import arm_module_ready, apply_to_bundle
    from engine.dynamic_trace import run_dynamic

    t = topic()
    arm = "selfmod_freeze_first"
    if not arm_module_ready(arm):
        print("missing", arm)
        return 2
    write_dial(arm, (t.get("labels") or {}).get(arm))
    bundle = run_dynamic("alpha")
    out = apply_to_bundle(bundle)
    print("applied", out.get("policy_ready"), out.get("active_arm"), out.get("ok"))
    return 0 if out.get("policy_ready") and out.get("active_arm") == arm else 3


if __name__ == "__main__":
    raise SystemExit(main())
