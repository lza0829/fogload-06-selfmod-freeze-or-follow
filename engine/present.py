"""把结构数据收成中文摘要行；观测页只吃这些，不甩原始包。"""

from __future__ import annotations

from typing import Any, Iterable, List, Sequence


def lines_of(*parts: str) -> List[str]:
    return [p for p in parts if p]


def table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> dict:
    return {
        "headers": list(headers),
        "rows": [[("" if c is None else str(c)) for c in row] for row in rows],
    }


def view(title: str, summary: str, *, lines: List[str] | None = None, table_data: dict | None = None) -> dict:
    out = {"title": title, "summary": summary, "lines": lines or []}
    if table_data is not None:
        out["table"] = table_data
    return out
