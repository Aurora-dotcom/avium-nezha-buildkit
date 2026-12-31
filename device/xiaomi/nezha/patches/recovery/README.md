# Nezha Recovery and fastbootd diagnostics

These are two alternative experiments for Evolution X system/core. The build does not apply either patch. Both instrument first-stage module loading on Nezha recovery boots. The serial variant additionally disables parallel module loading on that path. Do not stack them.

From the Android root run `python3 -B device/xiaomi/nezha/patches/recovery/check.py`. It checks application and reversal on disposable copies. Add `--proof` to exercise the matching host loader with simulated errors. A host timeout alone does not establish the cause of a black screen on a device.

Use `read_trace.py` on a local console-ramoops file from an instrumented test build. Keep raw device traces private. Select the same module list for both tests and compare the last incomplete module and the error counts.
