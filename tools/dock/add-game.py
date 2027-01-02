#!/usr/bin/env python3
"""On the Kubb, sent there and run by add-game.sh: a GameCube or Wii game's discs,
checked, compressed (.rvz) and installed in its maOS. The title and pictures
are found as the family's server does (wrap_rom)."""
import argparse
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path.cwd()
MAOS = pathlib.Path(os.environ.get("MAOS_DOCK", HERE / "dock"))
HOME = pathlib.Path.home() / ".local/share/maos-console"
TOOL = os.environ.get("DOLPHIN_TOOL", "/usr/games/dolphin-tool")
DISCS = (".rvz", ".iso", ".gcm", ".ciso", ".gcz", ".wbfs", ".wia")
MAX = 10 << 30


def run(*args):
    got = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    if got.returncode:
        sys.exit(f"{pathlib.Path(args[0]).name}: {got.stdout.strip()[-400:]}")
    return got.stdout


def disc(file, n, listed):
    """A file as sent, as a checked .rvz. listed(checksum): in the public lists of discs?"""
    if file.suffix.lower() in (".zip", ".7z"):
        into = HERE / f"out{n}"
        run("7z", "x", "-y", f"-o{into}", str(file))
        file.unlink()
        found = [f for f in into.rglob("*") if f.suffix.lower() in DISCS]
        if len(found) != 1:
            sys.exit(f"{file.name}: must hold exactly one disc (found {len(found)})")
        file = found[0]
    if file.suffix.lower() not in DISCS:
        sys.exit(f"{file.name}: not a disc ({' '.join(DISCS)})")
    user = str(HERE / f"user{n}")
    said = run(TOOL, "verify", "-u", user, "-i", str(file))
    # An NKit image (its padding left out) is never "a good dump", but keeps the whole one's checksum.
    crc = re.search(r"CRC32: ([0-9a-f]{8})", said)
    nkit = "NKit" in said and set(re.findall(r"Severity: (\w+)", said)) == {"Low"} and crc and listed(crc[1])
    if "Problems Found: No" not in said and not nkit:
        sys.exit(f"{file.name}: damaged\n" + said[-800:])
    if file.suffix.lower() != ".rvz":
        rvz = HERE / f"disc{n}.rvz"
        run(TOOL, "convert", "-u", user, "-i", str(file), "-o", str(rvz), "-f", "rvz", "-b", "131072", "-c", "zstd", "-l", "5")
        file.unlink()
        return rvz, file.name
    return file, file.name


def number(rvz):
    """(the game's id, 0 for disc 1), from the disc's own first bytes."""
    with open(rvz, "rb") as f:
        head = f.read(0x58 + 8)[0x58:]
    return head[:6], head[6]


def own(a):
    """What the command says of the game's own settings; None: as the others."""
    out = {"invert": None if a.invert == "none" else a.invert} if a.invert else {}
    return dict(out, wide=True if a.wide == "yes" else None) if a.wide else out


def change(packages, a):
    """A game already there: its right stick and its wide picture only."""
    if not a.id or not (a.invert or a.wide) or any((a.name, a.title, a.year, a.players, a.controller)):
        sys.exit("without a file: --id ID, with --invert x|y|xy|none or --wide yes|no")
    here = {g["file"].rsplit(".", 1)[0]: g for g in packages.games(HOME) if g["file"].endswith((".rvz", ".iso"))}
    if a.id not in here:
        sys.exit(f"{a.id}: not a GameCube or Wii game of this console (there: {', '.join(here) or 'none'})")
    info = dict(here[a.id].get("info", {}))
    if not info:
        sys.exit(f"{a.id}: its info cannot be read: add the game again")
    if a.invert and info.get("controller") == "wiimote":
        sys.exit(f"{a.id}: played with the Wii Remote, its right stick points")
    told = own(a)
    info = dict({k: v for k, v in info.items() if k not in told}, **{k: v for k, v in told.items() if v})
    packages.write(HOME / "info" / (a.id + ".json"), json.dumps(info, ensure_ascii=False).encode())
    print(f"{info.get('name', a.id)}: " + ", ".join(f"{k}: {v or 'no'}" for k, v in told.items()) + ". From its next start.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="*")
    for o in ("--id", "--name", "--title", "--year", "--players"):
        p.add_argument(o)
    p.add_argument("--controller", choices=["wiimote"], help="a Wii game that does not take the GameCube's")
    p.add_argument("--invert", choices=["x", "y", "xy", "none"], help="the right stick the other way round: left/right, up/down, both")
    p.add_argument("--wide", choices=["yes", "no"], help="a GameCube game made for a square screen: more of it at the sides")
    a = p.parse_args()
    sys.path.insert(0, str(MAOS))
    import packages
    if not a.files:
        return change(packages, a)
    spec = importlib.util.spec_from_file_location("maos_server", HERE / "server/maos-server.py")
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    server.DATA, server.MAX_ROM, packages.MAX_GAME = str(HERE / "data"), MAX, MAX

    def listed(crc):
        return any(f"crc {crc.upper()}" in (server.database("redump", "Nintendo - " + s, print) or "") for s in ("Wii", "GameCube"))

    discs = sorted((disc(HERE / f, i, listed) for i, f in enumerate(a.files, 1)), key=lambda d: number(d[0])[1])
    if len({number(d[0])[0] for d in discs}) != 1 or [number(d[0])[1] for d in discs] != list(range(len(discs))):
        sys.exit("not the discs of one game: " + ", ".join(d[1] for d in discs))
    rvz, name = discs[0]
    package = HERE / "game.mgame"
    try:
        # The title comes from the list by the disc's number; the id, else, from the file's name.
        _, _, info = server.wrap_rom(str(rvz), pathlib.Path(name).stem.lstrip("123456789-") + ".rvz",
                                     a.id, a.name, a.title, out=str(package))
    except ValueError as e:
        sys.exit(str(e))
    packages.open_game(HOME, package)
    more = {k: v for k, v in (("year", a.year), ("players", a.players), ("controller", a.controller), *own(a).items()) if v}
    if more:                                         # what the lists do not say of a disc
        packages.write(HOME / "info" / (info["id"] + ".json"), json.dumps(dict(info, **more), ensure_ascii=False).encode())
    packages.keep_discs(HOME, info["rom"], [d[0] for d in discs[1:]])
    print(f"Added: {info['name']} ({info['rom']}, {len(discs)} disc{'s' if len(discs) > 1 else ''})")
    # The page reads its games again at the shell's start; never under a game.
    if subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", "dolphin-emu|maos-play"], stdout=subprocess.DEVNULL).returncode:
        subprocess.run(["systemctl", "--user", "restart", "maos-dock"], check=False)
    else:
        print("A game is being played: shown at maOS's next start.")


if __name__ == "__main__":
    main()
