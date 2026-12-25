#!/usr/bin/env python3
"""The Dock's FamilySaves (dock/family.py), driven by tools/ci/family-test.py as
FamilyProbe.java drives the console's: <home> <server> <key>, one JSON command
per line, one JSON answer."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "dock"))
import server  # noqa: E402
from family import SYSTEMS, FamilySaves  # noqa: E402

home, url, key = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
now = {}


def call(method, path, body, headers):
    if now.get("cut") == "before" and method == "PUT":
        raise OSError("cut")
    with server.ask(url + path, method, body, dict(headers, Authorization="Bearer " + key)) as r:
        got = r.read()
    if now.get("cut") == "sent" and method == "PUT":
        raise OSError("answer lost")
    d = now.get("during")
    if d and method == "GET" and not path.endswith("/saves"):
        now["during"] = None
        if "play" in d:
            family.playing = d["play"]
        if "path" in d:
            (home / "saves" / d["path"]).write_bytes(d["data"].encode())
    return got


family = FamilySaves(home, call)
for line in sys.stdin:
    c, out = json.loads(line), {}
    now = {"cut": c.get("cut"), "during": c.get("during")}
    was = family.playing
    if c.get("docked"):                          # the Dock has no such state: a game is being played
        family.playing = "p1/mario-kart"
    try:
        if c["do"] == "sync":
            out["removed"] = family.sync(c["members"])
        elif c["do"] == "before":
            out["save"] = family.before(c["profile"], c["member"], c["game"])
        elif c["do"] == "choose":
            family.choose(c["member"], c["game"], c["version"], c["from"])
        elif c["do"] == "deleted":
            family.deleted(c["profile"], c["file"])
        elif c["do"] == "playing":
            family.playing = was = c["game"]
        elif c["do"] == "systems":
            out["systems"] = SYSTEMS
    except OSError as e:
        out["error"] = str(e)
    if c.get("docked"):
        family.playing = was
    print(json.dumps(out), flush=True)
