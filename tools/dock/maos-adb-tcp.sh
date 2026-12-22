#!/system/bin/sh
# maOS (docs/DOCK.md, "The whole console on the TV"): ADB over the network
# on port 5555, so the Dock can show the console with scrcpy. Still
# protected by its key: only the devices authorized once (the PC, the Dock)
# get in; ro.adb.secure is never touched.
# Goes in /data/adb/service.d/ (Magisk runs it at every start, as root).
until [ "$(getprop sys.boot_completed)" = 1 ]; do sleep 2; done
[ "$(getprop ro.adb.secure)" = 1 ] || exit 0   # never an open ADB
setprop service.adb.tcp.port 5555
stop adbd
start adbd
