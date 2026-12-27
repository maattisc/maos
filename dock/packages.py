"""maOS on the Kubb: the packages of games (.mgame) and apps (.mapp), opened
into its own console's folders (docs/PACKAGES.md; the rules of the portable's
GamePackages.java and AppPackages.java). Nothing is written unless the package
is whole; a newer one replaces the older, saves apart."""
import json
import os
import re
import shutil
import zipfile

from family import safe
from saves import write

GAMES = (".nes", ".gb", ".gbc", ".gba", ".sfc", ".smc", ".md", ".bin", ".gen", ".sms", ".gg", ".nds",
         ".z64", ".n64", ".v64", ".rvz", ".iso")
IMAGES = ("cover", "title", "snap")
APP_FILES = ("app.json", "icon.svg", "icon.png", "cover.png")
ID = re.compile(r"[a-z0-9-]{1,64}")
MAX_ENTRY, MAX_GAME = 64 << 20, 1536 << 20
MAX_WEB, MAX_WEB_FILES = 512 << 20, 10000


def is_game(file):
    return safe(file) and file.lower().endswith(GAMES)


def app_path(path):
    """A file of an app's web/ folder, as its pages ask for it."""
    return isinstance(path, str) and 0 < len(path) <= 1024 and all(
        p and not p.startswith(".") and len(p) <= 255 and not re.search(r"[\x00-\x1f\x7f\\:]", p) for p in path.split("/"))


def copy(z, info, to, limit):
    """One entry of a zip into a file; never more than limit, whatever its header says."""
    n = 0
    to.parent.mkdir(parents=True, exist_ok=True)
    with z.open(info) as src, open(to, "wb") as out:
        while piece := src.read(1 << 18):
            n += len(piece)
            if n > limit:
                raise ValueError(f"{to.name}: too big")
            out.write(piece)
    return n


def read(z, name, limit=MAX_ENTRY):
    if name not in z.namelist():
        return None
    with z.open(name) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{name}: too big")
    return data


def picture(home, base, kind):
    return home / "art" / (base + ("" if kind == "cover" else "." + kind) + ".png")


def open_game(home, package):
    with zipfile.ZipFile(package) as z:
        raw = read(z, "game.json")
        if raw is None:
            raise ValueError("game.json missing")
        info = json.loads(raw.decode("utf-8-sig"))
        id_, rom = info.get("id"), info.get("rom")
        if not isinstance(id_, str) or not ID.fullmatch(id_):
            raise ValueError("bad id")
        if not is_game(rom) or not rom.startswith(id_ + ".") or rom not in z.namelist():
            raise ValueError("bad rom")
        pictures = {k: read(z, k + ".png") for k in IMAGES}
        part = home / "roms" / f".{rom}.part"
        try:
            copy(z, rom, part, MAX_GAME)             # zipfile checks its CRC at the end
            os.replace(part, home / "roms" / rom)
        finally:
            part.unlink(missing_ok=True)
        for kind, png in pictures.items():
            if png:
                write(picture(home, id_, kind), png)
            else:
                picture(home, id_, kind).unlink(missing_ok=True)
        write(home / "info" / (id_ + ".json"), raw)


def open_app(home, package):
    tmp = home / "apps/.unpacking"                   # not an id: never listed
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        with zipfile.ZipFile(package) as z:
            raw = read(z, "app.json")
            if raw is None:
                raise ValueError("app.json missing")
            app = json.loads(raw.decode("utf-8-sig"))
            id_, start = app.get("id"), app.get("start")
            if not isinstance(id_, str) or not ID.fullmatch(id_):
                raise ValueError("bad id")
            tmp.mkdir(parents=True)
            for name in APP_FILES:
                data = read(z, name, 8 << 20)
                if data is not None:
                    (tmp / name).write_bytes(data)
            if start:
                left, count = MAX_WEB, 0
                for i in z.infolist():
                    rel = i.filename[4:]
                    if i.is_dir() or not i.filename.startswith("web/") or not app_path(rel):
                        continue
                    count += 1
                    if count > MAX_WEB_FILES:
                        raise ValueError("too many files")
                    left -= copy(z, i, tmp / "web" / rel, min(MAX_ENTRY, left))
                if not app_path(start) or not (tmp / "web" / start).is_file():
                    raise ValueError("start page missing")
            elif not re.match(r"https?://.+", str(app.get("url"))):
                raise ValueError("bad url")
        shutil.rmtree(home / "apps" / id_, ignore_errors=True)
        os.replace(tmp, home / "apps" / id_)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def discs(home, file):
    """The game's other discs, in order (discs/<game>.2.rvz...): never games of their own."""
    base = file.rsplit(".", 1)[0]                    # an id: no "*" in it
    return sorted((home / "discs").glob(base + ".[2-9].rvz"))


def keep_discs(home, file, others):
    """Its other discs, in place of those it had."""
    for f in discs(home, file):
        f.unlink()
    (home / "discs").mkdir(parents=True, exist_ok=True)
    for i, f in enumerate(others, 2):
        shutil.move(f, home / "discs" / f"{file.rsplit('.', 1)[0]}.{i}.rvz")


def info(home, file):
    """What the game's package said of it (game.json); {}: nothing."""
    try:
        got = json.loads((home / "info" / (file.rsplit(".", 1)[0] + ".json")).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def games(home):
    """[{"file", "size", "info", "images"}], as listGames says it."""
    out = []
    for f in sorted((home / "roms").glob("*")):
        if not f.is_file() or not is_game(f.name):
            continue
        base = f.name.rsplit(".", 1)[0]
        entry = {"file": f.name, "size": f.stat().st_size, "images": [k for k in IMAGES if picture(home, base, k).is_file()]}
        if said := info(home, f.name):               # listed without it, else
            entry["info"] = said
        out.append(entry)
    return out


def delete_game(home, file):
    """The game, all its discs, its pictures and its info; its saves stay."""
    f = home / "roms" / file if is_game(file) else None
    if f is None or not f.is_file():
        return False
    keep_discs(home, file, [])
    f.unlink()
    base = file.rsplit(".", 1)[0]
    (home / "info" / (base + ".json")).unlink(missing_ok=True)
    for kind in IMAGES:
        picture(home, base, kind).unlink(missing_ok=True)
    return True


def apps(home):
    """[{...app.json, "files"}], as listApps says it."""
    out = []
    for f in sorted((home / "apps").glob("*/app.json")):
        try:
            app = json.loads(f.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if isinstance(app, dict) and app.get("id") == f.parent.name:
            out.append(dict(app, files=[n for n in APP_FILES[1:] if (f.parent / n).is_file()]))
    return out


def delete_app(home, id_):
    if not isinstance(id_, str) or not ID.fullmatch(id_) or not (home / "apps" / id_).is_dir():
        return False
    shutil.rmtree(home / "apps" / id_)
    return True
