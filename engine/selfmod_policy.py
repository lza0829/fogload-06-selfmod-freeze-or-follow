"""topic-06 两种还原纪律的共享落库逻辑。

两个策略包（engine.policies.selfmod_freeze_first / selfmod_follow_live）的 handler
都只把各自的 arm 常量传进来；本模块负责从 bundle 自带的自改台账里选出唯一依据片，
并把同一套权威结论写进动态迹 / 荷载还原 / 关键点对读三类 bundle 的观测字段。

纪律是纯函数式的：不维护任何“当前正文”共享状态，不读写别的会话；每个 bundle
只依据自己那条迹解析出的台账 + 当前拨号臂得出结论。beta 等从不自改的样本走
peer-stable 中性分支，原始还原结果一个字节都不动（peer_sample_safe 依赖这一点）。
"""

from __future__ import annotations

from typing import Any, Dict, List

from engine.present import table
from engine.selfmod_ledger import (
    authority_for_arm,
    build_arm_contrast,
    labels as arm_labels,
    ledger_from_bundle,
    load_arm_manifest,
)

ARM_FREEZE_FIRST = "selfmod_freeze_first"
ARM_FOLLOW_LIVE = "selfmod_follow_live"

_FREEZE_RULE = "第一次命中该地址时的指令片冻成唯一依据；之后补丁只记事件，不得改正文。"
_FOLLOW_RULE = "始终跟最新一次补丁后的直播片；旧片不得再进交付。"


def _bundle_kind(out: dict) -> str:
    if "missing" in out and isinstance(out.get("got"), list):
        return "keypoints"
    if "want" in out and "dynamic" in out:
        return "recover"
    if "events" in out and "trace_path" in out:
        return "dynamic"
    return "generic"


def _patch_narrative(ledger: dict) -> str:
    patches = ledger.get("patches") or []
    if not patches:
        return "迹中没有 PATCH 事件"
    parts = []
    for p in patches:
        offs = p.get("diff_offsets") or []
        span = f"，改写字节偏移 {offs[0]}..{offs[-1]}" if offs else ""
        parts.append(
            f"seq{p.get('seq')} @ {p.get('va')} {p.get('from_gen')}->{p.get('to_gen')} "
            f"({p.get('kind')}){span}"
        )
    return "；".join(parts)


def _gate(auth: dict, ledger: dict, arm: str) -> tuple[bool, List[str]]:
    """权威片与清单/迹内执行结果的一致性闸门；任何一处打架都判失败。"""
    problems: List[str] = []
    manifest = load_arm_manifest()
    spec = (manifest.get("arms") or {}).get(arm) or {}
    expect_body = spec.get("payload_text")
    expect_keys = spec.get("keypoints") or []
    if not auth.get("available"):
        problems.append(auth.get("reason") or "所选依据片不可用")
    if not ledger.get("consistent", True):
        problems.extend(ledger.get("conflicts") or ["台账存在不一致"])
    if expect_body and auth.get("body") != expect_body:
        problems.append("所选片解码正文与裁决清单不一致")
    if expect_keys and sorted(auth.get("keypoints") or []) != sorted(expect_keys):
        problems.append(
            f"关键点不一致：迹={auth.get('keypoints')} 清单={expect_keys}"
        )
    if auth.get("keypoint_conflict"):
        problems.append(f"关键点越界：{auth['keypoint_conflict']}")
    return not problems, problems


def _arm_block_lines(arm: str, label: str, auth: dict, ledger: dict, gate_ok: bool,
                     problems: List[str]) -> List[str]:
    gen = auth.get("generation")
    role = auth.get("role")
    lines = [
        f"裁决臂：{label}（{arm}）",
        f"唯一依据片：同一虚拟地址 {auth.get('va')} 的 gen{gen} 指令片"
        f"（role={role}，{auth.get('slice_len')} 字节，指纹 sha256:{auth.get('slice_sha8')}）",
        f"纪律：{_FREEZE_RULE if arm == ARM_FREEZE_FIRST else _FOLLOW_RULE}",
        f"补丁序列：{_patch_narrative(ledger)}",
        f"该片解码交付正文：{auth.get('body') or '（空）'}",
        f"该片携带关键点：{'、'.join(auth.get('keypoints') or []) or '（无）'}",
    ]
    if arm == ARM_FREEZE_FIRST:
        lines.append("后续补丁只作为 PATCH 事件留痕，冻片正文与关键点不被补丁改写。")
    else:
        lines.append("gen0 首触旧片已剔除出交付，只保留最后一次补丁后的直播片。")
    lines.append("迹-还原一致性：" + ("一致（SLICE 字节解码 = 目标执行后写下的 GEN_BODY）"
                                    if gate_ok else "打架：" + "；".join(problems)))
    return lines


def apply_arm(bundle: Dict[str, Any], arm: str) -> Dict[str, Any]:
    """把当前拨号臂的纪律结论应用到任意观测 bundle；返回新的 bundle 视图。"""
    out = dict(bundle)
    labels = arm_labels()
    label = labels.get(arm) or {
        ARM_FREEZE_FIRST: "首触冻片",
        ARM_FOLLOW_LIVE: "跟直播补丁",
    }.get(arm, arm)

    out["policy_applied"] = True
    out["active_arm"] = arm
    out["arm_label"] = label

    ledger = ledger_from_bundle(out)
    is_selfmod = bool(ledger and ledger.get("selfmod"))
    out["ledger_selfmod"] = is_selfmod

    # 中性分支：样本指令区从不自改（beta），纪律题不碰它，原样保留还原/关键点结果。
    if not is_selfmod:
        note = "该样本指令区从不自改，冻片/跟播两档都不改变其稳定还原。"
        out["authority"] = None
        out["authority_gen"] = None
        out["policy_scope"] = "peer-stable"
        out["arm_note"] = note
        # 幂等：外层 harness 可能对同一 bundle 二次 apply，先去掉旧注记再追加。
        out["lines"] = [l for l in (out.get("lines") or []) if l != note] + [note]
        return out

    auth = authority_for_arm(ledger, arm) or {"arm": arm, "available": False}
    contrast = build_arm_contrast(ledger)
    gate_ok, problems = _gate(auth, ledger, arm)
    out["authority"] = auth
    out["arm_contrast"] = contrast
    out["authority_gen"] = auth.get("generation")
    out["arm_gate_ok"] = gate_ok

    kind = _bundle_kind(out)

    if kind == "recover":
        body = auth.get("body") or ""
        keys = list(auth.get("keypoints") or [])
        out["got"] = body
        out["want"] = (load_arm_manifest().get("arms", {}).get(arm, {}) or {}).get(
            "payload_text", body
        )
        out["match"] = gate_ok
        out["ok"] = bool(gate_ok)
        out["summary"] = (
            f"荷载还原·{label}：以同址 gen{auth.get('generation')}（{auth.get('role')}）"
            f"指令片为唯一依据，解出 {len(body)} 字符正文；"
            + ("与迹内 GEN_BODY、裁决清单全部对齐。" if gate_ok
               else "依据链不一致，整笔判错：" + "；".join(problems))
        )
        out["lines"] = _arm_block_lines(arm, label, auth, ledger, gate_ok, problems)
        out["table"] = table(
            ["裁决口径", "内容"],
            [
                ["样本", out.get("sample_id", "alpha")],
                ["裁决臂", f"{label}（{arm}）"],
                ["依据世代", f"gen{auth.get('generation')} / {auth.get('role')}"],
                ["同一虚拟地址", str(auth.get("va"))],
                ["指令片指纹", f"{auth.get('slice_len')}B · sha256:{auth.get('slice_sha8')}"],
                ["补丁事件", _patch_narrative(ledger)],
                ["交付正文", body or "（空交付）"],
                ["关键点", "、".join(keys) or "（无）"],
                ["一致性闸门", "通过" if gate_ok else "失败：" + "；".join(problems)],
            ],
        )
        return out

    if kind == "keypoints":
        keys = list(auth.get("keypoints") or [])
        out["got"] = keys
        out["missing"] = [] if gate_ok else list(
            (load_arm_manifest().get("arms", {}).get(arm, {}) or {}).get("keypoints") or []
        )
        out["ok"] = bool(gate_ok)
        out["summary"] = (
            f"关键点对读·{label}：关键点跟随所选 gen{auth.get('generation')}"
            f"（{auth.get('role')}）指令片，共 {len(keys)} 个；"
            + ("全部命中且与裁决清单一致。" if gate_ok
               else "对读失败：" + "；".join(problems))
        )
        out["lines"] = _arm_block_lines(arm, label, auth, ledger, gate_ok, problems)
        out["table"] = table(
            ["关键点", "结果", "所属依据片"],
            [[k, "命中", f"gen{auth.get('generation')}（{auth.get('role')}）"] for k in keys]
            or [["（无）", "缺失", "-"]],
        )
        return out

    if kind == "dynamic":
        # 动态迹页保留原始采集健康度，同时把当前裁决的权威结论追加为确定性块。
        base_lines = out.get("_base_lines")
        if base_lines is None:
            base_lines = list(out.get("lines") or [])
            out["_base_lines"] = base_lines
        out["lines"] = base_lines + _arm_block_lines(arm, label, auth, ledger, gate_ok, problems)
        out["ok"] = bool(out.get("ok")) and gate_ok
        out["delivered_body"] = auth.get("body")
        out["arm_keypoints"] = list(auth.get("keypoints") or [])
        return out

    # generic：只挂结论字段与行，不动其它页面结构
    out["lines"] = list(out.get("lines") or []) + _arm_block_lines(
        arm, label, auth, ledger, gate_ok, problems
    )
    out["ok"] = bool(out.get("ok", True)) and gate_ok
    return out
