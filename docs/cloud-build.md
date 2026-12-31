# 云主机 / GitHub Actions 编译方案

## 为什么不能在手机上编译

当前手机环境：6 核 aarch64、14 GB 内存、`/` 剩余约 62 GB。AOSP 17 完整同步 + 编译通常需要：

| 资源 | 最低 | 推荐 |
| :--- | :--- | :--- |
| CPU | 8 核 | 16–32 核 |
| 内存 | 32 GB | 64 GB |
| 磁盘 | 400 GB | 600 GB–1 TB NVMe |
| 系统 | Ubuntu 22.04/24.04 x86_64 | 同左 |

因此必须把源码同步和编译放到 x86_64 构建机上。

## 方案 A：云主机（最直接）

1. 购买一台 x86_64 云主机（Ubuntu 24.04，16 核 / 64 GB / 600 GB 以上）。
2. `ssh` 登录，安装依赖：

   ```bash
   git clone <你的本仓库地址> avium-nezha
   cd avium-nezha
   bash scripts/setup-host.sh
   ```

3. 同步源码并安装设备树（首次约 200 GB，数小时）：

   ```bash
   export AVIUM_SRC="$HOME/avium"
   bash scripts/init-source.sh
   ```

4. 编译：

   ```bash
   bash scripts/build.sh bacon
   # 首次调试可用快速模式：FAST=1 bash scripts/build.sh bacon
   ```

5. 产物在 `$AVIUM_SRC/out/target/product/nezha/`，主要是 `*.zip`（OTA）和各个 `*.img`。

成本参考（估算，按服务商现价为准）：16 核 / 64 GB 档按量计费大约每小时数元到十几元人民币；
完整同步加首次编译通常 4–10 小时。用完记得释放实例。

## 方案 B：GitHub Actions + self-hosted runner

GitHub 托管的 `ubuntu-latest` runner 只有约 14 GB 可用磁盘、单任务 6 小时上限，**跑不了**完整构建。
可行的做法是在云主机上装 self-hosted runner：

1. 在 GitHub 仓库 `Settings -> Actions -> Runners` 新建 runner，按页面提示下载并配置：

   ```bash
   mkdir -p ~/actions-runner && cd ~/actions-runner
   # 从 GitHub 页面复制具体的下载地址和版本
   curl -o actions-runner-linux-x64.tar.gz -L <runner 下载地址>
   tar xzf actions-runner-linux-x64.tar.gz
   ./config.sh --url https://github.com/<你>/<仓库> --token <TOKEN>
   sudo ./svc.sh install
   sudo ./svc.sh start
   ```

2. 给 runner 加标签 `avium`（`config.sh` 时加 `--labels avium`，或在 GitHub 页面编辑）。
3. 在仓库 `Settings -> Secrets and variables -> Actions -> Variables` 设置：
   - `AVIUM_SRC`：runner 上的源码目录，例如 `/home/runner/avium`
   - `AVIUM_JOBS`（可选）：并行数
4. 在 Actions 页面手动触发 `Build AviumUI (nezha)`，选择 `target`（默认 `bacon`）。

说明：

- self-hosted runner 单任务没有 6 小时限制，仓库里的 workflow 设了 18 小时超时。
- GitHub 托管的大规格 runner（付费，16 核 / 64 GB / 1 TB 档）也能用，但价格通常高于直接租云主机，
  且同样受 6 小时单任务上限影响，不建议首次完整构建使用。
- 源码目录不在 checkout 工作区内（由 `AVIUM_SRC` 指定），避免每次 `actions/checkout` 清理源码。
