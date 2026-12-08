"""失败对照：静态路径失败 vs 动态路径成功，写成人话对照。"""

from __future__ import annotations

from engine.catalog import get_sample
from engine.dynamic_trace import run_dynamic
from engine.payload_recover import recover
from engine.present import lines_of, table, view
from engine.static_scan import scan_sample


def compare_paths(sample_id: str) -> dict:
    meta = get_sample(sample_id)
    static = scan_sample(sample_id)
    dyn = run_dynamic(sample_id)
    rec = recover(sample_id, dynamic=dyn)

    static_fail = bool(static.get("static_failed"))
    dyn_ok = bool(dyn.get("ok"))
    rec_ok = bool(rec.get("ok"))

    summary = (
        f"{meta['name']} 对照：静态{'失败' if static_fail else '不应通过'}，"
        f"动态{'成功' if dyn_ok else '失败'}，还原{'对齐' if rec_ok else '未齐'}"
    )
    out = view(
        "失败对照",
        summary,
        lines=lines_of(
            "静态扫读应拿不到明文与关键点。",
            "动态调试迹应能吐出荷载与关键点。",
            "两者结论必须相反：静态失败、动态成功。",
        ),
        table_data=table(
            ["路径", "结果", "说明"],
            [
                ["静态扫读", "失败" if static_fail else "异常通过", static.get("summary", "")],
                ["动态调试迹", "成功" if dyn_ok else "失败", dyn.get("summary", "")],
                ["荷载还原", "对齐" if rec_ok else "不对齐", rec.get("summary", "")],
            ],
        ),
    )
    out.update(
        {
            "ok": static_fail and dyn_ok and rec_ok,
            "sample_id": sample_id,
            "static_failed": static_fail,
            "dynamic_ok": dyn_ok,
            "recover_ok": rec_ok,
        }
    )
    return out
