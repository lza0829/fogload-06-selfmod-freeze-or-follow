#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
mkdir -p "$ROOT/bin"

# 规范构建路径是 Docker 镜像里的 gcc（带 -g，供 gdb 改写断点符号解析）。
# 极简环境没有 cc/gcc/clang 时，回退到已安装的 ziglang（musl 静态目标）。
CC_BIN=""
for cand in cc gcc clang; do
    if command -v "$cand" >/dev/null 2>&1; then
        CC_BIN="$cand"
        break
    fi
done

if [ -n "$CC_BIN" ]; then
    "$CC_BIN" -O0 -g -o "$ROOT/bin/sample_alpha" "$ROOT/src/sample_alpha.c"
    "$CC_BIN" -O0 -g -o "$ROOT/bin/sample_beta" "$ROOT/src/sample_beta.c"
    echo "built alpha beta with $CC_BIN"
else
    ZIG_PY=""
    if command -v python3 >/dev/null 2>&1 && python3 -c "import ziglang" >/dev/null 2>&1; then
        ZIG_PY="python3"
    elif [ -x /tmp/fogvenv/bin/python ] && /tmp/fogvenv/bin/python -c "import ziglang" >/dev/null 2>&1; then
        ZIG_PY="/tmp/fogvenv/bin/python"
    fi
    if [ -z "$ZIG_PY" ]; then
        echo "no C compiler (cc/gcc/clang) and no ziglang available" >&2
        exit 1
    fi
    # 与 gcc 分支一致用 -O0 -g：-O0 让槽内手工机器码片段的 ABI 假设最保守，
    # -g 提供 selfmod_apply_patch 等符号供 gdb 改写断点解析。
    "$ZIG_PY" -m ziglang cc -target x86_64-linux-musl -O0 -g \
        -o "$ROOT/bin/sample_alpha" "$ROOT/src/sample_alpha.c"
    "$ZIG_PY" -m ziglang cc -target x86_64-linux-musl -O0 -g \
        -o "$ROOT/bin/sample_beta" "$ROOT/src/sample_beta.c"
    echo "built alpha beta with ziglang ($ZIG_PY)"
fi
