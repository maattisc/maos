#!/bin/sh
# maOS Dock (docs/KUBB.md, "Starting faster"): a shorter start for a Debian PC.
#   sudo sh tools/dock/fast-boot.sh          (install-dock.sh runs it too)
#   sudo sh tools/dock/fast-boot.sh undo
# - no start-up menu: one second, hidden (Esc then opens it);
# - the first file loaded (initramfs) holds this machine's drivers only;
# - nothing waits for the network, and the kiosk's login waits for nothing.
# The new initramfs is checked: without the disk's drivers, the old one is back.
set -eu
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }

GRUB=/etc/default/grub.d/maos.cfg
MODULES=/etc/initramfs-tools/conf.d/maos
LOGIN=/etc/systemd/system/getty@tty1.service.d/fast.conf
IMAGE=/boot/initrd.img-$(uname -r)
BEFORE=/boot/before-maos.initrd

if [ "${1:-}" = undo ]; then
  rm -f "$GRUB" "$MODULES" "$LOGIN" "$BEFORE"
  systemctl daemon-reload
  systemctl enable -q NetworkManager-wait-online.service
  update-initramfs -u
  update-grub
  echo "== as before, from the next start"
  exit 0
fi

# The initramfs, first: the only part that could stop the machine from starting.
if [ -f "$IMAGE" ] && [ ! -f "$MODULES" ]; then
  cp -p "$IMAGE" "$BEFORE"
  back() { rm -f "$MODULES"; mv "$BEFORE" "$IMAGE"; echo "the small initramfs is not right: the old one is back"; exit 1; }
  echo "MODULES=dep" > "$MODULES"
  update-initramfs -u -k "$(uname -r)" || back
  held=$(lsinitramfs "$IMAGE") || back
  root=$(findmnt -no SOURCE /)
  disk=$(lsblk -no PKNAME "$root" | head -1)
  need=$(findmnt -no FSTYPE /)
  case $disk in nvme*) need="$need nvme" ;; sd*) need="$need sd_mod" ;; esac
  for m in $need; do
    # Built into the kernel is as good as in the file.
    echo "$held" | grep -q "/$m\.ko" || grep -q "/$m\.ko" "/lib/modules/$(uname -r)/modules.builtin" || back
  done
  echo "   initramfs: $(du -m "$BEFORE" | cut -f1) MB before, $(du -m "$IMAGE" | cut -f1) MB now"
fi

if command -v update-grub > /dev/null; then
  mkdir -p "$(dirname "$GRUB")"
  printf 'GRUB_TIMEOUT_STYLE=hidden\nGRUB_TIMEOUT=1\n' > "$GRUB"
  update-grub
fi

systemctl disable -q NetworkManager-wait-online.service || true
mkdir -p "$(dirname "$LOGIN")"
# "idle" holds the login back until every other service has started (5 s at most).
printf '[Service]\nType=simple\n' > "$LOGIN"
systemctl daemon-reload
echo "== a shorter start, from the next one"
