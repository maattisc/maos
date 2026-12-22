#!/bin/bash
# maOS Dock (docs/DOCK.md, "The whole console on the TV"): shows the console's
# screen on the TV, with its sound, over the web kiosk; the kiosk comes back
# when it ends. Runs on the Raspberry Pi, as the user of the kiosk.
#
#   ~/scrcpy/console-on-tv.sh [seconds]    (default: 3 hours)
#   ~/scrcpy/console-on-tv.sh stop
#
# Picture and sound go over a Wi-Fi network the console makes for the Dock
# (direct-on.sh, once); through the router if that fails.
DIR=$HOME/scrcpy
LOG=/tmp/console-on-tv.log
exec 9> "/tmp/console-on-tv.lock"
if [ "$1" = stop ]; then pkill -TERM -x scrcpy; exit 0; fi
flock -n 9 || { echo "already running"; exit 1; }
LIMIT=${1:-10800}
export XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-0
say() { echo "$(date +%T) $*" | tee -a "$LOG"; }
: > "$LOG"
# ADB from new: it would hang on last time's direct link. It outlives this
# script, so it is started without the lock.
adb kill-server >/dev/null 2>&1; adb start-server >/dev/null 2>&1 9>&-

is_console() {   # $1: address. The key decides who gets in, not the address.
  timeout 1 bash -c "exec 3<>/dev/tcp/$1/5555" 2>/dev/null || return 1
  timeout 5 adb connect "$1:5555" >/dev/null 2>&1
  timeout 5 adb -s "$1:5555" shell pm path com.maos.launcher 2>/dev/null | grep -q package
}
direct_ip() { ip -4 -o addr show direct0 2>/dev/null | grep -q inet && nmcli -g IP4.GATEWAY,DHCP4.OPTION device show direct0 | grep -oE '(server_identifier|dhcp_server_identifier|routers) = [0-9.]+' | head -1 | sed 's/.*= //'; }
find_console() {   # its address changes: the last one, then the whole network
  local ip net
  for ip in $(direct_ip) $(cat "$DIR/last-address" 2>/dev/null); do is_console "$ip" && { echo "$ip"; return; }; done
  net=$(ip -4 -o addr show wlan0 | grep -oE '([0-9]+\.){3}' | head -1)
  for ip in $(seq 1 254 | xargs -P 64 -I{} timeout 1 bash -c "exec 3<>/dev/tcp/$net{}/5555 && echo $net{}" 2>/dev/null); do
    is_console "$ip" && { echo "$ip"; return; }
  done
}

IP=$(find_console)
[ -n "$IP" ] || { say "console not found: is it on, on the Wi-Fi?"; exit 2; }
case " $(direct_ip) " in *" $IP "*) ;; *) echo "$IP" > "$DIR/last-address";; esac
say "console found"

# On the console, until it restarts: no Wi-Fi power saving, the direct network.
root() { adb -s "$IP:5555" push "$1" /data/local/tmp/dock.sh >/dev/null && adb -s "$IP:5555" shell "su -c 'sh /data/local/tmp/dock.sh $2'; rm -f /data/local/tmp/dock.sh"; }
T=$(mktemp -d); chmod 700 "$T"
cleanup() {
  [ "$VIA" = direct ] && adb disconnect "$HOST:5555" >/dev/null 2>&1
  printf 'cmd wifi force-hi-perf-mode disabled\ncmd wifi stop-softap\n' > "$T/off"; root "$T/off" >/dev/null 2>&1
  [ -n "$MODE" ] && wlr-randr --output "$OUT" --mode "$MODE" 2>/dev/null
  rm -rf "$T"; say "ended"
}
trap cleanup EXIT
trap 'pkill -TERM -x scrcpy' INT TERM
{ echo 'cmd wifi force-hi-perf-mode enabled'
  if [ -r "$DIR/direct.cfg" ] && [ -e /sys/class/net/direct0 ]; then
    cat "$DIR/direct.cfg"
    echo 'iw dev | grep -q "type AP" || cmd wifi start-softap "$SSID" wpa2 "$PASS" -b 2 -f $(cmd wifi status | grep -oE "Frequency: [0-9]+" | head -1 | tr -dc 0-9)'
  fi; } > "$T/on"
root "$T/on" >/dev/null 2>&1
VIA=router; HOST=$IP
if [ -e /sys/class/net/direct0 ]; then
  for i in $(seq 1 25); do D=$(direct_ip); [ -n "$D" ] && is_console "$D" && { HOST=$D; VIA=direct; break; }; sleep 1; done
fi
say "link: $VIA"

# Lost packets sent again after 30 ms, not 200: they froze the picture.
ME=$(ip route get "$HOST" | grep -oE 'src [0-9.]+' | cut -d' ' -f2)
cat > "$T/route" <<'R'
r=$(ip route get "$1" | head -1); d=$(echo "$r" | sed 's/.* dev \([^ ]*\).*/\1/')
for t in "$d" "${d}_local" local_network; do ip route replace "$1/32" dev "$d" table "$t" rto_min 30ms 2>/dev/null; done
R
IP=$HOST root "$T/route" "$ME" >/dev/null 2>&1

# 720p: at 1920x1200 the Pi drops a third of the pictures.
OUT=$(wlr-randr | grep -oE '^[A-Za-z]+-[A-Z]-[0-9]+' | head -1)
MODE=$(wlr-randr | grep current | sed -E 's/ *([0-9x]+) px, ([0-9.]+) Hz.*/\1@\2/')
wlr-randr --output "$OUT" --mode 1280x720@60.000000 2>/dev/null || wlr-randr --output "$OUT" --mode 1280x720 2>/dev/null

# Constant bit rate and no regular key frame: bursts of 15 Mbit/s choked the
# Wi-Fi at each change of scene. The buffers hide what is left.
export SDL_VIDEO_DRIVER=wayland SDL_AUDIO_DRIVER=alsa ALSA_CARD=vc4hdmi
stdbuf -oL "$HOME/.local/bin/scrcpy" -s "$HOST:5555" --max-size 1024 --max-fps 60 \
  --video-bit-rate 4M --video-codec-options=bitrate-mode=2,i-frame-interval=600 \
  --video-buffer=50 --audio-buffer=80 --audio-output-buffer=20 \
  --fullscreen --mouse=disabled --print-fps --time-limit "$LIMIT" >> "$LOG" 2>&1 < /dev/null 9>&- &
wait $!; wait
