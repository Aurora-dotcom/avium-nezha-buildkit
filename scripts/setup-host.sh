#!/usr/bin/env bash
# 在 Ubuntu 22.04/24.04 x86_64 构建机上准备 AviumUI 编译环境。
# 需要能使用 sudo（或直接以 root 运行）。
set -euo pipefail

if [ "$(id -u)" -eq 0 ]; then
  SUDO=""
else
  SUDO="sudo"
fi

$SUDO apt-get update
$SUDO apt-get install -y --no-install-recommends \
  git git-lfs gnupg flex bison build-essential zip unzip zlib1g-dev \
  libc6-dev-i386 libncurses-dev lib32ncurses-dev x11proto-core-dev libx11-dev \
  lib32z1-dev libgl1-mesa-dev libxml2-utils xsltproc fontconfig \
  python3 python3-pip ccache rsync bc cpio libssl-dev libelf-dev lz4 kmod \
  openjdk-21-jdk

mkdir -p "$HOME/bin"
if [ ! -x "$HOME/bin/repo" ]; then
  curl -fsSL https://storage.googleapis.com/git-repo-downloads/repo -o "$HOME/bin/repo"
  chmod +x "$HOME/bin/repo"
fi
if ! grep -q 'export PATH="$HOME/bin:$PATH"' "$HOME/.bashrc" 2>/dev/null; then
  echo 'export PATH="$HOME/bin:$PATH"' >> "$HOME/.bashrc"
fi
export PATH="$HOME/bin:$PATH"

git config --global user.name "${GIT_NAME:-avium-builder}"
git config --global user.email "${GIT_EMAIL:-avium-builder@localhost}"
git config --global color.ui auto

# 给 ccache 50 GB 上限（磁盘紧张时可调小）。
ccache -M 50G >/dev/null 2>&1 || true

echo
echo "环境准备完成。"
echo "接下来："
echo "  export AVIUM_SRC=\$HOME/avium"
echo "  bash scripts/init-source.sh"
