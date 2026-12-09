"""失败对照：静态路径失败 vs 动态路径成功，并在 topic-06 样本上给出
首触冻片档 vs 跟直播补丁档的逐维数据对照（不是按钮文案替换）。

对外（/api/contrast 与 harness.suite 附带的 contrast）共用本模块产出的同一份
台账口径：两档正文、关键点、指令片指纹、补丁偏移全部来自同一条动态迹的 SLICE/PATCH。
"""

from __future__ import annotations

from engine.catalog import get_sample
from engine.dial_store import read_dial
from engine.dynamic_trace import run_dynamic
from engine.payload_recover import recover
from engine.present import lines_of, table, view
from engine.selfmod_ledger import build_arm_contrast, ledger_from_bundle
from engine.static_scan import scan_sample


def _path_table(static: dict, dyn: dict, rec: dict) -> dict:
    return table(
        ["路径", "结果", "说明"],
        [
            ["静态扫读", "失败" if static.get("static_failed") else "异常通过", static.get("summary", "")],
            ["动态调试迹", "成功" if dyn.get("ok") else "失败", dyn.get("summary", "")],
            ["荷载还原", "对齐" if rec.get("ok") else "不对齐", rec.get("summary", "")],
        ],
    )


def compare_paths(sample_id: str) -> dict:
    meta = get_sample(sample_id)
    static = scan_sample(sample_id)
    dyn = run_dynamic(sample_id)
    rec = recover(sample_id, dynamic=dyn)

    static_fail = bool(static.get("static_failed"))
    dyn_ok = bool(dyn.get("ok"))
    rec_ok = bool(rec.get("ok"))
    dial = read_dial()
    current_arm = dial.get("arm")

    ledger = ledger_from_bundle(dyn)
    is_selfmod = bool(ledger and ledger.get("selfmod"))

    # ---- 非自改样本（beta）：保持原有三路径对照，纪律题不碰它 ----
    if not is_selfmod:
        summary = (
            f"{meta['name']} 对照：静态{'失败' if static_fail else '不应通过'}，"
            f"动态{'成功' if dyn_ok else '失败'}，还原{'对齐' if rec_ok else '未齐'}；"
            "该样本指令区从不自改，冻片/跟播两档口径相同，稳定还原不受拨号影响。"
        )
        out = view(
            "失败对照",
            summary,
            lines=lines_of(
                "静态扫读应拿不到明文与关键点。",
                "动态调试迹应能吐出荷载与关键点。",
                "两者结论必须相反：静态失败、动态成功。",
                "本样本无同一 VA 两套指令片，不产生冻片/跟播分歧。",
            ),
            table_data=_path_table(static, dyn, rec),
        )
        out.update(
            {
                "ok": static_fail and dyn_ok and rec_ok,
                "sample_id": sample_id,
                "static_failed": static_fail,
                "dynamic_ok": dyn_ok,
                "recover_ok": rec_ok,
                "active_arm": current_arm,
                "arm_label": rec.get("arm_label"),
                "selfmod": False,
            }
        )
        return out

    # ---- topic-06 自改样本：冻片档 vs 跟播档数据对照为主表 ----
    contrast = build_arm_contrast(ledger)
    fz = contrast["freeze"] or {}
    fl = contrast["follow"] or {}
    current_auth = contrast["freeze"] if current_arm == "selfmod_freeze_first" else (
        contrast["follow"] if current_arm == "selfmod_follow_live" else None
    )

    arm_table = {"headers": contrast["headers"], "rows": contrast["rows"]}
    summary = (
        f"{meta['name']} 自改对照：静态扫读仍单独失败={static_fail}；"
        f"同一 VA {ledger.get('va')} 上两代指令片解出两套互斥正文"
        f"（冻片 gen{fz.get('generation')} vs 跟播 gen{fl.get('generation')}，"
        f"正文不同={contrast['bodies_differ']}）；"
        f"当前拨号【{current_auth.get('label') if current_auth else current_arm or '未选定'}】"
        f"交付 gen{current_auth.get('generation') if current_auth else '?'} 片。"
    )
    lines = lines_of(
        f"静态路径：{static.get('summary', '')}",
        f"动态路径：{dyn.get('summary', '')}",
        f"还原路径（当前臂 {current_arm}）：{rec.get('summary', '')}",
        "判读：两行“交付正文”必须是两套不同的片正文；把拨号翻到另一臂并重跑，"
        "还原/关键点/迹页结论必须整体落到另一版片上。",
        f"台账一致性：{'通过' if contrast['consistent'] else '打架：' + '；'.join(contrast['conflicts'])}",
    )
    out = view("失败对照·冻片 vs 跟播", summary, lines=lines, table_data=arm_table)
    out.update(
        {
            "ok": static_fail and dyn_ok and rec_ok and bool(contrast["ok"]),
            "sample_id": sample_id,
            "static_failed": static_fail,
            "dynamic_ok": dyn_ok,
            "recover_ok": rec_ok,
            "selfmod": True,
            "active_arm": current_arm,
            "arm_label": rec.get("arm_label") or (current_auth or {}).get("label"),
            "authority_gen": (current_auth or {}).get("generation"),
            "bodies_differ": bool(contrast["bodies_differ"]),
            "arm_contrast_ok": bool(contrast["ok"]),
            "freeze_body": fz.get("body"),
            "follow_body": fl.get("body"),
            "path_table": _path_table(static, dyn, rec),
            "arm_contrast": contrast,
        }
    )
    return out
