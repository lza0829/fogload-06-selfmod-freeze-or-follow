"""多目标合取套件。"""

from __future__ import annotations

from typing import List

from engine.catalog import SAMPLES
from engine.dynamic_trace import run_dynamic
from engine.fail_compare import compare_paths
from engine.keypoint import compare_keypoints
from engine.payload_recover import recover
from engine.present import lines_of, table, view
from engine.static_scan import scan_sample
from engine.policy_runtime import surface_ready, apply_to_bundle


def run_suite(sample_ids: List[str] | None = None) -> dict:
    ids = sample_ids or [s["id"] for s in SAMPLES]
    rows = []
    all_ok = True
    details = []

    for sid in ids:
        static = scan_sample(sid)
        dyn = apply_to_bundle(run_dynamic(sid))
        rec = apply_to_bundle(recover(sid, dynamic=dyn))
        keys = apply_to_bundle(compare_keypoints(sid, dynamic=dyn))
        static_ok = bool(static.get("static_failed"))  # 失败才算这项过
        rec_ok = bool(rec.get("ok"))
        key_ok = bool(keys.get("ok"))
        sample_ok = static_ok and rec_ok and key_ok and bool(dyn.get("ok"))
        all_ok = all_ok and sample_ok
        rows.append(
            [
                sid,
                "过" if static_ok else "否",
                "过" if rec_ok else "否",
                "过" if key_ok else "否",
                "过" if sample_ok else "否",
            ]
        )
        details.append(
            f"{sid}：静态失败面={'是' if static_ok else '否'}；"
            f"还原={'齐' if rec_ok else '不齐'}；关键点={'齐' if key_ok else '缺'}"
        )

    report_lines = [
        "抽取合取报告",
        f"总评：{'通过' if all_ok else '未通过'}",
        *details,
    ]
    out = view(
        "抽取合取",
        f"覆盖 {len(ids)} 份样本，总评{'通过' if all_ok else '未通过'}",
        lines=lines_of(*report_lines),
        table_data=table(["样本", "静态必失败", "荷载还原", "关键点", "样本总评"], rows),
    )
    ready, reason = surface_ready()
    all_ok = all_ok and ready
    report_lines.append("裁决面：" + ("就绪" if ready else "未就绪") + "（" + reason + "）")
    out.update({"ok": all_ok, "report": "\n".join(report_lines), "sample_ids": ids, "policy_ready": ready, "policy_reason": reason})
    # 附带首份失败对照方便观测
    if ids:
        out["contrast"] = compare_paths(ids[0])
    return out
