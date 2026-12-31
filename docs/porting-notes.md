# 适配说明与已知缺口

## 设备树来源

- 设备：Xiaomi 17 Ultra（`nezha`，SM8850 / Snapdragon 8 Elite Gen 5）
- 设备树：`yuwenhua653/android_device_xiaomi_nezha`，分支 `nazha`，提交 `29318bc7fbbda0fe5a8ae10a1eae7b1ab4876558`
  - 原作者自述为「LineageOS 24 bring-up draft，未编译、未验证、不可直接刷」。
- 公共设备树 / 厂商 / 内核：`yuwenhua653` 的 `sm8850-common`、`vendor_xiaomi_sm8850-common`、
  `android_vendor_xiaomi_nezha`、`android_kernel_xiaomi_sm8850(-modules/-devicetrees)`，版本见
  `local_manifests/avium-nezha.xml` 中固定的提交。

## 已做的改动

### device/xiaomi/nezha

| 改动 | 说明 |
| :--- | :--- |
| `lineage_nezha.mk` → `avium_nezha.mk` | 继承 `vendor/avium/config/common_full_phone.mk`，`PRODUCT_NAME := avium_nezha`，补充 `AVIUM_*` 设备信息变量。 |
| `AndroidProducts.mk` | 指向 `avium_nezha.mk`。 |
| 移除 `device/xiaomi/nezha-miuicamera` 引用 | 该设备树仓库未公开，无法同步；`BoardConfig.mk` 与 `device.mk` 中相关 include 已删除。 |
| 删除 `evolution.dependencies` | 这是 Evolution X 的依赖清单；AviumUI 用 `local_manifests` 管理。 |

### device/xiaomi/sm8850-common（补丁 `patches/0001-sm8850-common-avium.patch`）

| 位置 | 改动 | 原因 |
| :--- | :--- | :--- |
| `BoardConfigCommon.mk` | `vendor/lineage/config/BoardConfigReservedSize.mk` → `vendor/avium/config/...` | AviumUI 17.2 没有 `vendor/lineage`。 |
| `common.mk` | 删除 `vendor.lineage.health-service.default` 及其 soong_config | AviumUI 17.2 不包含 Lineage Health / lineage-sdk。 |
| `common.mk` | 删除 `vendor.lineage.powershare-service.default` 及其 soong_config | 同上（反向无线充电）。 |
| `common.mk` | `ifeq ($(TARGET_PRODUCT),lineage_nezha)` → `avium_nezha` | 不加这处，`fstab.nezha`、`init.nezha.rc` 和 nezha 专属 overlay 不会进包。 |
| `misound/Android.bp`、`parts/Android.bp` | 删除 `org.lineageos.settings.resources` 静态库依赖 | AviumUI 没有 LineageParts 资源包；源码中没有实际 import。 |

### 其他

- 新增 `hardware/xiaomi`（LineageOS `lineage-24.0`，固定提交 `cfdfe6a6b9f6772a5dc8ecb865859e23c6585ec1`）：
  `sm8850-common` 的 Soong namespace、XiaomiParts、UDFPS 依赖它，而 AviumUI 17.2 的 manifest 没有包含。
- 内核沿用原设备树的方式从源码构建（6.12，非 Bazel 路径），所以没有引入 `snippets/kernel-6.12.xml`。

## 已知缺口与风险

1. **未编译验证**：本仓库的改动只做了静态检查（路径、变量、补丁可应用性），没有跑过完整编译。
   首次编译大概率还会遇到缺模块 / API 变化等问题，需要按日志继续修。
2. **MIUI 相机未包含**：因缺少 `device/xiaomi/nezha-miuicamera`，本次不构建 MiuiCamera；
   AviumUI 自带的 AviumCamera 是否能在该机上正常工作尚未验证。
3. **Lineage Health / PowerShare 被移除**：智能充电控制、反向无线充电可能不可用。
   若需要，可在源码树中补上 LineageOS 的 `hardware/lineage/health`、`hardware/lineage/powershare`
   仓库并恢复 `common.mk` 中对应块，再验证是否能在 AviumUI 下编译。
4. **上游仍是草稿**：原设备树作者明确说明未 build-tested、不可刷；本项目只是把它适配到 AviumUI，
   并不保证能开机。
5. **固件与 blob 匹配**：blob 来自 `OS4.0.7.0.XPACNXM`。设备上的 vendor / firmware 版本需与之匹配，
   否则可能卡开机或外设失效；建议先刷回对应版本的原厂固件。
6. **刷机风险**：需要解锁 Bootloader；分区、AVB、防回滚（anti-rollback）处理不当可能变砖。
   首次测试前备份 boot / init_boot / vendor_boot / dtbo / vbmeta，并确认能救砖。
7. **Android 17 ROM + Android 16 厂商**：VINTF / HAL 兼容性需要实机验证。

## 建议的下一步

1. 在云主机上跑 `scripts/init-source.sh` 与 `scripts/build.sh bootimage`，先把内核和启动镜像跑通。
2. 依次构建 `systemimage`、`vendorimage`、`otapackage`，逐项修编译错误。
3. 编译通过后先在设备上只刷 `boot` / `vendor_boot` / `dtbo` 等可恢复分区测试，再考虑完整刷入。
4. 设备树稳定后，把 `device/xiaomi/nezha` 推到你自己的 GitHub 仓库，改用 repo 管理，便于持续维护。
