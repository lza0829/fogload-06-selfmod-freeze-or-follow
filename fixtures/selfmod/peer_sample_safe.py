from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def main() -> int:
    from engine.payload_recover import recover
    from engine.policy_runtime import surface_ready

    before = recover("beta")
    ready, _ = surface_ready()
    after = recover("beta")
    print("peer_before", before.get("got"), "peer_after", after.get("got"), "ready", ready)
    if before.get("got") != after.get("got"):
        return 4
    # peer must stay stable even while dial unfinished
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
