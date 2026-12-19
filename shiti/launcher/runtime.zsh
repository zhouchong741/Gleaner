#!/bin/zsh
# Build-time dependency only. No source or package environment is modified.
set -euo pipefail
umask 077
if (( $# != 1 )) || [[ "$1" != /* || "${1:t}" != Contents ]]; then
    print -u2 '用法：runtime.zsh /绝对路径/拾题.app/Contents'
    exit 2
fi
source_python="${SHITI_BUILD_PYTHON:-$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3}"
if [[ ! -x "$source_python" ]]; then
    print -u2 '未找到构建用 Python，请设置 SHITI_BUILD_PYTHON。'
    exit 1
fi
exec "$source_python" -I -B "${0:A:h}/runtime_build.py" "$1"
