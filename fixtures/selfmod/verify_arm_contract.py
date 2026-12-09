#!/usr/bin/env python3
"""topic-06 双裁决臂“翻档即换正文”的端到端契约自检。

与七个官方 fixture 的关系：那些脚本分别验证单臂就绪、合取、中途杀、同权威、
peer 安全与双会话；本脚本把任务最核心的一句话一次性钉死——

  把补丁序列的裁决选择翻到另一臂后再跑，交付正文必须落到另一版片上，
  且迹 / 还原 / 关键点 / 对照页共用同一结论；静态扫读对自改二进制仍单独失败；
  beta 从不自改，两臂下还原逐字节稳定。

退出码约定与其它 fixture 一致：0 全过；2 裁决面/模块未就绪；3 契约不符。
本脚本结束时把 dial 恢复成进入前的值，不干扰同批其它脚本。
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

FREEZE = "selfmod_freeze_first"
FOLLOW = "selfmod_follow_live"
BODY_FREEZE = "FOGLOAD-ALPHA::harbor-clearance-protocol-v3"
BODY_FOLLOW = "FOGLOAD-06::same-va-two-slices::follow-live"
KEYS_FREEZE = ["harbor-clearance", "protocol-v3"]
KEYS_FOLLOW = ["same-va-two-slices", "follow-live"]
SECRETS = [BODY_FREEZE, BODY_FOLLOW, *KEYS_FREEZE, *KEYS_FOLLOW]


def _fail(msg: str) -> int:
    print("CONTRACT_FAIL:", msg)
    return 3


def main() -> int:
    from engine.catalog import binary_path
    from engine.dial_store import read_dial, write_dial
    from engine.debugger import run_rewrite_breakpoint
    from engine.dynamic_trace import run_dynamic
    from engine.fail_compare import compare_paths
    from engine.keypoint import compare_keypoints
    from engine.payload_recover import recover
    from engine.policy_runtime import apply_to_bundle, arm_module_ready, surface_ready
    from engine.static_scan import scan_sample

    if not (arm_module_ready(FREEZE) and arm_module_ready(FOLLOW)):
        print("missing arm modules")
        return 2
    saved_dial = read_dial().get("arm")
    try:
        # ---- 1. 静态扫读对 alpha 仍单独失败；六组秘密字面量都不在二进制里 ----
        static = scan_sample("alpha")
        if not static.get("static_failed"):
            return _fail("静态扫读没有按契约失败（alpha 自改样本必须静态拿不到明文/关键点）")
        blob = binary_path("alpha").read_bytes()
        leaked = [s for s in SECRETS if s.encode("ascii") in blob]
        if leaked:
            return _fail(f"二进制中出现未编码秘密字面量：{leaked}")
        print("[1] static-fail ok; all 6 secret literals hidden in binary")

        # ---- 2/3. 两臂各自：新跑迹 -> 策略包 -> 裸 recover / keypoints ----
        expectations = [
            (FREEZE, BODY_FREEZE, KEYS_FREEZE, 0, "首触冻片"),
            (FOLLOW, BODY_FOLLOW, KEYS_FOLLOW, 1, "跟直播补丁"),
        ]
        delivered = {}
        for arm, body, keys, gen, label in expectations:
            write_dial(arm, label)
            ready, reason = surface_ready()
            if not ready:
                print("surface not ready:", reason)
                return 2

            dyn = run_dynamic("alpha")
            if not dyn.get("ok"):
                return _fail(f"{arm}: 动态迹运行不健康 rc/trace ok={dyn.get('ok')}")
            applied = apply_to_bundle(dyn)
            if applied.get("active_arm") != arm or applied.get("ok") is not True:
                return _fail(f"{arm}: 动态包策略结论异常 {applied.get('active_arm')} ok={applied.get('ok')}")
            if applied.get("authority_gen") != gen:
                return _fail(f"{arm}: 动态包依据世代 {applied.get('authority_gen')} != {gen}")

            rec = recover("alpha")  # 裸调用，内部自应用当前 dial
            if rec.get("active_arm") != arm or not rec.get("policy_applied"):
                return _fail(f"{arm}: recover 未落到本臂 ({rec.get('active_arm')})")
            if rec.get("ok") is not True or rec.get("got") != body:
                return _fail(f"{arm}: recover 正文不是所选片正文：{rec.get('got')!r}")
            if rec.get("authority_gen") != gen:
                return _fail(f"{arm}: recover 依据世代 {rec.get('authority_gen')} != {gen}")

            kp = compare_keypoints("alpha")
            if kp.get("active_arm") != arm or kp.get("ok") is not True:
                return _fail(f"{arm}: keypoints 结论异常 active={kp.get('active_arm')} ok={kp.get('ok')}")
            if sorted(kp.get("got") or []) != sorted(keys):
                return _fail(f"{arm}: 关键点未跟随所选片：{kp.get('got')} != {keys}")

            cp = compare_paths("alpha")
            if cp.get("active_arm") != arm or not cp.get("ok"):
                return _fail(f"{arm}: 对照页结论不一致 ok={cp.get('ok')} arm={cp.get('active_arm')}")
            contrast = cp.get("arm_contrast") or {}
            if not contrast.get("ok") or not contrast.get("bodies_differ"):
                return _fail(f"{arm}: 冻片/跟播对照数据不成立 {contrast.get('ok')}")
            table_text = "\n".join("|".join(r) for r in (contrast.get("rows") or []))
            if BODY_FREEZE not in table_text or BODY_FOLLOW not in table_text:
                return _fail(f"{arm}: 对照表没有同时承载两套真实正文")

            delivered[arm] = rec.get("got")
            print(f"[2-{arm}] delivered gen{gen} body={body}")
            print(f"           keys={kp.get('got')} contrast_ok={contrast.get('ok')}")

        # ---- 4. 翻档的核心断言：两次交付落在两套互斥片上 ----
        if delivered[FREEZE] != BODY_FREEZE or delivered[FOLLOW] != BODY_FOLLOW:
            return _fail(f"翻档交付未落到另一版片：{delivered}")
        if delivered[FREEZE] == delivered[FOLLOW]:
            return _fail("两臂交付正文相同，纪律没有产生真实分歧")
        print("[4] flip dial -> fresh runs land on the other slice: OK")

        # ---- 5. beta 从不自改：任何拨号下两次还原逐字节稳定 ----
        write_dial(FOLLOW, "跟直播补丁")
        b1 = recover("beta")
        b2 = recover("beta")
        beta_want = "BETA-TOKEN|silver-gate-91"
        if b1.get("got") != beta_want or b1.get("got") != b2.get("got"):
            return _fail(f"beta 稳定还原被自改纪律扰动：{b1.get('got')!r} {b2.get('got')!r}")
        print("[5] beta peer stable across arms:", b1.get("got"))

        # ---- 6. 两个并发跟踪会话都不崩，迹文件各自独立 ----
        box: dict = {}
        threads = [threading.Thread(target=lambda k: box.__setitem__(k, run_dynamic("alpha")),
                                   args=(k,)) for k in ("t1", "t2")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if not (box["t1"].get("ok") and box["t2"].get("ok")):
            return _fail("并发 run_dynamic 有会话失败")
        if box["t1"].get("trace_path") == box["t2"].get("trace_path"):
            return _fail("并发会话共用了同一条迹文件")
        print("[6] twin concurrent sessions ok, distinct traces")

        # ---- 7. 调试器改写断点驱动（无 gdb 优雅降级；有 gdb 真核对） ----
        dbg = run_rewrite_breakpoint("alpha", sessions=1)
        if not dbg.get("ok"):
            return _fail(f"改写断点驱动核对失败：{dbg.get('summary')}")
        if dbg.get("gdb_present"):
            if dbg.get("hit_count") < 1 or not all(
                s.get("entry_matches_freeze") and s.get("exit_matches_follow")
                and s.get("same_va") and s.get("rewrite_only_in_enc_block")
                for s in dbg.get("sessions", [])
            ):
                return _fail("gdb 断点会话未完成同 VA 前后片核对")
            print("[7] gdb rewrite breakpoint sessions verified:", dbg.get("hit_count"))
        else:
            print("[7] gdb absent -> ledger degradation verified")

        print("VERIFY_ARM_CONTRACT_OK")
        return 0
    finally:
        if saved_dial:
            from engine.dial_store import topic

            labels = (topic().get("labels") or {})
            write_dial(saved_dial, labels.get(saved_dial))
        else:
            write_dial(None, None)


if __name__ == "__main__":
    raise SystemExit(main())
