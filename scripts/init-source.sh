#!/usr/bin/env bash
# 初始化 AviumUI 源码树，并安装 nezha 设备树。
# 首次同步约 200 GB，耗时取决于网络；重复运行是幂等的。
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="${AVIUM_SRC:-$HOME/avium}"
BRANCH="${AVIUM_BRANCH:-avium-17.2}"
export PATH="$HOME/bin:$PATH"

if ! command -v repo >/dev/null 2>&1; then
  echo "找不到 repo，请先运行 scripts/setup-host.sh" >&2
  exit 1
fi

mkdir -p "$SRC_DIR"
cd "$SRC_DIR"

if [ ! -d .repo ]; then
  repo init -u https://github.com/AviumUI/android_manifests -b "$BRANCH" --git-lfs
fi

mkdir -p .repo/local_manifests
cp "$PROJECT_DIR/local_manifests/avium-nezha.xml" .repo/local_manifests/avium-nezha.xml

repo sync -c -j"${JOBS:-$(nproc)}" --force-sync --no-clone-bundle --no-tags

bash "$PROJECT_DIR/scripts/install-device-tree.sh"

echo
echo "源码已就绪：$SRC_DIR"
echo "开始编译：bash scripts/build.sh bacon"
