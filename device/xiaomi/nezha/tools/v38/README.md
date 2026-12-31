# Nezha V38 source checks

Sync the Nezha device and camera repositories on `nazha` together with the SM8850 common, kernel and module repositories on `lineage-24.0`. The device product selects the CN fallback region and the LCC theme. The common device tree supplies the matching exact system_ext property context. Keep Android and recovery module lists separate.

From the Android root run the host checks with Python 3.10+, Git, GNU Make, a C compiler and C++17.

```sh
python3 -B device/xiaomi/nezha/tools/v38/host_tests.py
python3 -B device/xiaomi/nezha/tools/v38/test_photo_check.py
```

To prepare the V38 camera from a clean checkout, follow `device/xiaomi/nezha-miuicamera/tools/stock407/README.md` before building. The camera vendor repository now supplies the unsigned MiuiCamera 6.7.000500.0 with Leica Essential and Palette via Git LFS. Sync both camera repositories, fetch the APK and validate it against the matching manifests. Only older 307 checkouts need the stock 407 APK or OTA. The V38 scripts do not install a gallery.

After boot, `adb shell getprop ro.theme_customize` should return `LCC`, `adb shell getprop -Z ro.theme_customize` should return `u:object_r:exported_default_prop:s0` and `adb shell getprop ro.debuggable` should return `0`. Check regular Photo and Leica Essential preview, capture and playback. Inspect M9 and M3 separately, then return to Photo to check the palette and switch lenses.

The optional `live38.py` tool reads counters over USB using adb. The optional `photo_check.py` tool checks local image structure. Neither test replaces checking preview and capture on a device. The recovery experiments under `patches/recovery` are separate from the active build.
