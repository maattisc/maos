"""maOS on the Dock: a save is never lost, nor put over a newer one (docs/DOCKED.md, "Saves").

The console's save is the one. When it is not there to take what a game just
wrote, the Dock keeps it (OWED) with the mark of the save it grew from, and
gives it at the next link: only if the console still has that very save. If
the game was played on the console meanwhile, the console's stays, and the
Dock's is put aside (KEPT), never erased.
"""
import hashlib
import json
import os
import pathlib
import threading
import time

HOME = pathlib.Path.home() / ".local/share/maos-dock"
OWED, KEPT = HOME / "owed", HOME / "kept"
_turn = threading.RLock()


def mark(data):
    """What tells a save from another; "" for none."""
    return hashlib.sha256(data).hexdigest() if data else ""


def write(path, data):
    """Whole or not at all, and on the disk when this returns."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".new")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _place(kind, core, rom, profile):
    return OWED / core / profile / f"{rom}.{kind}"


def _forget(place):
    place.unlink(missing_ok=True)
    place.with_name(place.name + ".json").unlink(missing_ok=True)


def give(console, kind, core, rom, profile, data, base):
    """A save to the console, else kept here; base: the mark of the console's own, as last seen."""
    with _turn:
        place = _place(kind, core, rom, profile)
        try:
            if console is not None and console.put(kind, core, rom, profile, data):
                _forget(place)
                return True
        except OSError:
            pass
        note = place.with_name(place.name + ".json")
        if not (note.is_file() and place.is_file()):     # kept already: it still grew from the first one
            write(note, json.dumps({"kind": kind, "core": core, "rom": rom, "profile": profile, "base": base}).encode())
        write(place, data)
        print(f"save: {core}: the console is not there, kept on the Dock", flush=True)
        return False


def settle(console):
    """What the console was not there to take."""
    with _turn:
        for note in sorted(OWED.glob("*/*/*.json")):
            place = note.with_name(note.name.removesuffix(".json"))
            if not place.is_file():
                note.unlink()
                continue
            n = json.loads(note.read_bytes())
            what = (n["kind"], n["core"], n["rom"], n["profile"])
            data = place.read_bytes()
            got = console.read(*what)                    # raises when the console cannot say
            now = mark(got[0]) if got else ""
            if now == n["base"]:
                console.put(*what, data)
                got = console.read(*what)                # it says so itself (raises when it left)
                now = mark(got[0]) if got else ""
                if now == mark(data):
                    print(f"save: {n['core']}: kept meanwhile, back on the console", flush=True)
            if now != mark(data):
                aside = KEPT / f"{time.strftime('%Y%m%d-%H%M%S')}-{n['profile']}-{place.name}"
                write(aside, data)
                print(f"save: {n['core']}: the console has another one, which stays; the Dock's is put aside", flush=True)
            _forget(place)
