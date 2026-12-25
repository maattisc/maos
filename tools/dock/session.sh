#!/bin/sh
# maOS Dock (docs/KUBB.md): the TV's kiosk. Started by the kiosk user's login
# on the machine's own screen (tty1, autologin), never over SSH
# (~/.bash_profile, made by install-dock.sh). Waits for a screen, then runs
# cage (one app, full screen) with Chromium on the Dock's page; again if it
# stops (a screen unplugged, a crash).
D="$HOME/dock"
screen() {
  for f in /sys/class/drm/card*-HDMI-*/status /sys/class/drm/card*-DP-*/status; do
    [ -r "$f" ] && [ "$(cat "$f")" = connected ] && return 0
  done
  return 1
}
while :; do
  until screen; do sleep 2; done
  # The whole range of colours, for a TV that takes it: before anything draws.
  timeout 5 python3 "$D/full-range.py" >"$D/full-range.log" 2>&1
  # -d: no window decorations; -s: the other consoles (Ctrl+Alt+F2) stay reachable.
  cage -d -s -- sh "$D/kiosk.sh" >"$D/kiosk.log" 2>&1
  sleep 2
done
