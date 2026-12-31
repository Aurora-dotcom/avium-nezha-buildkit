#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Validate the Nezha P1 automatic brightness resources in the Android source tree."""
import argparse
from pathlib import Path
from xml.etree import ElementTree as ET


CONFIG = Path("device/xiaomi/sm8850-common/overlay/nezha/frameworks/base/core/res/res/values/config.xml")
LUX = (
    6, 12, 18, 24, 30, 70, 140, 220, 300, 400, 480, 600, 700, 900, 1100, 1300, 1500, 1700,
    1900, 2000, 2500, 3000, 3500, 4000, 4250, 4500, 5000, 5500, 6000, 6500, 7000, 7500,
    8000, 8500, 9000, 9500,
)
BACKLIGHT = (
    10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 24, 26, 29, 32, 36, 40, 44,
    46, 57, 67, 76, 86, 91, 92, 96, 99, 103, 106, 110, 114, 117, 121, 124, 127,
)


def check(top):
    root = ET.parse(top / CONFIG).getroot()

    def resource(tag, suffix):
        key = "config_autoBrightness" + suffix
        matches = root.findall(f"./{tag}[@name='{key}']")
        if len(matches) != 1:
            raise ValueError(f"{key} must be defined once")
        return matches[0]

    for suffix, expected in (("Levels", LUX), ("LcdBacklightValues", BACKLIGHT)):
        items = resource("integer-array", suffix)
        if tuple(int(item.text) for item in items) != expected:
            raise ValueError(f"Unexpected Nezha brightness table: {suffix}")
    for suffix, delay in (("BrighteningLightDebounce", 1000), ("DarkeningLightDebounce", 2000)):
        if int(resource("integer", suffix).text) != delay:
            raise ValueError(f"Unexpected {suffix}, expected {delay} ms")
    for item in root:
        name = item.get("name", "")
        if name.startswith("config_screenBrightness") or "BrightnessMode" in name:
            raise ValueError("Manual brightness override in Nezha resources: " + name)
    print("PASS P1 brightness: 36 lux thresholds, 37 levels, 1000/2000 ms debounce")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=Path, default=Path.cwd())
    check(parser.parse_args().top)
