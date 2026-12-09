"""裁决臂 selfmod_follow_live（跟直播补丁）。

始终交付最后一次补丁之后的直播指令片；gen0 首触旧片只留在台账/对照里，
不得再进交付正文与关键点。
"""

from __future__ import annotations

from engine.selfmod_policy import ARM_FOLLOW_LIVE, apply_arm


def apply(bundle: dict) -> dict:
    return apply_arm(bundle, ARM_FOLLOW_LIVE)
