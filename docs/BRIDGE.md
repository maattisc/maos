# The bridge: how the interface talks to its shell

maOS's interface (`ui/`, a web page) asks its shell for everything it cannot
do itself: games, saves, Wi-Fi, the server, controllers. This page is the
list, kept the same by every shell:

- the **Android shell**, on the console (`android/`, `MainActivity.Bridge`);
- the **Dock's shell**, later (`docs/DOCKED.md`): it answers the screen's
  methods itself and forwards the console's to the console.

The list is checked in CI (`tools/ci/bridge-check.py`). A method or event
added to the Android shell and not written here fails the build, and so does
a call from the interface to a method that is not here.

## How it works

- **Methods**: `window.MaOS.<method>(...)`, synchronous: the call returns
  its answer. Answers are numbers, booleans, or text (often JSON as text).
- **The key**: methods that change something take `key` first, the
  `window.maosKey` the shell gives the maOS page only (on Android, pages from
  `file://`). A wrong key does nothing. An app's page never has it.
- **Events**: the shell calls functions the page defines, `window.maos…(…)`,
  when something happens (a download's progress, a controller's button).
  The page may leave one undefined: the shell checks first.

## Kinds (for the Dock)

| Kind | Who answers on the Dock |
|---|---|
| **console** | The console, asked over the direct link (forwarded the same way for every method) |
| **screen** | The device that shows the interface (the Dock's shell itself) |
| **hand** | Only when the interface is on the console: hidden on the Dock |
| **buttons** | Events from the controller, on the console: sent to the Dock as they are made |
| **dock** | The Dock's shell only: the console has none of it (a game on the TV, its pause menu) |

## Methods

### Battery, sound, light

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `getBattery` | → JSON `{"level": 0-100, "charging": bool}` | console | The console's battery |
| `vibrate` | `ms` | console | Vibrates the console |
| `getVolume` | → 0-100 | screen | Media volume |
| `setVolume` | `key, percent` → bool | screen | Sets it (no Android panel) |
| `setBrightness` | `key, value` (0.0-1.0); older interfaces: `value` alone | hand | The screen's brightness |
| `getSystemBrightness` | → 0.0-1.0 | hand | The phone's own brightness (the slider's start) |
| `getChargeLimit` | → %, 0 = off, -1 = none | console | Battery charge limit |
| `setChargeLimit` | `key, percent` → bool | console | Sets it |

### The interface and its updates

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `ready` | | screen | The page started: a new interface on trial is kept |
| `restartUi` | | screen | Reloads the interface (a new version) |
| `getPlace` | → `hand` or `dock` | screen | Where the interface runs: on the Dock it hides the **hand** rows and asks the console for its files (shell 0.4.76+) |
| `isAlone` | → bool | dock | The Dock is the console itself: its own profiles, games and server (Dock 0.6.0+) |
| `isDocked` | → bool | hand | The console is on the Dock: its page shows "Diffusion" (shell 0.4.78+) |
| `leaveDock` | `key` | console | "Arrêter", on the console or in Diffusion on the TV: leaves the Dock (shell 0.4.78+) |
| `joinDock` | `key` | hand | Diffusion, "Diffuser": goes on the Dock, the only way there (shell 0.4.85+) |
| `getDockState` | → `""`, `on`, `held` or `looking` | console | The Dock, for Diffusion: none set up, on it, not on it, on its way there (shell 0.4.85+) |
| `getShellVersion` | → text | screen | This shell's version, shown next to the interface's |
| `checkForUpdate` | | console | Looks for a new release; progress as `maosUpdateEvent` |
| `getUpdateStatus` | → JSON `{"state", "version", "message"}` | console | The last update's state |
| `setAppOpen` | `key, open` | screen | An app is open: nothing restarts maOS meanwhile |
| `setAppPad` | `key, mode` (`""`, `menu`, `game`) | screen | The open app takes the controller (`docs/CONTROLLERS.md`, "In apps") |

### Wi-Fi

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `getWifiLevel` | → 0 (none) to 3 | console | Signal, for the status bar |
| `isWifiAvailable` | → bool | console | maOS can scan and join networks itself |
| `getWifiStatus` | → JSON `{"enabled", "connected", "ssid", "level", "connecting"}` | console | The Wi-Fi now |
| `scanWifi` | → JSON list | console | Last results; fresh ones as `maosWifiEvent` |
| `connectWifi` | `key, ssid, password` → bool | console | Joins a network (empty password: open) |
| `disconnectWifi` | `key` → bool | console | Leaves it |

### The interface's storage

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `getStorage` | `key` → JSON `{name: value}` | console | The interface's own storage (`localStorage`: profiles, settings), for the Dock (shell 0.4.76+) |
| `setStorage` | `key, name, value` (`null`: removes it) → bool | console | Writes one entry of it, from the Dock |

### Games and saves

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `listGames` | → JSON | console | The games on the console |
| `launchGame` | `key, core, rom, profile` → `ok`, `no-rom`, `denied` | screen | Starts a game with the profile's saves |
| `playGame` | `key, core, rom, profile, name` → as above | screen | The same, with the name for the pause menu |
| `gameMenu` | `key, action` → bool | dock | The TV's pause menu: `resume`, `save`, `load` (the pause menu's save), `quit` |
| `listSaves` | `profile` → JSON | console | A profile's saves |
| `deleteSave` | `key, profile, path` → bool | console | Deletes one |
| `chooseSave` | `key, profile, rom, version, from` | console | The save to go on with, of those of `maosSaveChoice` (shell 0.4.93+) |
| `hasGame` | `file` → bool | console | A downloadable game's file is there |
| `downloadGame` | `key, id, url, file, sha256` → bool | console | Downloads a free game; progress as `maosDownloadEvent` |
| `deleteGame` | `key, file` → bool | console | Removes a downloaded game |

### Apps

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `listApps` | → JSON | console | The console's apps, from their packages |
| `deleteApp` | `key, id` → bool | console | Removes one |
| `getConfig` | → text (`config.json`, or `""`) | console | The console's configuration, written by hand |

### The family's server

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `getServer` | → JSON | console | The server this console is linked to (never its key) |
| `scanServer` | `key` | console | The camera reads the server's QR code; result as `maosServerEvent` |
| `linkServer` | `key, address` → bool | dock | Links the Dock's own console, from the TV: `maosServerEvent` with `"ask": {"code", "svg", "url"}` (the QR code maOS Admin opens), then `"paired"` or `"pairError"` (Dock 0.6.0+) |
| `backupNow` | `key` | console | Sends the saves now |
| `restoreSaves` | `key` | console | Brings back the saves the console lacks (and the profiles, by event) |
| `setServerProfiles` | `key, json` | console | The profiles, kept on the server |
| `serverLibrary` | `key` → bool | console | The server's games and apps, as `maosLibraryEvent` |
| `installFromServer` | `key, id, file` → bool | console | Installs one; progress as `maosDownloadEvent` |
| `listLockedPacks` | → JSON | console | Packs shown with a padlock |
| `activateCode` | `key, code` | console | A pack's code; the answer as `maosCodeEvent` |
| `getFamily` | `key` → JSON (`{}` without a server) | console | Members, unlocks, avatars (`docs/MEMBERS.md`) |
| `refreshFamily` | `key` | console | Asks the server now; `maosServerEvent {"family": true}` if it changed |
| `setMemberAvatar` | `key, member, avatar` | console | A member wears an avatar (`""`: none) |

### Controllers

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `listPads` | → JSON | console | The console's own controllers, asked by the Dock's shell: `[{id, name, own}]`, `own` the one it wears (the G8, on USB) (shell 0.4.91+) |
| `listControllers` | → JSON | screen | Connected, paired and found controllers. On the Dock: everyone (`players`: `id`, `name`, `where`, `player`, `battery`, `charging`), and the Dock's own Bluetooth |
| `searchControllers` | `key` → bool | screen | Looks for Bluetooth controllers (30 s) |
| `pairController` | `key, address` → bool | screen | Pairs one |
| `disconnectController` | `key, address` → bool | dock | Turns off a controller paired with the Dock, still paired (Dock 0.5.9+) |
| `forgetController` | `key, address` → bool | screen | Forgets one |
| `startRemotePad` | `key` → bool | hand | This console becomes a Bluetooth controller of the other one (shell 0.4.94+); its state as `maosRemotePad` |
| `stopRemotePad` | `key` → bool | hand | It is a console again |
| `movePlayer` | `key, id` → bool | dock | A controller changes places with the player before it (not during a game) |

### Diffusion (Miracast)

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `getCastDisplay` | → TV's name, or `""` | hand | The TV the console is mirrored to |
| `openCast` | `key` → bool | hand | Android's mirroring list |
| `castScan` | `key` → bool | hand | TVs around; `maosRootEvent("cast-scan", list)` |
| `castConnect` | `key, address` → bool | hand | Connects one; `maosRootEvent("cast-connect", …)` |
| `stopCast` | `key` → bool | hand | Stops mirroring |

### System

| Method | Arguments → answer | Kind | What |
|---|---|---|---|
| `isRooted` | → bool | console | The console is rooted |
| `getRootState` | → `ok`, `denied`, `lost`, `none`, `checking` | console | Root still working |
| `power` | `key, what` (`off`, `reboot`, `screen`) → bool | screen | Shuts down, restarts, or sleeps |
| `powerOptions` | → JSON `{"screen", "reboot", "off"}` | screen | What this console can do |
| `isKioskAvailable` | → bool | console | maOS can lock the phone (device owner) |
| `isKioskPaused` | → bool | console | Maintenance is on |
| `pauseKiosk` | `key` | hand | Maintenance: unlocks the phone, opens Android's settings |
| `resumeKiosk` | `key` | hand | Ends maintenance |

## Events

| Event | Arguments | Kind | When |
|---|---|---|---|
| `maosPad` | `word` (`up`, `ok`, `back`, `home`…) | buttons | The controller, in menus (`docs/CONTROLLERS.md`) |
| `maosAppPad` | `player, button, pressed` | buttons | The controller, in an app or game that took it. Over the link to the Dock, the first is the controller's id (`listPads`), not a player |
| `maosAppAxes` | `player, lx, ly, rx, ry, l2, r2` | buttons | The sticks (-100 to 100, right and down positive) and triggers (0 to 100), to the Dock only, for its games (shell 0.4.86+) |
| `maosBack` | | buttons | Android's back button |
| `maosScreenOff` | | screen | The screen went off (the lock screen comes) |
| `maosScreenOn` | | screen | It came back on |
| `maosVolumeEvent` | `percent` | screen | The volume changed |
| `maosUpdateEvent` | JSON | console | An update's progress |
| `maosServerEvent` | JSON | console | The server: linked, backup done, profiles, family |
| `maosSaveChoice` | JSON | console | A game's save moved on on two consoles: `{"rom", "from", "versions"}`; then the choice's answer, `{"rom", "chosen"}` or `{"rom", "error"}` |
| `maosWifiEvent` | JSON | console | Wi-Fi changes and scan results |
| `maosDownloadEvent` | JSON | console | A download's progress |
| `maosLibraryEvent` | JSON | console | The server's games and apps |
| `maosControllerEvent` | JSON | console | Controllers connected, paired, found |
| `maosRemotePad` | `state` (`pairing`, `connecting`, `connected`, `error`, `off`) | hand | The Manette app: how the link is; `off`: left with Home held |
| `maosCodeEvent` | JSON | console | A pack code's answer |
| `maosRootState` | `state` | console | Root's state, checked at start |
| `maosRootEvent` | `type, text` | hand | Answers of slow root actions: Diffusion's list and connection |
| `maosDocked` | `on` | hand | The console went on the Dock: its page shows "Diffusion" (it leaves by reloading) |
| `maosCastEvent` | `change` or `error` | hand | Mirroring started or stopped |
| `maosMaintenanceEnded` | | hand | Maintenance ended |
| `maosDockGame` | `json` | dock | A game on the TV: `{"state": "loading", "progress"}`, `playing`, `paused` (with `"name"`, `"state_saved"`), `ended` (with `"error"` when it could not start) |
