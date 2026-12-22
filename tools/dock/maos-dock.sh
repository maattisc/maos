#!/system/bin/sh
# maOS (docs/DOCK.md, "The whole console on the TV"), console side. While the
# screen is on, at home, with the Dock there and a TV plugged in: the console
# makes a Wi-Fi network for the Dock alone. The Dock joins it and shows the
# screen (console-on-tv.py). Screen off, or no TV: the network goes away.
# Goes in /data/adb/service.d/ (Magisk runs it at every start, as root), with
# /data/adb/maos/dock.cfg: SSID=, PASS=, DOCK= (the Dock's name).

# Magisk starts it with its busybox, whose ip and nc lack what is used here.
case "$(readlink /proc/$$/exe)" in *busybox*) ASH_STANDALONE=0 exec /system/bin/sh "$0";; esac
CFG=/data/adb/maos/dock.cfg
LOCK=maos-dock
until [ "$(getprop sys.boot_completed)" = 1 ]; do sleep 2; done
[ -r $CFG ] || exit 0
. $CFG
echo $$ > /data/adb/maos/dock.pid

screen_on() {
  s=$(getprop debug.tracing.screen_state)
  # Empty from the start until the screen first changes: ask Android.
  [ -n "$s" ] || { dumpsys power | grep -q "^ *mWakefulness=Awake" && s=2; }
  [ "$s" = 2 ]
}
tv_there() { [ "$(timeout 3 nc -4 -w 2 "$DOCK" 8471 < /dev/null 2>/dev/null | head -c 2)" = tv ]; }
ap() { iw dev | grep -B8 "type AP" | sed -n 's/.*Interface //p' | tail -1; }
start() {
  # On the router's channel: one radio, no hopping between two.
  F=$(iw dev wlan0 link | sed -n 's/.*freq: \([0-9]*\).*/\1/p')
  [ -n "$F" ] || return 1
  # The processor must stay up to take the network down after the screen.
  echo $LOCK > /sys/power/wake_lock
  cmd wifi force-hi-perf-mode enabled
  cmd wifi start-softap "$SSID" wpa2 "$PASS" -b $([ "$F" -lt 3000 ] && echo 2 || echo 5) -f "$F"
  # Lost packets sent again after 30 ms, not 200: they froze the picture.
  sleep 2; I=$(ap); [ -n "$I" ] || { stop; return 1; }
  N=$(ip route show table main dev "$I" | sed -n 's/^\([0-9./]*\) .*/\1/p' | head -1)
  for t in "$I" "${I}_local" local_network; do ip route replace "$N" dev "$I" table "$t" rto_min 30ms; done
}
stop() {
  cmd wifi stop-softap
  cmd wifi force-hi-perf-mode disabled
  echo $LOCK > /sys/power/wake_unlock
}

ON=0; MISS=0; stop >/dev/null 2>&1
while true; do
  if ! screen_on; then
    [ $ON = 1 ] && { stop; ON=0; }
  elif tv_there; then
    MISS=0
    # Also if Android took the network down by itself.
    [ $ON = 1 ] && [ -z "$(ap)" ] && ON=0
    [ $ON = 0 ] && start && ON=1
  else
    MISS=$((MISS + 1))
    [ $ON = 1 ] && [ $MISS -ge 3 ] && { stop; ON=0; }
  fi
  sleep 3
done >/dev/null 2>&1
