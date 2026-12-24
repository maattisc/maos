#!/usr/bin/env python3
"""bridge-check.py: docs/BRIDGE.md against the code.

  python3 tools/ci/bridge-check.py

Fails when the Android shell has a bridge method or sends an event that
docs/BRIDGE.md does not list (or the other way round), when a row has no
known kind, or when the interface calls a method that is not listed.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SHELL = ROOT / "android/src/com/maos/launcher"
KINDS = {"console", "screen", "hand", "buttons"}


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
        part[m.group(1)] = kind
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


def ui_calls():
    """Bridge methods the interface calls: M.bridge.x, bridge.x, MaOS.x."""
    found = {}
    for f in (ROOT / "ui/js").glob("*.js"):
        for name in re.findall(r"(?:\bM\.bridge|\bbridge|\bMaOS)\.(\w+)\b", f.read_text(encoding="utf-8")):
            found.setdefault(name, f.name)
    return found


def main():
    methods, events, bad = listed()
    problems = list(bad)
    have, sent = shell_methods(), shell_events()
    for name in sorted(have - methods.keys()):
        problems.append(f"method {name}: in the Android shell, not in docs/BRIDGE.md")
    for name in sorted(methods.keys() - have):
        problems.append(f"method {name}: in docs/BRIDGE.md, not in the Android shell")
    for name in sorted(sent - events.keys()):
        problems.append(f"event {name}: sent by the Android shell, not in docs/BRIDGE.md")
    for name in sorted(events.keys() - sent):
        problems.append(f"event {name}: in docs/BRIDGE.md, never sent by the Android shell")
    for name, where in sorted(ui_calls().items()):
        if name not in methods:
            problems.append(f"method {name}: called by ui/js/{where}, not in docs/BRIDGE.md")
    for p in problems:
        print("FAIL " + p)
    print(f"bridge: {len(methods)} methods, {len(events)} events, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
