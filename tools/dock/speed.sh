#!/bin/sh
# Lets maOS keep the Kubb's chips awake for the time of a game (dock/speed.py).
#
#   sudo sh tools/dock/speed.sh        (install-dock.sh runs it too)
#   sudo sh tools/dock/speed.sh undo
#
# The kiosk's user is in the group "video", which gets the right to three settings:
# the graphics chip's slowest pace, how fast the processor wakes up, and its fastest pace.
set -eu
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
RULE=/etc/udev/rules.d/91-maos-speed.rules
CONF=/etc/tmpfiles.d/maos-speed.conf
FASTEST=/sys/devices/system/cpu/intel_pstate/max_perf_pct

if [ "${1:-}" = undo ]; then
  rm -f "$RULE" "$CONF"
  GROUP=root MODE=0644
else
  GROUP=video MODE=0664
  echo 'ACTION=="add", SUBSYSTEM=="drm", KERNEL=="card[0-9]", RUN+="/bin/chgrp video /sys%p/gt_min_freq_mhz", RUN+="/bin/chmod 0664 /sys%p/gt_min_freq_mhz"' > "$RULE"
  echo "z /sys/devices/system/cpu/cpu*/cpufreq/energy_performance_preference 0664 root video" > "$CONF"
  echo "z $FASTEST 0664 root video" >> "$CONF"
fi
udevadm control --reload
for c in /sys/class/drm/card[0-9]; do
  [ -e "$c/gt_min_freq_mhz" ] || continue
  cat "$c/gt_RPn_freq_mhz" > "$c/gt_min_freq_mhz"
  chgrp "$GROUP" "$c/gt_min_freq_mhz"
  chmod "$MODE" "$c/gt_min_freq_mhz"
done
for f in /sys/devices/system/cpu/cpu*/cpufreq/energy_performance_preference; do
  [ -e "$f" ] || continue
  echo balance_performance > "$f"
  chgrp "$GROUP" "$f"
  chmod "$MODE" "$f"
done
if [ -e "$FASTEST" ]; then
  echo 100 > "$FASTEST"
  chgrp "$GROUP" "$FASTEST"
  chmod "$MODE" "$FASTEST"
fi
echo "a game's speed: ${1:-allowed}"
