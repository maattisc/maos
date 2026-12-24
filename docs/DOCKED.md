# maOS on the Dock (design, not built yet)

Status: agreed with the owner (2026-12-24), nothing built. Decision entry:
`docs/DECISIONS.md`, "maOS on the Dock". It comes after "The whole console
on the TV" (`docs/DOCK.md`, scrcpy), which stays as the fallback until this
is done.

## In one sentence

Put down near a TV, the console lends its screen to the Dock: the Dock runs
**the same maOS** (its interface and its games) at the TV's size, and only
the controller's buttons and small questions to the console cross the
direct link. **No video is sent.**

## Why

- Sending the screen as video costs picture (1024×472 at most: the phone's
  encoder), delay (encoding, Wi-Fi, decoding) and the console's battery.
- maOS's interface is a web page (`ui/`), and its games run on libretro
  cores, which also exist for PCs. A Dock with a little power can run both
  itself: a sharp picture, no delay from video, the console's battery spared.
- The device chosen for it: the **Kubb** mini PC at home (model to note,
  `docs/DOCK.md`, "The device"). Any x86-64 PC that can run Linux and
  Chromium would do.

## The four rules

### 1. One interface, two shells

- The interface (`ui/`) talks to its shell through **the bridge**:
  `window.MaOS` (63 methods today) and the events the shell sends to the
  page (`window.maos…`, 18 today).
- The Dock has its own shell, on Linux, which offers **the same bridge**.
  The interface does not know where it runs. **There is no TV version of the
  interface.**
- So the bridge is written down first, in `docs/BRIDGE.md`: each method and
  event, its arguments and answer, and its kind (below). Both shells keep to
  it, and a check in CI compares the Android shell's `@JavascriptInterface`
  methods with that list.
- The only addition: `getPlace()`, `hand` or `dock`, for the few things the
  interface shows differently (no Diffusion page and no brightness on the
  TV).

### 2. The console owns everything, the Dock borrows

Every bridge method is of one kind:

| Kind | Who answers | Examples |
|---|---|---|
| **The console's** | The console, asked over the link | profiles, config, library, saves, family, battery, Wi-Fi, backup, codes, vibrate |
| **The screen's** | Whoever shows the interface | launch a game, open an app, the app's pad mode, volume, restart the interface, ready |
| **Not on the Dock** | Hidden by the interface (`getPlace()`) | Diffusion (Miracast), brightness, charge limit, root, power |

- **Forwarding is generic**: one message for all the console's methods
  (`call`, method, arguments → answer) and one for its events. A method added
  to the console works on the Dock with nothing more.
- The bridge is synchronous (a call returns its answer). The Dock's page
  makes its calls to its own shell on the same machine (a synchronous
  request to `localhost`), which forwards them over the link: a few
  milliseconds on the direct network. To confirm by a first test (step 3).
- **The Dock keeps nothing of the family.** What it borrows (profiles,
  photos, the library's list) stays in memory and is gone when the console
  leaves. It never talks to the server.
- Games and box art may stay in a cache on the Dock (by their hash): they
  are not the family's data. Never profiles, photos or saves.

### 3. A save is never in two places

- At a game's start, the console sends the game (unless the Dock has it
  already) and its save. On quit, the save goes back to the console
  **before** the interface comes back; the console then sends it to the
  server as it does today.
- If the link breaks during a game, the Dock keeps the save until it can
  give it back, then deletes it.
- **One list of cores and their versions**, in the repository, followed by
  both shells: in-game saves (SRAM) then stay readable on both:
  `tools/cores/cores.json` (see `docs/EMULATORS.md`, "Pinned cores"). Save
  states may not cross from one core
  build to another; they stay on the device that made them until tested.

### 4. What exists is used again

- **Buttons**: the controller stays on the console, and `Pads.java` stays
  the only place that reads it. The Dock tells the console which mode it is
  in (menus, game, an app's mode), as an app does with `setAppPad` today;
  the console sends what it already makes for that mode (menu words, or
  player, button, pressed).
- **Apps**: the Dock serves apps carried in their package the way the
  console does, each from its own origin (`http://<id>.apps.localhost:…`,
  which Chromium keeps on the machine), with the same separation from the
  interface's key.
- **The console brings the Dock's software.** At each arrival, the console
  gives the Dock its own interface, the Dock's shell of the same release and
  the pinned cores for x86-64, each checked by its SHA-256. The Dock is a
  bare Linux, a Chromium kiosk and a small starter, and **never needs the
  Internet**: the console updates it.
- **The link**: the direct network of "The Dock needs no network" (BLE, then
  Wi-Fi), with a key shared once at pairing (`dock.cfg`), so neither side
  talks to a device that is not its own.
- **The shell** is written in Python 3, standard library only, like the
  server, in `dock/`. Games run with the same libretro cores; the program
  around them (RetroArch run without its menu, or a small frontend of
  maOS's) is chosen at step 5. The pause menu keeps maOS's look.

## On the console while it is on the Dock

- Its screen says "Sur la télé", dimmed; a button "Reprendre en main".
- The controller stays powered: being on the Dock counts as awake for
  `PadPower` (USB controllers sleep with the screen today).
- **Leaving the Dock** (the button, the link lost, or the TV unplugged): a
  game is saved (in-game save) and stops; the save comes back; the console's
  own screen comes back at home. Going on with the same game in hand is for
  later (save states, rule 3).

## Versions

The link carries a version number. A Dock older than the console is updated
by it (rule 4); a console older than the Dock says "Mettre à jour la
console" and falls back to the picture (scrcpy).

## Steps

1. `docs/BRIDGE.md`: every method and event, its kind; the CI check (done).
2. Pin the cores (both shells): the list and the console's side done
   (`tools/cores/`, shell 0.4.75); the first release comes from the "Pin the
   cores" workflow.
3. The link and the Dock's shell: the console's interface on the TV, its
   real profiles, navigated with the controller. Measure a call's time.
4. The Dock updated by the console (interface, shell, cores).
5. Games on the Dock: start, saves back, leaving mid-game; the pause menu.
6. Apps carried in their package.
7. The console's side: "Sur la télé", the controller kept on, leaving.
8. CI: the Dock's shell and the interface tested together in Chromium, with
   real cores (it all runs on Linux).
9. Then decide whether scrcpy stays as the fallback.

## What it avoids

- A second interface for the TV.
- The family's data copied onto the Dock.
- A case per method in the link.
- The Dock needing the Internet or the server.

## Open questions

- The Kubb's model (how far up the consoles go: N64, GameCube, PS2...).
- HDMI-CEC: PCs seldom have it; a USB-CEC adapter (Pulse-Eight), or the TV
  turned on by hand.
- The program around the cores on Linux (step 5).
- A second controller: plugged into the Dock, or always through a console.
