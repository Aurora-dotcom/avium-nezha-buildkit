#!/usr/bin/env bash
# 把本仓库里的设备树复制进源码树，并给 sm8850-common 打 AviumUI 适配补丁。
# repo sync 之后需要重新运行（它不属于 repo 管理，补丁也会被 sync 还原）。
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="${AVIUM_SRC:-$HOME/avium}"

if [ ! -d "$SRC_DIR/.repo" ]; then
  echo "$SRC_DIR 不是 AviumUI 源码根（缺少 .repo），请先运行 scripts/init-source.sh" >&2
  exit 1
fi

# 1. 设备树（不在 manifest 中，直接复制）
rm -rf "$SRC_DIR/device/xiaomi/nezha"
mkdir -p "$SRC_DIR/device/xiaomi"
cp -a "$PROJECT_DIR/device/xiaomi/nezha" "$SRC_DIR/device/xiaomi/nezha"
chmod +x "$SRC_DIR/device/xiaomi/nezha/"*.py 2>/dev/null || true

# 2. 公共设备树补丁（幂等）
PATCH="$PROJECT_DIR/patches/0001-sm8850-common-avium.patch"
COMMON_DIR="$SRC_DIR/device/xiaomi/sm8850-common"
if [ ! -d "$COMMON_DIR" ]; then
  echo "缺少 $COMMON_DIR，请先 repo sync" >&2
  exit 1
fi

if git -C "$COMMON_DIR" apply --check "$PATCH" 2>/dev/null; then
  git -C "$COMMON_DIR" apply "$PATCH"
  echo "已应用补丁：0001-sm8850-common-avium.patch"
elif git -C "$COMMON_DIR" apply --reverse --check "$PATCH" 2>/dev/null; then
  echo "补丁已应用，跳过"
else
  echo "补丁无法应用：sm8850-common 可能已更新，请对照 docs/porting-notes.md 重新生成补丁。" >&2
  exit 1
fi

echo "设备树已安装到 $SRC_DIR/device/xiaomi/nezha"
