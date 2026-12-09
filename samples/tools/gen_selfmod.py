#!/usr/bin/env python3
"""生成 topic-06 自改样本的两份指令片数据与双裁决台账清单。

唯一事实源：这里定义两套正文（gen0 首触片 / gen1 补丁后直播片）与各自关键点，
用固定槽内异或键编码后写成 C 头文件（二进制里不出现明文/关键点字面量），
同时写出 engine 侧核对用的 selfmod_arms.json 清单。

运行：python3 samples/tools/gen_selfmod.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "samples" / "src"
EXPECTED = ROOT / "samples" / "expected"

KEY = 0x5A  # 与槽内指令片段使用的异或键一致；主题 06 不引入密钥世代

# gen0 = 第一次命中同一虚拟地址时冻住的指令片：正文延续晨雾样本的经典荷载。
BODY_FREEZE = "FOGLOAD-ALPHA::harbor-clearance-protocol-v3"
KEYS_FREEZE = ["harbor-clearance", "protocol-v3"]

# gen1 = 最后一次补丁之后的直播指令片：跟播档唯一可交付的正文。
BODY_FOLLOW = "FOGLOAD-06::same-va-two-slices::follow-live"
KEYS_FOLLOW = ["same-va-two-slices", "follow-live"]

# 槽内指令片段布局（与 sample_alpha.c 的槽构造器严格一致）。
#   [0:CODE_LEN] 固定机器码模板（含 movabs rsi, &ENC 绝对地址与 cmp 长度立即数）
#   [ENC_OFF:ENC_OFF+BODY_LEN] 被异或编码的正文块（补丁改写的核心）
CODE_LEN = 37
ENC_OFF = CODE_LEN
SLOT_LEN = CODE_LEN + len(BODY_FREEZE)  # 两版正文等长 => 同一 VA 上两片等长


def enc_bytes(text: str) -> list[int]:
    return [c ^ KEY for c in text.encode("ascii")]


def c_array(name: str, data: list[int]) -> str:
    rows = []
    for i in range(0, len(data), 12):
        chunk = ", ".join(f"0x{b:02x}" for b in data[i : i + 12])
        rows.append("    " + chunk + ("," if i + 12 < len(data) else ""))
    return f"static const unsigned char {name}[{len(data)}] = {{\n" + "\n".join(rows) + "\n};\n"


def main() -> int:
    assert len(BODY_FREEZE) == len(BODY_FOLLOW) == 43, "两版正文必须等长，保证同 VA 两片等长"
    for k in KEYS_FREEZE + KEYS_FOLLOW:
        assert k not in BODY_FREEZE or k in KEYS_FREEZE
        assert all(32 <= ord(c) < 127 for c in k)

    enc_freeze = enc_bytes(BODY_FREEZE)
    enc_follow = enc_bytes(BODY_FOLLOW)
    kf = [enc_bytes(k) for k in KEYS_FREEZE]
    kl = [enc_bytes(k) for k in KEYS_FOLLOW]

    header = f"""/* 自动生成：samples/tools/gen_selfmod.py —— 勿手改。
 * topic-06 selfmod-freeze-or-follow：同一解码指令区（g_decode_slot）在运行中
 * 被改写，gen0=首触冻片（{len(BODY_FREEZE)} 字节正文），gen1=补丁后直播片。
 * 所有敏感正文/关键点均以 XOR 0x{KEY:02X} 编码存放，二进制静态串扫看不到明文。
 */
#ifndef FOGLOAD_SELFMOD_SLOT_DATA_H
#define FOGLOAD_SELFMOD_SLOT_DATA_H

#define FOGLOAD_SLOT_KEY 0x{KEY:02X}
#define FOGLOAD_SLOT_CODE_LEN {CODE_LEN}
#define FOGLOAD_SLOT_ENC_OFF {ENC_OFF}
#define FOGLOAD_SLOT_BODY_LEN {len(BODY_FREEZE)}
#define FOGLOAD_SLOT_LEN {SLOT_LEN}

{c_array("SLOT_ENC_GEN0", enc_freeze)}
{c_array("SLOT_ENC_GEN1", enc_follow)}
{c_array("SLOT_KEY_GEN0_A", kf[0])}
{c_array("SLOT_KEY_GEN0_B", kf[1])}
{c_array("SLOT_KEY_GEN1_A", kl[0])}
{c_array("SLOT_KEY_GEN1_B", kl[1])}

#endif /* FOGLOAD_SELFMOD_SLOT_DATA_H */
"""
    (SRC / "selfmod_slot_data.h").write_text(header, encoding="utf-8")

    manifest = {
        "topic": "06-selfmod-freeze-or-follow",
        "sample_id": "alpha",
        "fixture": "selfmod",
        "slot_symbol": "g_decode_slot",
        "rewrite_symbol": "selfmod_apply_patch",
        "layout": "fogload-slot-v1",
        "codec": {
            "rule": "slot_bytes[enc_off:enc_off+body_len] each byte XOR key",
            "enc_off": ENC_OFF,
            "code_len": CODE_LEN,
            "key": KEY,
            "key_hex": f"0x{KEY:02x}",
            "slot_len": SLOT_LEN,
            "body_len": len(BODY_FREEZE),
        },
        "patch_sequence": [
            {
                "seq": 1,
                "breakpoint": "selfmod_apply_patch",
                "va_field": "g_decode_slot",
                "from_generation": 0,
                "to_generation": 1,
                "kind": "rewrite-slot-bytes",
                "note": "同一虚拟地址上的指令片由 gen0 改写为 gen1；PATCH 只记事件。",
            }
        ],
        "arms": {
            "selfmod_freeze_first": {
                "label": "首触冻片",
                "generation": 0,
                "role": "first_hit",
                "payload_text": BODY_FREEZE,
                "keypoints": KEYS_FREEZE,
                "discipline": "第一次命中该地址时的指令片冻成唯一依据；之后补丁只记事件，不得改正文。",
            },
            "selfmod_follow_live": {
                "label": "跟直播补丁",
                "generation": 1,
                "role": "latest",
                "payload_text": BODY_FOLLOW,
                "keypoints": KEYS_FOLLOW,
                "discipline": "始终跟最新一次补丁后的直播片；旧片不得再进交付。",
            },
        },
    }
    (EXPECTED / "selfmod_arms.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {SRC / 'selfmod_slot_data.h'}")
    print(f"wrote {EXPECTED / 'selfmod_arms.json'}")
    print(f"slot_len={SLOT_LEN} body_len={len(BODY_FREEZE)} enc_off={ENC_OFF} key=0x{KEY:02x}")
    print(f"freeze body: {BODY_FREEZE}")
    print(f"follow body: {BODY_FOLLOW}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
