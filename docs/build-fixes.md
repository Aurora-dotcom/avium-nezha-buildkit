# 从失败到成功：本次构建的修复记录

成功构建的命令（云主机，Ubuntu 24.04，16 核 / 64 GB）：

```bash
export AVIUM_SRC=/opt/avium
bash scripts/init-source.sh
bash scripts/fetch-clang-r563880c.sh
bash scripts/apply-build-fixes.sh
SKIP_ABI_CHECKS=true bash scripts/build.sh bacon
```

最终产物：`AviumUI-17.2.0-nezha-20261231-Unofficial-Vanilla.zip`（5.0 GB，SHA-256
`5f432bbfb787f878c722d652e434eb3897c1a54970c1207dae5d58f255ffceae`）。

## 修复类别

### 1. 源码同步与构建环境

- AOSP 源站（`android.googlesource.com`）在云主机不可达，改用清华镜像
  `https://mirrors.tuna.tsinghua.edu.cn/git/AOSP/`。
- GitHub 连接不稳定，使用 `https://gh-proxy.com/https://github.com/` 代理；LFS 文件通过
  `media.githubusercontent.com` 的代理地址补齐。
- `repo init --depth=1` 控制源码体积；`prebuilts/clang/host/linux-x86` 与 AOSP 16 的
  `clang-r563880c` 另行处理（`scripts/fetch-clang-r563880c.sh`）。
- 完整构建用 `SKIP_ABI_CHECKS=true`，因为自定义 frameworks 的 ABI 与 AOSP ABI dump 不一致。

### 2. 音频（按 OnePlus sm8850-common 的音频改动移植）

- `device/xiaomi/sm8850-common/common.mk`：加入 `libar-pal`、`libaudiocorehal.default`、
  `libaudiocorehal.qti`、`libaudioeffecthal.qti`、`libdev_bt`、`libdev_speaker`、
  `libsession_*`、`libstream_compress`、`libstream_pcm` 等源码包。
- `proprietary-files*.txt`：移除 16 个预编译音频 HAL / PAL 库。
- `extract-files.py`：移除对应的 `libaudioeffecthal.qti.so` fixup。
- `vendor/xiaomi/sm8850-common/profiles/nezha/Android.bp`、`sm8850-common-vendor.mk`：
  移除对应 cc_prebuilt 模块与安装项，并删除 16 个 `.so`。
- 修复随源码构建暴露的问题：音频 AIDL V5/V6 混用（WFD 预编译库）、`<cstdlib>` /
  `<atomic>` / `<mutex>` 等缺失头文件、PAL 的 tinycompress 头文件路径、audio-kernel uapi
  路径、`primary-hal` 所需的 AOSP audio core 头文件与 XSD 生成头文件。
- 补齐缺失的 Call Translation RX gain 常量（取自 AudioReach 官方 `kvh2xml.h`）：
  `TRANSLATION_RX_GAIN_VALUES=0xE7050000`、`GAIN_*=0xE7050001..5`、`TAG_TRANSLATION_RX_GAIN=0xC0000068`。

### 3. 显示

- 为 display HAL 模块补 `kernel/xiaomi/sm8850-modules/.../display-drivers/include/uapi` 头文件路径。
- 为 `snapalloc`、`gralloc` 补 `securemsm-kernel/smmu-proxy/include/uapi`。
- 修复 `SnapAllocCore.h` 缺 `<atomic>`、`device_impl.h` 缺 `<mutex>`。

### 4. sepolicy

- `device/qcom/sepolicy_vndr/sm8850/generic/vendor/common/domain.te`：在 `vendor_qdsp_device` 的
  neverallow 例外中加入 `vendor_vppservice`（设备树有对应的 allow）。
- 删除 `device/xiaomi/sm8850-common/sepolicy/vendor/file_contexts` 中与 LineageOS qcom sepolicy
  重复的 `android.hardware.power-service-qti` 条目。
- `device/xiaomi/sm8850-common/sepolicy/private/parts_app.te`：`parts_app` 加上 `coredomain`，
  满足 Treble platform app 标签检查。

### 5. 预编译库与构建检查

- 对 `libsdmextension`、`lib-imsvideocodec`、`lib-imsvt` 关闭 `check_elf_files`
  （源码版 `libsdmcore` / `libgui` 不再导出其期望的旧符号，仅用于先跑通构建）。
- `device/xiaomi/sm8850-common/Android.bp`：`ViPER4Android` 设置 `enforce_uses_libs: false`。
- 这些规避项会让相关预编译库在运行时可能加载失败，属于首次构建的已知风险。

## 尚未完成

- 未实机刷入验证；首次启动可能失败。
- MIUI 相机未包含；Lineage Health / PowerShare 被移除。
- 音频预编译库的源码替换只通过构建，尚未验证通话/录音等功能。
