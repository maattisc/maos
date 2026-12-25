"""maOS on the Dock: its own console (docs/PLAN-DEUX-CONSOLES.md, step 4).

The same face as the portable console on the link (maos-dock.py, Console):
the interface's calls, its files, the games' pieces and saves. So nothing else
in the Dock knows which one it is talking to. The portable, when it comes
(Diffusion), takes its place until it leaves; neither sees the other's files.

Everything is in HOME, laid out as on the portable: roms/, info/, art/,
apps/, saves/<profile>/, members/, server-art/, and storage.json (the
interface's own storage: profiles, settings), server.json (the server's key).
"""
import hashlib
import json
import mimetypes
import os
import pathlib
import shutil
import threading
import time
import zipfile

import packages
import server
import wifi
from family import safe
from saves import write

HOME = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local/share") / "maos-console"
FILES = ("art/", "server-art/", "apps/", "members/avatars/")     # what the page may ask (DockLink.FILES)
CACHE = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "maos-dock/cores"
HERE = pathlib.Path(__file__).resolve().parent
NEW_PLAYER = "Joueur 1"
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("text/javascript", ".mjs")


def pinned():
    """The emulators and their SHA-256 (tools/cores/cores.json, beside this file once installed)."""
    for f in (HERE / "cores.json", HERE.parent / "tools/cores/cores.json"):
        if f.is_file():
            return json.loads(f.read_text(encoding="utf-8"))
    raise OSError("no list of the emulators")


def core_zip(core):
    """(zip, sha256) of a pinned emulator: downloaded once, then kept."""
    pins = pinned()
    it = pins["cores"].get(core, {}).get("files", {}).get("x86_64-linux")
    if not it:
        return None
    kept = CACHE / it["file"]
    if kept.is_file() and hashlib.sha256(kept.read_bytes()).hexdigest() == it["sha256"]:
        return kept.read_bytes(), it["sha256"]
    with server.ask(f"https://github.com/{pins['repo']}/releases/download/{pins['release']}/{it['file']}") as r:
        data = r.read(64 << 20)
    if hashlib.sha256(data).hexdigest() != it["sha256"]:
        raise OSError(f"the core {core} is not the pinned one")
    write(kept, data)
    return data, it["sha256"]


class Local:
    local = True

    def __init__(self, tell, reload, updates, home=None):
        """tell(event, value): to the page, when it is this console's; reload(): its page, again."""
        self.home = home or HOME
        self.home.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.tell_page, self.reload, self.updates = tell, reload, updates
        self.lock = threading.RLock()
        self.server = server.Server(self.home, self.tell, self.installed)
        self.server.first_family = self.players
        self.wifi = wifi.Wifi(self.tell)
        self.fetching = set()
        self.storage = self.stored()
        self.tidy()

    def tell(self, name, value):
        self.tell_page(name, [json.dumps(value)])

    def start(self):
        """At the Dock's start, then every 15 minutes: the saves and the family."""
        def loop():
            time.sleep(15)                           # the Wi-Fi comes up
            while True:
                self.server.backup()
                time.sleep(900)
        threading.Thread(target=loop, daemon=True).start()

    def tidy(self):
        """What a power cut left half done."""
        for f in [*(self.home / "roms").glob(".*.part"), *(self.home / "apps").glob(".*.part"), *(self.home / "saves").glob("*/*.new")]:
            f.unlink()
        for f in [*(self.home / "roms").glob("*.mgame"), *(self.home / "apps").glob("*.mapp")]:
            try:
                self.installed(f)
            except OSError as e:
                print(f"package: {f.name}: {e}", flush=True)

    # ----------------------------------------------------- The link's face ----
    def call(self, method, args):
        """One of the console's bridge methods; its key, if it takes one, is only a place."""
        do = getattr(self, "do_" + method, None)
        return do(*args) if do else None

    def send(self, msg):
        """The controller's words: the Dock's own controllers go by pads.py."""

    def timing(self):
        return None

    def file(self, path):
        if not isinstance(path, str) or "\\" in path or path.startswith("/") or not path.startswith(FILES):
            return None
        f = (self.home / path).resolve()
        if not any(f.is_relative_to((self.home / d).resolve()) for d in FILES) or not f.is_file():
            return None
        return mimetypes.guess_type(f.name)[0] or "application/octet-stream", f.read_bytes()

    def app_file(self, app, path):
        if not isinstance(app, str) or not packages.ID.fullmatch(app) or not packages.app_path(path):
            return None
        web = (self.home / "apps" / app / "web").resolve()
        f = (web / path).resolve()
        if not f.is_relative_to(web) or not f.is_file():
            return None
        return mimetypes.guess_type(f.name)[0] or "application/octet-stream", f.read_bytes()

    def place(self, kind, rom, profile):
        if not safe(rom) or not safe(profile):
            raise OSError("bad name")
        if kind == "rom":
            return self.home / "roms" / rom
        return self.home / "saves" / profile / (rom.rsplit(".", 1)[0] + "." + kind)

    def rom(self, rom):
        """The game's own file, played from where it is."""
        f = self.place("rom", rom, "x")
        if not f.is_file():
            raise FileNotFoundError(rom)
        return f

    def read(self, kind, core, rom, profile, progress=None):
        if kind == "core":
            return core_zip(core)
        f = self.place(kind, rom, profile)
        return (f.read_bytes(), None) if f.is_file() else None

    def put(self, kind, core, rom, profile, data):
        if kind not in ("srm", "state") or not data:
            return False
        with self.server.family.lock:
            write(self.place(kind, rom, profile), data)
        return True

    # -------------------------------------------------------------- A game ----
    def before_game(self, profile, rom):
        """The family's newest save; what to choose from when two consoles moved on."""
        choice = self.server.before_game(profile, rom)
        if choice is None:
            self.server.family.playing = f"{profile}/{rom.rsplit('.', 1)[0]}"
        return choice

    def after_game(self):
        self.server.family.playing = None
        self.server.backup()

    # ------------------------------------------------------------- Storage ----
    def stored(self):
        """The interface's storage; a new console's has a first player and the admin."""
        f = self.home / "storage.json"
        for path in (f, f.with_name("storage.json.before")):
            try:
                got = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(got, dict) and got.get("maos.profiles"):
                    return got
            except (OSError, ValueError):
                pass
        if f.exists():                               # damaged, and its copy too: put aside, not erased
            os.replace(f, f.with_name(f"storage.json.damaged-{int(time.time())}"))
        first = {"id": "p" + hex(int(time.time() * 1000))[2:], "name": NEW_PLAYER, "color": "blue"}
        admin = {"id": "admin", "name": "Admin", "color": "purple", "admin": True}
        return {"maos.profiles": json.dumps([first, admin]), "maos.profile": json.dumps(first["id"])}

    def do_getStorage(self, _key=None):
        with self.lock:
            return json.dumps(self.storage)

    def do_setStorage(self, _key, name, value):
        if not isinstance(name, str) or not (value is None or isinstance(value, str)):
            return False
        with self.lock:
            if value is None:
                self.storage.pop(name, None)
            else:
                self.storage[name] = value
            f = self.home / "storage.json"
            if f.is_file():
                shutil.copyfile(f, f.with_name("storage.json.copy"))
                os.replace(f.with_name("storage.json.copy"), f.with_name("storage.json.before"))
            write(f, json.dumps(self.storage).encode())
        return True

    def players(self, before):
        """Just linked, nobody has played here: this console's players are those the
        server knew it had, else one for each member of the family."""
        time.sleep(3)                                # the page says it is linked first
        with self.lock:
            mine = json.loads(self.storage["maos.profiles"])
            real = [p for p in mine if not p.get("admin")]
            if len(real) != 1 or real[0].get("name") != NEW_PLAYER or real[0].get("member") or any((self.home / "saves").glob("*/*.*")):
                return
            players = [{k: p[k] for k in ("id", "name", "color", "member") if k in p}
                       for p in before if isinstance(p, dict) and not p.get("admin") and safe(p.get("id")) and p.get("name") != NEW_PLAYER]
            if not players:
                family = json.loads(self.server.family_json()).get("members", [])
                players = [{"id": "p-" + m["id"], "name": m["name"], "color": m.get("color", "blue"), "member": m["id"]} for m in family]
            if not players:
                return
            admin = [p for p in mine if p.get("admin")]
            self.do_setStorage(None, "maos.profiles", json.dumps(players + admin))
            self.do_setStorage(None, "maos.profile", json.dumps(players[0]["id"]))
            self.server.keep(profiles=json.dumps(players + admin))
        print(f"players: {len(players)} from the family", flush=True)
        self.reload()

    # --------------------------------------------------------------- Games ----
    def installed(self, file):
        """A package that came: opened, then gone."""
        try:
            (packages.open_game if file.suffix == ".mgame" else packages.open_app)(self.home, file)
        except (ValueError, KeyError, RuntimeError, zipfile.BadZipFile) as e:
            print(f"package: {file.name}: {e}", flush=True)
            raise server.Told("paquet abîmé") from None
        finally:
            file.unlink(missing_ok=True)

    def do_listGames(self):
        return json.dumps(packages.games(self.home))

    def do_hasGame(self, file):
        return packages.is_game(file) and (self.home / "roms" / file).is_file()

    def do_deleteGame(self, _key, file):
        return packages.delete_game(self.home, file)

    def do_downloadGame(self, _key, id_, url, file, sha256):
        """A free game (ui/js/apps.js): only over https, and the very file listed."""
        if not isinstance(url, str) or not url.startswith("https://") or not packages.is_game(file) or not sha256:
            return False
        with self.lock:
            if id_ in self.fetching:
                return False
            self.fetching.add(id_)
        threading.Thread(target=self._download, args=(id_, url, file, sha256), daemon=True).start()
        return True

    def _download(self, id_, url, file, sha256):
        part = self.home / "roms" / f".{file}.part"
        try:
            part.parent.mkdir(parents=True, exist_ok=True)
            with server.ask(url) as r:
                server.fetch(r, part, 64 << 20, 1, lambda p: self.server.progress(id_, p))
            if zipfile.is_zipfile(part):
                with zipfile.ZipFile(part) as z:
                    name = next((n for n in z.namelist() if n.lower().endswith(packages.GAMES)), None)
                    data = name and packages.read(z, name)
                if not data:
                    raise server.Told("aucun jeu dans l'archive")
            else:
                data = part.read_bytes()
            if hashlib.sha256(data).hexdigest() != sha256.lower():
                raise server.Told("le fichier téléchargé ne correspond pas")
            write(self.home / "roms" / file, data)
            self.tell("maosDownloadEvent", {"id": id_, "state": "done"})
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            print(f"download: {file}: {e}", flush=True)
            said = str(e) if isinstance(e, server.Told) else "le téléchargement a échoué"
            self.tell("maosDownloadEvent", {"id": id_, "state": "error", "message": said})
        finally:
            part.unlink(missing_ok=True)
            self.fetching.discard(id_)

    def do_listSaves(self, profile):
        out = []
        for f in (self.home / "saves" / profile).glob("*") if safe(profile) else ():
            what = f.is_file() and not f.name.startswith(".") and server.describe(f.name)
            if what:
                s = f.stat()
                out.append(dict(what, path=f.name, size=s.st_size, time=int(s.st_mtime * 1000)))
        return json.dumps(sorted(out, key=lambda x: -x["time"]))

    def do_deleteSave(self, _key, profile, path):
        if not safe(profile) or not safe(path) or not server.describe(path):
            return False
        f = self.home / "saves" / profile / path
        if not f.is_file() or f"{profile}/{path.rsplit('.', 1)[0]}" == self.server.family.playing:
            return False
        f.unlink()
        self.server.delete(profile, path)
        return True

    def do_chooseSave(self, _key, profile, rom, version, base):
        if safe(profile) and safe(rom) and isinstance(version, str) and isinstance(base, str):
            self.server.choose(profile, rom, version, base)

    # ---------------------------------------------------------------- Apps ----
    def do_listApps(self):
        return json.dumps(packages.apps(self.home))

    def do_deleteApp(self, _key, id_):
        return packages.delete_app(self.home, id_)

    def do_getConfig(self):
        try:
            return (self.home / "config.json").read_text(encoding="utf-8")
        except OSError:
            return ""

    # ---------------------------------------------------------- The server ----
    def do_getServer(self):
        return json.dumps(self.server.state())

    def do_backupNow(self, _key):
        self.server.backup()

    def do_restoreSaves(self, _key):
        self.server.restore()

    def do_setServerProfiles(self, _key, text):
        self.server.set_profiles(text)

    def do_serverLibrary(self, _key):
        return self.server.library()

    def do_installFromServer(self, _key, id_, file):
        return self.server.install(id_, file)

    def do_listLockedPacks(self):
        return "[]"                                  # packs stay on the server

    def do_activateCode(self, _key, code):
        threading.Thread(target=lambda: self.tell("maosCodeEvent", self.server.redeem(code)), daemon=True).start()

    def do_getFamily(self, _key):
        return self.server.family_json()

    def do_refreshFamily(self, _key):
        self.server.refresh_family()

    def do_setMemberAvatar(self, _key, member, avatar):
        self.server.set_avatar(member, avatar)

    # -------------------------------------------------------------- Itself ----
    def do_listPads(self):
        return "[]"                                  # its controllers are the Dock's own (pads.py)

    def do_getBattery(self):
        return "null"

    def do_getChargeLimit(self):
        return -1

    def do_isRooted(self):
        return False

    def do_getRootState(self):
        return "none"

    def do_isKioskAvailable(self):
        return False

    def do_isKioskPaused(self):
        return False

    def do_getDockState(self):
        return ""

    def do_isWifiAvailable(self):
        return self.wifi.available()

    def do_getWifiLevel(self):
        return self.wifi.level()

    def do_getWifiStatus(self):
        return json.dumps(self.wifi.status())

    def do_scanWifi(self):
        return json.dumps(self.wifi.scan())

    def do_connectWifi(self, _key, ssid, password):
        return self.wifi.connect(ssid, password)

    def do_disconnectWifi(self, _key):
        return self.wifi.disconnect()

    def do_checkForUpdate(self):
        self.updates.check()

    def do_getUpdateStatus(self):
        return json.dumps(self.updates.status)
