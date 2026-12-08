"""内存切片：展示动态迹里各阶段十六进制片，便于对照解码过程。"""

from __future__ import annotations

from pathlib import Path

from engine.catalog import get_sample
from engine.dynamic_trace import run_dynamic
from engine.present import lines_of, table, view


def slices_for(sample_id: str, dynamic: dict | None = None) -> dict:
    meta = get_sample(sample_id)
    dyn = dynamic if dynamic is not None else run_dynamic(sample_id)
    trace_path = dyn.get("trace_path")
    rows = []
    if trace_path and Path(trace_path).is_file():
        stage = "-"
        for line in Path(trace_path).read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("EVENT "):
                # EVENT stage=xxx len=n
                parts = dict(
                    p.split("=", 1) for p in line[6:].split() if "=" in p
                )
                stage = parts.get("stage", stage)
            elif line.startswith("HEX "):
                hx = line[4:].strip()
                preview = " ".join(hx[i : i + 2] for i in range(0, min(len(hx), 32), 2))
                if len(hx) > 32:
                    preview += " …"
                rows.append([stage, str(len(hx) // 2), preview])

    summary = f"{meta['name']} 共整理 {len(rows)} 片内存摘录"
    out = view(
        "内存切片",
        summary,
        lines=lines_of(
            "切片来自动态转储，按阶段顺序排列。",
            f"运行编号 {dyn.get('run_id') or '-'}",
        ),
        table_data=table(["阶段", "字节数", "十六进制摘录"], rows or [["（无）", "0", "-"]]),
    )
    out["sample_id"] = sample_id
    out["slice_count"] = len(rows)
    return out
