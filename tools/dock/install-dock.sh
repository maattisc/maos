#!/bin/sh
# maOS on the Kubb (docs/KUBB.md): makes a PC a maOS console on the TV. Once,
# on a fresh Debian 13 (x86-64, no desktop), from a copy of this repository:
#   sudo sh tools/dock/install-dock.sh
# Run again to update the files: what the console has stays as it is.
#
# What it sets up, for the user who runs sudo (the kiosk's user):
#   - the packages: Python, SDL2 (the games' player), cage and Chromium (the
#     kiosk), NetworkManager, BlueZ, PipeWire (the sound), SSH;
#   - the login on the machine's own screen by itself, which starts the kiosk
#     (tools/dock/session.sh, kiosk.sh) on maOS's page;
#   - maOS's shell (dock/, a user service: maos-dock). It reaches the family's
#     server and GitHub's releases (its updates), over the home network.
set -eu

U=${SUDO_USER:?run it with sudo, as the kiosk user}
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
[ "$(uname -m)" = x86_64 ] || echo "note: not x86-64: the emulators are x86-64 only"
H=$(getent passwd "$U" | cut -d: -f6)
REPO=$(cd "$(dirname "$0")/../.." && pwd)
[ -f "$REPO/dock/maos-dock.py" ] || { echo "run it from the maOS repository"; exit 1; }
# maOS's shell goes in ~/maos/dock: a copy of the repository there would be copied onto itself.
[ "$REPO" != "$H/maos" ] || { echo "move this copy of the repository: ~/maos is where maOS goes (e.g. ~/maos-repo)"; exit 1; }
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
# NetworkManager for maOS (Paramètres > Wi-Fi), without a password.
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
for f in session.sh kiosk.sh keep.sh full-range.py; do as_user cp "$REPO/tools/dock/$f" "$H/dock/"; done
# maOS's font, before its page is there.
as_user mkdir -p "$H/.local/share/fonts"
for f in "$REPO"/ui/fonts/*.woff2; do as_user cp "$f" "$H/.local/share/fonts/"; done
as_user cp "$REPO/dock/maos-dock.service" "$H/.config/systemd/user/maos-dock.service"
as_user ln -sf ../maos-dock.service "$H/.config/systemd/user/default.target.wants/maos-dock.service"
# The kiosk at login, on tty1 only (never over SSH).
# bash reads ~/.bash_profile instead of ~/.profile: a new one reads it too.
P="$H/.bash_profile"
[ -e "$P" ] || as_user sh -c "echo '[ -f ~/.profile ] && . ~/.profile' > '$P'"
grep -q 'dock/session.sh' "$P" || as_user sh -c "printf '%s\n' '[ \"\$(tty)\" = /dev/tty1 ] && exec sh \"\$HOME/dock/session.sh\"' >> '$P'"

# Its browser never offers to keep a password, an address or a card.
mkdir -p /etc/chromium/policies/managed
echo '{"PasswordManagerEnabled": false, "AutofillAddressEnabled": false, "AutofillCreditCardEnabled": false}' > /etc/chromium/policies/managed/maos.json

echo "== the home network"
IFACE=$(iw dev 2>/dev/null | awk '/Interface/ {print $2; exit}')
# A Debian installed over Wi-Fi without a desktop keeps its Wi-Fi in
# /etc/network/interfaces, where NetworkManager does not touch it: that
# network moves to NetworkManager ("home", the same name and password), from
# the next start. The old file is kept beside it.
N=/etc/network/interfaces
if [ -n "$IFACE" ] && grep -qs "^iface $IFACE " "$N"; then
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
echo "== Bluetooth (an address that changes)"
rfkill unblock bluetooth || true
C=/etc/bluetooth/main.conf
if grep -q '^#\?\s*Privacy\s*=' "$C"; then sed -i 's/^#\?\s*Privacy\s*=.*/Privacy = device/' "$C"
else sed -i 's/^\[General\]/[General]\nPrivacy = device/' "$C"; fi
# The Xbox controllers (low energy): the short delays they want, as tested with a real one.
sed -i -E 's/^#?\s*JustWorksRepairing\s*=.*/JustWorksRepairing = confirm/
s/^#?\s*MinConnectionInterval\s*=.*/MinConnectionInterval=7/
s/^#?\s*MaxConnectionInterval\s*=.*/MaxConnectionInterval=9/
s/^#?\s*ConnectionLatency\s*=.*/ConnectionLatency=0/
s/^#?\s*ConnectionSupervisionTimeout\s*=.*/ConnectionSupervisionTimeout=200/' "$C"
systemctl enable -q bluetooth
systemctl restart bluetooth

echo "== a shorter start"
sh "$REPO/tools/dock/fast-boot.sh"
sh "$REPO/tools/dock/speed.sh"

echo "== done"
echo "   maOS's shell $(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/dock/maos-dock.py")"
echo "   next: sudo reboot, then Paramètres > Serveur on the TV (docs/KUBB.md)"
