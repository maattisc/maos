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

if [ "${1:-}" = undo ]; then
  rm -f "$RULE" "$CONF"
  GROUP=root MODE=0644
else
  GROUP=video MODE=0664
  echo 'ACTION=="add", SUBSYSTEM=="drm", KERNEL=="card[0-9]", RUN+="/bin/chgrp video /sys%p/gt_min_freq_mhz", RUN+="/bin/chmod 0664 /sys%p/gt_min_freq_mhz"' > "$RULE"
  for s in energy_performance_preference scaling_max_freq; do
    echo "z /sys/devices/system/cpu/cpu*/cpufreq/$s 0664 root video"
  done > "$CONF"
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
  cat "${f%/*}/cpuinfo_max_freq" > "${f%/*}/scaling_max_freq"
  chgrp "$GROUP" "$f" "${f%/*}/scaling_max_freq"
  chmod "$MODE" "$f" "${f%/*}/scaling_max_freq"
done
echo "a game's speed: ${1:-allowed}"
