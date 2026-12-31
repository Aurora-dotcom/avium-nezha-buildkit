#!/usr/bin/env bash
# 从 AOSP android16-qpr2-release 获取内核编译要求的 clang-r563880c。
# AviumUI 17.2 默认的 AOSP 17.2 prebuilts/clang 中没有这个版本。
set -euo pipefail

SRC_DIR="${AVIUM_SRC:-$HOME/avium}"
MIRROR="${AOSP_MIRROR:-https://mirrors.tuna.tsinghua.edu.cn/git/AOSP/}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

git clone --depth 1 --filter=blob:none --no-checkout \
  -b android16-qpr2-release \
  "${MIRROR}platform/prebuilts/clang/host/linux-x86" "$TMP/clang16"

cd "$TMP/clang16"
git sparse-checkout init --cone
git sparse-checkout set clang-r563880c
git checkout -q HEAD

mkdir -p "$SRC_DIR/prebuilts/clang/host/linux-x86"
rm -rf "$SRC_DIR/prebuilts/clang/host/linux-x86/clang-r563880c"
cp -a clang-r563880c "$SRC_DIR/prebuilts/clang/host/linux-x86/"
echo "clang-r563880c 已安装到 $SRC_DIR/prebuilts/clang/host/linux-x86/"
