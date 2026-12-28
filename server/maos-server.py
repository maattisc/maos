#!/usr/bin/env python3
"""maOS server: one household's consoles keep their game saves here,
and find the family's games and apps (the Bibliothèque's "Sur le serveur").

Optional (maOS works without it). Each console is linked with a QR code and
has its own key; the server only answers the consoles it knows. Python 3 standard library only; it listens on localhost
and a web server in front (Caddy, see server/README.md) gives it HTTPS.

    maos-server.py add <console>     new console: prints its key (shown once)
    maos-server.py remove <console>  the console's key stops working (its saves stay)
    maos-server.py list              known consoles: saves, last contact, last backup
    maos-server.py status [--json]   the whole picture: service, consoles, library, disk
    maos-server.py check [--notify]  health checks (exit code 1 if one fails); --notify: alert on change
    maos-server.py notify [<webhook>|test|off]   where alerts go (a Discord channel's webhook)
    maos-server.py admin-link [--url https://...]   a one-time link (QR code) to the web page, for a phone
    maos-server.py pair <console> [--url ...]       a QR code the console scans to link itself (no cable)
    maos-server.py admin-web [on|off|<id>]   the web page: on, off, sign a device out; none: show
    maos-server.py saves <console>   its saves, and those deleted on it
    maos-server.py undelete <console> <when>/<profile>/<file>   put a deleted save back
    maos-server.py library list      the family's games and apps
    maos-server.py library add <file> [--id --name --title --cover]
                                     a package, or a bare game file wrapped into a .mgame
    maos-server.py library remove <id>.mgame|.mapp
    maos-server.py serve [--host 127.0.0.1] [--port 8787] [--admin-port 8788]
    maos-server logs [-f]            the service's log (installed command only: journalctl)
    maos-server update [--force]     the latest server from GitHub (installed command only)

The owner's API (--admin-port, this machine only) is for scripts, through an
SSH tunnel; the web page (maOS Admin, /admin/) reaches the same routes with
its own sessions. The commands above do the same over SSH.

Data (MAOS_DATA, default /var/lib/maos-server):
    consoles.json                    {"<console>": {"key": sha256 of the key, "added": ...}}
    consoles/<console>/saves/<profile>/<file>
    consoles/<console>/previous/...  the copy each upload replaced
    consoles/<console>/versions/...  its past versions, by date (saves but not states; profiles.json)
    consoles/<console>/deleted/...   saves deleted, on the console or in maOS Admin
    consoles/<console>/gone.json     those deleted in maOS Admin: the console drops its copy too
    consoles/<console>/profiles.json the console's profiles (names, colours, the member each is)
    consoles/<console>/seen.json     {"seen": last call, "upload": last save received} (ISO, with offset)
    notify.json, check-state.json    where alerts go; the problems the last alert told
    drive.json                       the owner's Google Drive: its access, the last copy sent
    admin.json                       the web page: on/off, one-time links and sessions (hashed)
    pairing.json                     consoles' pairing codes (hashed, 10 minutes, once)
    library/<id>.mgame, <id>.mapp     the family's games and apps (docs/PACKAGES.md), for every console
    members.json                     the family's members (docs/MEMBERS.md)
    family-saves/<member>/<system>/<file>/   a member's save: its versions and index.json
    family-saves-removed/...         those of members removed
    consoles/<console>/profiles-back.json   deleted profiles put back in maOS Admin, not taken yet
    avatars/<member>.png|jpg|webp    the members' photos: for the owner and the consoles only

API, every call with "Authorization: Bearer <key>":
    POST   /v1/pair  (no key)              body {"code"}: a pairing code (QR) -> {"console", "key"}
    POST   /v1/link  (no key)              a console with no camera asks: {"id", "secret", "code", "url", "svg", "seconds"}
    GET    /v1/link/<id>  (its secret)     {"state": "waiting"}, then once {"console", "key"}
    GET    /v1/hello                       {"console": name}
    GET    /v1/saves                       {"files": [{"path", "size", "mtime"}], "gone": [the same]}
    GET    /v1/saves/<profile>/<file>      the file
    PUT    /v1/saves/<profile>/<file>      body: the file; header X-Mtime: ms
    DELETE /v1/saves/<profile>/<file>      moved to deleted/
    GET    /v1/profiles                    the profiles JSON ([] if none)
    PUT    /v1/profiles                    body: the profiles JSON
    GET    /v1/library                     {"items": [{"id", "kind": "game"|"app", "file", "size", "name",
                                           "platform", "year", "players", "colors", "icon", "dock", "cover"}],
                                           "space": {"games", "free", "total"}} (bytes on the server's disk)
    GET    /v1/library/<file>              the package
    GET    /v1/library/<file>/cover        its cover.png
    GET    /v1/members                     the family: {"members", "avatars": [{"id", "size", "mtime"}]}
    GET    /v1/avatars/<member>            a member's photo
    GET    /v1/family/saves                the members' saves, the same for every console: {"saves": [{"member",
                                           "system", "file", "head", "conflicts": [versions], "deleted"}]}
                                           (a version: {"id", "from", "console", "size", "mtime", "when", "sha"})
    GET    /v1/family/saves/<member>/<system>/<file>[/<version>]   the current one (or that one); X-Version, X-Mtime
    PUT    /v1/family/saves/<member>/<system>/<file>   header X-Version: the version it was made from (none: new)
                                           -> {"state": "saved"|"same"|"conflict"|"behind", "version", "head"}
    POST   /v1/family/saves/<member>/<system>/<file>   body {"version", "from"}: that version is the current one
    DELETE /v1/family/saves/<member>/<system>/<file>   header X-Version (409: it moved on meanwhile)

The owner's routes for the family (and maOS Admin's, under /admin/api/):
GET members (with the consoles' linked profiles), POST members {name, color},
POST members/<id> {name, color}, DELETE members/<id>; PUT, GET and DELETE
avatars/<member> (their photo: a PNG, JPEG or WebP, 4 MB at most); GET
members/<id>/saves (with their versions) and members/<id>/saves/<system>/<file>/<version>, POST
members/<id>/saves {system, file, version, from}.
"""

import argparse
import datetime
import hashlib
import hmac
import http.client
import io
import json
import os
import re
import secrets
import shutil
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlencode

VERSION = 39                       # maos-server update and the web page compare it with GitHub's
DATA = os.environ.get("MAOS_DATA", "/var/lib/maos-server")
MAX_SAVE = 32 * 1024 * 1024        # a save state is a few MB at most
MAX_PROFILES = 256 * 1024
MAX_PACKAGE = 1536 * 1024 * 1024   # a GameCube disc is up to 1.4 GB (a DS game: 512 MB)
PACKAGE = re.compile(r"^([a-z0-9][a-z0-9-]{0,63})\.(mgame|mapp)$")
CONSOLE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
# Same rule as the console's own file names (Games.safeName).
NAME = re.compile(r"^[A-Za-z0-9_.()\[\] -]+$")

VERSION_NAME = re.compile(r"^\d{8}-\d{6}$")
VERSIONS_NEWEST = 10

lock = threading.Lock()            # consoles.json and moves between folders


def safe(name):
    return bool(NAME.match(name)) and ".." not in name and not name.startswith(".")


def consoles_file():
    return os.path.join(DATA, "consoles.json")


def read_consoles():
    try:
        with open(consoles_file(), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def write_consoles(consoles):
    os.makedirs(DATA, exist_ok=True)
    write_atomic(consoles_file(), json.dumps(consoles, indent=2).encode("utf-8"))
    os.chmod(consoles_file(), 0o600)


def kept_versions(names, now):
    """Those that stay, of versions named by their date (YYYYMMDD-HHMMSS...):
    the 10 newest, one an hour for a day, one a day for 30 days."""
    seen, kept = set(), set()
    for n, name in enumerate(sorted(names, reverse=True)):
        age = now - datetime.datetime.strptime(name[:15], "%Y%m%d-%H%M%S")
        hour, day = name[:11], name[:8]
        if n < VERSIONS_NEWEST or (age.days < 1 and hour not in seen) or (age.days < 30 and day not in seen):
            kept.add(name)
        seen |= {hour, day}
    return kept


def keep_version(folder, data, now=None):
    """One more past version of a file, <folder>/<when>; the old ones are thinned."""
    now = now or datetime.datetime.now()
    os.makedirs(folder, exist_ok=True)
    write_atomic(os.path.join(folder, now.strftime("%Y%m%d-%H%M%S")), data)
    names = [v for v in os.listdir(folder) if VERSION_NAME.match(v)]
    for name in set(names) - kept_versions(names, now):
        os.remove(os.path.join(folder, name))


def write_atomic(path, data, mtime_ms=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".up-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())           # a power cut: the last one or this one, never half
        if mtime_ms is not None:
            os.utime(tmp, ns=(mtime_ms * 1_000_000, mtime_ms * 1_000_000))
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def key_hash(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def console_for(key):
    if not key:
        return None
    wanted = key_hash(key)
    for name, c in read_consoles().items():
        if hmac.compare_digest(c.get("key", ""), wanted):
            return name
    return None


def console_dir(name):
    return os.path.join(DATA, "consoles", name)


# ---------------------------------------------------------------- Phone ----
# Each console tells which phone it is (header X-Maos-Device: a hash of the
# phone's serial number, never the number itself). Kept in the console's own
# folder, so it outlives a removed key: a phone linked again by QR code takes
# its earlier entry back (name, saves) instead of becoming a second console.

DEVICE = re.compile(r"^[0-9a-f]{16,64}$")


def device_file(name):
    return os.path.join(console_dir(name), "device")


def read_device(name):
    try:
        with open(device_file(name), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def note_device(name, device):
    """Remember the phone a console calls from (written only when it changes)."""
    if not DEVICE.match(device or "") or read_device(name) == device:
        return
    try:
        write_atomic(device_file(name), device.encode("utf-8"))
    except OSError:
        pass                         # never fail a console's call for this


def console_of_device(device):
    """The console already known for this phone, or None: a linked one first,
    else the one seen last (its key may have been removed)."""
    if not DEVICE.match(device or ""):
        return None
    root = os.path.join(DATA, "consoles")
    names = [n for n in (os.listdir(root) if os.path.isdir(root) else [])
             if CONSOLE.match(n) and read_device(n) == device]
    if not names:
        return None
    linked = read_consoles()
    return max(names, key=lambda n: (n in linked, read_seen(n).get("seen", "")))


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, type(default)) else default
    except ValueError:
        shutil.copy2(path, path + ".damaged")      # the next write must not be the end of it
        return default
    except OSError:
        return default


def iso_now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def stamp_ms(when):
    """That moment in ms: a browser elsewhere does not know this machine's hour."""
    return int(datetime.datetime.strptime(when, "%Y%m%d-%H%M%S").timestamp() * 1000)


# ------------------------------------------------------------ Last seen ----
# When each console last called and last sent a save (the server's clock: a
# save's own time is the console's). Written at most once a minute per
# console for a plain call.

seen_written = {}                    # console -> time.monotonic() of the last write


def seen_file(name):
    return os.path.join(console_dir(name), "seen.json")


def read_seen(name):
    try:
        with open(seen_file(name), encoding="utf-8") as f:
            seen = json.load(f)
        return seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        return {}


def note_seen(name, upload=False):
    now = time.monotonic()
    if not upload and now - seen_written.get(name, -3600) < 60:
        return
    seen_written[name] = now
    with lock:
        seen = read_seen(name)
        seen["seen"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")   # with its offset
        if upload:
            seen["upload"] = seen["seen"]
        try:
            write_atomic(seen_file(name), json.dumps(seen).encode("utf-8"))
        except OSError:
            pass                     # never fail a console's call for this


# -------------------------------------------------------------- Library ----
# The family's games and apps, one package each (docs/PACKAGES.md): every
# console sees them in its Bibliothèque and installs what it wants.

library_cache = {}                   # file -> ((size, mtime), item)


def library_dir():
    return os.path.join(DATA, "library")


def read_package(path, file):
    """The item a package describes, or raises ValueError (not a valid package)."""
    m = PACKAGE.match(file)
    if not m:
        raise ValueError("a package is named <id>.mgame or <id>.mapp (lowercase, digits, -)")
    pid, ext = m.group(1), m.group(2)
    kind = "game" if ext == "mgame" else "app"
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            info = json.loads(z.read("game.json" if kind == "game" else "app.json"))
            cover = z.getinfo("cover.png").file_size if "cover.png" in names else 0
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise ValueError("not a maOS package (zip with %s)" % ("game.json" if kind == "game" else "app.json")) from None
    except OSError as e:                              # one that cannot be read hides nothing else
        raise ValueError("cannot be read (%s)" % (e.strerror or e)) from None
    if not isinstance(info, dict) or info.get("id") != pid or not info.get("name"):
        raise ValueError("its %s must have the id %s and a name" % ("game.json" if kind == "game" else "app.json", pid))
    if kind == "game" and info.get("rom") not in names:
        raise ValueError("the game file %s is missing" % info.get("rom"))
    if kind == "app" and info.get("start"):           # the app itself, in its package (web/)
        if "web/%s" % info["start"] not in names:
            raise ValueError("its first page web/%s is missing" % info["start"])
    elif kind == "app" and not re.match(r"^https?://", str(info.get("url", ""))):
        raise ValueError("an app needs an http(s) url, or its pages in web/ (start)")
    item = {"id": pid, "kind": kind, "file": file, "size": os.path.getsize(path), "name": str(info["name"]), "cover": cover}
    for k in ("platform", "year", "players", "colors", "icon", "dock"):
        if k in info:
            item[k] = info[k]
    return item


def library_items():
    items = []
    root = library_dir()
    for f in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        path = os.path.join(root, f)
        if not PACKAGE.match(f) or not os.path.isfile(path):
            continue
        st = os.stat(path)
        sig = (st.st_size, st.st_mtime_ns)
        cached = library_cache.get(f)
        if not cached or cached[0] != sig:
            try:
                cached = (sig, read_package(path, f))
            except ValueError:
                continue                 # a broken file is left out
            library_cache[f] = cached
        items.append(cached[1])
    return items


def library_space():
    """What the games take on the server's disk, and what is left."""
    games, root = 0, library_dir()
    for f in os.listdir(root) if os.path.isdir(root) else []:
        if f.endswith(".mgame"):
            try:
                games += os.path.getsize(os.path.join(root, f))
            except OSError:              # removed meanwhile
                pass
    disk = shutil.disk_usage(DATA)
    return {"games": games, "free": disk.free, "total": disk.total}


def library_file(file):
    """A package of the library, or None."""
    if not PACKAGE.match(file or ""):
        return None
    path = os.path.join(library_dir(), file)
    return path if os.path.isfile(path) else None


def library_add(tmp, file):
    """A package file (any path) joins the library under its name, checked first."""
    item = read_package(tmp, file)
    for i in library_items():
        if i["id"] == item["id"] and i.get("platform") != item.get("platform"):
            raise ValueError("another game or app of the library is already named %s (%s)" % (item["id"], i.get("platform") or i["kind"]))
    os.makedirs(library_dir(), exist_ok=True)
    dest = os.path.join(library_dir(), file)
    if os.path.dirname(os.path.abspath(tmp)) == os.path.abspath(library_dir()):
        os.replace(tmp, dest)
    else:
        shutil.copyfile(tmp, dest + ".part")
        os.replace(dest + ".part", dest)
    if hasattr(os, "geteuid") and os.geteuid() == 0:   # added by root: still the server's to read
        owner = os.stat(library_dir())
        os.chown(dest, owner.st_uid, owner.st_gid)
    item["size"] = os.path.getsize(dest)
    return item


def library_remove(file):
    """A package leaves the library, kept aside in library-removed/ (purge)."""
    path = library_file(file)
    if not path:
        raise ValueError("no such package: " + str(file))
    gone = os.path.join(DATA, "library-removed", stamp(), file)
    os.makedirs(os.path.dirname(gone), exist_ok=True)
    os.replace(path, gone)


# --------------------------------------------------------------- Removed ----
# What was removed is kept aside, dated, then erased: a game takes room and
# can be added again; a save is small, and nobody can make it again.

REMOVED = (("library-removed", 30), ("packs-removed", 30), ("consoles-removed", 365),
           ("family-saves-removed", 365), ("avatars-removed", 365))     # days
REMOVED_SAVES = 365


def purge(now=None):
    """Erases what was removed long ago: the folders erased, relative to DATA."""
    now = now or time.time()
    gone = []
    places = [(os.path.join(DATA, d), days) for d, days in REMOVED]
    root = os.path.join(DATA, "consoles")
    places += [(os.path.join(root, c, "deleted"), REMOVED_SAVES) for c in (os.listdir(root) if os.path.isdir(root) else [])]
    for place, days in places:
        for d in sorted(os.listdir(place)) if os.path.isdir(place) else []:
            if re.match(r"^\d{8}-\d{6}$", d) and stamp_ms(d) / 1000 < now - days * 86400:      # nothing else is ours
                shutil.rmtree(os.path.join(place, d), ignore_errors=True)
                gone.append(os.path.relpath(os.path.join(place, d), DATA))
    return gone


def purge_daily():
    while True:
        try:
            for d in purge():
                print("Removed long ago, erased: %s" % d, flush=True)
        except (OSError, ValueError) as e:
            print("purge: %s" % e, flush=True)
        time.sleep(86400)


# --------------------------------------------------------------- Packing ----
# A bare game file becomes a game package (.mgame, docs/PACKAGES.md):
# recognised by its CRC32 in the libretro
# database's No-Intro list (its exact title), year and players from the same
# database, box art, title screen and screenshot from libretro-thumbnails.
# The database lists are cached in DATA/cache. Without network, the game
# goes without (its name from the file).

PLATFORMS = {
    ".nes": ("nes", "Nintendo - Nintendo Entertainment System"),
    ".gb": ("gb", "Nintendo - Game Boy"),
    ".gbc": ("gbc", "Nintendo - Game Boy Color"),
    ".gba": ("gba", "Nintendo - Game Boy Advance"),
    ".sfc": ("snes", "Nintendo - Super Nintendo Entertainment System"),
    ".smc": ("snes", "Nintendo - Super Nintendo Entertainment System"),
    ".md": ("md", "Sega - Mega Drive - Genesis"),
    ".gen": ("md", "Sega - Mega Drive - Genesis"),
    ".bin": ("md", "Sega - Mega Drive - Genesis"),
    ".sms": ("sms", "Sega - Master System - Mark III"),
    ".gg": ("gg", "Sega - Game Gear"),
    ".nds": ("nds", "Nintendo - Nintendo DS"),
    ".z64": ("n64", "Nintendo - Nintendo 64"),
    ".n64": ("n64", "Nintendo - Nintendo 64"),
    ".v64": ("n64", "Nintendo - Nintendo 64"),
    ".rvz": ("gc", "Nintendo - GameCube"),           # a disc, compressed (Dolphin's format)
    ".iso": ("gc", "Nintendo - GameCube"),
}
DATABASE = os.environ.get("MAOS_DATABASE", "https://raw.githubusercontent.com/libretro/libretro-database/master/metadat")
THUMBNAILS = os.environ.get("MAOS_THUMBNAILS", "https://raw.githubusercontent.com/libretro-thumbnails")
MAX_ROM = MAX_PACKAGE


def fetch(url, timeout=30):
    """The bytes at url, or None (no network, not found)."""
    import urllib.request
    import urllib.error
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "maos-server/%d" % VERSION})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except (urllib.error.URLError, OSError, ValueError):
        return None


def database(kind, system, log):
    """A libretro .dat list (no-intro, releaseyear, maxusers), cached; '' without network."""
    from urllib.parse import quote
    cache = os.path.join(DATA, "cache")
    path = os.path.join(cache, "%s - %s.dat" % (kind, system))
    if not os.path.isfile(path):
        log("  downloading the database: %s (%s)" % (kind, system))
        data = fetch("%s/%s/%s" % (DATABASE, kind, quote(system + ".dat")), timeout=120)
        if data is None:
            log("  database unreachable: %s" % kind)
            return ""
        os.makedirs(cache, exist_ok=True)
        write_atomic(path, data)
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def dat_block(text, crcs):
    """The 'game ( ... )' block holding one of the checksums, up to it."""
    low = text.lower()
    for crc in crcs:
        at = low.find("crc " + crc.lower())
        if at >= 0:
            start = text.rfind("game (", 0, at)
            return text[start:at] if start >= 0 else None
    return None


def dat_blocks_by_title(text, base):
    """The blocks of the same game in its other versions: same title, any region."""
    out, low, needle, at = [], text.lower(), ('"' + base + " (").lower(), 0
    while base:
        at = low.find(needle, at)
        if at < 0:
            break
        start = text.rfind("game (", 0, at)
        end = text.find("\n)", at)
        end = len(text) if end < 0 else end
        out.append(text[max(start, 0):end])
        at = end
    return out


def dat_field(block, field):
    if not block:
        return None
    m = re.search(r'(?m)^\s*' + field + r'\s+(?:"([^"]*)"|(\S+))', block)
    return None if not m else (m.group(1) if m.group(1) is not None else m.group(2))


DISC_REGIONS = {"E": "USA", "J": "Japan", "P": "Europe", "F": "France", "D": "Germany", "S": "Spain", "I": "Italy", "K": "Korea"}


def disc_id(head, ext):
    """A disc's console and own number (("gc", "GM4P")), from the start of its file; None: not one."""
    if ext == ".rvz":
        if head[:4] != b"RVZ\x01":
            return None
        head = head[0x58:]                               # the disc's first 128 bytes, kept as they are
    console = ("gc" if head[0x1C:0x20] == b"\xc2\x33\x9f\x3d" else
               "wii" if head[0x18:0x1C] == b"\x5d\x1c\x9e\xa3" else None)
    if not console or not re.match(rb"[A-Z0-9]{4}", head[:4]):
        return None
    return console, head[:4].decode("ascii")


def disc_title(text, number):
    """The disc's exact title in the Redump list, by its number: that of its region first."""
    names = []
    for m in re.finditer(r'(?m)^\tserial "[^"]*-%s-[^"]*"' % re.escape(number), text):
        name = dat_field(text[text.rfind("game (", 0, m.start()):m.start()], "name")
        if name and name not in names:
            names.append(name)
    region = "(" + DISC_REGIONS.get(number[3], "?")
    return next((n for n in names if region in n), names[0] if names else None)


def crc32_of(src, skip=0):
    """CRC32 of a game's bytes, or of a file read in chunks (never whole in memory), from byte skip."""
    if isinstance(src, (bytes, bytearray)):
        return "%08X" % (zlib.crc32(src[skip:]) & 0xFFFFFFFF)
    crc = 0
    with open(src, "rb") as f:
        f.seek(skip)
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            crc = zlib.crc32(chunk, crc)
    return "%08X" % (crc & 0xFFFFFFFF)


def wrap_rom(src, filename, pid=None, name=None, title=None, cover=None, log=print, out=None):
    """A bare game (or a zip holding one) as a .mgame: (file name, package, game.json).
    src: the game's bytes or a file's path; out: a path to write the package to
    (then package is None), else the package is returned as bytes. With paths,
    the game is streamed: a GameCube disc never sits in memory."""
    unpacked = None
    try:
        if filename.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(src if isinstance(src, str) else io.BytesIO(src)) as z:
                    games = [n for n in z.namelist() if os.path.splitext(n)[1].lower() in PLATFORMS]
                    if len(games) != 1:
                        raise ValueError("the zip must hold exactly one game file (found %d)" % len(games))
                    filename = os.path.basename(games[0])
                    if isinstance(src, str):
                        fd, unpacked = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(src)), prefix=".up-")
                        with os.fdopen(fd, "wb") as fo, z.open(games[0]) as fi:
                            shutil.copyfileobj(fi, fo, 1024 * 1024)
                        src = unpacked
                    else:
                        src = z.read(games[0])
            except zipfile.BadZipFile:
                raise ValueError("not a zip") from None
        return wrap_game(src, filename, pid, name, title, cover, log, out, quote)
    finally:
        if unpacked and os.path.exists(unpacked):
            os.remove(unpacked)


def wrap_game(src, filename, pid, name, title, cover, log, out, quote):
    ext = os.path.splitext(filename)[1].lower()
    if ext not in PLATFORMS:
        raise ValueError("%s: not a game file maOS knows (%s)" % (filename, " ".join(sorted(PLATFORMS))))
    size = len(src) if isinstance(src, (bytes, bytearray)) else os.path.getsize(src)
    if isinstance(src, (bytes, bytearray)):
        head = bytes(src[:256])
    else:
        with open(src, "rb") as f:
            head = f.read(256)
    if not size or size > MAX_ROM:
        raise ValueError("empty, or too big (1.5 GB at most)")
    platform, system = PLATFORMS[ext]
    if ext in (".gen", ".bin"):
        ext = ".md"
    given = bool(pid)
    pid = pid or re.sub(r"[^a-z0-9]+", "-", os.path.splitext(filename)[0].lower()).strip("-")
    if not re.match(r"^[a-z0-9][a-z0-9-]{0,63}$", pid or ""):
        raise ValueError("the id must be lowercase letters, digits and dashes (got '%s')" % pid)

    disc = disc_id(head, ext) if platform == "gc" else None
    if platform == "gc" and not disc:
        raise ValueError("%s: not a GameCube or Wii disc" % filename)
    if disc:
        platform, disc = disc
        system = "Nintendo - Wii" if platform == "wii" else system
    # The same name on another console (Tetris.nes, Tetris.gb): another game, beside the first.
    if not given and any(i["id"] == pid and i.get("platform") != platform for i in library_items()):
        pid = "%s-%s" % (pid[:63 - len(platform)].rstrip("-"), platform)
    crcs = [] if disc else [crc32_of(src)]
    if ext == ".nes" and size > 16 and head[:3] == b"NES":       # the 16-byte header the database may leave out
        crcs.append(crc32_of(src, 16))
    if ext in (".sfc", ".smc") and size % 1024 == 512:           # a copier's 512-byte header, likewise
        crcs.append(crc32_of(src, 512))
    log("Looking for the game (%s)" % (disc or "CRC32 " + " / ".join(crcs)))
    if disc:                                                     # compressed: no checksum of the disc, but its number
        db_title = disc_title(database("redump", system, log), disc)
    else:
        db_title = dat_field(dat_block(database("no-intro", system, log), crcs), "name")
    if db_title:
        log("  recognised: " + db_title)
    elif title:
        db_title = title
        log("  not recognised; using the title given: " + title)
    else:
        log("  not recognised (give --title for the pictures, --name for the name)")
    base = re.sub(r"\s*\[[^\]]*\]", "", re.sub(r"\s*\([^)]*\)", "", db_title)).strip() if db_title else None

    def info_field(kind, field):
        text = database(kind, system, log)
        v = dat_field(dat_block(text, crcs), field)
        for b in ([] if v else dat_blocks_by_title(text, base)):
            v = dat_field(b, field)
            if v:
                break
        return v

    info = {"format": 1, "id": pid, "name": None, "platform": platform, "rom": pid + ext}
    if db_title and not disc:                                    # these lists have no discs
        year, users = info_field("releaseyear", "releaseyear"), info_field("maxusers", "users")
        if year:
            info["year"] = year
        if users and users.isdigit():
            info["players"] = "1 à %s" % users if int(users) > 1 else "1"
    if name:
        info["name"] = name
    elif base:
        info["name"] = re.sub(r"^(.+), (The|A|An)$", r"\2 \1", base)    # "Legend of Zelda, The" -> "The Legend of Zelda"
    else:
        info["name"] = " ".join(w.capitalize() for w in pid.split("-"))

    pictures = {}
    if cover:
        pictures["cover.png"] = cover
        log("  box art: your own")
    if db_title:
        repo = system.replace(" ", "_")
        thumbs = [re.sub(r'[&*/:`<>?\\|"]', "_", db_title) + ".png"]      # libretro-thumbnails' rule for names
        if "(Europe, Australia)" in db_title:                    # its pictures are often under the older name
            thumbs.append(thumbs[0].replace("(Europe, Australia)", "(Europe)"))
        if " (Rev " in db_title:                                  # one picture for all of its revisions
            thumbs.append(re.sub(r" \(Rev [^)]*\)", "", thumbs[0]))
        for entry, folder, what in (("cover.png", "Named_Boxarts", "box art"), ("title.png", "Named_Titles", "title screen"),
                                    ("snap.png", "Named_Snaps", "screenshot")):
            if entry in pictures:
                continue
            for thumb in thumbs:
                png = fetch("%s/%s/master/%s/%s" % (THUMBNAILS, quote(repo), folder, quote(thumb)))
                if png and png[:8] == b"\x89PNG\r\n\x1a\n":
                    pictures[entry] = png
                    break
            log("  %s: %s" % (what, "found" if entry in pictures else "none"))
    if "cover.png" not in pictures and "title.png" in pictures:       # the title screen stands in for the box art
        pictures["cover.png"] = pictures["title.png"]

    target = out or io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("game.json", json.dumps(info, ensure_ascii=False, separators=(",", ":")))
        if isinstance(src, (bytes, bytearray)):
            z.writestr(info["rom"], src)
        else:
            # Streamed from the file; a disc already compressed goes as it is.
            z.write(src, info["rom"], zipfile.ZIP_STORED if ext == ".rvz" else None)
        for k, v in pictures.items():
            z.writestr(k, v)
    return pid + ".mgame", (None if out else target.getvalue()), info


# ------------------------------------------------------------------- HTTP ----

class Handler(BaseHTTPRequestHandler):
    server_version = "maos-server"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):   # one line per call, no key in it
        sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

    def parse_request(self):
        """A request with a body is the last on its connection: a body a route
        does not read (a GET with one, a refused upload) would otherwise be
        read as the next request, and its answer reach the next client behind
        Caddy. Chunked bodies are refused (every client here sends a length)."""
        if not super().parse_request():
            return False
        if self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            self.send_error(411, "Content-Length required")
            return False
        if self.headers.get("Content-Length", "0").strip() not in ("", "0"):
            self.close_connection = True
        return True

    def reply(self, code, body=b"", kind="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def fail(self, code, message):
        self.reply(code, {"error": message})

    def send_file(self, path, kind="application/octet-stream"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(os.path.getsize(path)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as fh:
            shutil.copyfileobj(fh, self.wfile, 1024 * 1024)

    def library_get(self, parts):
        """GET library, library/<file>, library/<file>/cover; False when not one of them."""
        if parts == ["library"]:
            self.reply(200, {"items": library_items(), "space": library_space()})
            return True
        if len(parts) in (2, 3) and parts[0] == "library":
            path = library_file(parts[1])
            if not path or (len(parts) == 3 and parts[2] != "cover"):
                self.fail(404, "no such package")
            elif len(parts) == 2:
                self.send_file(path)
            else:
                try:
                    with zipfile.ZipFile(path) as z:
                        self.reply(200, z.read("cover.png"), "image/png")
                except (zipfile.BadZipFile, KeyError):
                    self.fail(404, "no cover")
            return True
        return False

    def photo(self, mid):
        path, kind = avatar_path(mid) if is_member(mid) else (None, None)
        return self.send_file(path, kind) if path else self.fail(404, "no such photo")

    def body(self, limit):
        try:
            n = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return None
        if n < 0 or n > limit:
            return None
        data = b""
        while len(data) < n:
            chunk = self.rfile.read(n - len(data))
            if not chunk:
                return None
            data += chunk
        return data

    def route(self):
        """(console, parts) or None once an error was sent."""
        auth = self.headers.get("Authorization", "")
        key = auth[7:].strip() if auth.startswith("Bearer ") else ""
        console = console_for(key)
        if not console:
            # Drain a refused upload so the connection stays usable.
            self.close_connection = True
            self.fail(401, "unknown console")
            return None
        note_seen(console)
        note_device(console, self.headers.get("X-Maos-Device", "").strip().lower())
        path = self.path.split("?", 1)[0]
        if not path.startswith("/v1/"):
            self.fail(404, "not found")
            return None
        parts = [unquote(p) for p in path[4:].split("/") if p]
        return console, parts

    def save_path(self, console, parts):
        if len(parts) != 3 or parts[0] != "saves" or not safe(parts[1]) or not safe(parts[2]):
            return None
        return os.path.join(console_dir(console), "saves", parts[1], parts[2])

    def family_save(self, parts):
        """The folder of <member>/<system>/<file>, or None."""
        return family_save_dir(*parts) if len(parts) == 3 else None

    def family_version(self, parts):
        """GET <member>/<system>/<file>[/<version>]: the current version, or that one."""
        folder = self.family_save(parts[:3])
        with lock:
            index = read_family_save(folder) if folder and is_member(parts[0]) else {"versions": [], "head": None}
            wanted = parts[3] if len(parts) == 4 else index["head"]
            v = next((v for v in index["versions"] if v["id"] == wanted), None) if len(parts) in (3, 4) else None
            if v:
                with open(os.path.join(folder, v["id"]), "rb") as fh:
                    data = fh.read()
        if not v:
            return self.fail(404, "no such save")
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", 'attachment; filename="%s"' % parts[2])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Version", v["id"])
        self.send_header("X-Mtime", str(v["mtime"]))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def choose_version(self, member, system, file, args):
        """POST {"version", "from": the current one as the caller knew it}."""
        folder = family_save_dir(member, str(system), str(file))
        if not folder:
            return self.fail(404, "no such save")
        try:
            with lock:
                if not is_member(member):
                    raise KeyError("no such member")
                choose_family_save(folder, str(args.get("version")), args.get("from"))
        except KeyError as e:
            return self.fail(404, e.args[0])
        except Moved as e:
            return self.fail(409, str(e))
        return self.reply(200, {"ok": True})

    def do_GET(self):
        r = self.route()
        if not r:
            return
        console, parts = r
        if parts == ["hello"]:
            return self.reply(200, {"console": console})
        if parts == ["members"]:                # the family (docs/MEMBERS.md)
            # "unlocks" is gone: a page before 0.9.126 still reads it.
            return self.reply(200, dict(family(), unlocks=[]))
        if len(parts) == 2 and parts[0] == "avatars":
            return self.photo(parts[1])
        if self.library_get(parts):
            return
        if parts == ["saves"]:
            root = os.path.join(console_dir(console), "saves")
            files = []
            if os.path.isdir(root):
                for profile in sorted(os.listdir(root)):
                    pdir = os.path.join(root, profile)
                    if not safe(profile) or not os.path.isdir(pdir):
                        continue
                    for name in sorted(os.listdir(pdir)):
                        f = os.path.join(pdir, name)
                        if safe(name) and os.path.isfile(f):
                            st = os.stat(f)
                            files.append({"path": profile + "/" + name, "size": st.st_size,
                                          "mtime": st.st_mtime_ns // 1_000_000})
            # Deleted in maOS Admin: the console deletes that same copy (shell 0.4.85+).
            gone = [dict(g, path=path) for path, g in sorted(gone_saves(console).items())]
            return self.reply(200, {"files": files, "gone": gone})
        if parts == ["profiles"]:
            # And the deleted ones put back in maOS Admin, until the console has them.
            back = read_json(os.path.join(console_dir(console), "profiles-back.json"), [])
            f = os.path.join(console_dir(console), "profiles.json")
            if back:
                return self.reply(200, read_json(f, []) + back)
            if not os.path.isfile(f):
                return self.reply(200, b"[]")
            with open(f, "rb") as fh:
                return self.reply(200, fh.read())
        if parts == ["family", "saves"]:
            with lock:
                found = family_saves()
            return self.reply(200, {"saves": found})
        if parts[:2] == ["family", "saves"]:
            return self.family_version(parts[2:])
        f = self.save_path(console, parts)
        if not f:
            return self.fail(404, "not found")
        if not os.path.isfile(f):
            return self.fail(404, "no such save")
        with open(f, "rb") as fh:
            return self.reply(200, fh.read(), "application/octet-stream")

    def do_PUT(self):
        r = self.route()
        if not r:
            return
        console, parts = r
        if parts == ["profiles"]:
            data = self.body(MAX_PROFILES)
            try:
                if data is None or not isinstance(json.loads(data), list):
                    raise ValueError
            except ValueError:
                self.close_connection = True
                return self.fail(400, "profiles: a JSON list")
            f = os.path.join(console_dir(console), "profiles.json")
            with lock:
                if os.path.isfile(f):
                    with open(f, "rb") as old:
                        was = old.read()
                    if was != data:
                        keep_version(os.path.join(console_dir(console), "versions", "profiles.json"), was)
                write_atomic(f, data)
                back = os.path.join(console_dir(console), "profiles-back.json")
                if os.path.isfile(back):
                    has = {p.get("id") for p in json.loads(data) if isinstance(p, dict)}
                    left = [p for p in read_json(back, []) if p.get("id") not in has]
                    write_atomic(back, json.dumps(left).encode("utf-8"))
            return self.reply(200, {"ok": True})
        family = parts[:2] == ["family", "saves"]
        f = self.family_save(parts[2:]) if family else self.save_path(console, parts)
        if not f:
            self.close_connection = True
            return self.fail(404, "not found")
        try:
            mtime = int(self.headers.get("X-Mtime", ""))
        except ValueError:
            self.close_connection = True
            return self.fail(400, "X-Mtime: the file's time, in ms")
        data = self.body(MAX_SAVE)
        if data is None:
            self.close_connection = True
            return self.fail(413, "too big or incomplete")
        if family:
            if not 0 <= mtime < 2 ** 42:
                return self.fail(400, "X-Mtime: the file's time, in ms")
            with lock:
                if not is_member(parts[2]):
                    return self.fail(404, "no such member")
                done = put_family_save(f, console, self.headers.get("X-Version") or None, mtime, data)
            note_seen(console, upload=True)
            return self.reply(200, done)
        with lock:
            gone = gone_saves(console)
            was = gone.get(parts[1] + "/" + parts[2])
            if was:
                # Deleted in maOS Admin, and the console still has that copy: it
                # does not come back. Played since: a new save, taken as any other.
                if was["size"] == len(data) and abs(was["mtime"] - mtime) < 2000:
                    return self.reply(200, {"ok": True})
                del gone[parts[1] + "/" + parts[2]]
                write_gone(console, gone)
            if os.path.isfile(f):          # the copy it replaces stays, one per file
                prev = os.path.join(console_dir(console), "previous", parts[1], parts[2])
                os.makedirs(os.path.dirname(prev), exist_ok=True)
                shutil.copy2(f, prev)
                if ".state" not in parts[2]:    # save states are 40 times bigger, and one emulator's
                    with open(f, "rb") as old:
                        keep_version(os.path.join(console_dir(console), "versions", parts[1], parts[2]), old.read())
            write_atomic(f, data, mtime)
        note_seen(console, upload=True)
        return self.reply(200, {"ok": True})

    def do_DELETE(self):
        r = self.route()
        if not r:
            return
        console, parts = r
        if parts[:2] == ["family", "saves"]:
            f = self.family_save(parts[2:])
            if not f:
                return self.fail(404, "not found")
            try:
                with lock:
                    delete_family_save(f, console, self.headers.get("X-Version") or None)
            except Moved as e:
                return self.fail(409, str(e))
            return self.reply(200, {"ok": True})
        f = self.save_path(console, parts)
        if not f:
            return self.fail(404, "not found")
        with lock:
            if os.path.isfile(f):          # kept aside, never erased by a console
                gone = os.path.join(console_dir(console), "deleted", stamp(), parts[1], parts[2])
                os.makedirs(os.path.dirname(gone), exist_ok=True)
                os.replace(f, gone)
        return self.reply(200, {"ok": True})


# ------------------------------------------------------- Family members ----
# docs/MEMBERS.md. A member is one person of the family, the same on every
# console: made by the owner in maOS Admin (Famille), to which a console's
# profiles may be linked. A member may have a photo (a face: private), given
# only to the owner and to the family's consoles (their key is their pass).
#
#   members.json   {"members": [{"id", "name", "color", "created"}]}
#   avatars/<member>.png|jpg|webp   their photo

MEMBER_COLORS = ("blue", "pink", "orange", "green", "purple", "red", "teal", "black")   # maOS's profile colours
MEMBER = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")      # a member's id
MAX_AVATAR = 4 * 1024 * 1024
AVATAR_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


def members_file():
    return os.path.join(DATA, "members.json")


def avatars_dir():
    return os.path.join(DATA, "avatars")


def read_members():
    return [x for x in read_json(members_file(), {}).get("members", []) if isinstance(x, dict) and MEMBER.match(str(x.get("id", "")))]


def write_private(path, value):
    write_atomic(path, json.dumps(value, indent=2, ensure_ascii=False).encode("utf-8"))
    os.chmod(path, 0o600)


def avatar_path(aid):
    """(path, type) of a member's photo, or (None, None)."""
    if not MEMBER.match(aid or ""):
        return None, None
    for ext, kind in AVATAR_TYPES.items():
        path = os.path.join(avatars_dir(), "%s.%s" % (aid, ext))
        if os.path.isfile(path):
            return path, kind
    return None, None


def avatar_ext(data):
    """png, jpg or webp from a picture's first bytes; None for anything else."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def clean_name(name):
    name = " ".join(str(name or "").split())
    if not 1 <= len(name) <= 24:
        raise ValueError("a first name: 1 to 24 letters")
    return name


def add_member(name, color):
    name = clean_name(name)
    if color not in MEMBER_COLORS:
        raise ValueError("a colour: " + ", ".join(MEMBER_COLORS))
    with lock:
        members = read_members()
        if any(x["name"].casefold() == name.casefold() for x in members):
            raise ValueError("%s is already a member" % name)
        mid = None
        while not mid or any(x["id"] == mid for x in members) or avatar_path(mid)[0]:
            mid = "m-" + secrets.token_hex(3)
        member = {"id": mid, "name": name, "color": color,
                  "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
        write_private(members_file(), {"members": members + [member]})
    return member


def update_member(mid, args):
    """Changes what args gives: name, color."""
    with lock:
        members = read_members()
        member = next((x for x in members if x["id"] == mid), None)
        if not member:
            raise KeyError("no such member")
        if "name" in args:
            name = clean_name(args["name"])
            if any(x["id"] != mid and x["name"].casefold() == name.casefold() for x in members):
                raise ValueError("%s is already a member" % name)
            member["name"] = name
        if "color" in args:
            if args["color"] not in MEMBER_COLORS:
                raise ValueError("a colour: " + ", ".join(MEMBER_COLORS))
            member["color"] = args["color"]
        write_private(members_file(), {"members": members})
    return member


def remove_member(mid):
    """The member and their photo go; their saves are kept aside in family-saves-removed/."""
    with lock:
        members = read_members()
        if not any(x["id"] == mid for x in members):
            raise KeyError("no such member")
        write_private(members_file(), {"members": [x for x in members if x["id"] != mid]})
        folder = os.path.join(DATA, "family-saves", mid)
        if os.path.isdir(folder):
            gone = os.path.join(DATA, "family-saves-removed", stamp(), mid)
            os.makedirs(os.path.dirname(gone), exist_ok=True)
            os.replace(folder, gone)
    remove_avatar(mid)


def save_avatar(aid, data):
    if not is_member(aid):
        raise KeyError("no such member")
    ext = avatar_ext(data or b"")
    if not ext:
        raise ValueError("a picture: PNG, JPEG or WebP")
    with lock:
        for other in AVATAR_TYPES:
            old = os.path.join(avatars_dir(), "%s.%s" % (aid, other))
            if other != ext and os.path.exists(old):
                os.remove(old)
        path = os.path.join(avatars_dir(), "%s.%s" % (aid, ext))
        write_atomic(path, data)
        os.chmod(path, 0o600)
    return {"id": aid, "size": len(data)}


def remove_avatar(aid):
    """False when there was none."""
    path, _ = avatar_path(aid)
    if not path:
        return False
    with lock:
        os.remove(path)
    return True


def member_profiles():
    """The consoles' profiles linked to a member: [{"console", "profile", "name", "member"}]."""
    out = []
    croot = os.path.join(DATA, "consoles")
    for c in sorted(os.listdir(croot)) if os.path.isdir(croot) else []:
        if not CONSOLE.match(c):
            continue
        for p in read_json(os.path.join(croot, c, "profiles.json"), []):
            if isinstance(p, dict) and isinstance(p.get("member"), str):
                out.append({"console": c, "profile": p.get("id"), "name": p.get("name"), "member": p["member"]})
    return out


def family():
    """The members ("avatar": their own id when they have a photo) and their photos."""
    members, photos = [], []
    for m in read_members():
        path, _ = avatar_path(m["id"])
        if path:
            st = os.stat(path)
            photos.append({"id": m["id"], "size": st.st_size, "mtime": st.st_mtime_ns // 1_000_000})
        members.append(dict(m, avatar=m["id"] if path else None))
    return {"members": members, "avatars": photos}


# --------------------------------------------------------- Family saves ----
# A member's game goes on from one console to another. A save belongs to a
# member, a system and a file (two games of the same name on two systems stay
# apart); every console reads and writes the same one. A console says which
# version it started from: when another console moved on meanwhile, both are
# kept and the family chooses. Save states stay with their console: they are
# one emulator's. A folder per save, in family-saves/<member>/<system>/<file>/:
# its versions, each a file, and index.json.

SYSTEM = re.compile(r"^[a-z0-9]{1,16}$")
SAVE_VERSION = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{8}(-\d+)?$")


class Moved(Exception):
    """The save is no longer at the version the caller knew."""


def family_save_dir(member, system, file):
    if not (MEMBER.match(member) and SYSTEM.match(system) and safe(file) and re.search(r"[^.]\.(srm|sav)$", file)):
        return None
    return os.path.join(DATA, "family-saves", member, system, file)


def is_member(mid):
    return any(x["id"] == mid for x in read_members())


def read_family_save(folder):
    """{"head": the current version or None, "versions": oldest first,
    "conflicts": those another console waits with, "deleted"}."""
    try:
        with open(os.path.join(folder, "index.json"), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        pass
    # No index, or a damaged one: made again from the versions themselves.
    versions = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if SAVE_VERSION.match(name):
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                sha = hashlib.sha256(f.read()).hexdigest()
            info = file_info(path, name)
            versions.append({"id": name, "from": None, "console": "", "mtime": info["mtime"], "size": info["size"],
                             "sha": sha, "when": info["mtime"]})
    return {"head": versions[-1]["id"] if versions else None, "versions": versions, "conflicts": [], "deleted": None}


def write_family_save(folder, index):
    """The index, then the versions it no longer needs leave."""
    asked = {index["head"], *index["conflicts"], (index["deleted"] or {}).get("version")}
    kept = kept_versions([v["id"] for v in index["versions"]], datetime.datetime.now()) | asked
    index["versions"] = [v for v in index["versions"] if v["id"] in kept]
    write_atomic(os.path.join(folder, "index.json"), json.dumps(index).encode("utf-8"))
    for name in os.listdir(folder):
        if SAVE_VERSION.match(name) and name not in kept:
            os.remove(os.path.join(folder, name))


def put_family_save(folder, console, base, mtime, data):
    """A console's save, made from the version base (None: from nothing).
    "saved": it is the current one. "same": it was already. "conflict": another
    console moved on, both are kept. "behind": received before (the answer was
    lost), and another console moved on since."""
    sha = hashlib.sha256(data).hexdigest()
    index = read_family_save(folder)
    head, versions, waiting = index["head"], index["versions"], index["conflicts"]
    known = {v["id"]: v for v in versions}
    if head and known[head]["sha"] == sha:
        return {"state": "same", "version": head, "head": head}
    for c in waiting:
        if known[c]["sha"] == sha:
            return {"state": "conflict", "version": c, "head": head}
    if base != head and base not in waiting:
        for v in versions:
            if v["sha"] == sha and v["from"] == base:
                return {"state": "behind", "version": v["id"], "head": head}
    vid = first = "%s-%s" % (stamp(), sha[:8])
    n = 1
    while vid in known or os.path.exists(os.path.join(folder, vid)):
        n += 1
        vid = "%s-%d" % (first, n)
    write_atomic(os.path.join(folder, vid), data, mtime)
    versions.append({"id": vid, "from": base, "console": console, "mtime": mtime, "size": len(data), "sha": sha,
                     "when": int(time.time() * 1000)})
    if head is None or base == head:         # a deleted save played since comes back
        index["head"], index["deleted"], state = vid, None, "saved"
    else:                                    # the same console again: its newer one waits instead
        index["conflicts"], state = [c for c in waiting if c != base] + [vid], "conflict"
    write_family_save(folder, index)
    return {"state": state, "version": vid, "head": index["head"]}


def choose_family_save(folder, version, base):
    """A past version, or one that waits, becomes the current one. The others stay in the history."""
    index = read_family_save(folder)
    if version not in {v["id"] for v in index["versions"]}:
        raise KeyError("no such version")
    if base != index["head"]:
        raise Moved("this save moved on meanwhile")
    index.update(head=version, conflicts=[], deleted=None)
    write_family_save(folder, index)


def delete_family_save(folder, console, base):
    """Deleted for the member, everywhere; its history stays."""
    index = read_family_save(folder)
    if index["head"] is None:
        return
    if base != index["head"] or index["conflicts"]:
        raise Moved("this save moved on meanwhile")
    index.update(head=None, deleted={"version": base, "console": console, "when": int(time.time() * 1000)})
    write_family_save(folder, index)


def family_saves(member=None, history=False):
    """Every save of the family, or of one member; history: with its versions, newest first."""
    out = []
    for m in [member] if member else [x["id"] for x in read_members()]:
        root = os.path.join(DATA, "family-saves", m)
        for system in sorted(os.listdir(root)) if os.path.isdir(root) else []:
            for file in sorted(os.listdir(os.path.join(root, system))):
                folder = family_save_dir(m, system, file)
                index = read_family_save(folder) if folder else None
                if not index or not index["versions"]:
                    continue
                known = {v["id"]: v for v in index["versions"]}
                item = {"member": m, "system": system, "file": file, "head": known.get(index["head"]),
                        "conflicts": [known[c] for c in index["conflicts"]], "deleted": index["deleted"]}
                if history:
                    item["versions"] = index["versions"][::-1]
                out.append(item)
    return out


def lost_profiles(console):
    """The profiles its past lists had and that it no longer has: [{"id", "name",
    "last": the newest list with it (ms), "back": put back, not taken yet}]."""
    base = console_dir(console)
    seen = {p.get("id") for p in read_json(os.path.join(base, "profiles.json"), []) if isinstance(p, dict)}
    back = {p.get("id") for p in read_json(os.path.join(base, "profiles-back.json"), [])}
    folder = os.path.join(base, "versions", "profiles.json")
    out = []
    for when in sorted(os.listdir(folder), reverse=True) if os.path.isdir(folder) else []:
        for p in read_json(os.path.join(folder, when), []) if VERSION_NAME.match(when) else []:
            if isinstance(p, dict) and isinstance(p.get("id"), str) and p["id"] not in seen:
                seen.add(p["id"])
                out.append({"id": p["id"], "name": p.get("name"), "last": stamp_ms(when), "back": p["id"] in back, "profile": p})
    return out


def profile_back(console, pid):
    """A deleted profile, given again to the console at its next "Récupérer"."""
    with lock:
        found = next((p["profile"] for p in lost_profiles(console) if p["id"] == pid), None)
        if not found:
            raise KeyError("no such profile")
        path = os.path.join(console_dir(console), "profiles-back.json")
        back = [p for p in read_json(path, []) if p.get("id") != pid] + [found]
        write_atomic(path, json.dumps(back).encode("utf-8"))


# ------------------------------------------------------------- Consoles ----

def add_console(name):
    """A new console: returns its key (only its hash is kept)."""
    if not CONSOLE.match(name or ""):
        raise ValueError("A console name: lowercase letters, digits and -, like salon or console-lea.")
    with lock:
        consoles = read_consoles()
        if name in consoles:
            raise ValueError("%s is already known (remove it first for a new key)." % name)
        key = secrets.token_urlsafe(32)
        consoles[name] = {"key": key_hash(key), "added": datetime.datetime.now().isoformat(timespec="seconds")}
        write_consoles(consoles)
    return key


def remove_console(name):
    """The console leaves: its key stops working and its folder (saves
    included) is kept aside in consoles-removed/."""
    with lock:
        consoles = read_consoles()
        linked = consoles.pop(name, None) is not None
        folder = console_dir(name) if CONSOLE.match(name or "") else None
        if not linked and not (folder and os.path.isdir(folder)):
            raise ValueError("No console named %s." % name)
        if linked:
            write_consoles(consoles)
        if folder and os.path.isdir(folder):
            gone = os.path.join(DATA, "consoles-removed", stamp(), name)
            os.makedirs(os.path.dirname(gone), exist_ok=True)
            os.replace(folder, gone)


# ---------------------------------------------------------------- Admin ----
# The owner's API (consoles and their saves), on its own port and only on
# this machine (never through Caddy): scripts reach it by an SSH tunnel, so
# SSH is its only lock (the web page, PublicHandler, has its own sessions). A
# web page open on that computer cannot use the tunnel: only a 127.0.0.1 or
# localhost address is accepted (no DNS rebinding) and every change needs a
# header that a cross-site form cannot send.


def file_info(path, rel):
    st = os.stat(path)
    return {"path": rel, "size": st.st_size, "mtime": st.st_mtime_ns // 1_000_000}


def area_file(name, area, rel):
    """A file of a console's saves/, previous/ or deleted/, or None."""
    bits = str(rel).split("/")
    if area not in ("saves", "previous", "deleted") or len(bits) != (3 if area == "deleted" else 2):
        return None
    if area == "deleted" and not re.match(r"^\d{8}-\d{6}$", bits[0]):
        return None
    if not all(safe(b) for b in bits):
        return None
    f = os.path.join(console_dir(name), area, *bits)
    return f if os.path.isfile(f) else None


def gone_saves(name):
    """The saves deleted in maOS Admin: {"<profile>/<file>": {"size", "mtime"}}."""
    try:
        with open(os.path.join(console_dir(name), "gone.json"), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def write_gone(name, gone):
    write_atomic(os.path.join(console_dir(name), "gone.json"), json.dumps(gone).encode())


def delete_save(name, rel):
    """maOS Admin deletes a save (and its picture): kept aside in deleted/, and
    noted in gone.json, so that the console deletes that copy too instead of
    sending it again."""
    if not area_file(name, "saves", rel):
        raise ValueError("no such save: " + str(rel))
    when = stamp()
    with lock:
        gone = gone_saves(name)
        for path in (rel, rel + ".png"):
            f = area_file(name, "saves", path)
            if not f:
                continue
            st = os.stat(f)
            gone[path] = {"size": st.st_size, "mtime": st.st_mtime_ns // 1_000_000}
            aside = os.path.join(console_dir(name), "deleted", when, *path.split("/"))
            os.makedirs(os.path.dirname(aside), exist_ok=True)
            os.replace(f, aside)
        write_gone(name, gone)


def undelete(name, rel):
    """A deleted save (deleted/<when>/<profile>/<file>) goes back to saves/: a
    console that lacks it gets it with "Récupérer"."""
    f = area_file(name, "deleted", rel)
    if not f:
        raise ValueError("no such deleted save: " + str(rel))
    _, profile, file = rel.split("/")
    dest = os.path.join(console_dir(name), "saves", profile, file)
    with lock:
        if os.path.exists(dest):
            raise FileExistsError("a save with this name is already there")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        os.replace(f, dest)
        if os.path.isfile(f + ".png") and not os.path.exists(dest + ".png"):
            os.replace(f + ".png", dest + ".png")
        gone = gone_saves(name)
        if gone.pop(profile + "/" + file, None) or gone.pop(profile + "/" + file + ".png", None):
            gone.pop(profile + "/" + file + ".png", None)
            write_gone(name, gone)


def console_files(name):
    """Its saves, the copies they replaced and the deleted ones."""
    base = console_dir(name)
    saves, previous, deleted = [], {}, []
    root = os.path.join(base, "saves")
    for profile in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        pdir = os.path.join(root, profile)
        for f in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
            if safe(f) and os.path.isfile(os.path.join(pdir, f)):
                saves.append(dict(file_info(os.path.join(pdir, f), profile + "/" + f), profile=profile, name=f))
    proot = os.path.join(base, "previous")
    for profile in os.listdir(proot) if os.path.isdir(proot) else []:
        pdir = os.path.join(proot, profile)
        for f in os.listdir(pdir) if os.path.isdir(pdir) else []:
            if os.path.isfile(os.path.join(pdir, f)):
                previous[profile + "/" + f] = file_info(os.path.join(pdir, f), profile + "/" + f)
    for s in saves:
        s["previous"] = previous.get(s["path"])
    droot = os.path.join(base, "deleted")
    for when in sorted(os.listdir(droot), reverse=True) if os.path.isdir(droot) else []:
        for profile in sorted(os.listdir(os.path.join(droot, when))):
            pdir = os.path.join(droot, when, profile)
            for f in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
                if os.path.isfile(os.path.join(pdir, f)):
                    deleted.append(dict(file_info(os.path.join(pdir, f), when + "/" + profile + "/" + f),
                                        profile=profile, name=f, deleted=when,
                                        when=stamp_ms(when) if VERSION_NAME.match(when) else None))
    try:
        with open(os.path.join(base, "profiles.json"), encoding="utf-8") as fh:
            profiles = {p.get("id"): p for p in json.load(fh) if isinstance(p, dict)}
    except (OSError, ValueError):
        profiles = {}
    return {"saves": saves, "deleted": deleted, "profiles": profiles}


def consoles_summary():
    """Every console, linked or only with saves left: one line each."""
    known = read_consoles()
    names = set(known)
    croot = os.path.join(DATA, "consoles")
    if os.path.isdir(croot):
        names |= {n for n in os.listdir(croot) if CONSOLE.match(n)}
    out = []
    for n in sorted(names):
        files = console_files(n)
        saves = files["saves"]
        seen = read_seen(n)
        out.append({"name": n, "linked": n in known, "added": known.get(n, {}).get("added"),
                    "saves": len(saves), "size": sum(f["size"] for f in saves),
                    "last": max([f["mtime"] for f in saves] or [0]),
                    "profiles": len(files["profiles"]) or len({f["profile"] for f in saves}),
                    "deleted": len(files["deleted"]),
                    "seen": seen.get("seen"), "upload": seen.get("upload")})
    return out


class AdminHandler(Handler):
    """The owner's page (see above). Same replies as Handler, other routes."""

    def allowed(self, change):
        host = self.headers.get("Host", "")
        if not re.match(r"^(127\.0\.0\.1|localhost)(:\d+)?$", host):
            self.close_connection = True
            self.fail(403, "only through the SSH tunnel")
            return False
        if change and self.headers.get("X-Maos-Admin") != "1":
            self.close_connection = True
            self.fail(403, "missing X-Maos-Admin")
            return False
        return True

    def parts(self):
        return [unquote(p) for p in self.path.split("?", 1)[0].split("/") if p]

    def console(self, name):
        if not CONSOLE.match(name or "") or (name not in read_consoles() and not os.path.isdir(console_dir(name))):
            self.fail(404, "no such console")
            return None
        return name

    def area_file(self, name, area, rel):
        return area_file(name, area, rel)

    def do_GET(self):
        if not self.allowed(False):
            return
        p = self.parts()
        if p == ["api", "version"]:
            return self.reply(200, {"version": VERSION})
        if p[:1] == ["api"] and self.library_get(p[1:]):
            return
        if p == ["api", "consoles"]:
            return self.reply(200, consoles_summary())
        if p == ["api", "members"]:
            return self.reply(200, dict(family(), profiles=member_profiles(), colors=list(MEMBER_COLORS)))
        if len(p) >= 4 and p[:2] == ["api", "members"] and p[3] == "saves":
            if len(p) > 4:
                return self.family_version([p[2]] + p[4:])
            if not is_member(p[2]):
                return self.fail(404, "no such member")
            with lock:
                found = family_saves(p[2], history=True)
            return self.reply(200, {"saves": found})
        if len(p) == 3 and p[:2] == ["api", "avatars"]:
            return self.photo(p[2])
        if len(p) == 4 and p[:2] == ["api", "consoles"] and p[3] == "files":
            if self.console(p[2]):
                lost = [{k: x[k] for k in ("id", "name", "last", "back")} for x in lost_profiles(p[2])]
                self.reply(200, dict(console_files(p[2]), lost=lost))
            return
        # /api/consoles/<name>/download/<area>/<path...>
        if len(p) >= 6 and p[:2] == ["api", "consoles"] and p[3] == "download":
            f = self.console(p[2]) and self.area_file(p[2], p[4], "/".join(p[5:]))
            if not f:
                return self.fail(404, "no such file")
            with open(f, "rb") as fh:
                data = fh.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(f))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
            return
        self.fail(404, "not found")

    def do_POST(self):
        if not self.allowed(True):
            return
        p = self.parts()
        data = self.body(64 * 1024)
        try:
            args = json.loads(data or b"{}")
        except ValueError:
            return self.fail(400, "JSON body")
        if p == ["api", "consoles"]:
            try:
                return self.reply(200, {"name": args.get("name"), "key": add_console(args.get("name"))})
            except ValueError as e:
                return self.fail(400, str(e))
        # The family (docs/MEMBERS.md): a new member; a member changed.
        if not isinstance(args, dict):
            return self.fail(400, "JSON body")
        if len(p) == 4 and p[:2] == ["api", "members"] and p[3] == "saves":
            return self.choose_version(p[2], args.get("system"), args.get("file"), args)
        try:
            if p == ["api", "members"]:
                return self.reply(200, add_member(args.get("name"), args.get("color")))
            if len(p) == 3 and p[:2] == ["api", "members"]:
                return self.reply(200, update_member(p[2], {k: args[k] for k in ("name", "color") if k in args}))
        except KeyError as e:
            return self.fail(404, e.args[0])
        except (TypeError, ValueError) as e:
            return self.fail(400, str(e))
        # Delete a save: kept aside here, deleted on the console at its next backup.
        if len(p) == 4 and p[:2] == ["api", "consoles"] and p[3] == "delete-save":
            if not self.console(p[2]):
                return
            try:
                delete_save(p[2], args.get("path", ""))
            except ValueError as e:
                return self.fail(404, str(e))
            return self.reply(200, {"ok": True})
        # A deleted profile, back on the console with "Récupérer".
        if len(p) == 4 and p[:2] == ["api", "consoles"] and p[3] == "profile-back":
            if not self.console(p[2]):
                return
            try:
                profile_back(p[2], args.get("id"))
            except KeyError as e:
                return self.fail(404, e.args[0])
            return self.reply(200, {"ok": True})
        # Put a deleted save back: a console that lacks it gets it with "Récupérer".
        if len(p) == 4 and p[:2] == ["api", "consoles"] and p[3] == "undelete":
            if not self.console(p[2]):
                return
            try:
                undelete(p[2], args.get("path", ""))
            except FileExistsError as e:
                return self.fail(409, str(e))
            except ValueError as e:
                return self.fail(404, str(e))
            return self.reply(200, {"ok": True})
        self.fail(404, "not found")

    def do_DELETE(self):
        if not self.allowed(True):
            return
        p = self.parts()
        if len(p) == 3 and p[:2] == ["api", "consoles"]:
            try:
                remove_console(p[2])
            except ValueError as e:
                return self.fail(404, str(e))
            return self.reply(200, {"ok": True})
        if len(p) == 3 and p[:2] == ["api", "members"]:
            try:
                remove_member(p[2])
            except KeyError as e:
                return self.fail(404, e.args[0])
            return self.reply(200, {"ok": True})
        if len(p) == 3 and p[:2] == ["api", "avatars"]:
            return self.reply(200, {"ok": True}) if remove_avatar(p[2]) else self.fail(404, "no such photo")
        # A package leaves the library (kept aside in library-removed/).
        if len(p) == 3 and p[:2] == ["api", "library"]:
            path = library_file(p[2])
            if not path:
                return self.fail(404, "no such package")
            library_remove(p[2])
            return self.reply(200, {"ok": True})
        self.fail(404, "not found")

    # A package joins the library (or replaces the one of the same name): PUT
    # /api/library/<id>.mgame|.mapp, body the package. Checked before it is kept.
    # A bare game: PUT /api/library/rom/<file name>[?id=&name=&title=], body the
    # game file (or a zip holding one): the server makes its .mgame (wrap_rom).
    def do_PUT(self):
        if not self.allowed(True):
            return
        p = self.parts()
        if len(p) == 3 and p[:2] == ["api", "avatars"]:     # a member's photo
            data = self.body(MAX_AVATAR)
            if data is None:
                self.close_connection = True
                return self.fail(413, "a picture of 4 MB at most")
            try:
                return self.reply(200, save_avatar(p[2], data))
            except KeyError as e:
                return self.fail(404, e.args[0])
            except ValueError as e:
                return self.fail(400, str(e))
        rom = len(p) == 4 and p[:3] == ["api", "library", "rom"] and os.path.splitext(p[3])[1].lower() in set(PLATFORMS) | {".zip"}
        if not rom and (len(p) != 3 or p[:2] != ["api", "library"] or not PACKAGE.match(p[2])):
            self.close_connection = True
            return self.fail(404, "a package: <id>.mgame or <id>.mapp, or rom/<game file>")
        try:
            n = int(self.headers.get("Content-Length", ""))
        except ValueError:
            n = -1
        if n <= 0 or n > MAX_PACKAGE:
            self.close_connection = True
            return self.fail(413, "too big (1.5 GB at most) or empty")
        os.makedirs(library_dir(), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=library_dir(), prefix=".up-")
        try:
            with os.fdopen(fd, "wb") as out:
                left = n
                while left > 0:
                    chunk = self.rfile.read(min(left, 1024 * 1024))
                    if not chunk:
                        raise ValueError("upload cut short")
                    out.write(chunk)
                    left -= len(chunk)
            if rom:
                from urllib.parse import parse_qs
                q = {k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "").items()}
                fd2, wrapped = tempfile.mkstemp(dir=library_dir(), prefix=".up-")
                os.close(fd2)
                try:
                    file, _, _ = wrap_rom(tmp, p[3], q.get("id"), q.get("name"), q.get("title"), log=lambda m: None, out=wrapped)
                    return self.reply(200, library_add(wrapped, file))
                finally:
                    if os.path.exists(wrapped):
                        os.remove(wrapped)
            return self.reply(200, library_add(tmp, p[2]))
        except ValueError as e:
            return self.fail(400, str(e))
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)


# ---------------------------------------------------------------- Update ----
# The web page's "Mettre à jour": the service has no rights over its own
# files, so it leaves update-request; maos-server-update.path (root, set up
# by install.sh) runs "maos-server update --record", which leaves update.log
# and update.json ({"at", "code"}). The newest version is read on GitHub
# (where /etc/maos-server/source says), at most every 10 minutes.

UPDATE_UNIT = "/etc/systemd/system/maos-server-update.path"
latest_cache = {}                     # "at", "version"


def update_source():
    repo, ref = "maattisc/maos", "main"
    try:
        with open("/etc/maos-server/source", encoding="utf-8") as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                if k == "REPO" and re.match(r"^[\w.-]+/[\w.-]+$", v):
                    repo = v
                elif k == "REF" and re.match(r"^[\w./-]+$", v):
                    ref = v
    except OSError:
        pass
    return repo, ref


def version_at(repo, ref):
    """The server's version at that branch or tag, or None (no such one, no network)."""
    try:
        req = urllib.request.Request("https://raw.githubusercontent.com/%s/%s/server/maos-server.py" % (repo, ref),
                                     headers={"Range": "bytes=0-16383", "User-Agent": "maos-server/%d" % VERSION})
        with urllib.request.urlopen(req, timeout=10) as r:
            m = re.search(rb"^VERSION = (\d+)", r.read(16384), re.M)
            return int(m.group(1)) if m else None
    except (urllib.error.URLError, OSError, ValueError):
        return None


def cmd_latest(args):
    """For "maos-server update": the version to take and where it is."""
    version = latest_version()
    if not version:
        sys.exit("GitHub does not answer.")
    ref = update_source()[1]
    print(version, "server-v%d" % version if ref == "main" else ref)


def latest_version(fresh=False):
    """The newest server version on GitHub, or None (no network). From main: the
    newest whose tests passed (release.yml tags it server-v<version>), never
    one that only just arrived. Asked again every 10 minutes, or on demand
    (fresh: the page's "Vérifier à nouveau"), at most every 30 seconds."""
    age = time.time() - latest_cache.get("at", 0)
    if age < (30 if fresh else 600):
        return latest_cache.get("version")
    repo, ref = update_source()
    version = version_at(repo, ref)
    if ref == "main" and version and version > VERSION:
        version = next((v for v in range(version, max(VERSION, version - 5), -1) if version_at(repo, "server-v%d" % v) == v), VERSION)
    latest_cache.update(at=time.time(), version=version)
    return version


def update_state(fresh=False):
    """What the page shows: this version, the newest, whether it can update, the last update."""
    last = None
    try:
        with open(os.path.join(DATA, "update.json"), encoding="utf-8") as f:
            last = json.load(f)
        with open(os.path.join(DATA, "update.log"), encoding="utf-8", errors="replace") as f:
            last["log"] = "".join(f.readlines()[-30:])
    except (OSError, ValueError, TypeError):
        pass
    return {"version": VERSION, "latest": latest_version(fresh), "possible": os.path.exists(UPDATE_UNIT),
            "pending": os.path.exists(os.path.join(DATA, "update-request")), "last": last}


def ask_update():
    write_atomic(os.path.join(DATA, "update-request"), b"from the web page\n")


# -------------------------------------------------------------- Pairing ----
# A console linked by its camera, without a cable (Paramètres › Serveur ›
# "Relier avec un QR code"): the owner asks for a code (the web page's
# "Ajouter une console", or maos-server pair <console>), shown as a QR code
# of https://<server>/pair#<code>, valid 10 minutes, once. The console reads
# it and trades the code for its key (POST /v1/pair): the key itself is
# never shown anywhere. A name already known gets a new key (its saves stay).

PAIR_MINUTES = 10


def pair_file():
    return os.path.join(DATA, "pairing.json")


def read_pairings():
    try:
        with open(pair_file(), encoding="utf-8") as f:
            pairs = json.load(f)
        return pairs if isinstance(pairs, list) else []
    except (OSError, ValueError):
        return []


def write_pairings(pairs):
    write_atomic(pair_file(), json.dumps(pairs, indent=2).encode("utf-8"))
    os.chmod(pair_file(), 0o600)


def new_pairing(name):
    """(pairing id, code) for a console to link by QR code."""
    if not CONSOLE.match(name or ""):
        raise ValueError("A console name: lowercase letters, digits and -, like salon or console-lea.")
    code = secrets.token_urlsafe(16)
    pid = secrets.token_hex(4)
    with lock:
        now = time.time()
        pairs = [p for p in read_pairings() if p.get("expires", 0) > now - 86400]
        pairs.append({"id": pid, "hash": key_hash(code), "console": name, "expires": now + PAIR_MINUTES * 60, "done": False})
        write_pairings(pairs)
    return pid, code


def pairing_state(pid):
    """("waiting" | "done" | "expired", the console linked): also "expired" for an unknown id."""
    p = next((p for p in read_pairings() if p.get("id") == pid), None)
    if not p:
        return "expired", None
    state = "done" if p.get("done") else "waiting" if p.get("expires", 0) > time.time() else "expired"
    return state, p.get("linked") if p.get("done") else None


def new_console_key(name):
    """A console's new key (the one it had stops working). Under the lock."""
    key = secrets.token_urlsafe(32)
    consoles = read_consoles()
    added = consoles.get(name, {}).get("added") or datetime.datetime.now().isoformat(timespec="seconds")
    consoles[name] = {"key": key_hash(key), "added": added}
    write_consoles(consoles)
    return key


def redeem_pairing(code, device=None):
    """(console, key) for a valid code (used up), else None. A phone already
    known (device, see "Phone") gets its earlier console back, whatever name
    the code was made for: no second entry for the same phone."""
    wanted, now = key_hash(code or ""), time.time()
    with lock:
        pairs = read_pairings()
        p = next((p for p in pairs if not p.get("done") and p.get("expires", 0) > now
                  and hmac.compare_digest(p.get("hash", ""), wanted)), None)
        if not p:
            return None
        name = console_of_device(device) or p["console"]
        key = new_console_key(name)
        p["done"], p["hash"], p["linked"] = True, "", name
        write_pairings(pairs)
    os.makedirs(console_dir(name), exist_ok=True)
    note_device(name, device)
    return name, key


# The other way round, for a console on a TV, which has no camera: it asks
# (POST /v1/link), shows the QR code it gets, and maOS Admin, opened by that
# code, says yes. The same 4 letters show on both, so that nobody says yes to
# another's request. In memory only: a server started again, it asks again.

LINK_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
links = {}                           # id -> {"secret" (hashed), "code", "device", "ip", "expires", "name"}


def new_link(device, ip):
    """What a console shows and keeps; None when too many are waiting."""
    with lock:
        now = time.time()
        for old in [k for k, v in links.items() if v["expires"] < now]:
            del links[old]
        if len(links) >= 20 or sum(v["ip"] == ip for v in links.values()) >= 8:
            return None
        lid, secret = secrets.token_urlsafe(12), secrets.token_urlsafe(24)
        code = "".join(secrets.choice(LINK_LETTERS) for _ in range(4))
        links[lid] = {"secret": key_hash(secret), "code": code, "device": device if DEVICE.match(device or "") else "",
                      "ip": ip, "expires": now + PAIR_MINUTES * 60, "name": None}
    return {"id": lid, "secret": secret, "code": code, "seconds": PAIR_MINUTES * 60}


def link_asked(lid):
    """A request still waiting, or None."""
    k = links.get(lid)
    return k if k and k["expires"] > time.time() else None


def accept_link(lid, name):
    """maOS Admin says yes: the console's name (its earlier one if it had one)."""
    with lock:
        k = link_asked(lid)
        if not k or k["name"]:
            raise KeyError("no such request")
        known = console_of_device(k["device"])
        name = known or name
        if not CONSOLE.match(name or ""):
            raise ValueError("A console name: lowercase letters, digits and -, like salon or console-lea.")
        if not known and name in read_consoles():
            raise ValueError("%s is another console" % name)
        k["name"] = name
    return name


def take_link(lid, secret):
    """For the console that asked: None (no such request), {"state": "waiting"}, or its name and key, once."""
    with lock:
        k = link_asked(lid)
        if not k or not hmac.compare_digest(k["secret"], key_hash(secret or "")):
            return None
        if not k["name"]:
            return {"state": "waiting"}
        del links[lid]
        key = new_console_key(k["name"])
    os.makedirs(console_dir(k["name"]), exist_ok=True)
    note_device(k["name"], k["device"])
    note_seen(k["name"])
    return {"console": k["name"], "key": key}


def pairing_link(base, code):
    return base.rstrip("/") + "/pair#" + code


def qr_svg(text):
    """The QR code of text as SVG (qrencode, installed by install.sh), or None."""
    if not shutil.which("qrencode"):
        return None
    import subprocess
    try:
        r = subprocess.run(["qrencode", "-t", "SVG", "-m", "2", "-o", "-", text], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8") if r.returncode == 0 and r.stdout.startswith(b"<?xml") else None


PAIR_PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>maOS Admin</title><body style="font-family:system-ui,sans-serif;background:#f4f5f8;color:#1d2028;text-align:center;padding:15vh 24px">
<h1 style="font-size:24px">Ce code est pour une console maOS</h1>
<p style="color:#6b7080;max-width:420px;margin:0 auto">Sur la console, profil admin : Paramètres › Serveur › Scanner.</p></body>"""


# ------------------------------------------------------------ Web admin ----
# The owner's page in a browser, a phone's above all: https://<server>/admin,
# through Caddy like the consoles' API. Off until "maos-server admin-link",
# which prints a one-time link (and its QR code) valid 10 minutes: opened, it
# gives that browser a session of its own (a cookie, kept a year; stored
# hashed in admin.json, each one revocable). No password to guess or type.
# The same routes as the owner API (AdminHandler) under /admin/api/, except
# adding a console (its key must never show on a screen), plus the page's own
# (check, alerts, sessions). Changes need the X-Maos-Admin header, like there.

WEB_LINK_MINUTES = 10
WEB_COOKIE = "maos_admin"
web_failures = {}                    # ip -> [count, first time]: refused sign-in links


def web_file():
    return os.path.join(DATA, "admin.json")


def read_web():
    try:
        with open(web_file(), encoding="utf-8") as f:
            web = json.load(f)
        if isinstance(web, dict):
            web.setdefault("links", [])
            web.setdefault("sessions", [])
            return web
    except (OSError, ValueError):
        pass
    return {"enabled": False, "links": [], "sessions": []}


def write_web(web):
    write_atomic(web_file(), json.dumps(web, indent=2).encode("utf-8"))
    os.chmod(web_file(), 0o600)


def new_admin_link(base):
    """A one-time login link to the page; turns the page on."""
    token = secrets.token_urlsafe(32)
    with lock:
        web = read_web()
        now = time.time()
        web["links"] = [l for l in web["links"] if l.get("expires", 0) > now] + [
            {"hash": key_hash(token), "expires": now + WEB_LINK_MINUTES * 60}]
        web["enabled"] = True
        web["base"] = base
        write_web(web)
    return base.rstrip("/") + "/admin/#login=" + token


def redeem_admin_link(token, device):
    """A new session's token for a valid link (used up), else None."""
    wanted, now = key_hash(token or ""), time.time()
    with lock:
        web = read_web()
        link = next((l for l in web["links"] if hmac.compare_digest(l.get("hash", ""), wanted)
                     and l.get("expires", 0) > now), None)
        if not link or not web.get("enabled"):
            return None
        session = secrets.token_urlsafe(32)
        stamp_now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        web["links"] = [l for l in web["links"] if l is not link and l.get("expires", 0) > now]
        web["sessions"].append({"id": secrets.token_hex(4), "hash": key_hash(session),
                                "device": str(device or "?")[:40], "created": stamp_now, "last": stamp_now})
        write_web(web)
    return session


session_written = {}                 # session id -> time.monotonic() of its last "last" write


def admin_session(token):
    """The session a cookie's token opens, or None."""
    if not token:
        return None
    web = read_web()
    if not web.get("enabled"):
        return None
    wanted = key_hash(token)
    s = next((s for s in web["sessions"] if hmac.compare_digest(s.get("hash", ""), wanted)), None)
    if s and time.monotonic() - session_written.get(s["id"], -3600) > 300:
        session_written[s["id"]] = time.monotonic()
        with lock:
            web = read_web()
            for x in web["sessions"]:
                if x["id"] == s["id"]:
                    x["last"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            write_web(web)
    return s


def revoke_session(sid):
    with lock:
        web = read_web()
        before = len(web["sessions"])
        web["sessions"] = [s for s in web["sessions"] if s.get("id") != sid]
        write_web(web)
    return len(web["sessions"]) < before


def site_base():
    """The address the consoles and the page use (https://...), or None."""
    base = read_web().get("base")
    if base:
        return base
    site = caddy_site()
    return (site if "://" in site else "https://" + site).rstrip("/") if site else None


def png(size, draw):
    """A PNG of size x size; draw(x, y) gives (r, g, b, a) for a pixel's centre (0..1 coordinates)."""
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            acc = [0, 0, 0, 0]
            for sy in (0.25, 0.75):          # 4 samples a pixel: smooth edges
                for sx in (0.25, 0.75):
                    r, g, b, a = draw((x + sx) / size, (y + sy) / size)
                    acc[0] += r * a; acc[1] += g * a; acc[2] += b * a; acc[3] += a
            a = acc[3] / 4
            rows += bytes([int(acc[0] / acc[3]) if acc[3] else 0, int(acc[1] / acc[3]) if acc[3] else 0,
                           int(acc[2] / acc[3]) if acc[3] else 0, int(a)])

    def chunk(kind, data):
        c = kind + data
        return len(data).to_bytes(4, "big") + c + (zlib.crc32(c) & 0xFFFFFFFF).to_bytes(4, "big")
    head = size.to_bytes(4, "big") * 2 + bytes([8, 6, 0, 0, 0])
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")


def maos_icon(size, padded):
    """maOS's logo: four dots, the top one blue. padded: on its light square, room around (a home screen's icon)."""
    dots = [(0.5, 0.2, (54, 185, 232)), (0.2, 0.5, (29, 32, 40)), (0.8, 0.5, (29, 32, 40)), (0.5, 0.8, (29, 32, 40))]
    scale, r = (0.62, 0.15 * 0.62) if padded else (1.0, 0.15)

    def draw(x, y):
        for cx, cy, c in dots:
            cx, cy = 0.5 + (cx - 0.5) * scale, 0.5 + (cy - 0.5) * scale
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                return c + (255,)
        return (246, 247, 251, 255) if padded else (0, 0, 0, 0)
    return png(size, draw)


icons = {}


def web_icon(name):
    sizes = {"icon-192.png": (192, True), "icon-512.png": (512, True), "apple-touch-icon.png": (180, True),
             "favicon.png": (64, False)}
    if name not in sizes:
        return None
    if name not in icons:
        icons[name] = maos_icon(*sizes[name])
    return icons[name]


WEB_MANIFEST = {
    "name": "maOS Admin", "short_name": "maOS", "start_url": "/admin/", "scope": "/admin/",
    "display": "standalone", "background_color": "#f4f5f8", "theme_color": "#f4f5f8",
    "icons": [{"src": "/admin/icon-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "/admin/icon-512.png", "sizes": "512x512", "type": "image/png"},
              {"src": "/admin/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}


class PublicHandler(AdminHandler):
    """What Caddy reaches: the consoles' API (/v1/, Handler) and the web admin (/admin)."""

    def web_path(self):
        path = self.path.split("?", 1)[0]
        return path if path == "/admin" or path.startswith("/admin/") else None

    def do_GET(self):
        if self.path.split("?", 1)[0] in ("/pair", "/pair/"):
            return self.static(PAIR_PAGE.encode("utf-8"), "text/html; charset=utf-8")
        m = re.match(r"^/v1/link/([\w-]{8,32})$", self.path)
        if m:
            got = take_link(m.group(1), self.headers.get("Authorization", "").removeprefix("Bearer ").strip())
            return self.reply(200, got) if got else self.fail(404, "no such request")
        return self.web("GET") if self.web_path() else Handler.do_GET(self)

    def do_HEAD(self):
        return self.do_GET()

    def do_POST(self):
        if self.path.split("?", 1)[0] == "/v1/pair":
            return self.pair()
        if self.path == "/v1/link":
            return self.link()
        if self.path.startswith("/v1/"):
            return self.console_post()
        return self.web("POST") if self.web_path() else self.fail(404, "not found")

    def console_post(self):
        """A console says which version of a member's save goes on."""
        r = self.route()
        if not r:
            return
        parts = r[1]
        args = self.json_body()
        if args is None:
            return self.fail(400, "JSON body")
        if len(parts) == 5 and parts[:2] == ["family", "saves"]:
            return self.choose_version(*parts[2:], args)
        self.fail(404, "not found")

    def link(self):
        """A console with no camera asks to be linked."""
        args = self.json_body() or {}
        base = site_base()
        if not base or not read_web().get("enabled"):
            return self.fail(409, "maOS Admin is off, or the server's address is unknown: sudo maos-server admin-link --url https://...")
        got = new_link(str(args.get("device", "")).strip().lower(), self.client_ip())
        if not got:
            return self.fail(429, "too many consoles waiting: wait 10 minutes")
        url = base.rstrip("/") + "/admin/#tv=" + got["id"]
        return self.reply(200, dict(got, url=url, svg=qr_svg(url)))

    def pair(self):
        """A console trades a pairing code (its QR code) for its key."""
        if self.blocked():
            return self.fail(429, "too many tries: wait 10 minutes")
        args = self.json_body() or {}
        got = redeem_pairing(str(args.get("code", "")), str(args.get("device", "")).strip().lower())
        if not got:
            self.refused()
            return self.fail(401, "code used or expired: make a new one")
        note_seen(got[0])
        return self.reply(200, {"console": got[0], "key": got[1]})

    def do_PUT(self):
        return self.web("PUT") if self.web_path() else Handler.do_PUT(self)

    def do_DELETE(self):
        return self.web("DELETE") if self.web_path() else Handler.do_DELETE(self)

    def client_ip(self):
        ip = self.client_address[0]
        fwd = self.headers.get("X-Forwarded-For", "")
        if ip in ("127.0.0.1", "::1") and fwd:   # Caddy says who it is
            ip = fwd.split(",")[-1].strip()
        return ip

    def blocked(self):
        f = web_failures.get(self.client_ip())
        return bool(f) and f[0] >= 10 and time.time() - f[1] < 600

    def refused(self):
        ip, now = self.client_ip(), time.time()
        for old in [k for k, v in web_failures.items() if now - v[1] > 600]:
            del web_failures[old]
        f = web_failures.get(ip)
        web_failures[ip] = [1, now] if not f or now - f[1] > 600 else [f[0] + 1, f[1]]

    def cookie(self):
        from http.cookies import SimpleCookie, CookieError
        try:
            c = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        return c[WEB_COOKIE].value if WEB_COOKIE in c else None

    def allowed(self, change):
        # Reached only once the session is checked (web()): the header, against a form from another site.
        if change and self.headers.get("X-Maos-Admin") != "1":
            self.close_connection = True
            self.fail(403, "missing X-Maos-Admin")
            return False
        return True

    def parts(self):
        return [unquote(p) for p in self.path.split("?", 1)[0].split("/") if p][1:]     # without "admin"

    def static(self, body, kind, cache="no-cache"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if kind.startswith("text/html"):
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; "
                             "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def web(self, method):
        path = self.web_path()
        if method in ("PUT", "POST") and not path.startswith("/admin/api/"):
            self.close_connection = True
        if not read_web().get("enabled"):
            if path.startswith("/admin/api/"):
                return self.fail(404, "the web page is off: sudo maos-server admin-link")
            return self.static(WEB_OFF.encode("utf-8"), "text/html; charset=utf-8")
        if method == "GET" and path in ("/admin", "/admin/"):
            if path == "/admin":
                self.send_response(301)
                self.send_header("Location", "/admin/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            return self.static(web_page().encode("utf-8"), "text/html; charset=utf-8")
        if method == "GET" and path == "/admin/manifest.json":
            return self.static(json.dumps(WEB_MANIFEST).encode("utf-8"), "application/manifest+json")
        m = re.match(r"^/admin/js/([a-z0-9-]+\.js)$", path)
        if method == "GET" and m:                # maOS Admin's scripts (admin/js), beside this file
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "admin", "js", m.group(1)), "rb") as f:
                    return self.static(f.read(), "text/javascript; charset=utf-8")
            except OSError:
                return self.fail(404, "no such script")
        if method == "GET" and web_icon(path[7:]):
            return self.static(web_icon(path[7:]), "image/png", "max-age=86400")
        if not path.startswith("/admin/api/"):
            return self.fail(404, "not found")

        p = self.parts()                     # ["api", ...]
        if method == "POST" and p == ["api", "login"]:
            # Only sign-in tries count (a link's token cannot be guessed, but
            # nobody gets to try forever). A session is never blocked.
            if self.blocked():
                self.close_connection = True
                return self.fail(429, "too many tries: wait 10 minutes")
            args = self.json_body()
            session = redeem_admin_link(args.get("token"), args.get("device")) if args is not None else None
            if not session:
                self.refused()
                return self.fail(401, "link used or expired: sudo maos-server admin-link")
            body = json.dumps({"ok": True}).encode("utf-8")
            self.send_response(200)
            self.send_header("Set-Cookie", "%s=%s; Path=/admin; Max-Age=31536000; HttpOnly; Secure; SameSite=Strict"
                             % (WEB_COOKIE, session))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        me = admin_session(self.cookie())
        if not me:
            # A signed-out or revoked device: its cookie is cleared (it does
            # not count as a try: the house shares one address).
            body = json.dumps({"error": "not signed in"}).encode("utf-8")
            self.send_response(401)
            if self.cookie():
                self.send_header("Set-Cookie", "%s=; Path=/admin; Max-Age=0; HttpOnly; Secure; SameSite=Strict" % WEB_COOKIE)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if method != "GET" and not self.allowed(True):
            return

        # The page's own routes.
        if method == "GET" and p == ["api", "me"]:
            return self.reply(200, {"device": me["device"], "id": me["id"], "version": VERSION,
                                    "host": __import__("socket").gethostname()})
        if method == "POST" and p == ["api", "logout"]:
            revoke_session(me["id"])
            return self.reply(200, {"ok": True})
        if p == ["api", "update"]:
            if method == "GET":
                return self.reply(200, update_state(fresh="fresh=1" in self.path.partition("?")[2]))
            if not os.path.exists(UPDATE_UNIT):
                return self.fail(409, "once on the server: sudo maos-server update (it sets this up)")
            ask_update()
            return self.reply(202, {"ok": True})
        if method == "GET" and p == ["api", "check"]:
            results = run_checks()
            return self.reply(200, {"results": results, "summary": check_summary(results)})
        if p == ["api", "sessions"] and method == "GET":
            return self.reply(200, [{k: s.get(k) for k in ("id", "device", "created", "last")}
                                    for s in read_web()["sessions"]])
        if len(p) == 3 and p[:2] == ["api", "sessions"] and method == "DELETE":
            return self.reply(200 if revoke_session(p[2]) else 404, {"ok": True})
        if p == ["api", "alerts"]:
            if method == "GET":
                # A webhook's address is a secret (whoever has it posts in the
                # channel): the page is told only whether there is one.
                return self.reply(200, {"discord": bool(notify_url())})
            args = self.json_body() or {}
            action = args.get("action")
            if action == "discord":
                url = str(args.get("url", "")).strip()
                if not is_discord(url):
                    return self.fail(400, "not a Discord webhook address")
                write_atomic(notify_file(), json.dumps({"url": url}).encode("utf-8"))
                os.chmod(notify_file(), 0o600)
                err = send_alert("alertes activées", "Une alerte arrivera ici quand le serveur a un problème, et quand il est réglé.", good=True)
                if err:                              # a wrong webhook: said now, not at the first problem
                    os.remove(notify_file())
                    return self.fail(502, "Discord refused: " + err)
                return self.reply(200, {"ok": True})
            if action == "test":
                err = send_alert("test", "Les alertes fonctionnent.", good=True)
                return self.reply(200 if not err else 502, {"ok": not err, "error": err})
            if action == "off":
                if os.path.exists(notify_file()):
                    os.remove(notify_file())
                return self.reply(200, {"ok": True})
            return self.fail(400, "action: discord, test or off")
        if p == ["api", "drive"]:
            if method == "GET":
                return self.reply(200, drive_state())
            return self.drive(self.json_body() or {})
        if method == "POST" and p == ["api", "pair"]:
            base = site_base()
            if not base:
                return self.fail(409, "the server's address is unknown: sudo maos-server admin-link --url https://...")
            try:
                pid, code = new_pairing(str((self.json_body() or {}).get("name", "")))
            except ValueError as e:
                return self.fail(400, str(e))
            link = pairing_link(base, code)
            return self.reply(200, {"id": pid, "url": link, "svg": qr_svg(link), "minutes": PAIR_MINUTES})
        if method == "GET" and len(p) == 3 and p[:2] == ["api", "pair"]:
            state, linked = pairing_state(p[2])
            return self.reply(200, {"state": state, "console": linked})
        if len(p) == 3 and p[:2] == ["api", "link"]:
            k = link_asked(p[2])
            if not k:
                return self.fail(404, "no such request")
            if method == "GET":
                return self.reply(200, {"code": k["code"], "console": console_of_device(k["device"]), "accepted": bool(k["name"])})
            if method == "POST":
                try:
                    return self.reply(200, {"console": accept_link(p[2], str((self.json_body() or {}).get("name", "")))})
                except KeyError as e:
                    return self.fail(404, e.args[0])
                except ValueError as e:
                    return self.fail(400, str(e))
        if method == "POST" and p == ["api", "consoles"]:
            return self.fail(403, "a console is linked by its QR code (its key never shows on a screen)")
        # The rest: the owner API's own routes.
        return getattr(AdminHandler, "do_" + method)(self)

    def drive(self, args):
        """The owner's Google Drive, from Réglages: linked, one copy now, unlinked."""
        action, d = args.get("action"), read_drive()
        if action == "link":                     # nothing given: the same access, asked again
            try:
                ask_drive(str(args.get("client") or d.get("client", "")).strip(), str(args.get("secret") or d.get("secret", "")).strip())
            except ValueError as e:
                return self.fail(400, str(e))
            except DriveError as e:
                return self.fail(502, str(e))
        elif action == "now":
            if not d.get("token"):
                return self.fail(409, "no Drive linked")
            threading.Thread(target=send_copy, daemon=True).start()
        elif action in ("cancel", "off"):
            with drive_lock:
                drive_asked.clear()
                if action == "off" and os.path.exists(drive_file()):
                    os.remove(drive_file())
        else:
            return self.fail(400, "action: link, cancel, now or off")
        return self.reply(200, {"ok": True})

    def json_body(self):
        data = self.body(64 * 1024)
        try:
            v = json.loads(data or b"{}")
            return v if isinstance(v, dict) else None
        except ValueError:
            return None


# ----------------------------------------------------------- Google Drive ----
# Each night, a copy of everything here but the games goes to the owner's
# Google Drive: the house can lose this machine. Set in maOS Admin (Réglages ›
# Sauvegarde sur Google Drive) with an access the owner makes at Google (a
# "TVs and Limited Input devices" client), then a code typed on google.com/device:
# the server never sees a password, and Google shows it only the files it made
# (scope drive.file). The copies are maos-server-<date>.tar.gz, in the folder
# "Sauvegardes maOS", as tools/backup-server.ps1 makes them; server/README.md
# says how to put one back.

GOOGLE_AUTH = "https://oauth2.googleapis.com"
GOOGLE_API = "https://www.googleapis.com"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
DRIVE_FOLDER = "Sauvegardes maOS"
DRIVE_HOUR = 4                        # from 4:00, this machine's clock
DRIVE_RETRY = 3600                    # a copy that failed: again an hour later
DRIVE_LATE = 36 * 3600                # no copy for longer: said by the check, so by the alerts
DRIVE_DAYS, DRIVE_WEEKS = 7, 4        # what is kept: 11 copies at most
DRIVE_COPY = re.compile(r"^maos-server-(\d{8})-(\d{6})\.tar\.gz$")
CLIENT_ID = re.compile(r"^[\w-]{5,150}\.apps\.googleusercontent\.com$")
CLIENT_SECRET = re.compile(r"^[\w-]{10,100}$")
# Not in a copy: the games (they can be added again), what can be made again;
# nor drive.json, this very access. A game is known by its name, wherever it is:
# a folder of them put aside by hand must not go to Drive.
NOT_COPIED = {"library", "library-removed", "packs-removed", "cache", "update-request"}
GAMES = (".mgame", ".mapp")
# In a copy, but no reason to send one: they change without anything having happened.
RESTLESS = {"seen.json", "check-state.json", "admin.json", "pairing.json", "update.log", "update.json"}

drive_lock = threading.Lock()         # drive.json
drive_busy = threading.Lock()         # one copy at a time
drive_asked = {}                      # the code being typed at Google: {"code", "url", "until", "error"}


class DriveError(Exception):
    """What went wrong with Google: why ("access", "full", "api", "gone", "busy" or "other"), and its words."""

    def __init__(self, why, text):
        Exception.__init__(self, text)
        self.why = why


DRIVE_FR = {
    "access": ("Google n'accepte plus l'accès du serveur au Drive", "Réglages › Sauvegarde sur Google Drive › Reconnecter"),
    "full": ("Le Google Drive est plein", "Y faire de la place : la sauvegarde repart toute seule"),
    "api": ("L'accès à Drive n'est pas activé chez Google", "Google Cloud › API et services › Bibliothèque › Google Drive API › Activer"),
    "other": ("La sauvegarde n'arrive pas sur Google Drive", "Le serveur réessaie toutes les heures"),
}


def drive_file():
    return os.path.join(DATA, "drive.json")


def read_drive():
    """{} when no Drive is linked."""
    v = read_json(drive_file(), {})
    return v if isinstance(v, dict) else {}


def note_drive(token, **changes):
    """Kept only if this access is still the one in use (unlinked meanwhile: nothing comes back)."""
    with drive_lock:
        d = read_drive()
        if d.get("token") == token:
            write_private(drive_file(), dict(d, **changes))


def google(method, url, token=None, form=None, body=None, headers=None, length=None):
    """(headers, answer) of a call to Google. body: JSON, or a file with its length."""
    h = dict(headers or {})
    if token:
        h["Authorization"] = "Bearer " + token
    if form is not None:
        body = urlencode(form).encode("ascii")
        h["Content-Type"] = "application/x-www-form-urlencoded"
    elif isinstance(body, dict):
        body = json.dumps(body).encode("utf-8")
        h["Content-Type"] = "application/json; charset=UTF-8"
    if length is not None:
        h["Content-Length"] = str(length)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, method=method, headers=h), timeout=120) as r:
            said = r.read()
            return r.headers, json.loads(said) if said else {}
    except urllib.error.HTTPError as e:
        raise google_refusal(e.code, e.read()) from None
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise DriveError("other", "Google does not answer: %s" % getattr(e, "reason", e)) from None


def google_refusal(status, said):
    """Google's two ways to refuse: {"error": "invalid_grant"} (access), {"error": {"errors": [{"reason"}]}} (Drive)."""
    try:
        err = json.loads(said).get("error")
    except (ValueError, AttributeError):
        err = None
    words = ""
    if isinstance(err, dict):
        words = str(err.get("message") or "")
        reasons = [str(x.get("reason")) for x in err.get("errors") or [] if isinstance(x, dict)]
        reasons += [str(x.get("reason")) for x in err.get("details") or [] if isinstance(x, dict)]
        name = reasons[0] if reasons else str(err.get("status"))
    else:
        reasons, name = [], str(err or status)
        if err:
            words = str(json.loads(said).get("error_description") or "")
    why = "other"
    if status == 401 or name in ("invalid_grant", "invalid_client", "deleted_client", "unauthorized_client"):
        why = "access"
    elif status == 404:
        why = "gone"
    elif "storageQuotaExceeded" in reasons:
        why = "full"
    elif {"accessNotConfigured", "SERVICE_DISABLED"} & set(reasons):
        why = "api"
    return DriveError(why, "Google refused: %s (%s)%s" % (name, status, " " + words[:300] if words else ""))


def ask_drive(client, secret):
    """Asks Google for the code the owner types on google.com/device, then waits for their yes."""
    if not CLIENT_ID.match(client) or not CLIENT_SECRET.match(secret):
        raise ValueError("a Google client id and its secret")
    _, got = google("POST", GOOGLE_AUTH + "/device/code", form={"client_id": client, "scope": DRIVE_SCOPE})
    url = str(got.get("verification_url", ""))
    if not got.get("device_code") or not got.get("user_code") or not url.startswith("https://"):
        raise DriveError("other", "Google gave no code")
    asked = {"code": str(got["user_code"]), "url": url, "until": time.time() + int(got.get("expires_in", 1800)), "error": None}
    with drive_lock:
        drive_asked.clear()
        drive_asked.update(asked)
    threading.Thread(target=wait_drive, args=(client, secret, got["device_code"], asked, int(got.get("interval", 5))), daemon=True).start()


def wait_drive(client, secret, device_code, asked, interval):
    """Until the owner said yes at Google; then the first copy."""
    def current():
        return drive_asked.get("code") == asked["code"]

    def give_up(error):
        with drive_lock:
            if current():
                drive_asked.update(code=None, error=error)
    while True:
        time.sleep(interval)
        if not current():                            # cancelled, or asked again
            return
        if time.time() > asked["until"]:
            return give_up("the code expired")
        try:
            _, got = google("POST", GOOGLE_AUTH + "/token", form={
                "client_id": client, "client_secret": secret, "device_code": device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        except DriveError as e:
            said = str(e)
            if "slow_down" in said:
                interval += 5
            elif "access_denied" in said:
                return give_up("refused at Google")
            elif "expired_token" in said:
                return give_up("the code expired")
            elif e.why == "access":
                return give_up(said)
            continue                                 # not yet, or no network: again
        if not got.get("refresh_token") or DRIVE_SCOPE not in str(got.get("scope", DRIVE_SCOPE)).split():
            return give_up("Google gave no access to Drive")
        break
    with drive_lock:
        if not current():
            return
        drive_asked.clear()
        write_private(drive_file(), {"client": client, "secret": secret, "token": got["refresh_token"], "since": iso_now()})
    send_copy()


def make_copy(out):
    """Everything here but NOT_COPIED and the games, as a .tar.gz in the open file
    out. Returns a mark that changes only when something worth a copy did, and
    what could not be read: a file put here by another account must not keep the
    family's saves from leaving, but it is told."""
    mark, unread = hashlib.sha256(), []
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        tar.add(DATA, "maos-server", recursive=False)
        for base, dirs, files in os.walk(DATA, onerror=lambda e: unread.append(os.path.relpath(e.filename, DATA))):
            here = os.path.relpath(base, DATA)
            dirs[:] = sorted(d for d in dirs if here != "." or d not in NOT_COPIED)
            for name in dirs + sorted(files):
                path = os.path.join(base, name)
                rel = os.path.normpath(os.path.join(here, name))
                if rel in NOT_COPIED or rel.startswith("drive.json") or name.startswith(".up-") or name.endswith(GAMES) or os.path.islink(path):
                    continue
                try:
                    if name in dirs:                 # with its owner: unpacked, the service still writes in it
                        tar.add(path, "maos-server/" + rel, recursive=False)
                        continue
                    with open(path, "rb") as f:      # each file is replaced whole, never half written: read at once
                        info = tar.gettarinfo(arcname="maos-server/" + rel, fileobj=f)
                        data = f.read()
                except FileNotFoundError:            # gone since
                    continue
                except PermissionError:
                    unread.append(rel)
                    continue
                info.type, info.linkname, info.size = tarfile.REGTYPE, "", len(data)
                tar.addfile(info, io.BytesIO(data))
                if name not in RESTLESS:
                    mark.update(json.dumps([rel, hashlib.sha256(data).hexdigest()]).encode("ascii"))
    return mark.hexdigest(), unread


def kept_copies(names):
    """Those that stay: the last one of each of the 7 newest days, then the last
    one of each of the 4 newest weeks before. By the copies there are, not by
    today's date: a house away for two months loses none."""
    days = {}
    for name in sorted(names):
        days[DRIVE_COPY.match(name).group(1)] = name
    newest = sorted(days, reverse=True)
    weeks = {}
    for day in newest[DRIVE_DAYS:]:
        weeks.setdefault(datetime.datetime.strptime(day, "%Y%m%d").isocalendar()[:2], days[day])
    return {days[d] for d in newest[:DRIVE_DAYS]} | set(list(weeks.values())[:DRIVE_WEEKS])


def drive_find(token, query):
    """The files Drive shows us (those this access made), oldest first."""
    found, page = [], None
    while True:
        ask = {"q": query + " and trashed = false", "fields": "nextPageToken,files(id,name,size)",
               "orderBy": "createdTime", "pageSize": "100", "spaces": "drive"}
        if page:
            ask["pageToken"] = page
        _, got = google("GET", GOOGLE_API + "/drive/v3/files?" + urlencode(ask), token)
        found += got.get("files", [])
        page = got.get("nextPageToken")
        if not page:
            return found


def send_copy():
    """One copy to Drive, if something changed since the last one, then the old
    ones erased. The error, or None; drive.json keeps what happened."""
    if not drive_busy.acquire(blocking=False):
        return DriveError("busy", "a copy is on its way")
    refresh = None
    try:
        d = read_drive()
        refresh = d.get("token")
        if not refresh:
            return DriveError("access", "no Drive linked")
        note_drive(refresh, tried=iso_now())
        try:
            copies = drive_copy(d)
            note_drive(refresh, last=iso_now(), error=None, copies=copies)
            return None
        except (OSError, ValueError, KeyError) as e:
            raise DriveError("other", "%s: %s" % (type(e).__name__, e)) from None
    except DriveError as e:
        print("Google Drive: %s" % e, flush=True)
        note_drive(refresh, error=[e.why, str(e)])
        return e
    finally:
        drive_busy.release()


def drive_copy(d):
    """What send_copy does, once it is its turn; how many copies Drive has."""
    _, got = google("POST", GOOGLE_AUTH + "/token", form={
        "client_id": d["client"], "client_secret": d["secret"], "refresh_token": d["token"], "grant_type": "refresh_token"})
    token = got["access_token"]
    # Found by our own mark: the owner can rename or move the folder.
    folders = drive_find(token, "appProperties has { key='maos' and value='backups' }")
    copies = [f for f in drive_find(token, "'%s' in parents" % folders[0]["id"]) if DRIVE_COPY.match(f["name"])] if folders else []
    with tempfile.TemporaryFile(dir=DATA) as f:      # nameless: nothing left behind by a power cut
        mark, unread = make_copy(f)
        note_drive(d["token"], unread=unread[:20])
        if not copies or mark != d.get("mark"):
            folder = folders[0]["id"] if folders else google("POST", GOOGLE_API + "/drive/v3/files?fields=id", token, body={
                "name": DRIVE_FOLDER, "mimeType": "application/vnd.google-apps.folder", "appProperties": {"maos": "backups"}})[1]["id"]
            sent = drive_send(token, folder, f)
            copies.append(sent)
            note_drive(d["token"], mark=mark, sent=iso_now(), size=int(sent["size"]))
    stay = kept_copies([c["name"] for c in copies])
    for c in copies:
        if c["name"] not in stay:
            drive_erase(token, c["id"])
    return len(stay)


def drive_erase(token, file_id):
    """For good: not in Drive's trash, where it would still take room."""
    try:
        google("DELETE", GOOGLE_API + "/drive/v3/files/" + quote(file_id, safe=""), token)
    except DriveError as e:
        if e.why != "gone":                          # the owner did it meanwhile
            raise


def drive_send(token, folder, f):
    """Sends the open file, and makes sure Drive has the very same."""
    digest = hashlib.md5(usedforsecurity=False)      # what Drive tells of a file
    f.seek(0)
    for block in iter(lambda: f.read(1 << 20), b""):
        digest.update(block)
    size = f.tell()
    f.seek(0)
    headers, _ = google("POST", GOOGLE_API + "/upload/drive/v3/files?uploadType=resumable&fields=id,name,size,md5Checksum", token,
                        body={"name": "maos-server-%s.tar.gz" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S"), "parents": [folder]},
                        headers={"X-Upload-Content-Type": "application/gzip", "X-Upload-Content-Length": str(size)})
    if not headers.get("Location"):
        raise DriveError("other", "Google gave no place to send to")
    _, sent = google("PUT", headers["Location"], body=f, length=size, headers={"Content-Type": "application/gzip"})
    if sent.get("md5Checksum") != digest.hexdigest() or int(sent.get("size", -1)) != size:
        if sent.get("id"):
            drive_erase(token, sent["id"])
        raise DriveError("other", "the copy arrived damaged")
    return sent


def drive_due(d, now=None):
    """Is it time: once a day from DRIVE_HOUR; after a failure, an hour later."""
    now = now or time.time()
    if not d.get("token"):
        return False
    if d.get("error"):
        return now - iso_time(d.get("tried"), 0) >= DRIVE_RETRY
    today = datetime.datetime.fromtimestamp(now)
    done = datetime.datetime.fromtimestamp(iso_time(d.get("last"), 0))
    return today.hour >= DRIVE_HOUR and done.date() < today.date()


def drive_daily():
    while True:
        time.sleep(300)
        try:
            if drive_due(read_drive()):
                send_copy()
        except Exception as e:                       # the next night must come, whatever this one met
            print("Google Drive: %s" % e, flush=True)


def drive_state():
    """What the page shows: never the access itself."""
    d = read_drive()
    with drive_lock:
        asked = dict(drive_asked)
    waiting = {"code": asked["code"], "url": asked["url"]} if asked.get("code") else None
    problem = DRIVE_FR[d["error"][0] if d["error"][0] in DRIVE_FR else "other"] if d.get("error") else None
    return {"linked": bool(d.get("token")), "waiting": waiting, "refused": asked.get("error"), "busy": drive_busy.locked(),
            "last": d.get("last"), "size": d.get("size"), "copies": d.get("copies", 0),
            "problem": list(problem) if problem else None, "detail": d["error"][1] if problem else None, "again": bool(d.get("error") and d["error"][0] == "access"),
            "most": DRIVE_DAYS + DRIVE_WEEKS}


def unread_check(d):
    """What the last copy lacks, as run_checks' line; None if nothing."""
    unread = d.get("unread") if d.get("token") else None
    if not unread:
        return None
    return ("WARN", "Google Drive copy without %d file(s) the server cannot read: %s" % (len(unread), ", ".join(unread[:3])),
            "sudo chown -R maos-server:maos-server %s" % DATA,
            ("Pas dans la sauvegarde Google Drive, car illisible : %s%s" % (unread[0], " et %d autres" % (len(unread) - 1) if len(unread) > 1 else ""),
             "Sur le serveur : sudo chown -R maos-server:maos-server %s" % DATA))


def drive_check():
    """The check's line: (level, what, hint, fr)."""
    d = read_drive()
    if not d.get("token"):
        return "OK", "Google Drive copy: off (maOS Admin, Réglages)", "", ("Sauvegarde sur Google Drive : coupée (Réglages)", "")
    late = time.time() - iso_time(d.get("last") or d.get("since"), 0) > DRIVE_LATE
    if d.get("error") and (late or d["error"][0] in ("access", "full", "api")):      # no use waiting for those
        what, hint = DRIVE_FR.get(d["error"][0], DRIVE_FR["other"])
        return "WARN", "Google Drive copy: %s" % d["error"][1], "maOS Admin, Réglages", (what, hint)
    if late:
        return "WARN", "Google Drive copy: none for %s" % ago(d.get("last") or d.get("since")).replace(" ago", ""), "maos-server logs", DRIVE_FR["other"]
    return ("OK", "Google Drive copy: %s, %d kept" % (ago(d.get("last")), d.get("copies", 0)), "",
            ("Sauvegarde sur Google Drive : %d copie%s" % (d.get("copies", 0), "s" if d.get("copies", 0) > 1 else ""), ""))


# -------------------------------------------------------------------- CLI ----

def cmd_add(args):
    try:
        key = add_console(args.console)
    except ValueError as e:
        sys.exit(str(e))
    print("Console %s added. Its key (shown once):" % args.console)
    print(key)


def cmd_remove(args):
    try:
        remove_console(args.console)
    except ValueError as e:
        sys.exit(str(e))
    print("Console %s removed: its key no longer works. Its saves are kept aside in %s."
          % (args.console, os.path.join(DATA, "consoles-removed")))


def size_label(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" if unit == "B" else "%.1f %s") % (n, unit)
        n /= 1024


def iso_time(when, default=None):
    """An ISO time (with or without offset) as a timestamp, or default."""
    try:
        return datetime.datetime.fromisoformat(when).timestamp()
    except (TypeError, ValueError):
        return default


def ago(when):
    """'3 min ago', '2 h ago', '5 days ago' for an ISO time or a ms timestamp; 'never' for none."""
    if not when:
        return "never"
    try:
        t = when / 1000 if isinstance(when, (int, float)) else datetime.datetime.fromisoformat(when).timestamp()
    except ValueError:
        return "?"
    s = max(0, time.time() - t)
    if s < 90:
        return "just now"
    if s < 90 * 60:
        return "%d min ago" % (s // 60)
    if s < 36 * 3600:
        return "%d h ago" % (s // 3600)
    return "%d days ago" % (s // 86400)


def service_ports():
    """The ports the installed service listens on (its unit file, or MAOS_PORT
    and MAOS_ADMIN_PORT: the tests), else the defaults."""
    ports = {"port": 8787, "admin_port": 8788}
    if os.environ.get("MAOS_PORT"):
        return {"port": int(os.environ["MAOS_PORT"]), "admin_port": int(os.environ.get("MAOS_ADMIN_PORT", "0"))}
    try:
        with open("/etc/systemd/system/maos-server.service", encoding="utf-8") as f:
            unit = f.read()
        for k, flag in (("port", "--port"), ("admin_port", "--admin-port")):
            m = re.search(r"%s[ =](\d+)" % flag, unit)
            if m:
                ports[k] = int(m.group(1))
    except OSError:
        pass
    return ports


def probe(url, timeout=3):
    """(HTTP status, JSON body or None), or (None, the error) when nothing answers."""
    local = url.startswith("http://127.0.0.1:")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if local else urllib.request.build_opener()
    try:
        with opener.open(url, timeout=timeout) as r:
            code, data = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, data = e.code, e.read()
    except (urllib.error.URLError, OSError) as e:
        return None, str(getattr(e, "reason", e))
    try:
        return code, json.loads(data)
    except ValueError:
        return code, None


def systemd_state(unit):
    """'active', 'inactive', 'failed'... or None without systemd or without
    that unit (a server started by hand, or in a container: nothing to say)."""
    if not shutil.which("systemctl"):
        return None
    import subprocess
    try:
        load = subprocess.run(["systemctl", "show", "-p", "LoadState", "--value", unit],
                              capture_output=True, text=True, timeout=10).stdout.strip()
        if load in ("", "not-found"):
            return None
        r = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() or None


def service_state():
    """What the running service says: {"systemd", "public", "version", "ports"}."""
    ports = service_ports()
    code, _ = probe("http://127.0.0.1:%d/v1/hello" % ports["port"])
    vcode, v = probe("http://127.0.0.1:%d/api/version" % ports["admin_port"])
    return {"systemd": systemd_state("maos-server"), "ports": ports,
            "public": code == 401,       # it answers, and refuses a call without a key
            "version": v.get("version") if vcode == 200 and isinstance(v, dict) else None}


def library_report():
    """The packages, and the files of library/ that are not valid ones (with why)."""
    items, broken = library_items(), []
    root = library_dir()
    good = {i["file"] for i in items}
    for f in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if f.startswith(".") or f in good or not os.path.isfile(os.path.join(root, f)):
            continue
        try:
            read_package(os.path.join(root, f), f)
        except ValueError as e:
            broken.append({"file": f, "error": str(e)})
    return items, broken


def dir_size(root):
    total = 0
    for base, _, files in os.walk(root):
        for f in files:
            try:
                total += os.lstat(os.path.join(base, f)).st_size
            except OSError:
                pass
    return total


def print_consoles(consoles):
    if not consoles:
        print("  No console yet: maos-server add <name>")
    for c in consoles:
        state = "" if c["linked"] else "  (key removed)"
        print("  %-16s %3d saves  %2d profiles  %9s   seen %-13s backup %s%s"
              % (c["name"], c["saves"], c["profiles"], size_label(c["size"]),
                 ago(c["seen"]), ago(c["upload"]), state))


def cmd_list(args):
    print_consoles(consoles_summary())


def cmd_status(args):
    svc = service_state()
    consoles = consoles_summary()
    items, broken = library_report()
    usage = shutil.disk_usage(DATA) if os.path.isdir(DATA) else None
    data_size = dir_size(DATA)
    if args.json:
        print(json.dumps({"version": VERSION, "data": DATA, "service": svc, "consoles": consoles,
                          "library": {"items": items, "broken": broken},
                          "disk": {"data": data_size, "free": usage.free if usage else None}}, indent=2))
        return
    if svc["version"] is None:
        running = "not answering" + (" (systemd: %s)" % svc["systemd"] if svc["systemd"] else "")
    elif svc["version"] != VERSION:
        running = "running version %s, this file is %d: sudo systemctl restart maos-server" % (svc["version"], VERSION)
    else:
        running = "running" + ("" if svc["public"] else ", but port %d does not answer" % svc["ports"]["port"])
    print("maOS server %d, data in %s" % (VERSION, DATA))
    print("Service    %s" % running)
    print("Consoles   %d linked" % sum(c["linked"] for c in consoles))
    print_consoles(consoles)
    games = [i for i in items if i["kind"] == "game"]
    print("Library    %d games, %d apps, %s%s"
          % (len(games), len(items) - len(games), size_label(sum(i["size"] for i in items)),
             "  (%d broken file(s): maos-server check)" % len(broken) if broken else ""))
    print("Disk       %s of data, %s free" % (size_label(data_size), size_label(usage.free) if usage else "?"))


def caddy_site():
    """The address Caddy serves this server at, or None."""
    try:
        with open("/etc/caddy/Caddyfile", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    port = service_ports()["port"]
    for m in re.finditer(r"(?m)^([^\s#{}][^{\n]*?)\s*\{([^}]*)\}", text):
        if re.search(r"reverse_proxy\s+(127\.0\.0\.1|localhost):%d\b" % port, m.group(2)):
            return m.group(1).split()[0].split(",")[0]
    return None


SILENT_DAYS = 7                      # a linked console quiet for longer: a warning


def run_checks():
    """Each check: {"level": OK, WARN (works, but look at it) or FAIL (does not
    work), "what", "hint", "key", "fr": [what, hint] for the web page}; key
    names it across runs (for --notify)."""
    results = []

    def say(level, what, hint="", key=None, fr=None):
        results.append({"level": level, "what": what, "hint": hint, "key": key or what,
                        "fr": list(fr) if fr else [what, hint]})

    # Data
    if not os.path.isdir(DATA):
        say("FAIL", "no data folder %s" % DATA, "sudo sh install.sh",
            fr=("Dossier des données absent", "Réinstaller le serveur : sudo sh install.sh"))
    else:
        mode = os.stat(DATA).st_mode & 0o777
        say("OK" if mode & 0o077 == 0 else "WARN", "data folder %s (%o)" % (DATA, mode),
            "" if mode & 0o077 == 0 else "others can read it: sudo chmod 700 %s" % DATA,
            fr=("Données protégées" if mode & 0o077 == 0 else "Données lisibles par d'autres comptes du serveur",
                "" if mode & 0o077 == 0 else "sudo chmod 700 %s" % DATA))
        try:
            consoles = read_consoles()
            mode = os.stat(consoles_file()).st_mode & 0o777 if os.path.exists(consoles_file()) else 0o600
            say("OK" if mode & 0o077 == 0 else "WARN", "consoles.json: %d console(s)" % len(consoles),
                "" if mode & 0o077 == 0 else "others can read the key hashes: chmod 600 %s" % consoles_file(),
                fr=("Clés des consoles : %d" % len(consoles) + ("" if mode & 0o077 == 0 else ", lisibles par d'autres comptes"),
                    "" if mode & 0o077 == 0 else "sudo chmod 600 %s" % consoles_file()))
        except (OSError, ValueError) as e:
            say("FAIL", "consoles.json unreadable: %s" % e, "no console can connect until it is fixed",
                fr=("Fichier des clés illisible", "Aucune console ne peut se connecter tant qu'il n'est pas réparé"))
        usage = shutil.disk_usage(DATA)
        say("OK" if usage.free > 1024 ** 3 else "WARN", "disk: %s free" % size_label(usage.free),
            "" if usage.free > 1024 ** 3 else "uploads fail once the disk is full", key="disk",
            fr=("Espace libre : %s" % size_label(usage.free),
                "" if usage.free > 1024 ** 3 else "Disque presque plein : les sauvegardes vont échouer"))
        stale = []
        for base, _, files in os.walk(DATA):
            stale += [os.path.join(base, f) for f in files
                      if f.startswith(".up-") and time.time() - os.path.getmtime(os.path.join(base, f)) > 3600]
        if stale:
            say("WARN", "%d unfinished upload(s) left (%s)" % (len(stale), size_label(sum(map(os.path.getsize, stale)))),
                "safe to delete: " + ", ".join(stale[:3]) + (" ..." if len(stale) > 3 else ""), key="uploads",
                fr=("%d envoi%s interrompu%s sur le disque" % (len(stale), "s" if len(stale) > 1 else "", "s" if len(stale) > 1 else ""),
                    "Sans danger à effacer (détails : sudo maos-server check)"))

    # Service
    svc = service_state()
    if svc["systemd"] is not None:
        say("OK" if svc["systemd"] == "active" else "FAIL", "service maos-server: %s" % svc["systemd"],
            "" if svc["systemd"] == "active" else "sudo systemctl restart maos-server; maos-server logs",
            fr=("Service : " + ("en marche" if svc["systemd"] == "active" else svc["systemd"]),
                "" if svc["systemd"] == "active" else "sudo systemctl restart maos-server"))
    say("OK" if svc["public"] else "FAIL", "consoles' port 127.0.0.1:%d %s"
        % (svc["ports"]["port"], "answers" if svc["public"] else "does not answer"),
        fr=("Les consoles peuvent joindre le service" if svc["public"] else "Le service ne répond pas aux consoles", ""))
    if svc["version"] is None:
        say("FAIL", "owner's port 127.0.0.1:%d does not answer" % svc["ports"]["admin_port"],
            "scripts through SSH use it (serve --admin-port)",
            fr=("Le port d'administration (8788) ne répond pas", "sudo systemctl restart maos-server"))
    else:
        say("OK" if svc["version"] == VERSION else "WARN", "running version %s, installed %d" % (svc["version"], VERSION),
            "" if svc["version"] == VERSION else "sudo systemctl restart maos-server", key="version",
            fr=("Version %s" % svc["version"] if svc["version"] == VERSION else
                "Le service tourne en version %s, la %d est installée" % (svc["version"], VERSION),
                "" if svc["version"] == VERSION else "Redémarrer : sudo systemctl restart maos-server"))

    # A newer version on GitHub (said, not alarming: the page offers the button)
    latest = latest_version()
    if latest and latest > VERSION:
        say("OK", "version %d available (sudo maos-server update)" % latest, key="update",
            fr=("Version %d disponible" % latest, ""))

    # HTTPS, as the consoles see it
    site = caddy_site()
    if site is None:
        say("WARN" if os.path.exists("/etc/caddy/Caddyfile") else "OK",
            "no Caddy site sends to port %d" % svc["ports"]["port"],
            "fine if another web server gives it HTTPS",
            fr=("L'adresse https du serveur n'a pas pu être vérifiée", "Normal si un autre serveur web que Caddy s'en charge"))
    else:
        url = (site if "://" in site else "https://" + site).rstrip("/") + "/v1/hello"
        code, err = probe(url, timeout=8)
        say("OK" if code == 401 else "FAIL", "%s %s" % (url, "answers" if code == 401 else
            "answers %s" % code if code else "unreachable: %s" % err),
            "" if code == 401 else "the consoles cannot back up (DNS, certificate, firewall, Caddy: systemctl status caddy)",
            key="https", fr=("%s répond" % url[8:-9] if code == 401 else "%s injoignable" % url[8:-9],
                             "" if code == 401 else "Les consoles ne peuvent plus sauvegarder (nom de domaine, certificat, pare-feu ou Caddy)"))

    # Alerts
    url = notify_url()
    say("OK", "alerts: %s" % ("Discord" if url else "off (maos-server notify <a Discord channel's webhook>)"),
        fr=("Alertes : " + ("dans Discord" if url else "coupées (Réglages › Alertes)"), ""))
    level, what, hint, fr = drive_check()
    say(level, what, hint, key="drive", fr=fr)
    lacks = unread_check(read_drive())
    if lacks:
        say(*lacks[:3], key="drive-unread", fr=lacks[3])
    timer = systemd_state("maos-server-check.timer")
    if timer is not None and timer != "active":
        say("WARN", "hourly check timer: %s" % timer, "sudo systemctl enable --now maos-server-check.timer",
            key="timer", fr=("La vérification horaire ne tourne pas", "sudo systemctl enable --now maos-server-check.timer"))

    # Consoles and library
    for c in consoles_summary():
        if c["linked"] and c["upload"] is None and c["saves"] == 0:
            say("WARN", "console %s never backed up" % c["name"], "linked on the console? Paramètres › Serveur",
                fr=("La console %s n'a jamais sauvegardé" % c["name"], "Est-elle bien reliée ? Paramètres › Serveur sur la console"))
        elif c["linked"] and time.time() - iso_time(c["seen"], time.time()) > SILENT_DAYS * 86400:
            say("WARN", "console %s not seen for %s" % (c["name"], ago(c["seen"]).replace(" ago", "")),
                "switched off, or no longer reaching the server (its Wi-Fi, Paramètres › Serveur)",
                key="silent " + c["name"],
                fr=("La console %s n'a pas donné de nouvelles depuis %d jours"
                    % (c["name"], (time.time() - iso_time(c["seen"], time.time())) // 86400),
                    "Éteinte, ou elle n'arrive plus au serveur (son Wi-Fi, Paramètres › Serveur)"))
    items, broken = library_report()
    say("OK", "library: %d package(s)" % len(items), fr=("Bibliothèque : %d jeu%s ou appli%s" % (len(items), "x" if len(items) > 1 else "", "s" if len(items) > 1 else ""), ""))
    for b in broken:
        say("WARN", "library/%s is left out: %s" % (b["file"], b["error"]),
            fr=("Le fichier %s n'est pas un paquet maOS valide" % b["file"], "Le retirer, ou le remplacer (onglet Jeux)"))

    return results


def check_summary(results):
    levels = [r["level"] for r in results]
    if "FAIL" not in levels and "WARN" not in levels:
        return "All good."
    return "%d failed, %d warning(s)." % (levels.count("FAIL"), levels.count("WARN"))


def cmd_check(args):
    results = run_checks()
    for r in results:
        print("%-4s  %s%s" % (r["level"], r["what"], ("\n      " + r["hint"]) if r["hint"] and r["level"] != "OK" else ""))
    print("\n" + check_summary(results))
    if args.notify:
        notify_changes(results)
    sys.exit(1 if any(r["level"] == "FAIL" for r in results) else 0)


# -------------------------------------------------------------- Alerts ----
# "check --notify" (the maos-server-check timer, every hour) tells the owner
# when something goes wrong or comes back, never twice for the same thing: a
# message in a Discord channel, through its webhook (the channel's Settings ›
# Integrations › Webhooks), red for a problem, green once fixed. Set with
# "maos-server notify <webhook>" or on the admin page (Réglages › Alertes).

def notify_file():
    return os.path.join(DATA, "notify.json")


DISCORD = re.compile(r"^https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+/?$")


def is_discord(url):
    return bool(url and DISCORD.match(url))


def notify_url():
    """The Discord webhook alerts go to, or None."""
    try:
        with open(notify_file(), encoding="utf-8") as f:
            url = json.load(f).get("url")
    except (OSError, ValueError, AttributeError):
        return None
    return url if is_discord(url) else None


def send_alert(title, text, urgent=False, good=None):
    """Posts it in the Discord channel; the error, or None once sent.
    good: True for good news (green), False for a problem (red, or orange
    when not urgent); by default, a problem if urgent."""
    url = notify_url()
    if not url:
        return "no Discord webhook: maos-server notify <webhook>"
    good = (not urgent) if good is None else good
    embed = {"title": "Serveur maOS : " + title, "description": text[:4000],
             "color": 0x34C27A if good else (0xEF5A5A if urgent else 0xE8A53A)}
    base = site_base() if read_web().get("enabled") else None
    if base:
        embed["url"] = base + "/admin/"              # the title opens maOS Admin
    body = {"username": "maOS", "embeds": [embed], "allowed_mentions": {"parse": []}}
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json",
        # Discord turns away Python's own User-Agent.
        "User-Agent": "DiscordBot (https://github.com/maattisc/maos, %d)" % VERSION})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            r.read()
        return None
    except (urllib.error.URLError, OSError) as e:
        return str(getattr(e, "reason", e))


def fr_summary(results):
    nf = sum(r["level"] == "FAIL" for r in results)
    nw = sum(r["level"] == "WARN" for r in results)
    parts = (["%d problème%s" % (nf, "s" if nf > 1 else "")] if nf else []) + \
            (["%d point%s à regarder" % (nw, "s" if nw > 1 else "")] if nw else [])
    return ", ".join(parts) or "tout va bien"


def notify_changes(results):
    """An alert when the problems differ from the last run's (new or gone)."""
    state_file = os.path.join(DATA, "check-state.json")
    try:
        with open(state_file, encoding="utf-8") as f:
            before = json.load(f)
    except (OSError, ValueError):
        before = {}
    if not all(isinstance(v, list) and len(v) == 2 for v in before.values()):
        before = {}
    now = {r["key"]: [r["level"], r["fr"][0]] for r in results if r["level"] != "OK"}
    if {k: v[0] for k, v in now.items()} == {k: v[0] for k, v in before.items()}:
        return
    new = [r for r in results if r["level"] != "OK" and before.get(r["key"], [None])[0] != r["level"]]
    gone = [v[1] for k, v in before.items() if k not in now]
    if new:
        lines = ["%s %s%s" % ("Problème :" if r["level"] == "FAIL" else "À regarder :", r["fr"][0],
                               ("\n→ " + r["fr"][1]) if r["fr"][1] else "") for r in new]
        lines += ["Réglé : %s" % w for w in gone]
        err = send_alert(fr_summary(results), "\n".join(lines), urgent=any(r["level"] == "FAIL" for r in new))
    else:
        err = send_alert("tout va bien" if not now else "ça va mieux",
                         "\n".join(["Réglé : %s" % w for w in gone]), good=True)
    if err:
        print("Alert not sent: %s" % err, file=sys.stderr)
        return                       # tried again at the next run
    write_atomic(state_file, json.dumps(now).encode("utf-8"))


def cmd_notify(args):
    if args.what is None:
        print(notify_url() or "No alerts: maos-server notify <a Discord channel's webhook>")
    elif args.what == "off":
        if os.path.exists(notify_file()):
            os.remove(notify_file())
        print("Alerts off.")
    elif args.what == "test":
        err = send_alert("test", "Les alertes fonctionnent.", good=True)
        if err:
            sys.exit("Not sent: %s" % err)
        print("Sent.")
    elif is_discord(args.what):
        write_atomic(notify_file(), json.dumps({"url": args.what}).encode("utf-8"))
        os.chmod(notify_file(), 0o600)
        err = send_alert("alertes activées", "Une alerte arrivera ici quand le serveur a un problème, et quand il est réglé.", good=True)
        print("Saved. %s" % ("Test sent." if not err else "But the test was not sent: %s" % err))
    else:
        sys.exit("A Discord webhook (https://discord.com/api/webhooks/...: the channel's Settings > Integrations > Webhooks), test or off.")


def known_console(name):
    if name not in read_consoles() and not os.path.isdir(console_dir(name)):
        sys.exit("No console named %s (maos-server list)." % name)


def when_label(ms):
    return datetime.datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M") if ms else "?"


def cmd_library_list(args):
    items = library_items()
    if not items:
        print("The library is empty: maos-server library add <game file or package>")
    for it in items:
        extra = " · ".join(str(x) for x in (it.get("platform") or it["kind"], it.get("year")) if x)
        print("%-28s %-34s %-16s %s" % (it["file"], it["name"][:34], extra, size_label(it["size"])))


def cmd_library_add(args):
    src = args.file
    os.makedirs(library_dir(), exist_ok=True)
    temps = []                                   # .up- files of this run, removed at the end

    def temp():
        fd, path = tempfile.mkstemp(dir=library_dir(), prefix=".up-")
        os.close(fd)
        temps.append(path)
        return path
    try:
        if src == "-":                           # streamed to a file: never whole in memory
            if not args.filename:
                sys.exit("From stdin, give --filename (its name tells the game type).")
            src, filename = temp(), args.filename
            with open(src, "wb") as f:
                shutil.copyfileobj(sys.stdin.buffer, f, 1024 * 1024)
        else:
            filename = args.filename or os.path.basename(src)
        if os.path.getsize(src) > MAX_PACKAGE:
            sys.exit("Too big (1.5 GB at most).")
        cover = None
        if args.cover:
            with open(args.cover, "rb") as f:
                cover = f.read()
        if PACKAGE.match(filename) and not (args.id or args.name or args.title or cover):
            file, package = filename, src          # a package, as it is
        else:
            if os.path.splitext(filename)[1].lower() in (".mgame", ".mapp"):
                sys.exit("A package is added as it is (named <id>.mgame or <id>.mapp), without --id/--name/--title/--cover.")
            package = temp()
            file, _, _ = wrap_rom(src, filename, args.id, args.name, args.title, cover, out=package)
        item = library_add(package, file)
    except (OSError, ValueError) as e:
        sys.exit(str(e))
    finally:
        for t in temps:
            if os.path.exists(t):
                os.remove(t)
    print("Added: %s (%s), %s. Every console sees it under \"Sur le serveur\"." % (item["name"], item["file"], size_label(item["size"])))


def cmd_library_remove(args):
    try:
        library_remove(args.file)
    except ValueError as e:
        sys.exit(str(e) + " (maos-server library list)")
    print("%s left the library (kept in %s). Consoles that installed it keep it."
          % (args.file, os.path.join(DATA, "library-removed")))


def cmd_saves(args):
    known_console(args.console)
    f = console_files(args.console)
    if not f["saves"]:
        print("No save from %s yet." % args.console)
    for s in f["saves"]:
        print("%-44s %10s  %s%s" % (s["path"], size_label(s["size"]), when_label(s["mtime"]),
                                    "  (previous copy kept)" if s.get("previous") else ""))
    if f["deleted"]:
        print("\nDeleted (maos-server undelete %s <path>):" % args.console)
        for d in f["deleted"]:
            print("  %-44s %10s" % (d["path"], size_label(d["size"])))
    print("\nFiles: %s" % console_dir(args.console))


def cmd_undelete(args):
    known_console(args.console)
    try:
        undelete(args.console, args.path)
    except (ValueError, FileExistsError) as e:
        sys.exit(str(e))
    print("Put back. On the console: Paramètres › Serveur › Récupérer.")


def cmd_admin_link(args):
    base = (args.url or site_base() or "").rstrip("/")
    if not re.match(r"^https?://[^/\s]+$", base):
        sys.exit("The server's https address? maos-server admin-link --url https://saves.example.org")
    link = new_admin_link(base)
    import subprocess
    if shutil.which("qrencode"):
        subprocess.run(["qrencode", "-t", "ANSIUTF8", "-m", "2", link])
    print("Scan it with the phone (or open the link) within %d minutes; it works once:" % WEB_LINK_MINUTES)
    print(link)
    if not shutil.which("qrencode"):
        print("(For a QR code: sudo apt install qrencode)")


def cmd_pair(args):
    base = (args.url or site_base() or "").rstrip("/")
    if not re.match(r"^https?://[^/\s]+$", base):
        sys.exit("The server's https address? maos-server pair <console> --url https://saves.example.org")
    try:
        _, code = new_pairing(args.console)
    except ValueError as e:
        sys.exit(str(e))
    link = pairing_link(base, code)
    import subprocess
    if shutil.which("qrencode"):
        subprocess.run(["qrencode", "-t", "ANSIUTF8", "-m", "2", link])
    print("On the console: Paramètres › Serveur › Relier avec un QR code, then show it this (%d minutes, once)."
          % PAIR_MINUTES)
    print(link)
    if not shutil.which("qrencode"):
        print("(For a QR code: sudo apt install qrencode)")


def cmd_admin_web(args):
    if args.what in ("on", "off"):
        with lock:
            web = read_web()
            web["enabled"] = args.what == "on"
            if args.what == "off":
                web["sessions"], web["links"] = [], []
            write_web(web)
        print("Web page on: maos-server admin-link to sign a device in." if args.what == "on"
              else "Web page off; every device signed out.")
        return
    if args.what:
        if not revoke_session(args.what):
            sys.exit("No device %s (maos-server admin-web)." % args.what)
        print("Signed out.")
        return
    web = read_web()
    print("Web page: %s%s" % ("on" if web.get("enabled") else "off (maos-server admin-link turns it on)",
                              ", " + site_base() + "/admin/" if web.get("enabled") and site_base() else ""))
    for s in web["sessions"]:
        print("  %-10s %-24s signed in %-14s seen %s" % (s["id"], s["device"], ago(s["created"]), ago(s["last"])))


def leave_packs_and_unlocks():
    """Once, after an update from version 36 or older: packs and avatars to
    unlock are gone. The packages still in a pack go back to the library; what
    is left (the pack, the pictures that are nobody's photo) is kept aside."""
    packs = os.path.join(DATA, "packs")
    for pid in sorted(os.listdir(packs)) if os.path.isdir(packs) else []:
        d = os.path.join(packs, pid)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if PACKAGE.match(f) and not os.path.exists(os.path.join(library_dir(), f)):
                os.makedirs(library_dir(), exist_ok=True)
                os.replace(os.path.join(d, f), os.path.join(library_dir(), f))
                print("Pack %s: %s is in the library again" % (pid, f), flush=True)
    if os.path.isdir(packs):
        gone = os.path.join(DATA, "packs-removed", stamp())
        os.makedirs(os.path.dirname(gone), exist_ok=True)
        os.replace(packs, gone)
    unlocks = os.path.join(DATA, "unlocks.json")
    if not os.path.exists(unlocks) and not any("avatar" in m for m in read_members()):
        return
    aside = os.path.join(DATA, "avatars-removed", stamp())

    def put_aside(path):
        os.makedirs(aside, exist_ok=True)
        os.replace(path, os.path.join(aside, os.path.basename(path)))
    members = read_members()
    for m in members:                    # what they wore becomes their photo; none worn, none
        worn, _ = avatar_path(m.get("avatar"))
        if "avatar" not in m or m["avatar"] == m["id"]:
            continue
        own, _ = avatar_path(m["id"])
        if own:
            put_aside(own)
        if worn:
            photo = os.path.join(avatars_dir(), m["id"] + os.path.splitext(worn)[1])
            shutil.copyfile(worn, photo)
            os.chmod(photo, 0o600)
    ids = {m["id"] for m in members}
    for f in os.listdir(avatars_dir()) if os.path.isdir(avatars_dir()) else []:
        if f.rpartition(".")[0] not in ids:
            put_aside(os.path.join(avatars_dir(), f))
    if os.path.exists(unlocks):
        put_aside(unlocks)
    if os.path.exists(members_file()):
        write_private(members_file(), {"members": [{k: v for k, v in m.items() if k != "avatar"} for m in members]})


def cmd_serve(args):
    os.makedirs(DATA, exist_ok=True)
    try:
        leave_packs_and_unlocks()
    except OSError as e:                 # the consoles are answered all the same; next start tries again
        print("packs: %s" % e, flush=True)
    if args.admin_port:
        admin = ThreadingHTTPServer(("127.0.0.1", args.admin_port), AdminHandler)
        threading.Thread(target=admin.serve_forever, daemon=True).start()
        print("Admin page on http://127.0.0.1:%d (this machine only)" % args.admin_port, flush=True)
    httpd = ThreadingHTTPServer((args.host, args.port), PublicHandler)
    print("maOS server on http://%s:%d, data in %s" % (args.host, args.port, DATA), flush=True)
    threading.Thread(target=purge_daily, daemon=True).start()
    threading.Thread(target=drive_daily, daemon=True).start()
    httpd.serve_forever()


def main():
    p = argparse.ArgumentParser(description="maOS server: game saves for a household's consoles.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="new console: prints its key")
    a.add_argument("console")
    a.set_defaults(fn=cmd_add)
    r = sub.add_parser("remove", help="a console leaves (its saves kept aside)")
    r.add_argument("console")
    r.set_defaults(fn=cmd_remove)
    sub.add_parser("list", help="known consoles: saves, last contact, last backup").set_defaults(fn=cmd_list)
    st = sub.add_parser("status", help="the whole picture: service, consoles, library, disk")
    st.add_argument("--json", action="store_true", help="for a script")
    st.set_defaults(fn=cmd_status)
    ck = sub.add_parser("check", help="health checks (exit code 1 if one fails)")
    ck.add_argument("--notify", action="store_true", help="alert (maos-server notify) when the problems change")
    ck.set_defaults(fn=cmd_check)
    sub.add_parser("latest", help="the newest version whose tests passed, and its tag (for update)").set_defaults(fn=cmd_latest)
    pa = sub.add_parser("pair", help="a QR code a console scans to link itself (no cable); a known name gets a new key")
    pa.add_argument("console")
    pa.add_argument("--url", help="the server's https address, when Caddy's cannot be read")
    pa.set_defaults(fn=cmd_pair)
    al = sub.add_parser("admin-link", help="a one-time link (QR code) that signs a phone into the web page")
    al.add_argument("--url", help="the server's https address, when Caddy's cannot be read")
    al.set_defaults(fn=cmd_admin_link)
    aw = sub.add_parser("admin-web", help="the web page: on, off (signs every device out), <id> (signs one out); none: show")
    aw.add_argument("what", nargs="?")
    aw.set_defaults(fn=cmd_admin_web)
    nt = sub.add_parser("notify", help="where alerts go: a Discord channel's webhook, test, off; none: show it")
    nt.add_argument("what", nargs="?")
    nt.set_defaults(fn=cmd_notify)
    sv = sub.add_parser("saves", help="a console's saves, and those deleted on it")
    sv.add_argument("console")
    sv.set_defaults(fn=cmd_saves)
    u = sub.add_parser("undelete", help="put back a save deleted on a console")
    u.add_argument("console")
    u.add_argument("path", help="<when>/<profile>/<file>, as maos-server saves lists it")
    u.set_defaults(fn=cmd_undelete)
    lib = sub.add_parser("library", help="the family's games and apps").add_subparsers(dest="what", required=True)
    lib.add_parser("list", help="what every console sees under \"Sur le serveur\"").set_defaults(fn=cmd_library_list)
    la = lib.add_parser("add", help="a package (.mgame, .mapp) or a game file (.nes .gb .gbc .gba .sfc .smc .md .sms .gg .nds .z64 .n64 .v64 .rvz .iso, or a zip)")
    la.add_argument("file", help="the file, or - for stdin (with --filename)")
    la.add_argument("--filename", help="its name, when it comes from stdin")
    la.add_argument("--id", help="a game's id (lowercase, digits, -); default: from the file name")
    la.add_argument("--name", help="the name shown; default: the database title")
    la.add_argument("--title", help="exact No-Intro title, when the game is not recognised (for its pictures)")
    la.add_argument("--cover", help="a box art of your own (PNG)")
    la.set_defaults(fn=cmd_library_add)
    lr = lib.add_parser("remove", help="take a package out (kept aside)")
    lr.add_argument("file", help="<id>.mgame or <id>.mapp")
    lr.set_defaults(fn=cmd_library_remove)
    s = sub.add_parser("serve", help="answer the consoles")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8787)
    s.add_argument("--admin-port", type=int, default=0, help="the owner's page, on 127.0.0.1 only (0: none)")
    s.set_defaults(fn=cmd_serve)
    args = p.parse_args()
    args.fn(args)



# ------------------------------------------------------------ Web pages ----

WEB_OFF = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>maOS Admin</title><body style="font-family:system-ui,sans-serif;background:#f4f5f8;color:#1d2028;text-align:center;padding:15vh 24px">
<h1 style="font-size:24px">maOS Admin</h1><p style="color:#6b7080">La page web est coupée. Sur le serveur :</p>
<p><code>sudo maos-server admin-link</code></p></body>"""

def web_page():
    """The owner's page: admin.html beside this file (install.sh puts both in
    /opt/maos-server). Read at each call:
    small, and an update needs no restart for it."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "admin.html"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return WEB_MISSING


WEB_MISSING = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>maOS Admin</title><body style="font-family:system-ui,sans-serif;background:#f4f5f8;color:#1d2028;text-align:center;padding:15vh 24px">
<h1 style="font-size:24px">maOS Admin</h1><p style="color:#6b7080">La page d'admin manque. Sur le serveur :</p>
<p><code>sudo maos-server update --force</code></p></body>"""


if __name__ == "__main__":
    main()
