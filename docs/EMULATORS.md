# Emulators built into maOS

Retro games run in maOS itself, with the libretro cores embedded: on the
portable console through LibretroDroid (GPL-3.0, the library behind the Lemuroid
app), on the Kubb through its own player (`docs/KUBB.md`, "Games"; Ocarina of Time
apart). Why:
docs/DECISIONS.md, "Emulators built into maOS".

## Pieces

| Piece | What | Ours or reused |
|---|---|---|
| Emulation, video (OpenGL), audio, input plumbing | LibretroDroid 0.14.0: `GLRetroView` (a `GLSurfaceView`) given a core, a game, a saves folder | reused (`tools/fetch-libs.ps1` → `android/libs/`) |
| Cores | libretro's own Android builds (`fceumm`, `gambatte`, `mgba`, `snes9x`, `genesis_plus_gx`, `melondsds`, and `mupen64plus_next` on the Kubb), pinned by maOS (below), downloaded by the console into its private storage (`files/cores`, loaded from there: allowed on Android 10) | reused |
| Game screen | `GameActivity`: the `GLRetroView` full screen, landscape, maOS's touch controls over it, pause menu (resume, save, quit) in maOS's look | **ours** |
| Touch controls | drawn by maOS (native view, low latency), per platform layout | **ours** |
| Saves | per profile: in-game saves (SRAM) and save states, in maOS's folder | **ours** |
| Games folder | `Android/data/com.maos.launcher/files/` (`roms/`, `art/`, `saves/`): needs no permission on Android 10, visible over a USB cable (file transfer) | **ours** |
| Core downloads | `Cores`: the pinned ones, once each | **ours** |

## Pinned cores

libretro rebuilds its cores every night at the same address, so maOS keeps
its own copy and the two consoles run the same build:

- `tools/cores/cores.json`: for each core, its version (the commit libretro
  writes in it), licence, source, and one file for the portable console
  (`arm64-v8a`) and one for the Kubb (`x86_64-linux`), each with its SHA-256. The APK carries it as `assets/cores.json`.
- The files are in a GitHub release of this repository, `cores-<date>`:
  libretro's zips, unchanged. The release notes give each core's licence and
  source (GPL-2.0, GPL-3.0, MPL-2.0; snes9x and Genesis Plus GX allow free
  copies, not selling them).
- One more core: `pin-cores.py <work dir> --add <core>`, then `gh release upload`
  its files to the same release. The others stay as they are.
- To pin again: Actions, "Pin the cores", Run. It runs
  `tools/cores/pin-cores.py`, which refuses a core whose two builds carry
  different versions, publishes the release and pushes the new list on the
  branch `pin/cores-<date>`, to merge by a pull request. The merge publishes a
  new shell.
- On the console (`Cores.java`, shell 0.4.75+): a missing core comes from the
  pinned release and must match its SHA-256. A core not in the list, or a
  pinned copy that cannot be fetched, comes from libretro's nightly builds as
  before. **A core already on the console is kept**, so its save states keep
  working.

## Build (no Gradle)

`build.ps1` adds the libraries: their `classes.jar` on the `javac` classpath
and into `d8`; LibretroDroid's `jni/<abi>/liblibretrodroid.so` into the APK
(`lib/arm64-v8a`); the Lifecycle
AAR's resource (`view_tree_lifecycle_owner`) linked with `--extra-packages`.
`GLRetroView` observes a `LifecycleOwner`: `GameActivity` keeps its own
`LifecycleRegistry` (maOS's activities are plain `Activity`s).
