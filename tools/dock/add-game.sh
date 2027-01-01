#!/bin/sh
# A GameCube or Wii game, from this computer straight to the Kubb (docs/KUBB.md,
# "GameCube and Wii"): it never goes through the family's server, which has no room
# for discs. From a copy of this repository, the Kubb on:
#   sh tools/dock/add-game.sh <file> [<disc 2>] [--id ID] [--name NAME] [--title TITLE]
#      [--year YEAR] [--players "1 à 2"] [--controller wiimote] [--invert x|y|xy]
# A game already there whose camera turns the wrong way (x: left/right, y: up/down; none: as before):
#   sh tools/dock/add-game.sh --id ID --invert x
# A file: .rvz, .iso, .gcm, .ciso, .gcz, .wbfs or .wia, or a .zip or .7z holding one.
# Cut on the way, it goes on from there, by itself or run again the same way.
# KUBB: its name for ssh (kubb). Keep the original: the Kubb has the only copy.
set -eu
KUBB=${KUBB:-kubb}
# On Windows, its own ssh (its keys and names), its arguments left as they are.
W=/c/Windows/System32/OpenSSH
if [ -x "$W/ssh.exe" ]; then
  ssh() { MSYS_NO_PATHCONV=1 "$W/ssh.exe" "$@"; }
  sftp() { MSYS_NO_PATHCONV=1 "$W/sftp.exe" "$@"; }
  here() { cygpath -ma "$1"; }
else
  here() { printf %s "$1"; }
fi
HERE=$(cd "$(dirname "$0")/../.." && pwd)
[ $# -gt 0 ] || { sed -n '2,10p' "$0"; exit 2; }
T=.cache/maos-add                                # in its home; kept after a cut
ssh "$KUBB" "mkdir -p $T"
quoted() { printf "'%s' " "$(printf %s "$1" | sed "s/'/'\\\\''/g")"; }

# A file, by sftp (faster than through ssh's own input), from where it stopped.
send() {
  SIZE=$(wc -c < "$1" | tr -d ' ')
  for TRY in 1 2 3 4 5 6 7 8; do
    [ "$TRY" = 1 ] || sleep 3
    HAS=$(ssh -o ConnectTimeout=15 "$KUBB" "cd $T && touch $(quoted "$2") && cat $(quoted "$2") | wc -c") || continue
    [ "$HAS" != "$SIZE" ] || return 0
    [ "$HAS" -lt "$SIZE" ] || { ssh "$KUBB" "rm -f $(quoted "$T/$2")" || true; continue; }
    if [ "$HAS" -gt 0 ] && [ "$HAS" -lt "$SIZE" ]; then       # a cut may leave a hole near its end
      ssh "$KUBB" "truncate -s $((HAS > 8388608 ? HAS - 8388608 : 0)) $(quoted "$T/$2")" || continue
      echo "  going on from $((HAS / 1000000)) of $((SIZE / 1000000)) MB"
    fi
    printf 'put -a "%s" "%s"\n' "$(here "$1")" "$T/$2" |
      sftp -q -b - -o ConnectTimeout=15 -o ServerAliveInterval=5 "$KUBB" >/dev/null || true
  done
  echo "cut too many times: run it again, it goes on from there"
  exit 1
}

ARGS= N=0
while [ $# -gt 0 ]; do
  case $1 in
    --*) ARGS="$ARGS$(quoted "$1")$(quoted "$2")"; shift 2 ;;
    *) N=$((N + 1)); F="$N-$(basename "$1")"
       echo "sending $(basename "$1")"
       send "$1" "$F"
       ARGS="$ARGS$(quoted "$F")"; shift ;;
  esac
done
tar -C "$HERE" -cf - server/maos-server.py dock tools/dock/add-game.py | ssh "$KUBB" "tar -C $T -xf -"
trap 'ssh "$KUBB" "rm -rf $T"' EXIT              # all there: nothing to go on from any more
ssh "$KUBB" "cd $T && python3 tools/dock/add-game.py $ARGS"
