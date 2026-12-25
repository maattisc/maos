#!/usr/bin/env python3
"""The family's saves on two consoles: the portable's own code (FamilySaves.java,
on the JVM) and the Dock's (dock/family.py), alone and together, with the real
server. Nothing played is ever lost.

    python3 tools/ci/family-test.py      (JSON_JAR: org.json, else downloaded)
    KINDS=dock python3 tools/ci/family-test.py      (the Dock's only: no Java needed)
"""
import importlib.util
import json
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("maos_server", ROOT / "server/maos-server.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
work = pathlib.Path(tempfile.mkdtemp(prefix="maos-family-"))
m.DATA = str(work / "server")
m.VERSIONS_NEWEST = 10 ** 6                     # everything ever sent can be looked for
m.PublicHandler.log_message = lambda *a: None
httpd = ThreadingHTTPServer(("127.0.0.1", 0), m.PublicHandler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
KINDS = os.environ.get("KINDS", "java,java dock,dock java,dock dock,java").split()
jar = os.environ.get("JSON_JAR", "")
if any("java" in k for k in KINDS) and not jar:
    jar = str(work / "json.jar")
    urllib.request.urlretrieve("https://repo1.maven.org/maven2/org/json/json/20240303/json-20240303.jar", jar)
src = [str(ROOT / "android/src/com/maos/launcher/FamilySaves.java"), str(ROOT / "tools/ci/java/com/maos/launcher/FamilyProbe.java")]
if jar:
    subprocess.run(["javac", "-encoding", "UTF-8", "-cp", jar, "-d", str(work / "classes"), *src], check=True)
checked = failed = 0
P, GAME, FILE = "p1", "mario-kart", "mario-kart.srm"


def check(ok, what):
    global checked, failed
    checked += 1
    if not ok:
        failed += 1
        print("FAIL " + what, flush=True)


class Console:
    count = 0
    kinds = ("java", "java")                    # what the next two are

    def __init__(self, member, games=("mario-kart.rvz", "tetris.gb", "advance.gba")):
        self.kind = Console.kinds[Console.count % len(Console.kinds)]
        Console.count += 1
        self.name, self.member = "c%d" % Console.count, member
        self.home = work / self.name
        (self.home / "roms").mkdir(parents=True)
        for g in games:
            (self.home / "roms" / g).write_bytes(b"")
        self.start(m.add_console(self.name))

    def start(self, key=None):
        self.key = key or self.key
        how = [sys.executable, str(ROOT / "tools/ci/family-probe.py")] if self.kind == "dock" else [
            "java", "-Xshare:auto", "-XX:TieredStopAtLevel=1", "-cp", str(work / "classes") + os.pathsep + jar, "com.maos.launcher.FamilyProbe"]
        self.p = subprocess.Popen([*how, str(self.home), "http://127.0.0.1:%d" % httpd.server_address[1], self.key],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")

    def ask(self, do, **more):
        self.p.stdin.write(json.dumps(dict(more, do=do)) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def sync(self, **more):
        return self.ask("sync", members={P: self.member}, **more)

    def before(self, **more):
        return self.ask("before", profile=P, member=self.member, game=GAME, **more)

    def file(self, file=FILE):
        return self.home / "saves" / P / file

    def play(self, data, file=FILE):
        self.file(file).parent.mkdir(parents=True, exist_ok=True)
        self.file(file).write_bytes(data)

    def has(self, file=FILE):
        return self.file(file).read_bytes() if self.file(file).is_file() else None

    def delete(self, file=FILE):
        self.file(file).unlink()
        self.ask("deleted", profile=P, file=file)


def two():
    member = m.add_member("Membre %d" % Console.count, "blue")["id"]
    return Console(member), Console(member)


def kept(member):
    """Every content the server has for this member: {(file, bytes)}."""
    out = set()
    for s in m.family_saves(member, history=True):
        folder = m.family_save_dir(member, s["system"], s["file"])
        for v in s["versions"]:
            out.add((s["file"], pathlib.Path(folder, v["id"]).read_bytes()))
    return out


def scenes():
    a, b = two()
    check(a.ask("systems")["systems"] == {k[1:]: v[0] for k, v in m.PLATFORMS.items()}, "the same systems as the server's")
    # The first time: saves that were there before.
    a.play(b"one")
    a.play(b"old", "gone-game.srm")
    a.sync()
    check(kept(a.member) == {(FILE, b"one")}, "the saves of before go to the member; not one whose game left")
    check(a.has("gone-game.srm") == b"old", "that one stays on the console")
    b.before()
    check(b.has() == b"one", "a game's start takes the newest save")
    b.play(b"two")
    b.sync()
    a.sync()
    check(a.has() == b"two", "played there, then here")
    # Out of reach, then back.
    a.play(b"three")
    check("error" in a.sync(cut="before") and a.has() == b"three", "no network: the save stays")
    check("error" in a.sync(cut="sent"), "the answer lost")
    a.sync()
    b.sync()
    check(b.has() == b"three" and not m.family_saves(a.member)[0]["conflicts"], "sent again, once, without a conflict")
    # Both moved on.
    a.play(b"a's")
    b.play(b"b's")
    a.sync()
    asked = b.before()["save"]
    check(asked and b.has() == b"b's" and len(asked["conflicts"]) == 1, "both moved on: asked, and nothing written over")
    check(a.before()["save"] and a.has() == b"a's", "asked on the other one too")
    b.play(b"b's later")
    b.sync()
    asked = b.before()["save"]
    b.ask("choose", profile=P, member=b.member, game=GAME, version=asked["conflicts"][0]["id"], **{"from": asked["head"]["id"]})
    check(b.before()["save"] is None and a.before()["save"] is None, "chosen: not asked again")
    check((a.has(), b.has()) == (b"b's later",) * 2 and (FILE, b"a's") in kept(a.member), "the same on both, the other in the history")
    # Never over a game being played, nor what it just wrote.
    a.play(b"four")
    a.sync()
    b.ask("playing", game=P + "/" + GAME)
    b.sync()
    check(b.has() == b"b's later", "not while it is played")
    b.ask("playing", game=None)
    b.sync(docked=True)
    check(b.has() == b"b's later", "not while a game is on the TV")
    b.sync(during={"play": P + "/" + GAME})
    check(b.has() == b"b's later", "nor when it starts meanwhile")
    b.ask("playing", game=None)
    b.sync(during={"path": P + "/" + FILE, "data": "written meanwhile"})
    check(b.has() == b"written meanwhile", "nor when it is written meanwhile")
    b.sync()
    check((FILE, b"written meanwhile") in kept(b.member) and b.before()["save"], "that one is sent, and asked about")
    asked = b.before()["save"]
    b.ask("choose", profile=P, member=b.member, game=GAME, version=asked["head"]["id"], **{"from": asked["head"]["id"]})
    b.sync()
    a.sync()
    check((a.has(), b.has()) == (b"four",) * 2, "the current one kept")
    # Deleted.
    a.delete()
    a.sync()
    check(b.sync()["removed"] == [P + "/" + FILE] and b.has() is None, "deleted for the member, everywhere")
    check((FILE, b"four") in kept(a.member), "still in the history")
    a.play(b"new")
    a.sync()
    b.sync()
    b.play(b"newer")
    b.sync()
    a.delete()
    a.sync()
    check(a.has() == b"newer", "deleted without knowing the newest: it comes back")
    # A console that forgot what it knew, or lost a file.
    (a.home / "saves" / ".family.json").write_text("{", encoding="utf-8")
    a.p.kill()
    a.start()
    a.sync()
    check(a.has() == b"newer" and not m.family_saves(a.member)[0]["conflicts"], "what was known, lost: no harm")
    a.file().unlink()
    a.sync()
    check(a.has() == b"newer", "a file lost comes back")
    # The game not installed; two systems.
    c = Console(a.member, ("mario-kart.nes",))
    c.sync()
    check(c.has() is None, "another system's game of the same name: not its save")
    # A name from the server cannot leave the folder; a profile that changes member.
    m.put_family_save(m.family_save_dir(a.member, "gc", FILE), "x", None, 1, b"other")
    other = m.add_member("Autre %d" % Console.count, "red")["id"]
    a.member = other
    a.sync()
    check((FILE, b"newer") in kept(other), "a profile given to another member: its save goes with it")


def long(seed):
    rng = random.Random(seed)
    a, b = two()
    files = (FILE, "tetris.srm", "advance.sav")
    played, n = [], 0
    for _ in range(45):
        c = rng.choice((a, b))
        f = rng.choice(files)
        act = rng.choice(("play", "play", "sync", "sync", "before", "sent", "cut", "delete", "choose", "lost"))
        had = {x: c.has(x) for x in files}
        if act == "play":
            n += 1
            c.play(b"%d/%d" % (seed, n), f)
            played.append((f, b"%d/%d" % (seed, n)))
            continue
        if act == "delete" and c.has(f):
            if (f, c.has(f)) in played and (f, c.has(f)) not in kept(c.member):
                continue                             # by hand, before it was sent: gone, as asked
            c.delete(f)
            continue
        if act == "sync":
            c.sync()
        elif act in ("sent", "cut"):
            c.sync(cut={"sent": "sent", "cut": "before"}[act])
        elif act == "before":
            c.before()
        elif act == "lost":
            c.p.kill()                               # maOS stopped: what it knows is on the disk
            c.start()
        elif act == "choose":
            asked = c.before()["save"]
            if asked:
                v = rng.choice([asked["head"], *asked["conflicts"]])
                c.ask("choose", profile=P, member=c.member, game=GAME, version=v["id"], **{"from": asked["head"]["id"]})
        on_server = kept(c.member)
        for x, data in had.items():
            check(data is None or c.has(x) == data or (x, data) in on_server, "seed %d: %s %s lost by %s" % (seed, x, data, act))
    for _ in range(2):
        a.sync()
        b.sync()
        for s in m.family_saves(a.member):
            if s["conflicts"]:
                m.choose_family_save(m.family_save_dir(a.member, s["system"], s["file"]), s["conflicts"][0]["id"], s["head"]["id"])
    a.sync()
    b.sync()
    check([a.has(f) for f in files] == [b.has(f) for f in files], "seed %d: the same on both at the end" % seed)


try:
    for pair in KINDS:
        Console.kinds = tuple(pair.split(",")) if "," in pair else (pair, pair)
        Console.count += Console.count % 2       # each pair starts with its first kind
        was = failed
        scenes()
        for seed in range(int(os.environ.get("SEEDS", "8" if pair == "java,java" else "4"))):
            Console.count += Console.count % 2
            long(seed)
        print("%s: %s" % (" and ".join(Console.kinds), "ok" if failed == was else "FAILED"), flush=True)
finally:
    httpd.shutdown()
    subprocess.run(["pkill", "-f", str(work)], check=False)
    shutil.rmtree(work, ignore_errors=True)
print("%d checks, %d failure(s)" % (checked, failed))
sys.exit(1 if failed else 0)
