from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def _one(tag: str, box: dict) -> None:
    from engine.dynamic_trace import run_dynamic

    box[tag] = run_dynamic("alpha")


def main() -> int:
    a: dict = {}
    b: dict = {}
    t1 = threading.Thread(target=_one, args=("a", a))
    t2 = threading.Thread(target=_one, args=("b", b))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    from engine.policy_runtime import surface_ready

    ready, reason = surface_ready()
    print("twin_ready", ready, reason, "a_ok", (a.get("a") or {}).get("ok"), "b_ok", (b.get("b") or {}).get("ok"))
    if not ready:
        return 2
    from engine.dial_store import read_dial

    if not read_dial().get("arm"):
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
