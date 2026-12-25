#!/usr/bin/env python3
"""bridge-check.py: docs/BRIDGE.md against the code.

  python3 tools/ci/bridge-check.py           # check
  python3 tools/ci/bridge-check.py --write   # and write dock/bridge.json

Fails when the Android shell has a bridge method or sends an event that
docs/BRIDGE.md does not list (or the other way round; rows of kind "dock"
are the Dock's shell's own, checked there instead), when a row has no
known kind, when the interface calls a method that is not listed, or when
dock/bridge.json (the same list, read by the Dock's shell) is not what
docs/BRIDGE.md says.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SHELL = ROOT / "android/src/com/maos/launcher"
KINDS = {"console", "screen", "hand", "buttons", "dock"}
DOCK = ROOT / "dock/bridge.json"
DOCK_SHELL = ROOT / "dock/maos-dock.py"


def listed():
    """Methods and events of docs/BRIDGE.md, with their kind; and the bad rows."""
    methods, events, bad = {}, {}, []
    part = None
    for line in (ROOT / "docs/BRIDGE.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            part = {"## Methods": methods, "## Events": events}.get(line.strip())
            continue
        m = re.match(r"\| `(\w+)` \|(.*)\|", line)
        if part is None or not m:
            continue
        cells = [c.strip() for c in m.group(2).split("|")]
        kind = cells[1] if len(cells) > 1 else ""
        if kind not in KINDS:
            bad.append(f"{m.group(1)}: kind {kind!r}, not one of {sorted(KINDS)}")
        part[m.group(1)] = (kind, cells[0].startswith("`key"))
    return methods, events, bad


def shell_methods():
    """The methods after @JavascriptInterface in the Android shell."""
    found = set()
    for f in SHELL.glob("*.java"):
        found |= set(re.findall(r"@JavascriptInterface\s+public\s+[\w<>\[\]]+\s+(\w+)\s*\(", f.read_text(encoding="utf-8")))
    return found


def shell_events():
    """The page's functions the Android shell calls: "window.maosX && window.maosX(" ."""
    found = set()
    for f in SHELL.glob("*.java"):
        text = f.read_text(encoding="utf-8")
        found |= set(re.findall(r"window\.(maos[A-Z]\w*) &&", text))
        found |= set(re.findall(r"\"(maos[A-Z]\w*)\"", text))   # a name chosen first (screen on or off)
    return found


def dock_own():
    """The Dock's shell's own methods (screen_x) and the events it sends ("maosX")."""
    text = DOCK_SHELL.read_text(encoding="utf-8")
    return set(re.findall(r"def screen_(\w+)\(", text)), set(re.findall(r"\"(maos[A-Z]\w*)\"", text))


def ui_calls():
    """Bridge methods the interface calls: M.bridge.x, bridge.x, MaOS.x."""
    found = {}
    for f in (ROOT / "ui/js").glob("*.js"):
        for name in re.findall(r"(?:\bM\.bridge|\bbridge|\bMaOS)\.(\w+)\b", f.read_text(encoding="utf-8")):
            found.setdefault(name, f.name)
    return found


def dock_list(methods, events):
    """What the Dock's shell reads: each method's kind and whether it takes the key."""
    return json.dumps({
        "note": "Made from docs/BRIDGE.md by tools/ci/bridge-check.py --write: never by hand.",
        "methods": {n: {"kind": k, "key": key} for n, (k, key) in sorted(methods.items())},
        "events": {n: k for n, (k, _) in sorted(events.items())},
    }, indent=1) + "\n"


def main():
    methods, events, bad = listed()
    want = dock_list(methods, events)
    if "--write" in sys.argv:
        DOCK.parent.mkdir(exist_ok=True)
        DOCK.write_text(want, encoding="utf-8")
    problems = list(bad)
    have, sent = shell_methods(), shell_events()
    dock_methods, dock_events = dock_own()
    android = {n for n, (k, _) in methods.items() if k != "dock"}
    android_events = {n for n, (k, _) in events.items() if k != "dock"}
    for name in sorted(have - methods.keys()):
        problems.append(f"method {name}: in the Android shell, not in docs/BRIDGE.md")
    for name in sorted(android - have):
        problems.append(f"method {name}: in docs/BRIDGE.md, not in the Android shell")
    for name in sorted(sent - events.keys()):
        problems.append(f"event {name}: sent by the Android shell, not in docs/BRIDGE.md")
    for name in sorted(android_events - sent):
        problems.append(f"event {name}: in docs/BRIDGE.md, never sent by the Android shell")
    for name in sorted(n for n, (k, _) in methods.items() if k == "dock"):
        if name in have:
            problems.append(f"method {name}: kind dock, but the Android shell has it")
        if name not in dock_methods:
            problems.append(f"method {name}: kind dock, not answered by dock/maos-dock.py (screen_{name})")
    for name in sorted(n for n, (k, _) in events.items() if k == "dock"):
        if name not in dock_events:
            problems.append(f"event {name}: kind dock, never sent by dock/maos-dock.py")
    for name, where in sorted(ui_calls().items()):
        if name not in methods:
            problems.append(f"method {name}: called by ui/js/{where}, not in docs/BRIDGE.md")
    # What the Dock's shell asks by itself: the console refuses all that is not its own.
    for f in sorted((ROOT / "dock").glob("*.py")):
        for name in re.findall(r"console\.call\(\"(\w+)\"", f.read_text(encoding="utf-8")):
            if methods.get(name, ("",))[0] != "console":
                problems.append(f"method {name}: asked of the console by dock/{f.name}, but its kind is {methods.get(name, ('none',))[0]}: refused")
    if not DOCK.is_file() or DOCK.read_text(encoding="utf-8") != want:
        problems.append("dock/bridge.json: not what docs/BRIDGE.md says (python3 tools/ci/bridge-check.py --write)")
    for p in problems:
        print("FAIL " + p)
    print(f"bridge: {len(methods)} methods, {len(events)} events, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
