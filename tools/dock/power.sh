#!/bin/sh
# maOS Dock (docs/KUBB.md, "Sleep and power"): what the system lets maOS do.
#   sudo sh tools/dock/power.sh        (install-dock.sh runs it too)
# - the Kubb can sleep, and the kiosk's user may ask for sleep, off, restart;
# - its button sleeps (held 5 s, it cuts, whatever happens: the PC itself does that);
# - maOS has 20 s to put a game away first;
# - a controller's button wakes it, by the Bluetooth card.
set -eu
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
U="${KIOSK_USER:-${SUDO_USER:?run it with sudo}}"
systemctl unmask -q sleep.target suspend.target
cat > /etc/polkit-1/rules.d/51-maos-power.rules <<R
polkit.addRule(function (action, subject) {
  if (/^org\.freedesktop\.login1\.(suspend|power-off|reboot)(-multiple-sessions)?$/.test(action.id) && subject.user === "$U") return polkit.Result.YES;
});
R
mkdir -p /etc/systemd/logind.conf.d
printf '[Login]\nHandlePowerKey=suspend\nInhibitDelayMaxSec=20\n' > /etc/systemd/logind.conf.d/maos.conf
systemctl kill -s HUP systemd-logind
# Intel's Bluetooth, on the inside USB.
echo 'ACTION=="add", SUBSYSTEM=="usb", ATTR{idVendor}=="8087", ATTR{power/wakeup}="enabled"' > /etc/udev/rules.d/90-maos-wake.rules
udevadm control --reload
for d in /sys/bus/usb/devices/*; do
  if [ "$(cat "$d/idVendor" 2>/dev/null)" = 8087 ] && [ -w "$d/power/wakeup" ]; then echo enabled > "$d/power/wakeup"; fi
done
echo "== sleep and power: ready"
