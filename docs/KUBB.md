# The Kubb: maOS on the TV

A mini PC (Kubb, i7-8559U) plugged into the TV, a maOS console of its own: the
same interface as the portable one, its own games and saves on its disk, joined
to it by the family's server only (`docs/PLAN-DEUX-CONSOLES.md`). Its code is in
`dock/`, its setup in `tools/dock/`; the releases are `dock-v…` (names from when
it was the portable's "Dock").

To set it up again: about half an hour, with **Debian 13** on it, the home
network (Wi-Fi or a cable), the TV, and a PC with `ssh`.

## 1. The Kubb reachable from the PC

1. From the PC: `ssh <user>@<the Kubb's name>.local`, or its address on the
   router. If SSH does not answer, on the Kubb itself (once, with a screen
   and a keyboard): `sudo apt-get install -y openssh-server`.
2. `sudo true` must work for that user. If not: `su -`, then
   `usermod -aG sudo <user>`, then log out and in again.
   Its clock must be right (`date`): with an old date, Debian refuses its own
   packages ("Not live until..."). If it is wrong:
   `sudo date -s "$(curl -sI http://deb.debian.org | sed -n 's/^[Dd]ate: //p')"`.
3. As it is now is fine:
   - **Its Wi-Fi at home**: if it is set in `/etc/network/interfaces` (a
     Debian without a desktop), the script moves it to NetworkManager (the same
     name and password, the old file kept as `interfaces.before-maos`), from
     the next start.
   - **A desktop** (GNOME...): the machine no longer starts it by itself, so
     that the TV is the kiosk's (`sudo systemctl set-default
     graphical.target` brings it back).

(A Kubb without Debian: install Debian 13 netinst for amd64 from a USB stick
first, with only "SSH server" and "standard system utilities", and an empty
root password so the user gets `sudo`.)

## 2. maOS (one script)

On the Kubb, over SSH:

```sh
sudo apt-get install -y git
git clone https://github.com/maattisc/maos ~/maos-repo   # not ~/maos: maOS goes there
cd ~/maos-repo
sudo sh tools/dock/install-dock.sh
sudo reboot
```

`tools/dock/install-dock.sh` installs and sets up everything (it says what at
its top): the packages, the login on the TV by itself and the kiosk on it,
maOS's shell (`maos-dock`), Bluetooth with an address that changes. It can run
again (after a `git pull`): what the console has stays. GameCube and Wii games need
Dolphin: `sudo apt install dolphin-emu`.

After the restart, the TV (plugged in by HDMI) shows maOS. To link it to the
family's server: Paramètres › Serveur, the server's address, then the QR code
with a phone signed in to maOS Admin. A controller: the app Manettes
(`docs/CONTROLLERS.md`); the first one with a USB cable.

If something is wrong: `journalctl --user -u maos-dock`, `~/dock/kiosk.log`,
`curl -s 127.0.0.1:8480/state`. No sound: `pactl list short sinks` (the HDMI one
must be the default). Another resolution than 1920×1080: in `~/dock/mode` (e.g.
`1280x720`), then turn the TV off and on.

## How it works

- **The shell** (`dock/maos-dock.py`, Python 3, standard library only) serves
  the interface to the kiosk (Chromium) on this machine only, and answers the
  bridge (`docs/BRIDGE.md`): the page has a key, and only the kiosk's name for
  this machine is answered. An app from its package has its own origin
  (`http://<id>.apps.localhost:<port>/`), apart from all that.
- **What the console has** (`dock/local.py`): players, settings, games, saves,
  the link with the server (`server.py`, `family.py`). `updates.py` brings the
  new versions, on trial; `wifi.py`, `bluetooth.py`, `pads.py` and `power.py`
  are what their names say.

## Games

- **The player** (`dock/maos-play.py`): a small libretro frontend, the
  counterpart of LibretroDroid on the portable console, with SDL2 (software
  video). The same pinned cores (`tools/cores/cores.json`, x86-64), checked by
  their SHA-256; the same saves byte for byte; the same buttons.
- It plays over the page, from a temporary folder in memory. **Home** pauses:
  it gives its picture and hides, and the page shows the pause menu, drawn as
  the portable's (`GameActivity.openPause`): a change to one goes to the other
  (`ui/css/maos.css`, "dockgame").
- **Saves**: the game's own within seconds of the player saving (else every 30 s while it changes), and at the end; the
  pause menu's when it is made. Written whole or not at all; one that cannot be
  written is put aside in `~/.local/share/maos-dock/kept`, never erased. One
  that cannot be read is not "no save": the game does not start.

## Ocarina of Time

Played by Ship of Harkinian (`dock/soh.py`), the game rebuilt for computers, and not by
the emulator: on the Nintendo 64 it draws 17 to 20 pictures a second whatever the machine;
here 60, those in between made up. Only for the European cartridge 1.1, in French.

- **Where it comes from**: its own release on GitHub, one version, checked by its SHA-256,
  downloaded at the first start (28 MB) to `~/.cache/maos-dock`. maOS gives no copy of it:
  it says no licence of its own.
- **The game** is still the profile's `.z64`: made ready once (9 s) into
  `~/.local/share/maos-soh/oot.o2r`. Without it nothing starts.
- **The save**: its files (`file1.sav`...) in a zip, as `<game>.srm`. One of the emulator's is
  put aside in `~/.local/share/maos-dock/kept`: the two cannot be exchanged.
- **The controllers**: read by the game itself; maOS lends them (`Pads.lend`) and keeps
  hearing Home. No save state: the pause menu resumes or quits.
- Its settings are written again at each start (French, 60 pictures a second); the rest is its own.

On the TV: 60.0 pictures a second, 11 % of one core, no wait over 42 ms in 45 s.

## YouTube

Its tile (in the Bibliothèque too, where it can be taken off the home) opens [VacuumTube](https://github.com/shy1132/VacuumTube) (`dock/youtube.py`): YouTube's
own page for televisions, its ads left out, driven by the controller.

- **Where it comes from**: its release on GitHub, one version, checked by its SHA-256,
  downloaded at the first start (123 MB) to `~/.cache/maos-dock`. It does not update itself.
- **Home closes it**. YouTube knows where a video was left.
- **The account**: one for the whole home, signed in with a phone (the code on the TV). In
  `~/.local/share/maos-youtube`, with its settings; nowhere else.
- **"This video couldn't be decoded"**: YouTube sometimes sends protected videos, which it cannot
  play, above all without an account. Sign in, or wait: nothing to repair here.

On the Kubb: 1080p at 60, 1 picture lost in 14 s.

## Navigateur

Its tile opens Firefox (`dock/internet.py`; Debian's, updated with the system), full screen, with
[uBlock Origin](https://github.com/gorhill/uBlock): its usual lists, and those for French ads and cookie notices.

| The controller | |
|---|---|
| Left stick, Cross | The mouse, its click (held: drag) |
| Right stick, the cross | Scrolls, the arrow keys |
| Triangle | An address, or words to search for |
| Square | Writes again in the field chosen; a click on a field opens the keyboard by itself (its buttons: [`CONTROLLERS.md`](CONTROLLERS.md)) |
| Circle | Out of a full screen, else the page before, else closes the tab |
| L1, R1 | The other tabs |
| L2, R2 | Smaller, bigger |
| Home | Closes it; the pages open are there the next time |

- **How**: the mouse and a few keys are said to the display (cage) in Wayland's words (`dock/pointer.py`); a text
  is written with maOS's keyboard (`ui/js/keyboard.js`), drawn over the page by a small extension
  (`dock/internet-main.js`, `-page.js`, `-keys.js`), which sees when a field is chosen and does the rest; `-words.js` has the words
  the keyboard offers, `-google.js` hides Google's AI Mode. It speaks to the shell over a socket of
  its own: no site reaches maOS, and the blocker refuses sites the home network.
- **Where**: all in `~/.local/share/maos-internet` (accounts, pages open), one for the whole home; erased, it starts anew.
  The blocker is downloaded once (4.4 MB, one version, checked by its SHA-256), then Firefox keeps it up to date.
- **Not there**: downloads (cancelled), sending a file, printing, the camera, the microphone, notifications, kept passwords.

## Steam

Its tile, in the admin's profile only, opens Steam's own full-screen interface (`dock/steam.py`), driven by the controller.

- **Installed once**: `sudo sh tools/dock/install-steam.sh`, from a copy of this repository on the Kubb. Debian's package
  (92 MB with the 32-bit libraries), which fetches Steam from Valve at its first start (500 MB, two minutes).
  Steam then keeps itself up to date.
- **The account**: signed in on the TV, with the code to scan from Steam's app on a phone. One for the whole home.
- **Home** closes it, and its downloads with it: they go on the next time. In a game, Home is Steam's own menu.
- **Its games**, once installed, are in maOS's library by themselves, for every profile. Opened there, Steam stays out of
  sight and does not read the controllers: Home is maOS's pause menu, and nobody reaches the store. Leaving the game
  closes Steam, once the saves are sent. The saves are the account's: one for the whole home, whatever the profile.
- **Where**: all in `~/.local/share/maos-steam` (the account, the games, their saves).
- The Kubb's graphics are for light games; Windows' ones go through Proton, which Steam brings, held at 60 images a second.

## GameCube and Wii

A GameCube or Wii game (`.rvz`, `.iso`) is played in Dolphin, by `dock/dolphin.py`. Only
the Kubb is offered it: the portable console is too slow for it.

- **Where it is**: on the Kubb's own disk only, sent there from the computer:
  `sh tools/dock/add-game.sh <file> [<disc 2>]` (an `.iso`, `.rvz`..., or the
  `.zip` or `.7z` holding it). The disc is checked, compressed, given its title
  and pictures, and installed. The server keeps its saves, never the disc: keep
  the original on the computer.
- **Several discs**: the others in `discs/<game>.2.rvz`; Dolphin changes them
  when the game asks.
- **The save**: the profile's memory card, as `<game>.srm`: a zip of its `.gci`
  files. In Dolphin only for the time of the game; saved within seconds of each
  time the game writes on it. For a Wii game, its files in the Wii's memory
  (`Wii/<kind>/<number>/<file>` in the zip). A shell stopped mid-game finds it at its next start.
- **The controllers**: one named pipe each, up to four, as GameCube controllers.
  A Wii game that does not take those, added with `--controller wiimote`, has a Wii
  Remote and its Nunchuk imitated: right stick to point, left stick the Nunchuk's, Cross A,
  R2 B, L1 C, L2 Z, Square 1, Triangle 2, Circle and R1 to swing, Options + and Share −.
- **A camera that turns the wrong way**: `sh tools/dock/add-game.sh --id <game> --invert x`
  (left/right; `y` up/down, `xy` both, `none` as before) turns the right stick round
  for that game alone, from its next start. Also when adding it, beside the file.
- **60 pictures a second**: the GameCube's own settings say "60 Hz" at each start, so a
  European game that asks offers it first. One that has no such mode stays at 50.
- **A wide picture**: `--wide yes`, in the same way, for a GameCube game made for a square
  screen: Dolphin shows more at the sides. Flat things (menus, counters) are stretched.
- **The pause menu**: Dolphin is stopped where it is and its window put away
  (`dock/xwindow.py`). No save states: the game's own saves only.

## Starting faster

`tools/dock/fast-boot.sh` (run by `install-dock.sh`; `undo` puts everything
back): no start-up menu (one second, hidden: Esc opens it, for another system
or an older kernel), an initramfs with this machine's drivers only, no wait
for the network, the kiosk's login at once. Measured on the Kubb, after its
own BIOS:

| | Before | After |
|---|---|---|
| Loader (menu, files read) | 11.4 s | 4.2 s |
| Kernel | 6.6 s | 4.8 s |
| Then, until the kiosk starts | 8.5 s | 3.9 s |

The BIOS adds about 30 s from power on, 9 s on a restart: only its own
settings change that (Fast Boot, no network boot). The initramfs of before
stays in `/boot/before-maos.initrd`. A disk moved to another machine needs
`undo` first.

## Speed

For the time of a game, maOS keeps the graphics chip at 700 MHz at least, has the
processor wake up faster, and holds it at 3.0 GHz (`dock/speed.py`); at the home, all rest as before.
`tools/dock/speed.sh` (run by `install-dock.sh`; `undo`) gives it the right to.
Ocarina of Time on the Kubb, 1239 pictures:

| | Late pictures | Work for a picture, 1 in 100 over | Processor |
|---|---|---|---|
| Before | 143 | 26 ms | 48 °C |
| Graphics chip at 700 MHz | 38 | 18 ms | 50 °C |
| And the processor faster | 2 | 7 ms | 66 °C |
| Graphics chip at 1000 MHz instead | 2 | 6 ms | 68 °C |

Without the limit, the processor goes to 4.4 GHz for half a core of work, and holds itself back
at 100 °C. The start of a race in Double Dash, 1140 pictures, without the TV:

| | Late pictures | Hottest | Held back by heat |
|---|---|---|---|
| No limit, after a long play | 2 | 100 °C | 168 ms |
| No limit, started cold | 0, then 3 | 89, then 92 °C | 0, then 32 ms |
| No limit, but waking up slower (`balance_performance`) | 6 | 78 °C | 0 |
| **3.0 GHz** | 2 | 53 °C | 0 |
| 2.6 GHz | 4 | 53 °C | 0 |

## Sleep and power

`tools/dock/power.sh` (run by `install-dock.sh`) lets maOS ask for sleep, off and
restart, makes the button sleep, and lets a controller wake the Kubb. Before it
sleeps, the game goes behind its menu; before it goes off, the game ends; its
save is on the disk and sent in both cases (`dock/power.py`, 20 s at most).

It never sleeps by itself: a lock screen left alone for 5 minutes only goes black.

By itself: a game that no longer answers ends 6 s after Home; a TV page that
crashed comes back in about 90 s; maOS's shell that no longer answers starts
again after 90 s. After a power cut, the PC starts by itself only if its BIOS
says so ("AC power recovery").

## Where things are on the Kubb

| What | Where |
|---|---|
| The home Wi-Fi, before the script (if it was there) | `/etc/network/interfaces.before-maos` |
| maOS's shell (updates itself; the one before, to come back) | `~/maos/dock/`, `~/maos/dock-before/` |
| What the console has: players, games, saves, the server's key (secret) | `~/.local/share/maos-console/` |
| The kiosk | `~/dock/session.sh`, `~/dock/kiosk.sh`, `~/dock/full-range.py` (the TV's colours); its last crash in `~/dock/crash` |
| Its service | `~/.config/systemd/user/maos-dock.service` |
| The emulators | `~/.cache/maos-dock/cores/` |
| Logs | `journalctl --user -u maos-dock`, `~/dock/kiosk.log` |
