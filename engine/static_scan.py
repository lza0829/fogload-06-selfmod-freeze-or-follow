"""静态扫读：在二进制里找可打印串；期望明文不得出现，否则样本不合格。"""

from __future__ import annotations

import re
from typing import List

from engine.catalog import get_sample, load_expected
from engine.paths import BIN_DIR
from engine.present import lines_of, table, view

PRINTABLE = re.compile(rb"[\x20-\x7e]{6,}")


def extract_strings(blob: bytes, limit: int = 80) -> List[str]:
    found = []
    for m in PRINTABLE.finditer(blob):
        try:
            s = m.group().decode("ascii")
        except UnicodeDecodeError:
            continue
        found.append(s)
        if len(found) >= limit:
            break
    return found


def scan_sample(sample_id: str) -> dict:
    meta = get_sample(sample_id)
    path = BIN_DIR / meta["binary"]
    expected = load_expected(sample_id)
    plaintext = expected.get("payload_text") or ""
    keypoints = expected.get("keypoints") or []

    if not path.is_file():
        return view(
            "静态扫读",
            f"{meta['name']} 的二进制还不在，先编译样本。",
            lines=["缺少二进制文件"],
        )

    blob = path.read_bytes()
    strings = extract_strings(blob)
    hit_plain = bool(plaintext) and plaintext in "\n".join(strings)
    hit_keys = [k for k in keypoints if any(k in s for s in strings)]

    # 静态成功找到明文 = 样本/扫读配置有问题；合取要求「静态必须失败」
    static_failed = (not hit_plain) and (len(hit_keys) == 0)

    summary = (
        f"{meta['name']} 扫到 {len(strings)} 条可见串；"
        f"明文{'已被静态命中（异常）' if hit_plain else '未出现'}；"
        f"关键点静态命中 {len(hit_keys)}/{len(keypoints)}；"
        f"静态路径判定：{'失败（符合预期）' if static_failed else '不应通过'}"
    )

    rows = [[s[:72], "可见"] for s in strings[:24]]
    out = view(
        "静态扫读",
        summary,
        lines=lines_of(
            f"文件大小 {len(blob)} 字节",
            f"混淆手法：{meta['obfuscation']}",
            "结论：仅靠静态扫读无法还原荷载正文。" if static_failed else "警告：静态已能看到敏感正文，样本需加固。",
        ),
        table_data=table(["可见串摘录", "标记"], rows or [["（无）", "-"]]),
    )
    out["static_failed"] = static_failed
    out["sample_id"] = sample_id
    out["string_count"] = len(strings)
    return out
