#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check Nezha module load order and the GKI fragment in the kernel checkout."""
import argparse
from pathlib import Path


def check(top):
    kernel = top / "kernel/xiaomi/sm8850"
    fragment = kernel / "arch/arm64/configs/vendor/nezha_GKI.config"
    lines = fragment.read_text().splitlines()
    for flag in ("CONFIG_QCOM_MEMLAT=m", "CONFIG_QCOM_BWMON=m", "CONFIG_TARGET_PRODUCT_NEZHA=y"):
        if lines.count(flag) != 1:
            raise ValueError(f"Expected one {flag} in {fragment.name}")

    clients = ["cameralog.ko", "cameramsger.ko", "mi_cam.ko"]
    for mode in ("vendor_dlkm", "recovery"):
        path = kernel / "android/nezha-native" / ("modules.load." + mode)
        modules = [row.split("#", 1)[0].strip() for row in path.read_text().splitlines()]
        modules = [m for m in modules if m]
        wanted = ["bwmon.ko", "memlat.ko", "msm_performance.ko"]
        if mode == "recovery":
            providers = ["qcom-dcvs.ko", "qcom-pmu-lib.ko", "qcom_scmi_client.ko", "sched-walt.ko"]
            if set(clients).intersection(modules):
                raise ValueError(f"Unexpected camera helper in {path.name}")
        else:
            providers = []
            wanted += ["camera.ko", *clients]
        for name in providers + wanted:
            if modules.count(name) != 1:
                raise ValueError(f"Expected one {name} in {path.name}")
        a, b, c = map(modules.index, wanted[:3])
        if not a < b < c or any(modules.index(m) >= a for m in providers):
            raise ValueError(f"Incorrect DCVS load order in {path.name}")
        if mode == "vendor_dlkm":
            start = modules.index("camera.ko") + 1
            if modules[start:start + len(clients)] != clients:
                raise ValueError(f"Incorrect camera helper order in {path.name}")
    print("PASS Nezha GKI selection, vendor_dlkm and recovery module order")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=Path, default=Path.cwd())
    check(parser.parse_args().top)
