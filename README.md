# AviumUI for Xiaomi 17 Ultra (nezha)

为 **Xiaomi 17 Ultra（nezha，SM8850）** 准备的一套 AviumUI 17.2 云端编译工程：
设备树已按 AviumUI 的 `vendor/avium` + `avium_<device>` 约定改好，依赖固定在 manifest 里，
配好云主机或 self-hosted runner 后即可同步、编译。

> **当前状态**：已成功编译出 OTA（2026-12-31，`bacon` 目标，Unofficial Vanilla），但尚未实机刷入验证。
> AviumUI 官方没有 nezha 设备树，这里基于社区 LineageOS 24 草稿设备树适配，原草稿作者自述未经实机验证。
> 详见 [docs/porting-notes.md](docs/porting-notes.md) 与 [docs/build-fixes.md](docs/build-fixes.md)。

## 已构建产物

| 项目 | 值 |
| :--- | :--- |
| 文件 | `AviumUI-17.2.0-nezha-20261231-Unofficial-Vanilla.zip` |
| 大小 | 5.0 GB |
| SHA-256 | `5f432bbfb787f878c722d652e434eb3897c1a54970c1207dae5d58f255ffceae` |
| 格式 | A/B OTA（`payload.bin`），testkey 签名 |
| 其他产物 | `boot.img`、`init_boot.img`、`vendor_boot.img`、`recovery.img`、`super.img` 等 |

## 为什么需要云主机

当前手机是 6 核 aarch64、14 GB 内存、磁盘剩余约 62 GB；AOSP 17 完整同步 + 编译通常要
32 GB 以上内存、400 GB 以上磁盘。手机只能用来准备文件，编译必须放到 x86_64 机器上。

## 目录结构

```
.
├── device/xiaomi/nezha/          # 适配后的设备树（avium_nezha 产品）
├── local_manifests/avium-nezha.xml   # 公共设备树、厂商 blob、内核、hardware/xiaomi
├── patches/0001-sm8850-common-avium.patch  # 对 sm8850-common 的适配补丁
├── build-fixes.tar.gz            # 成功构建时对源码树的全部修复（覆盖到源码根）
├── build-fixes-deleted.txt       # 需要删除的 vendor 预编译文件清单
├── scripts/
│   ├── setup-host.sh             # 云主机依赖 + repo 工具
│   ├── init-source.sh            # repo init / sync + 安装设备树
│   ├── install-device-tree.sh    # 复制设备树并打补丁（repo sync 后可重跑）
│   ├── apply-build-fixes.sh      # 覆盖构建修复 + 删除被源码替代的 vendor 库
│   ├── fetch-clang-r563880c.sh   # 从 AOSP 16 分支取内核需要的 clang
│   └── build.sh                  # breakfast nezha userdebug + m
├── .github/workflows/build.yml   # self-hosted runner 上的自动构建
└── docs/
    ├── cloud-build.md            # 云主机 / GitHub Actions 方案与步骤
    ├── porting-notes.md          # 改动清单、已知缺口与风险
    └── build-fixes.md            # 从失败到成功构建的全部修复说明
```

## 快速开始（云主机）

```bash
# 1. 在 Ubuntu 22.04/24.04 x86_64 构建机上
git clone <你的仓库地址> avium-nezha && cd avium-nezha
bash scripts/setup-host.sh

# 2. 同步源码（首次约 200 GB，耗时较长）
export AVIUM_SRC="$HOME/avium"
bash scripts/init-source.sh

# 3. 安装内核需要的 clang-r563880c（AOSP 17.2 预编译里没有）
bash scripts/fetch-clang-r563880c.sh

# 4. 应用成功构建时用到的源码修复
bash scripts/apply-build-fixes.sh

# 5. 编译（默认 bacon 完整 OTA）
bash scripts/build.sh bacon
```

产物在 `$AVIUM_SRC/out/target/product/nezha/`。首次调试可加 `FAST=1` 跳过大部分 dexpreopt。
构建脚本默认设置 `SKIP_ABI_CHECKS=true`（本次成功构建需要跳过 ABI 检查）。

> 注意：`build-fixes.tar.gz` 是失败→成功过程中逐步修出来的补丁集合，覆盖了设备树、音频/显示 HAL 头文件路径、
> sepolicy 和 vendor 预编译库清单。重新 sync 后必须先运行 `scripts/apply-build-fixes.sh`。

## GitHub Actions

`.github/workflows/build.yml` 使用 self-hosted runner（需要打标签 `avium`），
因为 GitHub 托管的 `ubuntu-latest` 只有约 14 GB 可用磁盘、单任务 6 小时上限，跑不了 Android 17。
runner 安装、变量设置见 [docs/cloud-build.md](docs/cloud-build.md)。

## 本次适配做了什么

- `lineage_nezha.mk` → `avium_nezha.mk`，继承 `vendor/avium/config/common_full_phone.mk`，
  `PRODUCT_NAME := avium_nezha`，补了 `AVIUM_*` 设备信息。
- 删除不存在的 `device/xiaomi/nezha-miuicamera` 引用（本次不含 MIUI 相机）。
- 给 `sm8850-common` 打补丁：`vendor/lineage` → `vendor/avium`、产品名判断改为 `avium_nezha`、
  去掉 AviumUI 没有的 Lineage Health / PowerShare 包和 `org.lineageos.settings.resources` 依赖。
- 本地 manifest 补上 `hardware/xiaomi`，并把所有依赖固定到具体提交。

成功构建还依赖以下修复（已打包进 `build-fixes.tar.gz`，详见 [docs/build-fixes.md](docs/build-fixes.md)）：

- 按 `sm8850-common: Build most of the audio stack from source` 的思路，把 16 个预编译音频库换成源码构建，
  并从 vendor 树移除对应的预编译模块和文件（额外修复音频 AIDL、头文件和 PAL 编译问题）。
- 为 display HAL / PAL 模块补齐 kernel-modules 的 uapi 头文件路径。
- 修复 sepolicy neverallow、重复 file_contexts、`parts_app` 缺少 `coredomain` 等问题。
- 禁用会因 ABI 不一致而失败的预编译 ELF 检查（`libsdmextension`、`lib-imsvideocodec`、`lib-imsvt`）。

## 风险提醒

- 设备树仍是社区草稿，首次编译失败、编译通过但不开机都是可能的结果。
- 需要解锁 Bootloader；刷机前备份分区，并确认可以救砖。
- blob 对应 `OS4.0.7.0.XPACNXM`，设备固件版本要匹配。
- 默认 Vanilla（不含 GMS）；需要 GMS 时可在源码树里 `avium get_gms` 后设置 `WITH_GMS := true`。
