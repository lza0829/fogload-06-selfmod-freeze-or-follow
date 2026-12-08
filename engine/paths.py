from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = Path(os.environ.get("FOGLOAD_SAMPLES", str(ROOT / "samples")))
BIN_DIR = SAMPLES / "bin"
SRC_DIR = SAMPLES / "src"
EXPECTED_DIR = SAMPLES / "expected"
RUNS_DIR = Path(os.environ.get("FOGLOAD_RUNS", str(ROOT / "data" / "runs")))
