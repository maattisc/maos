"""maOS on the Kubb: a member's saves, the same on every console (server 30+).

The rules of the console's FamilySaves.java, on the Kubb's own saves (local.py),
both run against the real server by tools/ci/family-test.py:
 - what was played here is sent, with the version it was made from;
 - what another console made is taken, never over something not sent, nor over
   the save of the game being played;
 - two consoles that both moved on: each keeps its own until the family
   chooses (before() gives the choice, at the game's start).
Save states stay with their console. No network: the game plays with the save
it has, sent later. What is known of each file is in saves/.family.json; lost,
nothing is: the server says "same", or keeps both.
"""
import hashlib
import json
import os
import re
import threading
import urllib.parse

from saves import write

SYSTEMS = dict(p.split("=") for p in ("nes=nes gb=gb gbc=gbc gba=gba sfc=snes smc=snes md=md gen=md bin=md "
                                      "sms=sms gg=gg nds=nds z64=n64 n64=n64 v64=n64 rvz=gc iso=gc").split())
SAFE = re.compile(r"(?!\.)(?!.*\.\.)[A-Za-z0-9_.()\[\] -]+")      # Games.safeName on the console


class Refused(OSError):
    """The server's answer is no."""

    def __init__(self, code):
        super().__init__(f"HTTP {code}")
        self.code = code


def safe(name):
    return isinstance(name, str) and bool(SAFE.fullmatch(name))


def enc(s):
    return urllib.parse.quote(s, safe="")


def mark(data):
    return hashlib.sha256(data).hexdigest()


def is_save(name):
    return not name.startswith(".") and name.endswith((".srm", ".sav")) and len(name) > 4


def where(member, system, file):
    return f"/v1/family/saves/{enc(member)}/{enc(system)}/{enc(file)}"


class FamilySaves:
    def __init__(self, home, server):
        """server(method, path, body, headers) -> bytes; raises Refused, or OSError without a network."""
        self.saves, self.roms, self.server = home / "saves", home / "roms", server
        self.turn = threading.RLock()            # one exchange with the server at a time
        self.lock = threading.RLock()            # the files and what is known of them
        self.playing = None                      # "<profile>/<game>": its save is the game's
        self.taken = set()                       # the paths that came from another console, not played here since
        self._known = None

    # ------------------------------------------------------ From outside ----
    def sync(self, members):
        """Every save of the linked profiles {profile: member}, sent and taken.
        Those deleted here because they were elsewhere: ["<profile>/<file>"]."""
        removed = []
        if not members:
            return removed
        with self.turn:
            there = self.list()
            if there is None:                    # a server from before
                return removed
            systems, changed = self.systems(), False
            for profile, member in members.items():
                folder = self.saves / profile
                for f in sorted(folder.iterdir()) if folder.is_dir() else ():
                    if f.is_file() and is_save(f.name):
                        changed |= self.send(profile, member, f.name, systems)
                changed |= self.send_deleted(profile, member)
            if changed:
                there = self.list() or []
            for item in there:
                for profile, member in members.items():
                    if member == item["member"] and self.take(profile, item, systems):
                        removed.append(f"{profile}/{item['file']}")
        return removed

    def before(self, profile, member, game):
        """A game is about to start: its save is made the newest. When two
        consoles moved on, nothing is taken: the save, with its "conflicts"."""
        if not self.turn.acquire(timeout=2):
            return None
        try:
            systems, file = self.systems(), game + ".srm"
            if game not in systems:
                return None
            if (self.saves / profile / file).is_file():
                self.send(profile, member, file, systems)
            for item in self.list() or []:
                if (item["member"], item["file"], item["system"]) != (member, file, systems[game]):
                    continue
                if item["conflicts"]:
                    return item
                self.take(profile, item, systems)
            return None
        finally:
            self.turn.release()

    def choose(self, member, game, version, base):
        """The family chose: that version is the one, here and everywhere."""
        system = self.systems().get(game)
        if system is None:
            raise OSError("no such game")
        self.server("POST", where(member, system, game + ".srm"),
                    json.dumps({"version": version, "from": base}).encode(), {})

    def deleted(self, profile, file):
        """A save deleted by hand: for the member too, at the next sync."""
        with self.lock:
            path = f"{profile}/{file}"
            e = self.known().get(path)
            if e:
                self.keep(path, dict(e, deleted=True))

    # ---------------------------------------------------------- One save ----
    def send(self, profile, member, file, systems):
        """What was played here, to the server."""
        system = systems.get(file.rsplit(".", 1)[0])
        if system is None:                       # a game no longer here: its save stays as it is
            return False
        path = f"{profile}/{file}"
        f = self.saves / path
        time = int(f.stat().st_mtime * 1000)
        data = f.read_bytes()
        e, now = self.entry(path, member, system), mark(data)
        if not data or (e and e["sha"] == now):
            return False
        self.taken.discard(path)
        headers = {"X-Mtime": str(max(0, time))}
        if e:
            headers["X-Version"] = e["version"]
        try:
            got = json.loads(self.server("PUT", where(member, system, file), data, headers))
        except Refused as r:
            if r.code == 401:
                raise
            return False                         # this one is refused: the others still go
        self.keep(path, {"member": member, "system": system, "version": got["version"], "sha": now})
        return True

    def send_deleted(self, profile, member):
        with self.lock:
            owed = [p for p, e in self.known().items()
                    if p.startswith(profile + "/") and e.get("deleted") and e["member"] == member]
        for path in owed:
            e = dict(self.known()[path])
            try:
                self.server("DELETE", where(member, e["system"], path[len(profile) + 1:]), None, {"X-Version": e["version"]})
            except Refused as r:
                if r.code == 401:
                    raise
                e.pop("deleted")                 # played elsewhere since: it stays, and comes back here
                self.keep(path, e)
                continue
            with self.lock:
                f = self.saves / path
                if f.is_file() and mark(f.read_bytes()) == e["sha"]:
                    f.unlink()
                self.keep(path, None)
        return bool(owed)

    def take(self, profile, item, systems):
        """The server's, here, if nothing here would be lost. True: deleted elsewhere, so here."""
        member, system, file = item["member"], item["system"], item["file"]
        if not is_save(file) or not safe(file) or systems.get(file.rsplit(".", 1)[0]) != system:
            return False
        path = f"{profile}/{file}"
        f = self.saves / path
        e, here = self.entry(path, member, system), self.here(f)
        if not self.untouched(e, here):
            return False
        want = item.get("head")
        for v in item["conflicts"] if e else ():
            if v["id"] == e["version"]:
                if here is not None:             # this console's own waits for the choice
                    return False
                want = v
        if want is None:                         # deleted for the member
            if e is None:
                return False
            with self.lock:
                if not self.free(path) or not self.untouched(e, self.here(f)):
                    return False
                was = f.is_file()
                f.unlink(missing_ok=True)
                self.keep(path, None)
                return was
        if e and here is not None and want["id"] == e["version"]:
            return False
        data = None
        if want["sha"] != here:
            data = self.server("GET", where(member, system, file) + "/" + enc(want["id"]), None, {})
            if mark(data) != want["sha"]:
                raise OSError(path + ": not the save expected")
        with self.lock:
            # Looked at again: a game may have started, or written, meanwhile.
            if not self.free(path) or not self.untouched(self.entry(path, member, system), self.here(f)):
                return False
            if data is not None:
                write(f, data)
                self.taken.add(path)
                os.utime(f, (want["mtime"] / 1000,) * 2)
            self.keep(path, {"member": member, "system": system, "version": want["id"], "sha": want["sha"]})
        return False

    @staticmethod
    def here(f):
        return mark(f.read_bytes()) if f.is_file() else None

    @staticmethod
    def untouched(e, here):
        """Nothing here that the server does not have."""
        if e is None:
            return here is None
        return not e.get("deleted") and here in (None, e["sha"])

    def free(self, path):
        return path.rsplit(".", 1)[0] != self.playing

    # ------------------------------------------------------------ Pieces ----
    def list(self):
        """The family's saves; None: a server that has none (before 30)."""
        try:
            return json.loads(self.server("GET", "/v1/family/saves", None, {}))["saves"]
        except Refused as r:
            if r.code == 404:
                return None
            raise

    def systems(self):
        """The games here: name without extension -> system."""
        out = {}
        for f in sorted(self.roms.iterdir()) if self.roms.is_dir() else ():
            base, _, ext = f.name.rpartition(".")
            if base and not base.startswith(".") and ext.lower() in SYSTEMS:
                out.setdefault(base, SYSTEMS[ext.lower()])
        return out

    def known(self):
        if self._known is None:
            try:
                self._known = json.loads((self.saves / ".family.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._known = {}
            if not isinstance(self._known, dict):
                self._known = {}
        return self._known

    def entry(self, path, member, system):
        with self.lock:
            e = self.known().get(path)
            return e if e and e.get("member") == member and e.get("system") == system else None

    def keep(self, path, e):
        with self.lock:
            if e is None:
                self.known().pop(path, None)
            else:
                self.known()[path] = e
            write(self.saves / ".family.json", json.dumps(self.known()).encode())
