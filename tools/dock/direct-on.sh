#!/bin/sh
# maOS Dock (docs/DOCK.md, "The whole console on the TV"): the direct Wi-Fi
# link to the console. Once, on the Raspberry Pi: sudo sh direct-on.sh
# Adds a second Wi-Fi interface (direct0) next to wlan0, which stays on the
# router and is not touched. direct0 joins the console's own network by itself
# whenever the console makes its network (Dock.java in maOS). Undo: direct-off.sh
set -e
U=${SUDO_USER:?run it with sudo}
DIR=$(getent passwd "$U" | cut -d: -f6)/scrcpy
mkdir -p "$DIR"
# The network's name and a password drawn here, known to the Pi only.
if [ ! -s "$DIR/direct.cfg" ]; then
  (umask 077; printf 'SSID=maos-direct\nPASS=%s\n' "$(tr -dc a-z0-9 < /dev/urandom | head -c 20)" > "$DIR/direct.cfg")
  chown "$U:" "$DIR" "$DIR/direct.cfg"
fi
. "$DIR/direct.cfg"
cat > /etc/systemd/system/maos-direct.service <<'S'
[Unit]
Description=maOS Dock: second Wi-Fi interface for the direct link to the console
After=sys-subsystem-net-devices-wlan0.device
Wants=sys-subsystem-net-devices-wlan0.device
Before=NetworkManager.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c '[ -e /sys/class/net/direct0 ] || /usr/sbin/iw dev wlan0 interface add direct0 type managed'
ExecStop=-/usr/sbin/iw dev direct0 del

[Install]
WantedBy=multi-user.target
S
systemctl daemon-reload
systemctl enable --now maos-direct.service
nmcli connection delete maos-direct >/dev/null 2>&1 || true
nmcli connection add type wifi ifname direct0 con-name maos-direct ssid "$SSID" \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PASS" 802-11-wireless.powersave 2 \
  ipv4.never-default yes ipv4.ignore-auto-dns yes ipv6.method disabled \
  connection.autoconnect yes connection.autoconnect-retries 0 >/dev/null
echo "done: direct0 is ready"
