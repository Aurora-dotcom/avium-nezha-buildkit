#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test the kernel release script in isolated Git trees. No checkout writes."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

K = Path("kernel/xiaomi/sm8850")
SCRIPT = "scripts/setlocalversion"
NZ = "arch/arm64/configs/vendor/nezha_GKI.config"
VERSION = "6.12.123"


def need(ok, why):
    if not ok:
        raise ValueError(why)


def clean_environment():
    return {k: v for k, v in os.environ.items()
            if not k.startswith("GIT_") and k not in ("KERNELRELEASE", "LOCALVERSION")}


def command(cmd, cwd, env):
    return subprocess.check_output(cmd, cwd=cwd, env=env, text=True).strip()


def check_fragments(top):
    nz = (top / K / NZ).read_text().splitlines()
    for line in ('CONFIG_LOCALVERSION=""', 'CONFIG_LOCALVERSION_AUTO=y',
                 'CONFIG_TARGET_PRODUCT_NEZHA=y', '# CONFIG_TARGET_PRODUCT_MYRON is not set'):
        need(nz.count(line) == 1, 'Nezha fragment missing or duplicate ' + line)
    for cfg in ('CONFIG_LOCALVERSION=', 'CONFIG_LOCALVERSION_AUTO=', 'CONFIG_TARGET_PRODUCT_NEZHA='):
        need(sum(l.startswith(cfg) for l in nz) == 1, 'Conflicting assignment ' + cfg)
    need('CONFIG_TARGET_PRODUCT_MYRON=y' not in nz, 'Nezha selects Myron')


def test(top):
    check_fragments(top)
    script = (top / K / SCRIPT).resolve(strict=True)
    subprocess.run(["sh", "-n", script], check=True)
    with tempfile.TemporaryDirectory(prefix="nezha-release-") as td:
        root = Path(td).resolve()
        src = root / "source"
        out = root / "out"
        conf = out / "include/config/auto.conf"
        conf.parent.mkdir(parents=True)
        src.mkdir()
        env = clean_environment()
        env.update(HOME=str(root), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   GIT_CEILING_DIRECTORIES=str(root), KERNELVERSION=VERSION, LC_ALL="C")

        def git(*args):
            return command(["git", *args], src, env)

        checks = 0

        def check(expected, product="NEZHA", no_local=False, local=None, auto=True, config=""):
            nonlocal checks
            flags = ["CONFIG_LOCALVERSION=" + config]
            if auto:
                flags.append("CONFIG_LOCALVERSION_AUTO=y")
            if product:
                flags.append("CONFIG_TARGET_PRODUCT_" + product + "=y")
            if no_local:
                conf.unlink(missing_ok=True)
            else:
                conf.write_text("\n".join(flags) + "\n")
            e = env.copy()
            if local is not None:
                e["LOCALVERSION"] = local
            cmd = ["sh", script] + (["--no-local"] if no_local else []) + [src]
            value = command(cmd, out, e)
            need(value == VERSION + expected, f"{product} expected {VERSION + expected!r}, got {value!r}")
            checks += 1

        check("-yuzuli")
        check("-yuzuli", local="-yuzuli", config="-yuzuli")
        check("", no_local=True)
        git("init", "-q")
        git("config", "user.name", "Local test")
        git("config", "user.email", "kernel-check@example.invalid")
        f = src / "tracked"
        f.write_text("one\n")
        git("add", "tracked")
        git("commit", "-qm", "one")
        rev = "-g" + git("rev-parse", "HEAD")[:12]
        check(rev + "-yuzuli")
        check(rev + "-yuzuli", product="MYRON")
        check(rev + "-yuzuli", auto=False)
        check(rev + "-yuzuli", local="-yuzuli")
        check("-custom" + rev + "-yuzuli", local="-custom-yuzuli-yuzuli")
        check("-custom-yuzulix" + rev + "-yuzuli", local="-custom-yuzulix")
        a = src / "localversion-test"
        b = out / "localversion-out"
        a.write_text("-src-yuzuli\n")
        b.write_text("-out-yuzuli\n")
        check("-out-src-cfg-local" + rev + "-yuzuli", local="-local-yuzuli", config="-cfg-yuzuli")
        check("-out-yuzuli-src-yuzuli-cfg-local" + rev, product="OTHER", local="-local", config="-cfg")
        check(rev, no_local=True, local="-yuzuli")
        a.unlink()
        b.unlink()
        f.write_text("two\n")
        status = git("status", "--porcelain")
        check(rev + "-yuzuli")
        check(rev + "-yuzuli", product="MYRON")
        check("-custom" + rev + "-yuzuli", product="MYRON", local="-custom")
        check(rev + "-dirty", product="NEZHA_EXTRA")
        check(rev + "-dirty", product="OTHER")
        check("+", product="", auto=False)
        check("", product="", auto=False, local="")
        check(rev, no_local=True)
        need(status and git("status", "--porcelain") == status, "Dirty tree changed")
        git("commit", "-qam", "two")
        new = "-g" + git("rev-parse", "HEAD")[:12]
        need(new != rev, "Expected a new HEAD")
        check(new + "-yuzuli")
        git("tag", "-a", "v" + VERSION, "-m", "tag")
        check("-yuzuli")
        check("-yuzuli", product="MYRON")
        check("", no_local=True)
        f.write_text("three\n")
        check("-yuzuli")
        check("-dirty", product="OTHER")
        git("commit", "-qam", "three")
        counted = "-00001-g" + git("rev-parse", "HEAD")[:12]
        check(counted + "-yuzuli")
        check(counted + "-yuzuli", product="MYRON")
        check(counted, no_local=True)
        print("PASS", checks, "release cases with real Git, tags, local inputs, archives and other products")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=Path, default=Path.cwd())
    top = parser.parse_args().top.resolve()
    tree = top / K
    makefile = tree / "Makefile"
    if makefile.is_file():
        source = makefile.read_text()
        components = []
        for name in ("VERSION", "PATCHLEVEL", "SUBLEVEL"):
            match = re.search(r"^" + name + r"\s*=\s*(\d+)\s*$", source, re.M)
            need(match, "Missing kernel version component " + name)
            components.append(match[1])
        need(".".join(components) == VERSION, "Expected kernel " + VERSION)
        need(os.access(tree / SCRIPT, os.X_OK), "scripts/setlocalversion must be executable")
        print("PASS kernel version", VERSION, "and executable release script")
    else:
        print("SKIP kernel version and executable bit (no kernel Makefile in this source subset)")
    test(top)


if __name__ == "__main__":
    main()
