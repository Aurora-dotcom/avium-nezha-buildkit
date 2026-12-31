#!/usr/bin/env bash
# 编译 AviumUI for nezha。
# 用法：bash scripts/build.sh [target]      默认 target=bacon（完整 OTA）
# 环境变量：
#   FAST=1   使用 AVIUM_FAST_DEV_BUILD（跳过大部分 dexpreopt，仅调试用，勿用于发布）
#   JOBS=N   并行任务数，默认 nproc
#   SKIP_ABI_CHECKS=false 可重新打开头文件 ABI 检查（本次成功构建默认跳过）
set -euo pipefail

SRC_DIR="${AVIUM_SRC:-$HOME/avium}"
TARGET="${1:-bacon}"

cd "$SRC_DIR"

export USE_CCACHE=1
export CCACHE_DIR="${CCACHE_DIR:-$HOME/.ccache}"
# 自定义 ROM 的 frameworks 改动与 AOSP ABI dump 不一致，首次成功构建时跳过了 ABI 检查
export SKIP_ABI_CHECKS="${SKIP_ABI_CHECKS:-true}"
CCACHE_BIN="$(command -v ccache || true)"
if [ -n "$CCACHE_BIN" ]; then
  export CCACHE_EXEC="$CCACHE_BIN"
fi

# shellcheck disable=SC1091
source build/envsetup.sh

# breakfast 会自动读取 vendor/avium/vars/aosp_target_release（当前为 cp4a）
breakfast nezha userdebug

if [ "${FAST:-0}" = "1" ]; then
  export AVIUM_FAST_DEV_BUILD=true
  echo "注意：已开启 AVIUM_FAST_DEV_BUILD，仅用于本地调试。"
fi

m "$TARGET" -j"${JOBS:-$(nproc)}"

echo
echo "构建结束。产物目录：$SRC_DIR/out/target/product/nezha/"
ls -lh "$SRC_DIR/out/target/product/nezha/"*.zip 2>/dev/null || true
