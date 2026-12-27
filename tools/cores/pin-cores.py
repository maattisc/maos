#!/usr/bin/env python3
"""pin-cores.py: the emulators (libretro cores) maOS uses, pinned.

  python3 tools/cores/pin-cores.py <work dir>            # fetch, check, write cores.json
  python3 tools/cores/pin-cores.py <work dir> --publish  # and make the GitHub release
  python3 tools/cores/pin-cores.py <work dir> --add <core>  # one more, the others as they are

libretro rebuilds its cores every night at the same address, so maOS keeps
its own copy: a GitHub release "cores-<date>" of this repository, with each
core for the console (arm64-v8a, armeabi-v7a) and the Kubb (x86_64-linux).
All three are built from the same commit the same night: this script reads
the version each one carries and refuses a core whose builds disagree.
It writes tools/cores/cores.json, which both shells follow (the console
copies it into its APK). --add keeps the release too: its files are put in it with
"gh release upload" (a core of another build cannot read the save states kept).
docs/EMULATORS.md.
"""
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIST = ROOT / "tools/cores/cores.json"
REPO = "maattisc/maos"
NIGHTLY = "https://buildbot.libretro.com/nightly"
ABIS = {
    "arm64-v8a": (NIGHTLY + "/android/latest/arm64-v8a/{core}_libretro_android.so.zip"),
    "armeabi-v7a": (NIGHTLY + "/android/latest/armeabi-v7a/{core}_libretro_android.so.zip"),
    "x86_64-linux": (NIGHTLY + "/linux/x86_64/latest/{core}_libretro.so.zip"),
}
# Every core the interface names (ui/js/core.js, PLATFORMS), with its licence
# and source. snes9x's and Genesis Plus GX's licences allow free copies, not
# selling them: maOS is never sold.
CORES = {
    "fceumm": ("GPL-2.0", "https://github.com/libretro/libretro-fceumm"),
    "gambatte": ("GPL-2.0", "https://github.com/libretro/gambatte-libretro"),
    "mgba": ("MPL-2.0", "https://github.com/libretro/mgba"),
    "snes9x": ("snes9x licence (non-commercial)", "https://github.com/libretro/snes9x"),
    "genesis_plus_gx": ("Genesis Plus GX licence (non-commercial)", "https://github.com/libretro/Genesis-Plus-GX"),
    "melondsds": ("GPL-3.0", "https://github.com/JesseTG/melonds-ds"),
    "mupen64plus_next": ("GPL-2.0", "https://github.com/libretro/mupen64plus-libretro-nx"),
}
# Another name on Android: for the OpenGL ES 3 of its phones.
ANDROID = {"mupen64plus_next": "mupen64plus_next_gles3"}
# Builds that carry no commit: their builds of the same night are taken as one.
NO_COMMIT = {"melondsds"}
# The version a core carries, as libretro builds write it: its own version,
# then the commit ("1.63 af870e0", "v1.7.4 51348f6", "(SVN) fb919fb",
# "0.11-199-0756cfb").
VERSION = re.compile(rb"\x00((?:\(SVN\)|[vV]?[0-9][0-9A-Za-z._+~-]*?)(?: |-g?)([0-9a-f]{7,40}))\x00")


def fetch(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "maOS"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as out:
        while chunk := r.read(1 << 16):
            out.write(chunk)


def version(zip_path):
    """The version written in the core, read from the .so inside the zip."""
    import zipfile
    with zipfile.ZipFile(zip_path) as z:
        so = [n for n in z.namelist() if n.endswith(".so")]
        if len(so) != 1:
            raise SystemExit(f"{zip_path.name}: {len(so)} .so files inside")
        data = z.read(so[0])
    found = {(m.group(1).decode(), m.group(2).decode()) for m in VERSION.finditer(data)}
    if len(found) != 1:
        raise SystemExit(f"{zip_path.name}: no single version inside ({sorted(found)})")
    return found.pop()   # (version, commit)


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    work = pathlib.Path(sys.argv[1])
    work.mkdir(parents=True, exist_ok=True)
    release = "cores-" + datetime.date.today().isoformat()
    cores, wanted = {}, CORES
    if "--add" in sys.argv:
        kept = json.loads(LIST.read_text(encoding="utf-8"))
        release, cores = kept["release"], kept["cores"]
        wanted = {c: CORES[c] for c in sys.argv[sys.argv.index("--add") + 1:]}
    for core, (licence, source) in wanted.items():
        files, versions = {}, {}
        for abi, url in ABIS.items():
            address = url.format(core=ANDROID.get(core, core) if "android" in url else core)
            name = f"{abi}-{address.rsplit('/', 1)[1]}"
            dest = work / name
            fetch(address, dest)
            data = dest.read_bytes()
            versions[abi] = None if core in NO_COMMIT else version(dest)
            files[abi] = {"file": name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        if len(set(versions.values())) != 1:
            raise SystemExit(f"{core}: the builds disagree {versions}")
        if core in NO_COMMIT:
            v, tree = f"nightly {datetime.date.today().isoformat()} (no commit inside)", source
        else:
            v, commit = versions["arm64-v8a"]
            tree = f"{source}/tree/{commit}"
        cores[core] = {"version": v, "licence": licence, "source": tree, "files": files}
        print(f"{core}: {v}")
    LIST.write_text(json.dumps({"release": release, "repo": REPO, "cores": cores}, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {LIST.relative_to(ROOT)} ({release})")
    if "--publish" in sys.argv:
        notes = work / "NOTES.md"
        notes.write_text(
            "The emulators (libretro cores) maOS uses, pinned: tools/cores/cores.json.\n"
            "Copies of libretro's nightly builds, unchanged; each core's licence and source:\n\n"
            + "".join(f"- {c}: {e['version']}, {e['licence']}, source {e['source']}\n" for c, e in cores.items()),
            encoding="utf-8")
        assets = [str(work / f["file"]) for e in cores.values() for f in e["files"].values()]
        subprocess.run(["gh", "release", "create", release, "--repo", REPO, "--title", release,
                        "--notes-file", str(notes), "--latest=false", *assets], check=True)


if __name__ == "__main__":
    main()
