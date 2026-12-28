#!/bin/bash
# Source this file (bash) to configure the environment expected by
# smart_run/Makefile and smart_run/tests/lib/Makefile.
#
#   source smart_run/setup/setup.sh
#
# It points CODE_BASE_PATH at the pristine vendored RTL and TOOL_EXTENSION at
# the ci/toolchain shim that adapts the upstream T-HEAD toolchain invocation to
# Debian riscv64-linux-gnu-gcc + clang.

_c910_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export CODE_BASE_PATH="$_c910_root/C910_RTL_FACTORY"
export TOOL_EXTENSION="$_c910_root/ci/toolchain"
unset _c910_root

echo "CODE_BASE_PATH=$CODE_BASE_PATH"
echo "TOOL_EXTENSION=$TOOL_EXTENSION"
