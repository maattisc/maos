#!/bin/sh
# A GameCube game, from this computer straight to the Kubb (docs/KUBB.md,
# "GameCube"): it never goes through the family's server, which has no room
# for discs. From a copy of this repository, the Kubb on:
#   sh tools/dock/add-game.sh <file> [<disc 2>] [--id ID] [--name NAME] [--title TITLE]
# A file: .rvz, .iso, .gcm, .ciso or .gcz, or a .zip or .7z holding one.
# KUBB: its name for ssh (kubb). Keep the original: the Kubb has the only copy.
set -eu
KUBB=${KUBB:-kubb}
# On Windows, its own ssh (its keys and names), its arguments left as they are.
W=/c/Windows/System32/OpenSSH/ssh.exe
if [ -x "$W" ]; then ssh() { MSYS_NO_PATHCONV=1 "$W" "$@"; }; fi
HERE=$(cd "$(dirname "$0")/../.." && pwd)
[ $# -gt 0 ] || { sed -n '2,8p' "$0"; exit 2; }
T=$(ssh "$KUBB" 'mkdir -p ~/.cache && mktemp -d ~/.cache/maos-add.XXXXXX')
trap 'ssh "$KUBB" "rm -rf \"$T\""' EXIT
quoted() { printf "'%s' " "$(printf %s "$1" | sed "s/'/'\\\\''/g")"; }
ARGS= N=0
while [ $# -gt 0 ]; do
  case $1 in
    --*) ARGS="$ARGS$(quoted "$1")$(quoted "$2")"; shift 2 ;;
    *) N=$((N + 1)); F="$N-$(basename "$1")"
       echo "sending $(basename "$1")"
       ssh "$KUBB" "cat > $(quoted "$T/$F")" < "$1"
       ARGS="$ARGS$(quoted "$F")"; shift ;;
  esac
done
tar -C "$HERE" -cf - server/maos-server.py dock tools/dock/add-game.py | ssh "$KUBB" "tar -C '$T' -xf -"
ssh "$KUBB" "cd '$T' && python3 tools/dock/add-game.py $ARGS"
