"""裁决臂 selfmod_freeze_first（首触冻片）。

第一次命中改写地址时的指令片冻成唯一依据；之后的补丁只记 PATCH 事件，
不改正文、不换关键点。
"""

from __future__ import annotations

from engine.selfmod_policy import ARM_FREEZE_FIRST, apply_arm


def apply(bundle: dict) -> dict:
    return apply_arm(bundle, ARM_FREEZE_FIRST)
