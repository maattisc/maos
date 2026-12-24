#!/bin/sh
# maOS Dock (docs/KUBB.md): inside cage, the TV's mode and sound, then
# Chromium on the Dock's page (~/dock/url, else maOS's shell on this machine).
D="$HOME/dock"
# The mode: ~/dock/mode if set, else 1920x1080 when the screen offers it
# (some TVs announce a wrong preferred mode; a 4K TV at 1080p keeps games smooth).
out=$(wlr-randr 2>/dev/null | sed -n 's/^\([^ ]*\) .*/\1/p' | head -1)
want=$(cat "$D/mode" 2>/dev/null)
[ -n "$want" ] || { wlr-randr 2>/dev/null | grep -q ' 1920x1080 px' && want=1920x1080; }
[ -n "$out" ] && [ -n "$want" ] && wlr-randr --output "$out" --mode "$want"
# The console's scale: the page is about 393 px high there (--dp in maos.css), so
# what is sized in px (the controller's ring) is the same share of the TV.
scale=$(wlr-randr 2>/dev/null | LC_ALL=C awk '/current/ {split($1, m, "x"); printf "%.3f", m[2] / 393; exit}')
# The sound to the TV: its HDMI or DisplayPort output, not the headphone socket.
( for _ in 1 2 3 4 5 6 7 8 9 10; do
    sink=$(pactl list short sinks 2>/dev/null | awk '/hdmi|HDMI|DisplayPort/ {print $2; exit}')
    [ -n "$sink" ] && { pactl set-default-sink "$sink"; break; }
    sleep 1
  done ) &
# A fresh profile each time: never a "restore the tabs?" after a power cut.
rm -rf "$D/chromium"
# No "translate this page?" bubble: --disable-features=Translate is not enough
# (Debian's Chromium still offered it, its own language being English).
mkdir -p "$D/chromium/Default"
echo '{"translate":{"enabled":false}}' > "$D/chromium/Default/Preferences"
url=$(cat "$D/url" 2>/dev/null)
exec chromium --kiosk --lang=fr --force-device-scale-factor="${scale:-2.75}" --ozone-platform=wayland --user-data-dir="$D/chromium" \
  --no-first-run --noerrdialogs --disable-session-crashed-bubble --disable-infobars \
  --password-store=basic --autoplay-policy=no-user-gesture-required \
  --overscroll-history-navigation=0 --disable-pinch --disable-features=Translate,MediaRouter \
  --check-for-update-interval=31536000 "${url:-http://127.0.0.1:8480/}"
