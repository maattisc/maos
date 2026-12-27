"""maOS on the Kubb: a save is never lost, nor put over by a damaged one.

What cannot be written in its place is put aside (KEPT), never erased.
"""
import hashlib
import os
import pathlib
import time

HOME = pathlib.Path.home() / ".local/share/maos-dock"
KEPT = HOME / "kept"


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


def put(local, kind, core, rom, profile, data):
    """A game's save to the console's own (local.py): whether it is there."""
    try:
        return bool(local.put(kind, core, rom, profile, data))
    except OSError as e:
        print(f"save: {core}: {e}", flush=True)
        return False


def aside(kind, core, rom, profile, data):
    """One that cannot be in its place, kept: whether it is."""
    try:
        write(KEPT / f"{time.strftime('%Y%m%d-%H%M%S')}-{profile}-{rom}.{kind}", data)
        print(f"save: {core}: not written in its place, put aside", flush=True)
    except OSError as e:                                 # a full disk: the game goes on, tried again at its next save
        print(f"save: {core}: not put aside either: {e}", flush=True)
        return False
    return True


def give(local, kind, core, rom, profile, data):
    """In its place (True), else put aside."""
    if put(local, kind, core, rom, profile, data):
        return True
    aside(kind, core, rom, profile, data)
    return False
