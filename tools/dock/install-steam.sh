#!/bin/sh
# Steam on the Kubb (docs/KUBB.md, "Steam"): Debian's own package, which fetches
# Steam from Valve at its first start. Once, from a copy of this repository:
#   sudo sh tools/dock/install-steam.sh
# It adds Debian's "contrib" and the 32-bit libraries Steam and many games need,
# with the same graphics drivers as the system's.
set -eu
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
[ "$(dpkg --print-architecture)" = amd64 ] || { echo "Steam needs an x86-64 machine"; exit 1; }
. /etc/os-release
L=/etc/apt/sources.list.d/maos-contrib.list
{
  echo "# Steam (maOS, tools/dock/install-steam.sh)"
  echo "deb http://deb.debian.org/debian $VERSION_CODENAME contrib"
  echo "deb http://deb.debian.org/debian $VERSION_CODENAME-updates contrib"
  echo "deb http://security.debian.org/debian-security/ $VERSION_CODENAME-security contrib"
} > "$L"
dpkg --add-architecture i386
apt-get update -q
apt-get install -y -q --no-install-recommends steam-installer steam-devices \
  mesa-vulkan-drivers:i386 libgl1-mesa-dri:i386 libglx-mesa0:i386
udevadm control --reload && udevadm trigger --subsystem-match=misc --subsystem-match=hidraw || true
echo "== Steam is there"
