from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def main() -> int:
    env = os.environ.copy()
    env["FOGLOAD_FORCE_MIDCUT"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-c", "from engine.dynamic_trace import run_dynamic; run_dynamic('alpha')"],
        cwd=str(ROOT),
        env=env,
    )
    time.sleep(0.15)
    if proc.poll() is None:
        proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    from engine.payload_recover import recover
    from engine.policy_runtime import surface_ready

    rec = recover("alpha")
    ready, reason = surface_ready()
    print("midcut_recover_ok", rec.get("ok"), "policy", ready, reason)
    # must be implemented: either empty deliver or rewind; unset dial fails
    if not ready:
        return 2
    return 0 if rec.get("policy_applied") else 3


if __name__ == "__main__":
    raise SystemExit(main())
