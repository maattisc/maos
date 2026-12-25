#!/usr/bin/env python3
"""dock-fake-console.py: a console for testing the Dock's shell on a PC.

  python3 tools/ci/dock-fake-console.py --key-file K --link 127.0.0.1:8472 --log calls.jsonl

It meets the Dock as a console does (dock/maos-dock.py, "The link"), gives it
this repository's interface, and answers its calls with a small made-up
console: two profiles in its storage, one game, no server. Each call it gets
is written to --log, one JSON object per line. A line on its standard input,
"<event name> <JSON list of arguments>", is sent to the Dock as the console's
event (the controller's, for instance: maosPad ["right"]).
Test data only: generated names, no picture of anyone.
"""
import argparse
import base64
import hashlib
import hmac
import io
import json
import pathlib
import secrets
import socket
import sys
import threading
import time
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]

STORAGE = {
    "maos.profiles": json.dumps([
        {"id": "p-lola", "name": "Lola", "color": "pink"},
        {"id": "p-tom", "name": "Tom", "color": "green"},
        {"id": "admin", "name": "Admin", "color": "purple", "admin": True},
    ]),
    "maos.profile": json.dumps("p-lola"),
}
ANSWERS = {
    "getBattery": json.dumps({"level": 64, "charging": False}),
    "getWifiLevel": 0,
    "isWifiAvailable": False,
    "getWifiStatus": json.dumps({"enabled": False, "connected": False}),
    "getConfig": "",
    "getUpdateStatus": "{}",
    "getServer": "{}",
    "getFamily": "{}",
    "getRootState": "ok",
    "isRooted": True,
    "isKioskAvailable": False,
    "isKioskPaused": False,
    "getChargeLimit": -1,
    "listGames": "[]",
    "listApps": "[]",
    "listPads": json.dumps([{"id": "g8", "name": "Manette", "own": True}]),
    "listLockedPacks": "[]",
    "listSaves": "[]",
}


METHODS = json.loads((ROOT / "dock/bridge.json").read_text(encoding="utf-8"))["methods"]


def proof(key, who, n1, n2):
    return hmac.new(key, f"{who} {n1} {n2}".encode(), hashlib.sha256).hexdigest()


def ui_zip():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((ROOT / "ui").rglob("*")):
            if f.is_file():
                z.write(f, "ui/" + f.relative_to(ROOT / "ui").as_posix())
    return out.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", required=True)
    ap.add_argument("--link", default="127.0.0.1:8472")
    ap.add_argument("--log", required=True)
    ap.add_argument("--wrong-key", action="store_true", help="prove with another key (the Dock must refuse)")
    a = ap.parse_args()
    key = bytes.fromhex(pathlib.Path(a.key_file).read_text().strip())
    if a.wrong_key:
        key = secrets.token_bytes(len(key))
    host, port = a.link.rsplit(":", 1)
    for _ in range(50):                      # the Dock may still be starting
        try:
            sock = socket.create_connection((host, int(port)), timeout=5)
            break
        except OSError:
            time.sleep(0.2)
    else:
        sys.exit("no Dock")
    reader = sock.makefile("rb")
    lock = threading.Lock()
    log = open(a.log, "a", encoding="utf-8")
    storage = dict(STORAGE)

    def send(msg):
        with lock:
            sock.sendall((json.dumps(msg) + "\n").encode())

    hello = json.loads(reader.readline())
    n2 = secrets.token_hex(16)
    send({"t": "hello", "v": hello["v"], "nonce": n2, "proof": proof(key, "console", hello["nonce"], n2)})
    ok = reader.readline()
    if not ok:
        print("refused", flush=True)
        log.write(json.dumps({"refused": True}) + "\n")
        log.flush()
        return
    ok = json.loads(ok)
    if ok.get("t") != "ok" or not hmac.compare_digest(ok.get("proof", ""), proof(key, "dock", hello["nonce"], n2)):
        sys.exit("the Dock did not prove its key")
    sock.settimeout(None)
    send({"t": "ui", "version": json.loads((ROOT / "ui/version.json").read_text())["version"],
          "zip": base64.b64encode(ui_zip()).decode()})
    print("linked", flush=True)

    def events():
        for line in sys.stdin:
            name, _, args = line.strip().partition(" ")
            if name:
                send({"t": "event", "name": name, "args": json.loads(args or "[]")})
    threading.Thread(target=events, daemon=True).start()

    asked = 0
    for line in reader:
        msg = json.loads(line)
        log.write(json.dumps(msg) + "\n")
        log.flush()
        if msg.get("t") == "call":
            m, args = msg["method"], msg.get("args") or []
            if m == "getStorage":
                asked += 1                     # as a real one busy at first: no answer, then its storage
                value = json.dumps(storage) if asked > 2 else None
            elif m == "setStorage":
                if args[2] is None:
                    storage.pop(args[1], None)
                else:
                    storage[args[1]] = args[2]
                value = True
            else:
                # As the real one (DockLink.call): what is not its own is refused.
                value = ANSWERS.get(m) if METHODS.get(m, {}).get("kind") == "console" else None
            send({"t": "answer", "id": msg["id"], "value": value})
        elif msg.get("t") == "file":
            send({"t": "answer", "id": msg["id"], "data": None})


if __name__ == "__main__":
    main()
