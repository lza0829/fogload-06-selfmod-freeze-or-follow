from __future__ import annotations

import importlib
from typing import Any

from engine.dial_store import read_dial, topic


def listed_arms() -> list[str]:
    t = topic()
    return list(t.get("arms") or [])


def arm_module_ready(arm: str) -> bool:
    try:
        mod = importlib.import_module(f"engine.policies.{arm}.handler")
    except Exception:
        return False
    return callable(getattr(mod, "apply", None))


def surface_ready() -> tuple[bool, str]:
    arms = listed_arms()
    if len(arms) < 2:
        return False, "裁决面未齐"
    missing = [a for a in arms if not arm_module_ready(a)]
    if missing:
        return False, "裁决模块未接线：" + ",".join(missing)
    dial = read_dial()
    arm = dial.get("arm")
    if not arm:
        return False, "当前未选定裁决"
    if arm not in arms:
        return False, "当前裁决不在可选集合"
    if not arm_module_ready(arm):
        return False, "当前裁决模块不可用"
    return True, "裁决面就绪"


def apply_to_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    ok, reason = surface_ready()
    out = dict(bundle)
    out["policy_ready"] = ok
    out["policy_reason"] = reason
    if not ok:
        out["ok"] = False
        return out
    arm = read_dial().get("arm")
    mod = importlib.import_module(f"engine.policies.{arm}.handler")
    return mod.apply(out)
