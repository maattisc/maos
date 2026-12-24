# Setting up the Kubb as the Dock (maOS on the TV)

The steps to make the Kubb mini PC the Dock of `docs/DOCKED.md`, then to try
it with the console. About an hour, most of it Debian's installer. Nothing
private goes in this repository: the key, the network's password and the
machine's name stay on the Kubb and on the console.

What is needed: the Kubb, a USB stick (4 GB or more), an Ethernet cable to
the router for the installation (the Kubb's Wi-Fi card is the console's
afterwards), a keyboard for the installer, the TV, the console with maOS's
shell **0.4.83** or later (release `shell-v0.4.83`), and the PC with `adb`
and `ssh` (Windows has both: `ssh` built in, `adb` from Android's platform
tools).

## 1. Debian 13 on the Kubb (by hand, once)

1. Write Debian 13's **netinst** image for amd64 (debian.org) on the USB
   stick (Rufus or balenaEtcher on the PC), and start the Kubb from it
   (F7, F11 or Del at power on, depending on its firmware).
2. The installer, in order:
   - language and keyboard: French is fine;
   - the network: **the Ethernet cable**;
   - machine name: e.g. `kubb` (then `kubb.local` from the PC);
   - **root password: leave it empty** (so the user gets `sudo`);
   - a user, e.g. `dock`: the kiosk's user;
   - the disk: whole disk, all in one partition;
   - software: **only "SSH server" and "standard system utilities"**
     (no desktop: untick "Debian desktop environment" and GNOME).
3. After its restart, from the PC: `ssh dock@kubb.local` (else the address
   the router gives it).

## 2. The Dock's software (one script)

On the Kubb, over SSH:

```sh
sudo apt-get install -y git
git clone https://github.com/maattisc/maos
cd maos
sudo sh tools/dock/install-dock.sh
sudo reboot
```

`tools/dock/install-dock.sh` installs and sets up everything (it says what at
its top): the packages, the login on the TV by itself and the kiosk on it,
maOS's shell (`maos-dock`) and the starter (`console-on-tv`: the Bluetooth
announcement and the console's network), the key and the network's password
(drawn there), Bluetooth with an address that changes, no sleep. It can run
again (after a `git pull`) without changing the key or the network.

After the restart, the TV (plugged in by HDMI) shows maOS's waiting page:
"Allumez la console".

## 3. The console knows its Dock (from the PC)

The console on USB, rooted (Magisk: allow the shell when asked):

```powershell
powershell -ExecutionPolicy Bypass -File tools/dock/pair-console.ps1 -Dock dock@kubb.local
```

It copies the Kubb's `~/dock/console-dock.cfg` (the network's name and
password, the link's key) into the console's `/data/adb/maos/dock.cfg` (root
only, 600), without keeping it on the PC, and restarts maOS. If the old
`maos-dock.sh` (scrcpy, before maOS 0.4.74) is still in
`/data/adb/service.d`, it says so: run it again with `-RemoveOld`.

The Raspberry Pi's setup (scrcpy, `docs/DOCK.md`) is replaced by this one:
the console has one Dock, the Kubb. To go back to the Pi, put its
`~/scrcpy/direct.cfg` lines back in `dock.cfg` (without `KEY=`).

## 4. Trying it

The console's screen on, near the Kubb, a TV plugged in. In order, and what
to look at if it does not:

| # | Try | Expected | If not |
|---|---|---|---|
| 1 | The console's screen on | within about 15 s, maOS on the TV; "Diffusion" on the console | Kubb: `journalctl --user -u console-on-tv -u maos-dock -f`; console: `adb logcat -s maOS` |
| 2 | The controller: move, open the Bibliothèque | the ring moves at once on the TV | `curl -s 127.0.0.1:8480/state` on the Kubb: `calls.median_ms` (a few ms expected, under 20 fine) |
| 3 | Sound: a game, a menu sound | from the TV | `pactl list short sinks` (the HDMI one must be the default: `pactl set-default-sink …`) |
| 4 | A NES game | "Préparation du jeu…", then the game in front, full screen | `~/dock/kiosk.log`; the player's lines in `journalctl --user -u maos-dock` |
| 5 | Home in the game | the pause menu in front of the frozen game | the window stacking in cage (see below) |
| 6 | "Sauvegarder la partie", then "Quitter le jeu" | back on maOS; the save on the console (the game shows "Reprendre la sauvegarde" next time) | `journalctl --user -u maos-dock` (`put`) |
| 7 | An app carried in its package | it opens, the controller works in it | |
| 8 | "Reprendre" on the console | the console back in hand, the TV on the waiting page | |
| 9 | The TV off, then on | the kiosk comes back by itself | `~/dock/kiosk.log` |
| 10 | HDMI-CEC: `cec-client -l` | an adapter listed | most Intel mini PCs have none: the TV is then turned on by hand |

To note for the record (`docs/DOCK.md`, "The device"): the Kubb's exact
model (`sudo dmidecode -s system-product-name`, its processor:
`lscpu | grep 'Model name'`), the TV's model, the call times of row 2, and
anything that differed.

**Known to check** (not tried on a real screen yet):

- **The game's window in front of the kiosk's** (row 4) and the page back in
  front when it hides (row 5). cage shows the newest window; if the game
  stays behind or the menu does not come back, the fix is in
  `dock/maos-play.py` (`hide`/`show`) or a compositor that stacks windows
  (labwc).
- **The sound's output** (row 3): the kiosk picks the first HDMI or
  DisplayPort output it finds (`tools/dock/kiosk.sh`).
- **The resolution**: 1920×1080 when the TV offers it; another one in
  `~/dock/mode` (e.g. `1280x720`), then turn the TV off and on.

## Where things are on the Kubb

| What | Where |
|---|---|
| maOS's shell (kept up to date by the console) | `~/maos/dock/` |
| The starter, the kiosk | `~/dock/console-on-tv.py`, `~/dock/session.sh`, `~/dock/kiosk.sh` |
| Their services | `~/.config/systemd/user/maos-dock.service`, `console-on-tv.service` |
| The key, the network (secret) | `~/dock/link.key`, `~/dock/direct.cfg`, `~/dock/console-dock.cfg` |
| The cores (nobody's, from the console) | `~/.cache/maos-dock/cores/` |
| Logs | `journalctl --user -u maos-dock -u console-on-tv`, `~/dock/kiosk.log` |
