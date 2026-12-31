#!/usr/bin/env bash
# 在 repo sync + scripts/install-device-tree.sh 之后运行：
# 把 2026-12-31 成功构建时云主机上的全部源码改动覆盖回源码树，
# 并删除已被源码版替代的 vendor 预编译音频库。
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="${AVIUM_SRC:-$HOME/avium}"
TARBALL="$PROJECT_DIR/build-fixes.tar.gz"
DELETED="$PROJECT_DIR/build-fixes-deleted.txt"

if [ ! -d "$SRC_DIR/.repo" ]; then
  echo "$SRC_DIR 不是 AviumUI 源码根，请先运行 scripts/init-source.sh" >&2
  exit 1
fi
if [ ! -f "$TARBALL" ]; then
  echo "缺少 $TARBALL" >&2
  exit 1
fi

tar xzf "$TARBALL" -C "$SRC_DIR"
echo "已覆盖构建修复文件：$(tar tzf "$TARBALL" | wc -l) 个"

while IFS= read -r rel; do
  [ -n "$rel" ] || continue
  rm -f "$SRC_DIR/$rel"
done < "$DELETED"
echo "已删除 vendor 中已被源码版替代的预编译文件：$(grep -c . "$DELETED") 个"

echo
echo "构建修复已应用。还需要："
echo "  - 如缺少 clang-r563880c，运行 bash scripts/fetch-clang-r563880c.sh"
echo "  - 然后运行 bash scripts/build.sh bacon"
