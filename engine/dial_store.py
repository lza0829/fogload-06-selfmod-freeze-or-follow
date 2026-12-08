from __future__ import annotations

import json
from pathlib import Path

from engine.paths import ROOT

DIAL_PATH = Path(__file__).resolve().parents[1] / "data" / "dial.json"


def read_dial() -> dict:
    if not DIAL_PATH.is_file():
        return {"arm": None, "label": None}
    try:
        return json.loads(DIAL_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"arm": None, "label": None}


def write_dial(arm: str | None, label: str | None = None) -> dict:
    DIAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {"arm": arm, "label": label}
    DIAL_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def topic() -> dict:
    p = ROOT / "fogload.topic.json"
    if not p.is_file():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))
