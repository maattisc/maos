# maOS on the Dock (design, not built yet)

Status: agreed with the owner (2026-12-24), nothing built. Decision entry:
`docs/DECISIONS.md`, "maOS on the Dock". It comes after "The whole console
on the TV" (`docs/DOCK.md`, scrcpy), which stays as the fallback until this
is done.

**Since Dock 0.6.0 the Dock is also a console of its own** when no portable is
on it (`docs/DECISIONS.md`, "The Dock is a console of its own"). What follows is
about the portable shown on the TV (Diffusion): there, the Dock still keeps
nothing of the portable's.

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

## The Dock's shell (built: step 3, the Dock's half)

`dock/maos-dock.py`, with `dock/bridge.js` and `dock/bridge.json`:

- **The link** (port 8472, on the direct network): the console connects; both
  prove they hold the key shared at pairing (HMAC over two random numbers),
  and the link's version must match. Then one JSON object per line: the
  console's interface (a zip), the Dock's calls and their answers, the
  console's files asked by the page, the console's events, the pad mode.
  The messages are listed at the top of `maos-dock.py`.
- **The page** (`http://127.0.0.1:8480/`, the kiosk's only): the console's
  interface, with `dock/bridge.js` loaded first. It makes `window.MaOS` from
  `dock/bridge.json` (made from `docs/BRIDGE.md` by `bridge-check.py
  --write`, checked in CI): each method is a synchronous request to the
  shell. The events come by one stream (`/events`).
- **The answers**: the console's methods go to the console with an empty
  key, which the console fills with its own; the screen's are the shell's
  (`getPlace` is `dock`); the hand's get a still answer. Only the console's
  and the controller's events reach the page, never the console's screen's.
- **The console's storage**: the interface keeps its profiles and settings
  in its page's storage (`localStorage`). That is the console's data too: on
  the Dock, the interface reads it from the console once (`getStorage`) and
  writes each change back (`setStorage`); the Dock's own storage is never
  used.
- **The console's files** (covers, app icons, the family's pictures):
  `/files/...`, asked of the console and kept in memory only.
- **Guarded**: the bridge answers only requests to the kiosk's own name
  (`127.0.0.1:8480`, so another name pointed at the machine cannot use it)
  that carry the page's key, which apps never get.
- **Before the console, and after it leaves**: "En attente de la
  console", under the logo and the name drawn as on the console. The interface comes as soon as the
  console gives it, and goes with it.
- **Tested** by `tools/ci/dock-test.mjs` (CI job "maOS on the Dock"): the
  shell, a made-up console (`tools/ci/dock-fake-console.py`) and the
  interface in Chromium; 19 checks.
- **Not yet**: apps.

## Apps on the Dock (built: step 6; UI 0.9.97, shell 0.4.83, Dock 0.5.0)

An app carried in its package (`.mapp` with `"start"`, docs/PACKAGES.md),
opened on the TV:

- **Its own origin, as on the console.** The console serves it at
  `https://<id>.apps.maos.invalid/`; the Dock at
  `http://<id>.apps.localhost:8480/` (Chromium keeps every `*.localhost` on
  the machine, and counts it as a secure page). The interface asks the
  page's `window.maosAppOrigin(id)` (given by the Dock's `bridge.js`) for it.
- **Its files come from the console** over the link (`read` of kind `app`, a
  megabyte at a time, 64 MB a file at most), checked on both sides
  (`AppPackages.webFile`: its id, a path inside its `web/` folder). The small
  ones (2 MB or less, 64 MB in all) stay in memory while the console is on
  the Dock; nothing is written to the Dock's disk.
- **Apart from the interface**: on its address, the Dock serves that app's
  files and nothing else: no bridge (403), no events, no console file; the
  interface's page and key are another origin.
- **The controller**: as on the console (`setAppPad`, `maosAppPad`, the
  messages of docs/CONTROLLERS.md, "In apps"): the console sends the
  buttons, the page gives them to the app.
- **Web apps** (an address, `"url"`) open as they are, through the console:
  its direct network also passes the Dock on to the Wi-Fi the console is on
  (Android's own sharing; `tools/dock/install-dock.sh` lets the Dock use it).
  Without Wi-Fi on the console, maOS says so instead of opening them. The
  Dock itself still needs neither the Internet nor the server.
- Tested in CI (`dock-test.mjs --console java`): an app made for the test
  opened from the console's packages, a button from the console reaching it,
  a file of 3 MB whole, the app reaching neither the key nor the bridge nor
  the interface's address, a path leaving its folder and an unknown app
  refused.

## Games on the Dock (built: step 5; UI 0.9.95, shell 0.4.81, Dock 0.4.0)

A game started on the TV (`playGame`, answered by the Dock):

1. **The console gives its pieces**, a megabyte at a time over the link
   (`read`): the pinned core for the Dock (its zip, checked by its SHA-256,
   then kept on the Dock: it is nobody's), the game, and the profile's two
   saves when it has them. The TV shows "Préparation du jeu…" and how far.
   The console fetches the Dock's cores itself (the Dock has no Internet):
   all of them, as soon as it is on the Dock, else when one is asked.
2. **The player starts** (`maos-play.py`) over the page, the game and its
   saves in a temporary folder in memory; the console sends every button
   (pad mode `game`), and the Dock gives them to the player only.
3. **Home pauses** (as on the console): the player keeps its picture
   (`frame`, a BMP) and hides; the page shows the console's own pause menu
   (Reprendre, Sauvegarder la partie, Reprendre la sauvegarde, Quitter le
   jeu), **drawn as the console draws it** (`GameActivity.openPause`): the
   game frozen behind, dimmed the same; the same light card, colours, sizes
   (the console's dp as the same share of the screen's height) and font; the
   console's 3 dp line on the chosen choice; "Partie sauvegardée" as
   Android's short notice, then the menu again from its first choice.
   Navigated with the controller; back resumes. Two drawings of one menu: a
   change to the console's goes to the TV's too (`ui/css/maos.css`,
   "dockgame").
4. **Every save goes back at once** (`put`): the game's own save each time
   the player writes it (every 30 s while it changes, and at the end), the
   pause menu's when it is made. The console writes it into the profile's
   saves folder, the same files as its own games, and sends it on to the
   server as usual.
5. **At the end**, the TV is back on maOS and the temporary folder is gone:
   the Dock keeps nothing of the game.

- **Leaving mid-game** (the console taken away): the game ends; what it
  saved last is kept on the Dock and given at the next link ("Saves", below).
- Names are checked on both sides (`Games.safeName`); the console answers
  only for its games, its saves and the Dock's cores, never another file.
- **New in the bridge**: the kind **dock** (the Dock's shell only):
  `gameMenu(key, action)` and the event `maosDockGame`. `bridge-check.py`
  checks them against `maos-dock.py`.
- Tested in CI (`dock-test.mjs --console java`): with `DockLink.java` and
  the pinned fceumm for x86-64, a game made for the test started from the
  page, a button from the console reaching it, Home and the TV's menu, the
  pause menu's save and the game's own save back in the console's folder,
  nothing left on the Dock, the core kept; a name leaving the folder refused.
- **To check on the Kubb**: the player's window over the kiosk's, and the
  page back in front when it hides (its compositor: cage shows the newest
  window; another may be needed).

### Saves (Dock 0.5.7, `dock/saves.py`)

No save is lost, and none is put over a newer one:

- A save the console was not there to take is kept on the Dock
  (`~/.local/share/maos-dock/owed`) with the mark (SHA-256) of the console's
  save it grew from. At the next link it is given **only if the console still
  has that very save**. Played on the console meanwhile: the console's stays,
  the Dock's is put aside (`.../kept`), never erased.
- A save the console **cannot read** is not "no save": the game does not
  start, rather than start from nothing and write over it.
- Written whole or not at all, on both sides (a temporary file, synced, then
  renamed).
- What may still be lost: the last seconds, if the power goes before the game
  or the emulator has written its save.
- Checked by `tools/ci/dock-saves-test.py`, which provokes each case.

## GameCube (Dock 0.5.7; the console 0.4.86, UI 0.9.99, server 26)

A GameCube game (`.rvz`, `.iso`) is in the Bibliothèque like any other, on the
server, then installed on the console, marked **"Jouable sur Dock"**: the
phone is too slow for it. On the TV, the Dock plays it in Dolphin (`dolphin-emu`,
from Debian: `sudo apt install dolphin-emu`), by `dock/dolphin.py`.

- **The game**: a disc is up to 1.4 GB, the direct network gives about 4 MB/s
  (measured, 2.4 GHz). The first launch copies it to the Dock, saying how far;
  Home stops the copy, which goes on from there next time. The copy stays
  (rule 2 allows a game) as long as the console has the game.
- **The save**: the profile's memory card, on the console as `<game>.srm`: a
  zip of its `.gci` files. In Dolphin only for the time of the game; sent
  back within seconds of each time the game writes on it. A Dock stopped
  mid-game finds it again at its next start.
- **The controllers** (`dock/pads.py`): one named pipe each, up to four.
- **The pause menu**: Dolphin is stopped where it is and its window put away
  (`dock/xwindow.py`). No save states: the game's own saves only.

## The player (built: step 5, first part; Dock 0.3.0)

`dock/maos-play.py`, the counterpart of LibretroDroid on the console: a small
libretro frontend in Python 3 (standard library) with the system's SDL2
(`libsdl2-2.0-0`) through ctypes, software video only.

- **The same as the console**: the pinned cores (their x86-64 builds), the
  same saves byte for byte (the game's SRAM as `.srm`, the pause menu's
  state as `.state`), the same buttons by the same names (AppPad's), placed
  as on the console (bottom B, right A, left Y, top X).
- **Driven by the Dock's shell**, one line each way on its standard input
  and output: `pad <player> <button> <1|0>`, `pause`, `resume`, `save`,
  `save-state`, `load-state`, `quit`; it answers `ready`, `saved`,
  `state-saved`... While paused, the controller is the menu's: no button
  reaches the game.
- **Saves** are written whole or not at all (a `.new` file, then renamed),
  at the end, and every 30 s while the game's own save changes.
- The Dock's keyboard plays as player 1 (Escape: the pause menu). Controllers
  come by the shell only (`docs/CONTROLLERS.md`, "Players").
- Shipped in the APK with the rest of `dock/`, so the console brings it.
- **Tested in CI** (`tools/ci/play-test.py`, no screen): the pinned fceumm
  for x86-64 (its SHA-256 checked) with a tiny game made for the test
  (`tools/ci/make-test-nes.py`, nobody's game): its picture, the console's
  button reaching it, its save written and read back, the pause menu's save
  and load, no button while paused.

## The Dock updated by the console (built: step 4, shell 0.4.79, Dock 0.2.0)

- **The interface** comes at every arrival already (step 3): the Dock never
  keeps one.
- **The Dock's shell**: the APK carries `dock/` (`assets/dock/`). The Dock's
  hello says its version; when the console's copy is newer, the console says
  so in its own hello and, once both have proved the key, gives the shell
  (a zip and its SHA-256) instead of the interface. The Dock checks it (only
  its own kind of files, flat; `maos-dock.py` must read as Python), replaces
  its files one by one, and stops with code 3; its service starts it again,
  and the console links to it a few seconds later. A Dock that refuses is not
  asked twice by the same console run. This exchange never changes, whatever
  the link's version, so any Dock can be brought up to date.
- **Trust**: only a console that holds the key can update the Dock, and the
  Dock runs what it gives: the key is the whole boundary, which is why it
  stays root-only on the console (`dock.cfg`) and `chmod 600` on the Dock.
- **First install**: by hand once (`dock/` copied, `maos-dock.service`);
  after that, the console keeps it up to date. Nothing on the Dock reaches
  the Internet.
- Tested in CI: an older Dock taken to the console's shell, started again
  and linked, not updated twice; a shell with a file outside the folder, or
  one that does not read, refused while the Dock goes on.

## The two screens (built: step 7, UI 0.9.94, shell 0.4.78)

- **On the TV** (`M.place` is `dock`): no Diffusion, no sleep button, no
  brightness or sleep in Écran et son, no Redémarrer/Éteindre, no
  Maintenance. The TV keeps its own screen; the console keeps its own kiosk.
- **On the console**, once linked (`maosDocked(true)`, or `isDocked()` when
  the page loads again): a black "Diffusion" screen above everything,
  dimmed. Its screen stays on (UI 0.9.98): Android gives an app no button of
  the controller while the screen is off. If the power button turns it off, the network,
  the link and the controller's power stay (`Dock.screenOff`,
  `PadPower.screenOff` skipped while docked). The direct network keeps the
  CPU awake as before (its wake lock). Android closes the connections of an
  app off the screen for 5 s, unless it is exempt from battery saving: maOS
  is (`SystemSetup`, shell 0.4.85). A screen that goes off while the Dock is
  being joined (the lock screen left alone, 10 s) does not stop it
  (`Dock.joining`).
- **Leaving**: "Arrêter" (`leaveDock`; on the TV in the Diffusion app, on
  the console after a touch) takes the network down.
- **Going there**: only "Diffuser", on the Dock's row of the Diffusion page
  (`joinDock`, shell 0.4.89). An app open on the console is closed: it would
  play on, unseen. Taking the console away does the same by itself (the Dock leaves its
  network after a few seconds). Either way, maOS's page loads again in hand.

## The console's half (built: step 3, shell 0.4.77)

`android/.../DockLink.java`, plain Java and org.json (no Android), so that the
same code runs on a PC in CI against the Dock's shell
(`tools/ci/java/.../DockLinkProbe.java`, `dock-test.mjs --console java`):

- **When**: `Dock.java` sees the Dock on the direct network (its station),
  reads the Dock's address there (`ip neigh`), and the link connects to it,
  port 8472. The Dock never calls the console. When the network goes down,
  the link goes with it.
- **The key**: `KEY=` in `/data/adb/maos/dock.cfg` (root only), hex, the same
  as the Dock's `~/dock/link.key`. Without it, the Dock shows the picture
  (scrcpy) as before.
- **What it gives**: the interface the console runs (its update, or the
  APK's), as a zip; then answers. Only the console's methods of
  `docs/BRIDGE.md` are called (the APK carries `dock/bridge.json`), with the
  console's own key put in the key's place: a Dock asking for anything else
  (power, Diffusion) gets nothing. Files only from `art/`, `server-art/`,
  `apps/`, `members/avatars/` and `old-art/`, 8 MB at most each.
- **Events**: every event of maOS goes through one place,
  `MainActivity.emit`. While linked, the console's events also go to the
  Dock, and the controller's (`maosPad`, `maosAppPad`, `maosBack`) go to the
  Dock **only**: maOS's own page does not move meanwhile. The Dock's page says
  which buttons it wants (`setAppPad`, the link's `pad`).
- **Back in hand**: maOS's page loads again, to read its storage as the
  Dock left it.
- **On the Dock**: `dock/maos-dock.service` (a user service) starts the
  shell; the kiosk shows `http://127.0.0.1:8480/`. To make the key, on the
  Dock: `head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > ~/dock/link.key`
  (then `chmod 600`), and the same text after `KEY=` in the console's
  `dock.cfg`.

## On the console while it is on the Dock

- Its screen is black, dimmed but on; a touch shows "Diffusion" and a button
  "Arrêter" for 5 s (also when it goes on the Dock). On the TV, the Diffusion
  app has the same button.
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
2. Pin the cores (both shells) (done: `tools/cores/`, release
   `cores-2026-12-24`, shell 0.4.75).
3. The link and the Dock's shell: the console's interface on the TV, its
   real profiles, navigated with the controller. Measure a call's time.
   **Built, both halves** ("The Dock's shell" and "The console's half"
   below), tested in CI on a PC; still to try with the real console and the
   Kubb, and to measure a call's time there (`/state`, "calls"). Setting
   the Kubb up and trying it: `docs/KUBB.md`.
4. The Dock updated by the console (interface, shell, cores).
   **Built** for the interface and the shell ("The Dock updated by the
   console" below); the cores come with games (step 5).
5. Games on the Dock: start, saves back, leaving mid-game; the pause menu.
   **Built** ("The player" and "Games on the Dock" below); still to try on
   the Kubb with a real screen.
6. Apps carried in their package.
   **Built** ("Apps on the Dock" below).
7. The console's side: "Diffusion", the controller kept on, leaving.
   **Built** ("The two screens" below); still to try on the console.
8. CI: the Dock's shell and the interface tested together in Chromium, with
   real cores (it all runs on Linux). **Done** (`dock-test.mjs`,
   `play-test.py`).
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
- ~~The program around the cores on Linux (step 5).~~ maOS's own small
  player (`dock/maos-play.py`), chosen over RetroArch so that the TV has the
  same thing as the console: same cores, same saves, maOS's pause menu.
- A second controller: plugged into the Dock, or always through a console.
