# The bridge: how the interface talks to its shell

maOS's interface (`ui/`, a web page) asks its shell for everything it cannot
do itself: games, saves, Wi-Fi, the server, controllers. This page is the
list, kept the same by every shell:

- the **Android shell**, on the console (`android/`, `MainActivity.Bridge`);
- the **Kubb's shell** (`dock/`, `docs/KUBB.md`), which reads this list as
  `dock/bridge.json`.

The list is checked in CI (`tools/ci/bridge-check.py`). A method or event
added to a shell and not written here fails the build, and so does a call
from the interface to a method that is not here, or one of kind **both** that
the Kubb does not answer.

## How it works

- **Methods**: `window.MaOS.<method>(...)`, synchronous: the call returns
  its answer. Answers are numbers, booleans, or text (often JSON as text).
- **The key**: methods that change something take `key` first, the
  `window.maosKey` the shell gives the maOS page only (on Android, pages from
  `file://`). A wrong key does nothing. An app's page never has it.
- **Events**: the shell calls functions the page defines, `window.maos…(…)`,
  when something happens (a download's progress, a controller's button).
  The page may leave one undefined: the shell checks first.

## Kinds

| Kind | Who has it |
|---|---|
| **both** | The two consoles |
| **hand** | The portable console only (its phone); the Kubb answers nothing |
| **dock** | The Kubb only (a game on the TV, its pause menu, its controllers) |

## Methods

### Battery, sound, light

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `getBattery` | → JSON `{"level": 0-100, "charging": bool}` | both | The console's battery |
| `vibrate` | `ms` | hand | Vibrates the console |
| `getVolume` | → 0-100 | both | Media volume |
| `setVolume` | `key, percent` → bool | both | Sets it (no Android panel) |
| `setBrightness` | `key, value` (0.0-1.0); older interfaces: `value` alone | hand | The screen's brightness |
| `getSystemBrightness` | → 0.0-1.0 | hand | The phone's own brightness (the slider's start) |
| `getChargeLimit` | → %, 0 = off, -1 = none | both | Battery charge limit |
| `setChargeLimit` | `key, percent` → bool | hand | Sets it |

### The interface and its updates

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `ready` | | both | The page started: a new interface on trial is kept |
| `restartUi` | | both | Reloads the interface (a new version) |
| `getPlace` | → `hand` or `dock` | both | Where the interface runs: the portable console, or the Kubb |
| `getShellVersion` | → text | both | This shell's version, shown next to the interface's |
| `checkForUpdate` | | both | Looks for a new release; progress as `maosUpdateEvent` |
| `getUpdateStatus` | → JSON `{"state", "version", "message"}` | both | The last update's state |
| `setAppOpen` | `key, open` | both | An app is open: nothing restarts maOS meanwhile |
| `setAppPad` | `key, mode` (`""`, `menu`, `game`) | both | The open app takes the controller (`docs/CONTROLLERS.md`, "In apps") |

### Wi-Fi

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `getWifiLevel` | → 0 (none) to 3 | both | Signal, for the status bar |
| `isWifiAvailable` | → bool | both | maOS can scan and join networks itself |
| `getWifiStatus` | → JSON `{"enabled", "connected", "ssid", "level", "connecting"}` (Kubb: `wired`, on by its cable) | both | The Wi-Fi now |
| `scanWifi` | → JSON list | both | Last results; fresh ones as `maosWifiEvent` |
| `connectWifi` | `key, ssid, password` → bool | both | Joins a network (empty password: open, or kept: `known` in the Kubb's list) |
| `disconnectWifi` | `key` → bool | both | Leaves it |

### Games and saves

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `listGames` | → JSON | both | The games on the console |
| `getSpace` | → JSON | both | `{"games", "free", "total"}`: what the games take on its disk, what is left, in bytes (shell 0.4.97+, Dock 0.7.1+) |
| `launchGame` | `key, core, rom, profile` → `ok`, `no-rom`, `denied` | both | Starts a game with the profile's saves |
| `playGame` | `key, core, rom, profile, name` → as above | both | The same, with the name for the pause menu |
| `getStorage` | `key` → JSON `{name: value}` | dock | The interface's own storage (`localStorage` on the portable console): profiles, settings |
| `setStorage` | `key, name, value` (`null`: removes it) → bool | dock | Writes one entry of it |
| `gameMenu` | `key, action` → bool | dock | The TV's pause menu: `resume`, `save`, `load` (the pause menu's save), `quit` |
| `listSaves` | `profile` → JSON | both | A profile's saves |
| `deleteSave` | `key, profile, path` → bool | both | Deletes one |
| `chooseSave` | `key, profile, rom, version, from` | both | The save to go on with, of those of `maosSaveChoice` (shell 0.4.93+) |
| `hasGame` | `file` → bool | both | A downloadable game's file is there |
| `downloadGame` | `key, id, url, file, sha256` → bool | both | Downloads a free game; progress as `maosDownloadEvent` |
| `deleteGame` | `key, file` → bool | both | Removes a downloaded game |

### Apps

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `listApps` | → JSON | both | The console's apps, from their packages |
| `deleteApp` | `key, id` → bool | both | Removes one |
| `getConfig` | → text (`config.json`, or `""`) | both | The console's configuration, written by hand |

### The family's server

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `getServer` | → JSON | both | The server this console is linked to (never its key) |
| `scanServer` | `key` | hand | The camera reads the server's QR code; result as `maosServerEvent` |
| `linkServer` | `key, address` → bool | dock | Links the Kubb, from the TV: `maosServerEvent` with `"ask": {"code", "svg", "url"}` (the QR code maOS Admin opens), then `"paired"` or `"pairError"` (Dock 0.6.0+) |
| `backupNow` | `key` | both | Sends the saves now |
| `restoreSaves` | `key` | both | Brings back the saves the console lacks (and the profiles, by event) |
| `setServerProfiles` | `key, json` | both | The profiles, kept on the server |
| `serverLibrary` | `key` → bool | both | The server's games and apps, as `maosLibraryEvent` |
| `installFromServer` | `key, id, file` → bool | both | Installs one; progress as `maosDownloadEvent` |
| `listLockedPacks` | → JSON | both | Packs shown with a padlock |
| `activateCode` | `key, code` | both | A pack's code; the answer as `maosCodeEvent` |
| `getFamily` | `key` → JSON (`{}` without a server) | both | Members, unlocks, avatars (`docs/MEMBERS.md`) |
| `refreshFamily` | `key` | both | Asks the server now; `maosServerEvent {"family": true}` if it changed |
| `setMemberAvatar` | `key, member, avatar` | both | A member wears an avatar (`""`: none) |

### Controllers

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `listControllers` | → JSON | both | Connected, paired and found controllers. On the Kubb, also `players`: `id`, `name`, `player`, `battery`, `charging` |
| `searchControllers` | `key` → bool | both | Looks for Bluetooth controllers (30 s) |
| `pairController` | `key, address` → bool | both | Pairs one |
| `disconnectController` | `key, address` → bool | dock | Turns off a controller paired with the Kubb, still paired (Dock 0.5.9+) |
| `forgetController` | `key, address` → bool | both | Forgets one |
| `startRemotePad` | `key` → bool | hand | This console becomes a Bluetooth controller of the other one (shell 0.4.94+); its state as `maosRemotePad` |
| `stopRemotePad` | `key` → bool | hand | It is a console again |
| `movePlayer` | `key, id` → bool | dock | A controller changes places with the player before it (not during a game) |

### System

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `isRooted` | → bool | both | The console is rooted |
| `getRootState` | → `ok`, `denied`, `lost`, `none`, `checking` | both | Root still working |
| `power` | `key, what` (`off`, `reboot`, `screen`) → bool | both | Shuts down, restarts, or sleeps |
| `powerOptions` | → JSON `{"screen", "reboot", "off"}` | both | What this console can do |
| `isKioskAvailable` | → bool | both | maOS can lock the phone (device owner) |
| `isKioskPaused` | → bool | both | Maintenance is on |
| `pauseKiosk` | `key` | hand | Maintenance: unlocks the phone, opens Android's settings |
| `resumeKiosk` | `key` | hand | Ends maintenance |

## Events

| Event | Arguments | Kind | When |
|---|---|---|---|
| `maosPad` | `word` (`up`, `ok`, `back`, `home`…) | both | The controller, in menus (`docs/CONTROLLERS.md`) |
| `maosAppPad` | `player, button, pressed` | both | The controller, in an app or game that took it. |
| `maosAppAxes` | `player, lx, ly, rx, ry, l2, r2` | dock | The sticks (-100 to 100, right and down positive) and triggers (0 to 100), for the GameCube's games; never sent to the page |
| `maosBack` | | both | Android's back button |
| `maosScreenOff` | | both | The screen went off (the lock screen comes) |
| `maosScreenOn` | | both | It came back on |
| `maosVolumeEvent` | `percent` | both | The volume changed |
| `maosUpdateEvent` | JSON | both | An update's progress |
| `maosServerEvent` | JSON | both | The server: linked, backup done, profiles, family. A backup's end: `"sent"`, how many saves made here the server now has; after a game, `"waiting"`: one is not there yet |
| `maosSaveChoice` | JSON | both | A game's save moved on on two consoles: `{"rom", "from", "versions"}`; then the choice's answer, `{"rom", "chosen"}` or `{"rom", "error"}` |
| `maosWifiEvent` | JSON | both | Wi-Fi changes and scan results |
| `maosDownloadEvent` | JSON | both | A download's progress |
| `maosLibraryEvent` | JSON | both | The server's games and apps, and its disk (`"space"`, as `getSpace`; server 32+) |
| `maosControllerEvent` | JSON | both | Controllers connected, paired, found |
| `maosRemotePad` | `state` (`pairing`, `connecting`, `connected`, `error`, `off`) | hand | The Manette app: how the link is; `off`: left with Home held |
| `maosCodeEvent` | JSON | both | A pack code's answer |
| `maosRootState` | `state` | both | Root's state, checked at start |
| `maosMaintenanceEnded` | | hand | Maintenance ended |
| `maosDockGame` | `json` | dock | A game on the TV: `{"state": "loading"}`, `playing`, `paused` (with `"name"`, `"state_saved"`, `"save_failed"`), `ended` (with `"error"` when it could not start) |
