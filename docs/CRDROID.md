# The family console on crDroid (Redmi Note 7, lavender)

Decision: docs/DECISIONS.md, "crDroid replaces MIUI on the family console".
Done on 2026-11-30, from MIUI 12.0.3 EEA (bootloader already unlocked).

## Files (git-ignored `root/crdroid/`, all checked against official checksums)

| File | From | Check |
|---|---|---|
| `crDroidAndroid-17.0-20261110-lavender-v13.1.zip` (1.44 GB) | crdroid.net/lavender/13 → SourceForge | SHA-256 `faf361019d92e98181523b8999ef6dad93917da05ee15fbee1b58cd17e1d50e6` |
| `OrangeFox-R11.3_1_kernel_419-lavender.zip` (70 MB, `recovery.img` inside) | orangefox.download (the recovery crDroid links to; kernel 4.19, dynamic partitions) | MD5 `a8ccb1e21a22e032744fd956c394480f` |
| `fw_lavender_miui_LAVENDERGlobal_V12.5.3.0.QFGMIXM_0baf420181_10.0.zip` (64.5 MB, firmware only) | xmfirmwareupdater.com → GitHub XiaomiFirmwareUpdaterReleases | MD5 `0f9ce49367268cf99e6a55a4ed5a2b8f` |

## Steps (everything from the PC; the phone plugged in)

1. `adb reboot bootloader`, then `fastboot flash recovery recovery.img` and
   **`fastboot boot recovery.img`**. (`fastboot reboot recovery` boots MIUI on
   this phone, and MIUI puts its own recovery back.)
2. OrangeFox asks for the data password (MIUI's encryption): ignore it, the
   data is formatted anyway. Its screen locks after a while: swipe; adb may go
   "offline" meanwhile: replug the cable, `adb kill-server`.
3. From OrangeFox's root shell (`adb shell`, its `twrp` command):
   - `adb push OrangeFox…zip /tmp/of.zip`, `twrp install /tmp/of.zip`
     (installs OrangeFox for good; it restarts by itself)
   - `adb push fw_…zip /tmp/fw.zip`, `twrp install /tmp/fw.zip` (firmware V12.5.3.0)
   - `twrp format data`
   - `twrp sideload`, then on the PC `adb sideload crDroidAndroid-…zip`
     ("Process ended with no errors"; the phone moves to dynamic partitions)
   - `adb reboot`: the first boot takes a few minutes.
4. crDroid's setup wizard, on the phone: French, Wi-Fi, location on (maOS needs
   it to see Wi-Fi names), enhanced location off, **3-button navigation** (edge
   gestures would fire "back" in games), no account, no lock.
5. Developer options (About › tap "Build number" 7 times) › USB debugging.
6. maOS by cable (no MIUI restrictions any more):
   `adb install -r -t build/maos.apk`, `cmd package set-home-activity`, the
   `pm grant` / `appops` of `build.ps1 -Install`, then
   `dpm set-device-owner com.maos.launcher/.AdminReceiver`.
   (`wm set-fix-to-user-rotation` no longer exists on Android 17: harmless.)

## Result

crDroid 13.1, Android 17 (SDK 37), web engine (WebView) 156, no account. maOS
0.4.37 device owner, kiosk, Wi-Fi seen, updated itself to UI 0.9.44 at once.
The Novatek touchscreen works.

## Going back

MIUI or LineageOS 18.1 need Xiaomi's full fastboot ROM first (the partitions
are dynamic now). crDroid is updated by hand (see "Updating crDroid" below):
its own updater is frozen.

## Root (Magisk v31.1, same evening)

1. `Magisk-v31.1.apk` from github.com/topjohnwu/Magisk (SHA-256
   `89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7`), kept in
   git-ignored `root/magisk/` with crDroid's own `boot.img` (from the ROM zip:
   `boot-crdroid-13.1-20261110-stock.img`, to go back).
2. Patched from the PC, no root needed: Magisk's `magiskboot`, `magiskinit`,
   `magisk`, `init-ld` (the APK's `lib/arm64-v8a/lib*.so`), `boot_patch.sh` and
   `util_functions.sh` pushed to `/data/local/tmp/mg`, then
   `BOOTMODE=false PREINITDEVICE=mmcblk0p66 sh boot_patch.sh boot.img`.
   **PREINITDEVICE is needed**: without it Magisk logs "preinit dir not found"
   and never puts `su` in the command path. `mmcblk0p66` comes from
   `/debug_ramdisk/magisk --preinit-device` on a first patched boot. In Git
   Bash, `MSYS_NO_PATHCONV=1` (or adb paths become Windows paths).
3. `fastboot flash boot boot-crdroid-13.1-20261110-magisk-v31.1.img`, `adb install
   Magisk-v31.1.apk`; maOS in maintenance mode, Magisk opened from the PC (`am
   start -n com.topjohnwu.magisk/.ui.MainActivity`; maOS is the home screen, so
   there is no icon): "Additional setup" › OK, it restarts. `su` is then in
   `/product/bin` (first folder of PATH on this Android).
4. In Magisk › Superuser: maOS and Shell allowed (a first prompt that timed
   out is remembered as "deny"). From the PC, as root: the root keeper
   (`tools/magisk-grant/maos-root.sh`) into `/data/adb/service.d`, then the
   Shell policy deleted. maOS: battery limit 80 % running, system setup as root.
   maOS 0.4.38 also looks for `su` in `/product/bin` (`isRooted`).

## Updating crDroid (by hand)

crDroid's updater (`org.lineageos.updater`) is frozen by maOS (shell 0.4.44,
tested with a restart): an update replaces boot.img, so Magisk and root go
with it, and with root the battery limit, the frozen apps and the system
setup. To update, from the PC, when there is time to repair:

1. Download the new crDroid zip for lavender, check its checksum, keep it in
   `root/crdroid/`.
2. Step 3 of "Steps" without `format data` (sideload from OrangeFox).
3. Patch the new zip's `boot.img` with Magisk as in "Root" step 2, flash it
   (step 3); keep the stock and patched images in `root/magisk/`.
4. Restart: Paramètres › Système › Accès root must say "Actif".
5. Put maOS's kernel back (below, "The kernel"): crDroid's own kernel has
   no USB power switch, and the G8 drains the battery in standby again
   (maOS then simply does nothing). If crDroid's kernel changed version,
   build from its new branch first.

If root is ever lost anyway, maOS says so: "Accès root: Perdu" in Paramètres ›
Système and a notice at start (`RootCheck`), and the log
`Android/data/com.maos.launcher/files/logs/maos.log` notes it.

## The kernel: a switch for the USB port's power (2026-12-21)

**Why**: the GameSir G8 has no battery, the phone powers it from its USB-C
port, screen off too: about 200 mA in standby, and the USB host keeps the
phone from sleeping (21 mA without the G8). Nothing in Android or root
holds the port's 5 V off while the G8 is plugged in: the Type-C `sink` role
is undone by the driver within 0.4 s, Android's `set-port-roles` needs USB
PD, the charger's `typec_power_role` is read-only, Xiaomi's `pd_vbus` only
pulses it, and the G8 ignores USB suspend. The kernel has no modules.

**What**: crDroid's kernel (`crdroidandroid/android_kernel_xiaomi_sdm660`,
branch `17.0`, SouthWest-NG 0.17.3, the exact one the console runs) with
`tools/kernel/vbus_hold_off.patch`, 64 lines in the USB PD driver:
`/sys/class/usbpd/usbpd0/vbus_hold_off`, 1 cuts the port's 5 V and stops
the USB host, 0 (the default) brings them back if the controller is still
there. maOS writes it (`PadPower`, `docs/CONTROLLERS.md` "Standby").
Measured, screen off, G8 plugged in: 200 mA before, 27–43 mA cut, the
phone really asleep.

**Build** (Ubuntu in WSL, as root; about 4 GB downloaded once, 3 minutes
on 10 cores; the clang and the config are the console's own):

```sh
adb exec-out 'su -c "cat /proc/config.gz"' > config.gz
bash tools/kernel/build.sh config.gz
```

Built without the patch, the same way gives a kernel identical to
crDroid's (same version, config and DTB): checked before the first flash.

**Into the boot image, on the console** (Magisk's `magiskboot`; only the
kernel changes, Magisk's ramdisk, the DTBs and the command line stay):

```sh
adb push Image /data/local/tmp/Image
adb shell su -c 'mkdir -p /data/local/tmp/boot && cd /data/local/tmp/boot &&
  cat /dev/block/by-name/boot > boot.img &&
  /data/adb/magisk/magiskboot unpack boot.img &&
  cp /data/local/tmp/Image kernel &&
  /data/adb/magisk/magiskboot repack boot.img new-boot.img'
```

Keep a copy of `boot.img` on the PC first (outside git), then
`dd if=new-boot.img of=/dev/block/by-name/boot`, check its SHA-256 against
the partition, restart. Check: `uname -r` unchanged, root works,
`vbus_hold_off` exists. **Going back**: `fastboot flash boot` the saved
image (G8 unplugged, cable), or `dd` it as above (done once, over the
network: restored, then maOS's kernel put back).

**Never write the Type-C port's role** (`/sys/class/typec/port0/port_type`,
or Xiaomi's `/sys/class/usbpd/usbpd0/pd_vbus`, which even a read pulses):
a test that forced `sink` then `dual` left the charger stuck at about
15 mA, recognised as a QC 2.0 charger instead of USB PD, until a restart
(seen 2026-12-22, wrongly blamed on the kernel at first: a fresh start on
maOS's kernel charges at 1.9 A, as on crDroid's). Check charging after a
restart, never after such tests.

## Wi-Fi: no scan while connected (2026-12-22)

crDroid 13.1's SystemUI looks for Wi-Fi networks every 10 s, for as long as
the screen is on. Its own service `AxPlatformServiceImpl` registers an access
point callback at start-up and never removes it, so the scanner of
`AccessPointControllerImpl` never stops. No setting turns it off. Restarting
SystemUI, removing the Wi-Fi tile and `cmd wifi force-low-latency-mode` do
not help.

While the chip scans (about 7 s out of 10) it is away from the network's
channel: anything live stutters. It was found with scrcpy on the TV, where
sound and picture broke up. Measured by pings from the console to the router
(5 per second):

| | Mean | Over 50 ms |
|---|---|---|
| Scans on, streaming | 32 ms | 23 of 100 |
| SystemUI frozen for 28 s, streaming | 10 ms | 1 of 80 |
| The module below, after a restart, not streaming | 20 ms | 3 of 150 |

The Magisk module `tools/wifi/maos-wifi` adds `gEnableConnectedScan=0` to the
Wi-Fi driver's settings (`WCNSS_qcom_cfg.ini`): the driver refuses scans while
the console is connected. Android still asks every 10 s; the time spent
scanning is 0. The file is made again from the ROM's own at every start, so a
crDroid update needs nothing.

**The cost:** while connected, the list of other networks is not refreshed. To
change network, disconnect first. Not connected, scans work as before.

**Install:** copy `tools/wifi/maos-wifi` to `/data/adb/modules/` as root
(`post-fs-data.sh` executable) and restart. **Going back:** remove the module
in Magisk, or delete its folder from OrangeFox, and restart.

## Lighter console: apps frozen (same evening)

Memory before: 2.7 GB in all, about 0.9 GB available (`MemAvailable`), with
crDroid's own home screen (Trebuchet, 83 MB), settings search (50 MB), doze,
weather, backup and game-overlay services loaded for nothing.

32 apps frozen (`pm disable-user --user 0`: still installed, nothing deleted),
listed with the reason for each in `SystemSetup.FROZEN`: crDroid's home screen
(maOS is the home), camera, gallery, calendar, contacts, dialer, messages,
browser, music, recorder, calculator, clock, FM radio, logcat viewer, easter
egg, screen savers, live wallpapers, printing, backups (Seedvault, contacts),
crDroid's game overlay, weather, floating windows and sidebar, theme store,
Google camera test app, back-tap gesture, settings search, SIM toolkit, avatar
picker.

Kept on purpose: keyboard (Wi-Fi passwords), settings, documents (file
picker), Bluetooth, sound and AudioFX, telephony and network services (more
delicate), Magisk, WebView, the Lineage settings and device services.
crDroid's updater was kept at first, then frozen (shell 0.4.44, restart
tested): see "Updating crDroid".

Checked with a full restart: the phone came straight back to maOS, root and
battery limit working, no crash. Memory available after: about 1.1 GB
(+230 MB for the games).

maOS 0.4.39 freezes the same list at every start (as root, a missing package
is skipped) and enables all of it again when maOS is removed (`undo`, so the
phone gets its home screen back). By hand: `adb shell pm enable <package>`.
Rule (see the lightening incident in docs/DECISIONS.md): any change to the
list is tested with a restart first.

## Start-up 100 % maOS (same evening)

From the power button on, only maOS shows, on maOS's light background
(`#f4f5f8`, the "Doux" look): no Redmi logo, no "unlocked" padlock, no crDroid
animation, no black screen.

**Splash** (the first screen, drawn by the bootloader). The `splash` partition
(`/dev/block/by-name/splash`, 64 MB) is a `DDPH` header then four 1080 x 2340
BMP images (24 bpp, bottom-up), one after the other from offset 16384:
0 = boot logo, 1 = Fastboot rabbit, 2 = "The system has been destroyed",
3 = boot logo on an unlocked phone (with a padlock, the one this phone shows).
`tools/boot/make-boot-art.ps1` rewrites only the pixels of images 0 and 3
with maOS's logo (the four dots, the top one blue), in place: offsets,
headers and sizes stay the bootloader's. Checked: exactly two images' worth
of bytes changed. Written from recovery (`dd` to `by-name/splash`), read back
identical. Backup: `root/splash/splash-stock.img` (SHA-256 `6a129b1c…6ba13d8`);
to go back: `dd` it to the partition, or `fastboot flash splash splash-stock.img`.

**Boot animation.** The same script draws `bootanimation.zip` (1080 x 2340,
30 frames a second, stored): part0 once, the four dots popping in one after
the other (the blue one first); part1 in a loop until Android has started,
the blue dot breathing. Installed as a Magisk module, nothing changed in the
system: `/data/adb/modules/maos-boot/system/product/media/bootanimation.zip`
(+ `module.prop`), which Magisk puts over crDroid's
`/product/media/bootanimation.zip`. Remove the module (Magisk app, or delete
the folder) to get crDroid's back.

Images are made on the PC with System.Drawing (no other tool); the generated
files are kept in git-ignored `root/splash/`.
