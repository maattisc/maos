#!/bin/sh
# maOS Dock (docs/KUBB.md): makes a PC the Dock, maOS on the TV. Once, on a
# fresh Debian 13 (x86-64, no desktop), from a copy of this repository:
#   sudo sh tools/dock/install-dock.sh
# Run again to update the files: the key and the network stay as they are.
#
# What it sets up, for the user who runs sudo (the kiosk's user):
#   - the packages: Python, SDL2 (the games' player), cage and Chromium (the
#     kiosk), NetworkManager, BlueZ, PipeWire (the sound), SSH;
#   - the login on the machine's own screen by itself, which starts the kiosk
#     (tools/dock/session.sh, kiosk.sh) on maOS's page;
#   - maOS's shell (dock/, a user service: maos-dock) and the starter
#     (tools/dock/console-on-tv.py, a user service: console-on-tv): the
#     console's own Wi-Fi network;
#   - the link's key and the network's name and password, drawn here: never
#     in the repository. ~/dock/console-dock.cfg holds what the console needs
#     (its /data/adb/maos/dock.cfg; tools/dock/pair-console.ps1 puts it there).
# The Dock is a console itself (docs/PLAN-DEUX-CONSOLES.md, step 4): it reaches
# the family's server and GitHub's releases (its updates), over the home
# network. ~/dock/dock-only (an empty file) makes it a screen for the console only.
set -eu

U=${SUDO_USER:?run it with sudo, as the kiosk user}
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
[ "$(uname -m)" = x86_64 ] || echo "note: not x86-64: the console's cores for the Dock are x86-64 only"
H=$(getent passwd "$U" | cut -d: -f6)
REPO=$(cd "$(dirname "$0")/../.." && pwd)
[ -f "$REPO/dock/maos-dock.py" ] || { echo "run it from the maOS repository"; exit 1; }
# maOS's shell goes in ~/maos/dock: a copy of the repository there would be copied onto itself.
[ "$REPO" != "$H/maos" ] || { echo "move this copy of the repository: ~/maos is where the Dock's shell goes (e.g. ~/maos-repo)"; exit 1; }
as_user() { sudo -u "$U" "$@"; }

echo "== packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q --no-install-recommends \
  python3 libsdl2-2.0-0 \
  cage chromium wlr-randr libgl1-mesa-dri mesa-va-drivers fonts-roboto fonts-noto-core \
  network-manager iw rfkill bluez polkitd dbus-user-session \
  pipewire pipewire-pulse pipewire-alsa wireplumber pulseaudio-utils \
  openssh-server avahi-daemon git curl ca-certificates
apt-get install -y -q --no-install-recommends cec-utils || true    # HDMI-CEC, if the machine has it
# The clock kept right while on the home network (a Kubb whose battery is worn
# out forgets it when unplugged), unless something already does.
if [ "$(timedatectl show -p CanNTP --value)" != yes ]; then apt-get install -y -q systemd-timesyncd; fi
timedatectl set-ntp true || true

echo "== the kiosk's user"
for g in video render input audio bluetooth netdev; do
  getent group "$g" >/dev/null && usermod -aG "$g" "$U"
done
# NetworkManager for the starter (joining the console's network), without a password.
mkdir -p /etc/polkit-1/rules.d
cat > /etc/polkit-1/rules.d/50-maos-dock.rules <<R
polkit.addRule(function (action, subject) {
  if (action.id.indexOf("org.freedesktop.NetworkManager.") === 0 && subject.user === "$U") return polkit.Result.YES;
});
R
# Its login on the machine's own screen (tty1), by itself.
mkdir -p /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/autologin.conf <<A
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin $U --noclear %I \$TERM
A
# Its services run from the start. Sleep and power: tools/dock/power.sh.
KIOSK_USER="$U" sh "$REPO/tools/dock/power.sh"
systemctl mask -q hibernate.target hybrid-sleep.target
loginctl enable-linger "$U"

# A desktop already installed: its login screen would take the TV from the
# kiosk. The machine starts without it (undo: sudo systemctl set-default graphical.target).
if [ "$(systemctl get-default)" = graphical.target ]; then
  systemctl set-default -q multi-user.target
  echo "   the desktop no longer starts by itself: the TV is the kiosk's"
fi

echo "== the files"
as_user mkdir -p "$H/maos/dock" "$H/dock" "$H/.config/systemd/user/default.target.wants"
for f in "$REPO"/dock/*.*; do as_user cp "$f" "$H/maos/dock/"; done
as_user cp "$REPO/tools/cores/cores.json" "$H/maos/dock/"        # the emulators' list
as_user cp -r "$REPO/ui" "$H/maos/"                              # the interface, until its first update
for f in session.sh kiosk.sh keep.sh full-range.py console-on-tv.py; do as_user cp "$REPO/tools/dock/$f" "$H/dock/"; done
# maOS's font, for the waiting page (the console brings its own with the interface).
as_user mkdir -p "$H/.local/share/fonts"
for f in "$REPO"/ui/fonts/*.woff2; do as_user cp "$f" "$H/.local/share/fonts/"; done
as_user cp "$REPO/dock/maos-dock.service" "$H/.config/systemd/user/maos-dock.service"
as_user sh -c "cat > '$H/.config/systemd/user/console-on-tv.service'" <<'S'
# maOS Dock (docs/KUBB.md): the console's network.
[Unit]
Description=maOS Dock: the console's network, and the TV to maOS

[Service]
ExecStart=/usr/bin/python3 %h/dock/console-on-tv.py
Restart=always
RestartSec=3
KillSignal=SIGINT
KillMode=mixed

[Install]
WantedBy=default.target
S
for s in maos-dock console-on-tv; do
  as_user ln -sf "../$s.service" "$H/.config/systemd/user/default.target.wants/$s.service"
done
# The kiosk at login, on tty1 only (never over SSH).
# bash reads ~/.bash_profile instead of ~/.profile: a new one reads it too.
P="$H/.bash_profile"
[ -e "$P" ] || as_user sh -c "echo '[ -f ~/.profile ] && . ~/.profile' > '$P'"
grep -q 'dock/session.sh' "$P" || as_user sh -c "printf '%s\n' '[ \"\$(tty)\" = /dev/tty1 ] && exec sh \"\$HOME/dock/session.sh\"' >> '$P'"

echo "== the key and the console's network"
if [ ! -s "$H/dock/link.key" ]; then
  as_user sh -c "umask 077; head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > '$H/dock/link.key'"
fi
chmod 600 "$H/dock/link.key"
IFACE=$(iw dev 2>/dev/null | awk '/Interface/ {print $2; exit}')
[ -n "$IFACE" ] || { echo "no Wi-Fi card found (iw dev)"; exit 1; }
if [ ! -s "$H/dock/direct.cfg" ]; then
  as_user sh -c "umask 077; printf 'IFACE=%s\nSSID=maos-direct\nPASS=%s\n' '$IFACE' \"\$(tr -dc a-z0-9 < /dev/urandom | head -c 20)\" > '$H/dock/direct.cfg'"
fi
SSID=$(sed -n 's/^SSID=//p' "$H/dock/direct.cfg")
PASS=$(sed -n 's/^PASS=//p' "$H/dock/direct.cfg")
IFACE=$(sed -n 's/^IFACE=//p' "$H/dock/direct.cfg")
as_user sh -c "umask 077; printf 'SSID=%s\nPASS=%s\nKEY=%s\n' '$SSID' '$PASS' \"\$(cat '$H/dock/link.key')\" > '$H/dock/console-dock.cfg'"
# A Debian installed over Wi-Fi without a desktop keeps its Wi-Fi in
# /etc/network/interfaces, where NetworkManager does not touch it: that
# network moves to NetworkManager ("home", the same name and password), from
# the next start. The old file is kept beside it.
N=/etc/network/interfaces
if grep -qs "^iface $IFACE " "$N"; then
  HS=$(awk -v i="$IFACE" '$1 == "iface" {on = ($2 == i)} on && $1 == "wpa-ssid" {sub(/^[ \t]*wpa-ssid[ \t]+/, ""); print; exit}' "$N")
  HP=$(awk -v i="$IFACE" '$1 == "iface" {on = ($2 == i)} on && $1 == "wpa-psk" {sub(/^[ \t]*wpa-psk[ \t]+/, ""); print; exit}' "$N")
  cp "$N" "$N.before-maos"
  if [ -n "$HS" ] && [ -n "$HP" ]; then
    nmcli connection delete home >/dev/null 2>&1 || true
    systemctl enable -q --now NetworkManager
    nmcli connection add type wifi ifname "$IFACE" con-name home ssid "$HS" \
      wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$HP" connection.autoconnect yes >/dev/null
    echo "   the home Wi-Fi ($HS) moves to NetworkManager from the next start"
  fi
  # Its lines out of the file: "auto/allow-hotplug IFACE", "iface IFACE ..." and what follows, indented.
  awk -v i="$IFACE" '
    ($1 == "auto" || $1 == "allow-hotplug") && $2 == i {next}
    $1 == "iface" {skip = ($2 == i)}
    skip && ($1 == "iface" || /^[ \t]/ || /^$/) {next}
    {skip = 0; print}' "$N.before-maos" > "$N"
fi
systemctl enable -q --now NetworkManager
nmcli connection delete maos-direct >/dev/null 2>&1 || true
nmcli connection add type wifi ifname "$IFACE" con-name maos-direct ssid "$SSID" \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PASS" 802-11-wireless.powersave 2 \
  ipv4.never-default no ipv4.ignore-auto-dns no ipv6.method disabled \
  connection.autoconnect yes connection.autoconnect-priority 10 connection.autoconnect-retries 0 >/dev/null

echo "== Bluetooth (an address that changes)"
rfkill unblock bluetooth || true
C=/etc/bluetooth/main.conf
if grep -q '^#\?\s*Privacy\s*=' "$C"; then sed -i 's/^#\?\s*Privacy\s*=.*/Privacy = device/' "$C"
else sed -i 's/^\[General\]/[General]\nPrivacy = device/' "$C"; fi
systemctl enable -q bluetooth
systemctl restart bluetooth

echo "== a shorter start"
sh "$REPO/tools/dock/fast-boot.sh"

echo "== done"
echo "   the Dock: maOS's shell $(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/dock/maos-dock.py"), Wi-Fi card $IFACE, network $SSID"
echo "   next: reboot (sudo reboot), then from the PC: tools/dock/pair-console.ps1 (docs/KUBB.md)"
echo "   the console's settings: $H/dock/console-dock.cfg (secret: never in the repository)"
