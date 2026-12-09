# fogload topic-06: 在自改样本 alpha 的改写断点上反复踩点。
#
# 用法（在仓库根目录）：
#   gdb -batch -nx -x samples/tools/rewrite_breakpoint.gdb samples/bin/sample_alpha
# 或交互式：
#   gdb samples/bin/sample_alpha
#   (gdb) source samples/tools/rewrite_breakpoint.gdb
#
# 每次运行样本只会发生一次 selfmod_apply_patch 改写（同一 VA：g_decode_slot），
# 所以“反复踩”= 反复启动本脚本/驱动（engine/debugger.py 默认跑多个会话）。
# 断点入口处 rdi 即槽地址；此时片还是 gen0（首触冻片）；
# finish 到补丁函数返回后，同一地址已是 gen1（跟直播片）。

set pagination off
set confirm off
set print thread-events off
set width 240
set height 0

break selfmod_apply_patch

commands
  silent
  printf "FOGLOAD_HIT entry slot=%p\n", $rdi
  set $fog_slot = $rdi
  x/80xb $fog_slot
  printf "FOGLOAD_ABOUT_TO_FINISH patch body rewrites this page at the same VA\n"
  finish
  printf "FOGLOAD_HIT exit slot=%p\n", $fog_slot
  x/80xb $fog_slot
  continue
end

run

quit
