#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run Nezha V38 host checks using synced Android sources.

Requires a Linux host with Python 3.10+, Git, GNU Make, a C compiler and C++17.
All host builds and Git fixtures run in temporary directories. These tests do
not build Android or require a connected phone.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


TESTS = Path(__file__).resolve().parent / "tests"
SUITES = ("brightness", "load", "release", "als", "memlat", "camera", "micam", "crm", "panel")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=Path, default=Path.cwd(), help="Android source root (default: cwd)")
    args = parser.parse_args()
    top = args.top.resolve()
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        parser.error("run with Python assertions enabled, without -O or PYTHONOPTIMIZE")
    for name in ("device/xiaomi/sm8850-common", "kernel/xiaomi/sm8850", "kernel/xiaomi/sm8850-modules"):
        if not (top / name).is_dir():
            parser.error(f"missing {name} under --top, check the synced Android source root")
    env = os.environ.copy()
    for key in ("MAKEFLAGS", "MFLAGS", "MAKEFILES", "GNUMAKEFLAGS"):
        env.pop(key, None)
    with tempfile.TemporaryDirectory(prefix="nezha-host-") as work:
        for suite in SUITES:
            print(f"Running {suite}", flush=True)
            cmd = [sys.executable, "-B", TESTS / f"test_{suite}.py", "--top", top]
            try:
                subprocess.run(cmd, cwd=work, env=env, check=True, timeout=180)
            except (OSError, subprocess.SubprocessError) as exc:
                sys.exit(f"FAIL {suite}: {exc}")
    print(f"PASS all {len(SUITES)} Nezha host suites")


if __name__ == "__main__":
    main()
