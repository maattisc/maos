#!/bin/sh
# maOS Dock: run before each start of maOS's shell (maos-dock.service). A new
# shell (dock/updates.py) that started twice without ever answering is put
# away, and the previous one is back. This file does not change with it.
M="$HOME/maos"
: > "$M/keep-shell"
# Cut in the middle of the swap: the one there was.
[ -d "$M/dock" ] || { [ -d "$M/dock-before" ] && mv "$M/dock-before" "$M/dock"; }
[ -f "$M/dock-trial" ] || exit 0
n=$(cat "$M/dock-trial")
if [ "${n:-0}" -ge 2 ] && [ -d "$M/dock-before" ]; then
  sed -n 's/^VERSION = "\([0-9.]*\)".*/\1/p' "$M/dock/maos-dock.py" > "$M/dock-broken"
  rm -rf "$M/dock-failed"
  mv "$M/dock" "$M/dock-failed"
  mv "$M/dock-before" "$M/dock"
  rm -f "$M/dock-trial"
  echo "the new shell did not start: back to the previous one"
else
  echo $((${n:-0} + 1)) > "$M/dock-trial"
fi
exit 0
