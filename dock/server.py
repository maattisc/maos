"""maOS on the Kubb: the family's server (server/maos-server.py), for the
Kubb (local.py); as Backup.java and ServerLibrary.java do for
the portable one.

Linked from the TV, which has no camera: the server's address is typed once,
the server gives a QR code to show, and maOS Admin, opened by it, says yes
(POST /v1/link, server 31+). The key stays in server.json, readable by this
user only; the interface never sees it.
"""
import hashlib
import http.client
import json
import os
import pathlib
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from family import FamilySaves, Refused, enc, safe
from saves import write

ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
PACKAGE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\.(mgame|mapp)")
STATE = re.compile(r"(.+)\.state(\d*|\.auto)")
SAVE = re.compile(r"(.+)\.(?:srm|sav)")
MAX = 1536 << 20                                  # a GameCube disc is up to 1.4 GB
ROOM = 1 << 30                                    # always left free on the disk


def describe(name):
    """{"rom", "kind", "slot"} for a save file's name, or None (Games.describe)."""
    m = SAVE.fullmatch(name)
    if m:
        return {"rom": m[1], "kind": "save", "slot": 0}
    m = STATE.fullmatch(name)
    return m and {"rom": m[1], "kind": "state", "slot": 0 if not m[2] else -1 if m[2] == ".auto" else int(m[2])}


def device():
    """Which machine this is, for the server: a hash, never the number itself."""
    try:
        number = pathlib.Path("/etc/machine-id").read_text().strip()
    except OSError:
        return ""
    return hashlib.sha256(("maos-device:" + number).encode()).hexdigest()[:32] if number else ""


def ask(url, method="GET", body=None, headers=None, timeout=60):
    """An open answer (to be closed); Refused, or OSError without a network."""
    req = urllib.request.Request(url, data=body, method=method, headers=dict(headers or {}, **{"User-Agent": "maOS"}))
    try:
        got = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        e.close()
        raise Refused(e.code) from None
    except http.client.HTTPException as e:
        raise OSError(f"cut short: {e!r}") from None
    read = got.read

    def whole(*size):                             # cut in the middle: no network, as any other time
        try:
            return read(*size)
        except http.client.HTTPException as e:
            raise OSError(f"cut short: {e!r}") from None
    got.read = whole
    return got


def address(typed):
    """What was typed, as an address: https, or http on this machine (tests)."""
    t = typed.strip().rstrip("/")
    if not re.match(r"https?://", t):
        t = "https://" + t
    u = urllib.parse.urlsplit(t)
    if not u.hostname or (u.scheme == "http" and u.hostname not in ("127.0.0.1", "localhost")):
        return None
    return f"{u.scheme}://{u.netloc}"


class Server:
    def __init__(self, home, tell, installed):
        """tell(event, dict): to the interface; installed(file): a package to open."""
        self.home, self.tell, self.installed = home, tell, installed
        self.file = home / "server.json"
        try:
            self.cfg = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.cfg = {}
        self.family = FamilySaves(home, self.call)
        self.lock = threading.RLock()
        self.pictures = threading.Lock()          # one look at the family at a time
        self.worker = threading.Lock()            # one backup, restore... at a time
        self.busy, self.error = False, ""
        self.asking = 0                           # the QR code on the TV: only the last one counts
        self.running = set()                      # packages on their way
        self.waiting = threading.Event()
        self.first_family = None                  # called once, when just linked

    # ------------------------------------------------------------ Its link ----
    def linked(self):
        return bool(self.cfg.get("url") and self.cfg.get("key"))

    def keep(self, **more):
        with self.lock:
            self.cfg.update(more)
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_name(".server.json.new")
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                json.dump(self.cfg, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.file)

    def open(self, method, path, body=None, headers=None):
        h = {"Authorization": "Bearer " + self.cfg["key"], **(headers or {})}
        if device():
            h["X-Maos-Device"] = device()
        return ask(self.cfg["url"] + path, method, body, h)

    def call(self, method, path, body=None, headers=None):
        with self.open(method, path, body, headers) as r:
            return r.read()

    def state(self):
        if not self.linked():
            return {"linked": False}
        return {"linked": True, "host": urllib.parse.urlsplit(self.cfg["url"]).hostname, "console": self.cfg.get("console", ""),
                "busy": self.busy, "last": self.cfg.get("last", 0), "error": self.error}

    def emit(self, **more):
        self.tell("maosServerEvent", dict(self.state(), **more))

    def link(self, typed):
        """The TV shows a QR code; maOS Admin says yes; then linked."""
        self.asking += 1
        threading.Thread(target=self._link, args=(typed, self.asking), daemon=True).start()

    def _link(self, typed, mine):
        try:
            url = address(typed)
            if not url:
                return self.emit(pairError="address")
            body = json.dumps({"device": device()}).encode()
            with ask(url + "/v1/link", "POST", body, {"Content-Type": "application/json"}, 15) as r:
                got = json.loads(r.read())
            self.emit(ask={"code": got["code"], "svg": got.get("svg"), "url": got["url"]})
            end = time.monotonic() + got["seconds"]
            while mine == self.asking and time.monotonic() < end:
                time.sleep(2)
                try:
                    with ask(url + "/v1/link/" + enc(got["id"]), "GET", None, {"Authorization": "Bearer " + got["secret"]}, 15) as r:
                        now = json.loads(r.read())
                except Refused as e:
                    if e.code == 404:
                        break
                    continue
                except OSError:
                    continue                      # the Wi-Fi blinks: asked again
                if now.get("key"):
                    return self.accept(url, now)
            if mine == self.asking:
                self.emit(pairError="expired")
        except Refused as e:
            self.emit(pairError="wait" if e.code == 429 else "old" if e.code in (401, 404) else "network")
        except (OSError, ValueError, KeyError) as e:
            print(f"server: link: {e}", flush=True)
            self.emit(pairError="network")

    def accept(self, url, got):
        self.keep(url=url, key=got["key"], console=got["console"], last=0, sent="")
        self.error = ""
        print("server: linked", flush=True)
        self.emit(paired=got["console"])
        try:
            self.sync_family()
            if self.first_family:
                self.first_family(json.loads(self.call("GET", "/v1/profiles")))
        except (OSError, ValueError) as e:
            print(f"server: family: {e}", flush=True)
        self.backup()

    # -------------------------------------------------------------- Backup ----
    def background(self, what, job):
        """The thread that does it, to be waited for; None without a server."""
        if not self.linked():
            return None
        t = threading.Thread(target=self.work, args=(what, job), daemon=True)
        t.start()
        return t

    def work(self, what, job):
        with self.worker:
            self.busy = True
            self.emit()
            more = {}
            before = self.cfg.get("last", 0)
            try:
                more = job() or {}
                self.error = ""
                if what != "delete":
                    self.keep(last=int(time.time() * 1000))
            except (OSError, ValueError, KeyError) as e:
                print(f"server: {what}: {e}", flush=True)
                self.error = "key" if isinstance(e, Refused) and e.code == 401 else "network"
                if what == "game" and self.played_since(before):
                    more = {"waiting": True}
            finally:
                self.busy = False
            self.emit(**more)

    def profiles(self):
        try:
            all_ = json.loads(self.cfg.get("profiles") or "[]")
        except ValueError:
            all_ = []
        return [p for p in all_ if isinstance(p, dict)]

    def set_profiles(self, text):
        try:
            if not isinstance(json.loads(text), list):
                return
        except (TypeError, ValueError):
            return
        if text != self.cfg.get("profiles"):
            self.keep(profiles=text)
            self.backup()

    def members(self):
        """The profiles linked to a member: {profile: member}."""
        return {p["id"]: p["member"] for p in self.profiles()
                if safe(p.get("id")) and isinstance(p.get("member"), str) and ID.fullmatch(p["member"])}

    def backup(self, after_game=False):
        """Its last event says what the interface confirms: "sent", how many saves
        made here the server now has; after a game, "waiting": one is not there yet."""
        return self.background("game" if after_game else "backup", lambda: self._backup(after_game))

    def played_since(self, last):
        """A save made here after that time (ms)."""
        return any(f.is_file() and describe(f.name) and f"{f.parent.name}/{f.name}" not in self.family.taken
                   and f.stat().st_mtime * 1000 > last for f in (self.home / "saves").glob("*/*"))

    def _family_saves(self):
        for path in self.family.sync(self.members()):
            print("family: a save deleted elsewhere, deleted here", flush=True)
            self.call("DELETE", "/v1/saves/" + "/".join(map(enc, path.split("/"))))

    def _backup(self, after_game=False):
        last, sent, waiting = self.cfg.get("last", 0), 0, False
        self.keep(console=json.loads(self.call("GET", "/v1/hello"))["console"])
        failed = None
        try:
            self._family_saves()
        except (OSError, ValueError, KeyError) as e:      # this console's own copy still goes
            failed = e
        got = json.loads(self.call("GET", "/v1/saves"))
        there = {f["path"]: f for f in got["files"]}
        gone = {f["path"]: f for f in got.get("gone", [])}

        def same(r, f):
            s = f.stat()
            return bool(r) and r["size"] == s.st_size and abs(r["mtime"] - s.st_mtime * 1000) < 2000
        for f in sorted((self.home / "saves").glob("*/*")):
            rel = f"{f.parent.name}/{f.name}"
            if not f.is_file() or not safe(f.parent.name) or not safe(f.name) or not describe(f.name):
                continue
            if rel not in there and same(gone.get(rel), f):   # deleted in maOS Admin, not played since
                f.unlink()
                self.family.deleted(f.parent.name, f.name)
                continue
            if same(there.get(rel), f):
                continue
            try:
                stat = f.stat()
                self.call("PUT", f"/v1/saves/{enc(f.parent.name)}/{enc(f.name)}", f.read_bytes(),
                          {"X-Mtime": str(int(stat.st_mtime * 1000))})
                sent += rel not in self.family.taken          # another console's is no news
            except Refused as e:                              # this one is refused: the others still go
                if e.code == 401:
                    raise
                waiting |= after_game and stat.st_mtime * 1000 > last
                print(f"server: backup: {e}", flush=True)
        text = self.cfg.get("profiles")
        if text and hashlib.sha256(text.encode()).hexdigest() != self.cfg.get("sent"):
            self.call("PUT", "/v1/profiles", text.encode())
            self.keep(sent=hashlib.sha256(text.encode()).hexdigest())
        try:
            self.sync_family()
        except (OSError, ValueError) as e:
            print(f"server: family: {e}", flush=True)
        if failed:
            raise failed
        # Just linked, everything goes: nothing to confirm.
        return {"waiting": True} if waiting else {"sent": sent} if sent and last else {}

    def restore(self):
        self.background("restore", self._restore)

    def _restore(self):
        """The saves the server has and this console has not; its players too."""
        for item in json.loads(self.call("GET", "/v1/saves"))["files"]:
            parts = item["path"].split("/")
            if len(parts) != 2 or not all(map(safe, parts)) or not describe(parts[1]):
                continue
            f = self.home / "saves" / parts[0] / parts[1]
            if not f.exists():                                # this console's own wins
                write(f, self.call("GET", "/v1/saves/" + "/".join(map(enc, parts))))
                os.utime(f, (item["mtime"] / 1000,) * 2)
        return {"profiles": json.loads(self.call("GET", "/v1/profiles"))}

    def delete(self, profile, file):
        if not self.linked() or not safe(profile) or not safe(file):
            return
        self.family.deleted(profile, file)

        def job():
            self.call("DELETE", f"/v1/saves/{enc(profile)}/{enc(file)}")
            self._family_saves()
        self.background("delete", job)

    # ------------------------------------------------------ Before a game ----
    def before_game(self, profile, rom):
        """The profile's save is made the newest, in 2.5 s at most. When two
        consoles moved on: what to choose from (maosSaveChoice); else None."""
        member = self.members().get(profile) if self.linked() else None
        if not member:
            return None
        got = []

        def look():
            try:
                got.append(self.family.before(profile, member, rom.rsplit(".", 1)[0]))
            except (OSError, ValueError, KeyError) as e:      # no network: it plays with the save it has
                print(f"family: before the game: {e}", flush=True)
        t = threading.Thread(target=look, daemon=True)
        t.start()
        t.join(2.5)
        save = got[0] if got else None
        if not save:
            return None

        def version(v, current):
            return {"id": v["id"], "console": v.get("console", ""), "here": v.get("console") == self.cfg.get("console"),
                    "current": current, "size": v["size"], "time": v["mtime"]}
        return {"rom": rom, "from": save["head"]["id"],
                "versions": [version(save["head"], True)] + [version(v, False) for v in save["conflicts"]]}

    def choose(self, profile, rom, version, base):
        def job():
            answer = {"rom": rom}
            try:
                member = self.members().get(profile) if self.linked() else None
                if not member:
                    raise OSError("no member")
                self.family.choose(member, rom.rsplit(".", 1)[0], version, base)
                answer["chosen"] = True
            except Refused:                                   # it moved on meanwhile: asked again as it is now
                answer["chosen"] = True
            except OSError as e:
                print(f"family: choice: {e}", flush=True)
                answer["error"] = "network"
            self.tell("maosSaveChoice", answer)
        threading.Thread(target=job, daemon=True).start()

    # -------------------------------------------------------------- Family ----
    def family_json(self):
        try:
            return (self.home / "members/family.json").read_text(encoding="utf-8") if self.linked() else "{}"
        except OSError:
            return "{}"

    def refresh_family(self):
        def job():
            try:
                self.sync_family()
            except (OSError, ValueError) as e:
                print(f"server: family: {e}", flush=True)
        if self.linked():
            threading.Thread(target=job, daemon=True).start()

    def set_avatar(self, member, avatar):
        if not self.linked() or not ID.fullmatch(member or "") or (avatar and not ID.fullmatch(avatar)):
            return

        def job():
            try:
                self.call("POST", f"/v1/members/{member}/avatar", json.dumps({"avatar": avatar or None}).encode())
                self.sync_family()
            except (OSError, ValueError) as e:
                print(f"server: family: {e}", flush=True)
                self.emit(family=True)                        # the interface shows what is true again
        threading.Thread(target=job, daemon=True).start()

    def sync_family(self):
        with self.pictures:
            got = json.loads(self.call("GET", "/v1/members"))
            pics = self.home / "members/avatars"
            pics.mkdir(parents=True, exist_ok=True)
            before = self.family_json()
            had = {a.get("id"): a for a in json.loads(before).get("avatars", [])}
            kept = []
            for a in got.get("avatars", []):
                if not ID.fullmatch(str(a.get("id"))):
                    continue
                h = had.get(a["id"], {})
                file = h.get("file", "")
                if (h.get("size"), h.get("mtime")) != (a.get("size"), a.get("mtime")) or not file or not (pics / file).is_file():
                    data = self.call("GET", "/v1/avatars/" + a["id"])
                    ext = "png" if data[:1] == b"\x89" else "jpg" if data[:1] == b"\xff" else "webp"
                    file = f"{a['id']}-{int(a.get('mtime') or 0)}.{ext}"       # a new name: never an old copy shown
                    write(pics / file, data)
                kept.append(dict(a, file=file))
            got["avatars"] = kept
            files = {a["file"] for a in kept}
            for f in pics.iterdir():
                if f.name not in files:
                    f.unlink()
            text = json.dumps(got)
            if text == before:
                return
            write(self.home / "members/family.json", text.encode())
        self.emit(family=True)

    # ------------------------------------------------------------- Library ----
    def library(self):
        if not self.linked():
            return False
        threading.Thread(target=self._library, daemon=True).start()
        return True

    def _library(self):
        try:
            got = json.loads(self.call("GET", "/v1/library"))
            items = got["items"]
            for it in items:
                size = it.get("cover") or 0
                if not safe(it.get("id")) or not isinstance(size, int) or size <= 0:
                    continue
                f = self.home / "server-art" / (it["id"] + ".png")
                if not f.is_file() or f.stat().st_size != size:       # new, or changed on the server
                    try:
                        write(f, self.call("GET", f"/v1/library/{enc(it['file'])}/cover"))
                    except OSError as e:
                        print(f"library: a cover: {e}", flush=True)
                it["art"] = f.is_file()
            self.tell("maosLibraryEvent", {"items": items, "space": got.get("space")})
        except (OSError, ValueError, KeyError) as e:
            print(f"library: {e}", flush=True)
            self.tell("maosLibraryEvent", {"error": "network"})

    def install(self, id_, file):
        if not self.linked() or not isinstance(id_, str) or not PACKAGE.fullmatch(file or ""):
            return False
        with self.lock:
            if id_ in self.running:
                return False
            self.running.add(id_)
        threading.Thread(target=self._install, args=(id_, file), daemon=True).start()
        return True

    def _install(self, id_, file):
        folder = self.home / ("roms" if file.endswith(".mgame") else "apps")
        part = folder / f".{file}.part"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with self.open("GET", "/v1/library/" + enc(file)) as r:
                fetch(r, part, MAX, 2, lambda p: self.progress(id_, p))
            os.replace(part, folder / file)
            self.installed(folder / file)
            self.tell("maosDownloadEvent", {"id": id_, "state": "done"})
        except (OSError, ValueError, KeyError) as e:
            print(f"library: {file}: {e}", flush=True)
            part.unlink(missing_ok=True)
            said = str(e) if isinstance(e, Told) else "le serveur ne répond pas"
            self.tell("maosDownloadEvent", {"id": id_, "state": "error", "message": said})
        finally:
            self.running.discard(id_)

    def progress(self, id_, percent):
        self.tell("maosDownloadEvent", {"id": id_, "state": "progress", "percent": percent})

    # --------------------------------------------------------------- Codes ----
    def redeem(self, code):
        """A pack's code, asked of the server (the packs are there)."""
        if len(re.sub(r"[^0-9A-Za-z]", "", code or "")) != 12:
            return {"error": "format"}
        if not self.linked():
            return {"error": "unknown"}
        try:
            got = json.loads(self.call("POST", "/v1/redeem", json.dumps({"code": code}).encode()))
            return {"state": "unlocked", "id": got.get("id"), "name": got.get("name"), "server": True,
                    "count": len(got.get("items") or [])}
        except Refused as e:
            return {"error": {409: "used", 410: "expired", 429: "wait", 404: "unknown", 400: "unknown"}.get(e.code, "network")}
        except (OSError, ValueError):
            return {"error": "network"}


class Told(OSError):
    """An error the interface shows as it is."""


def fetch(r, to, limit, times, told, digest=None):
    """An answer into a file, whole; times: how much of its size the disk must have left."""
    total = int(r.headers.get("Content-Length") or 0)
    if shutil.disk_usage(to.parent).free < times * total + ROOM:
        raise Told("pas assez de place")
    done, last = 0, -1
    with open(to, "wb") as f:
        while piece := r.read(1 << 18):
            done += len(piece)
            if done > limit:
                raise Told("fichier trop gros")
            f.write(piece)
            if digest:
                digest.update(piece)
            percent = min(99, done * 100 // total) if total else 0
            if percent != last:
                last = percent
                told(percent)
        f.flush()
        os.fsync(f.fileno())
    if total and done != total:
        raise OSError("cut short")
