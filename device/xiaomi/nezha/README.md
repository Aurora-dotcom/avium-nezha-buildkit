# Device Tree for Xiaomi 17 Ultra (nezha) — AviumUI 适配

本目录是从 [yuwenhua653/android_device_xiaomi_nezha](https://github.com/yuwenhua653/android_device_xiaomi_nezha)
（分支 `nazha`，提交 `29318bc7fbbda0fe5a8ae10a1eae7b1ab4876558`）复制并适配到 AviumUI 17.2 的版本。

> 原设备树作者说明：该树是 LineageOS 24 的 bring-up 草稿，**未编译验证、不可直接刷机**。
> 本项目只做了 AviumUI 兼容性适配，同样没有经过完整编译。

## 相对原设备树的改动

- `lineage_nezha.mk` → `avium_nezha.mk`，继承 `vendor/avium/config/common_full_phone.mk`，
  `PRODUCT_NAME := avium_nezha`，补充 `AVIUM_*` 设备信息变量。
- `AndroidProducts.mk` 指向 `avium_nezha.mk`。
- 移除不存在的 `device/xiaomi/nezha-miuicamera` 的 include（本次不构建 MIUI 相机）。
- 删除 Evolution X 的 `evolution.dependencies`（AviumUI 使用 `local_manifests`）。

## Spec Sheet

| Feature | Specification |
| :--- | :--- |
| CPU | 2 × Oryon Prime up to 4.6 GHz + 6 × Oryon Performance up to 3.62 GHz |
| Chipset | Qualcomm Snapdragon 8 Elite Gen 5 (SM8850, 3 nm) |
| GPU | Adreno 840 |
| Memory | 12 GB / 16 GB LPDDR5X |
| Shipped Software | Android 16, Xiaomi HyperOS 3 |
| Storage | 512 GB / 1 TB UFS 4.1 |
| Battery | 6,800 mAh (China), 90 W wired and 50 W wireless charging |
| Display | 6.9-inch HyperRGB OLED, 2608 × 1200, 1–120 Hz |
| Rear Camera | 50 MP main, 23 mm, f/1.67, 1-inch sensor, OIS |
| | 200 MP telephoto, 75–100 mm, f/2.39–2.96, optical zoom, OIS |
| | 50 MP ultrawide, 14 mm, f/2.2, 115° field of view |
| Front Camera | 50 MP, 21 mm, f/2.2, autofocus |
| Release Date | December 2025 (China) |

## 构建

设备树需要与 `sm8850-common`、`vendor/xiaomi/*`、`kernel/xiaomi/*` 一起放在 AviumUI 源码树中。
完整的 manifest 与步骤见上级目录的 `local_manifests/avium-nezha.xml`、`scripts/` 与 `docs/`。

```bash
# 在 AviumUI 源码根目录
source build/envsetup.sh
breakfast nezha userdebug
m bacon -j$(nproc)
```

## 厂商文件

原设备树的 `extract-files.py` 仍保留，可用 `OS4.0.7.0.XPACNXM` 的 `odm` + `vendor` 重新提取。
当前构建直接使用已同步的 `vendor/xiaomi/nezha` 与 `vendor/xiaomi/sm8850-common`，无需重新提取。

原 README 中提到的 thermal HAL 补丁位于 `patches/thermal/nezha-calibrated-skin.patch`，
如需应用请自行检查 `hardware/qcom-caf/thermal` 是否匹配。
