"""关键点对读：动态出现的标志串是否覆盖期望集合。"""

from __future__ import annotations

from engine.catalog import get_sample, load_expected
from engine.dynamic_trace import run_dynamic
from engine.present import lines_of, table, view


def compare_keypoints(sample_id: str, dynamic: dict | None = None) -> dict:
    meta = get_sample(sample_id)
    expected = load_expected(sample_id)
    want = list(expected.get("keypoints") or [])
    dyn = dynamic if dynamic is not None else run_dynamic(sample_id)
    got = list(dyn.get("keypoints") or [])
    missing = [k for k in want if k not in got]
    extra = [k for k in got if k not in want]
    ok = not missing

    rows = []
    for k in want:
        rows.append([k, "命中" if k in got else "缺失"])
    for k in extra:
        rows.append([k, "多余"])

    summary = (
        f"{meta['name']} 关键点对读：期望 {len(want)}，命中 {len(want) - len(missing)}，"
        f"缺失 {len(missing)}，多余 {len(extra)}"
    )
    out = view(
        "关键点对读",
        summary,
        lines=lines_of(
            f"缺失：{'、'.join(missing) if missing else '无'}",
            f"多余：{'、'.join(extra) if extra else '无'}",
        ),
        table_data=table(["关键点", "结果"], rows or [["（无）", "-"]]),
    )
    out.update(
        {
            "ok": ok,
            "sample_id": sample_id,
            "missing": missing,
            "got": got,
            # 让策略 handler 能从本次动态迹的台账里按裁决臂选世代关键点
            "dynamic": dyn,
        }
    )
    # 与 recover 同口径：裸调用也要按当前裁决臂选择所属世代的关键点集合。
    from engine.policy_runtime import apply_to_bundle, surface_ready

    if surface_ready()[0]:
        out = apply_to_bundle(out)
    return out
