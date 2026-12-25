# Setting up the Kubb as the Dock (maOS on the TV)

The steps to make the Kubb mini PC the Dock of `docs/DOCKED.md`, then to try
it with the console. About half an hour. Nothing
private goes in this repository: the key, the network's password and the
machine's name stay on the Kubb and on the console.

What is needed: the Kubb with **Debian 13** (already installed at home), on
the home network for the setup (Wi-Fi or a cable), the TV, the console with
maOS's shell **0.4.83** or later (release `shell-v0.4.83`), and the PC with
`adb` and `ssh` (Windows has `ssh` built in; `adb` comes with Android's
platform tools).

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
   - **Its Wi-Fi at home** stays its home network while the console is
     away: if it is set in `/etc/network/interfaces` (a Debian without a
     desktop), the script moves it to NetworkManager (the same name and
     password, the old file kept as `interfaces.before-maos`), from the next
     start. When the console comes, the same card joins the console's
     network instead, and goes back home after.
   - **A desktop** (GNOME...): the machine no longer starts it by itself, so
     that the TV is the kiosk's (`sudo systemctl set-default
     graphical.target` brings it back).

(A Kubb without Debian: install Debian 13 netinst for amd64 from a USB stick
first, with only "SSH server" and "standard system utilities", and an empty
root password so the user gets `sudo`.)

## 2. The Dock's software (one script)

On the Kubb, over SSH:

```sh
sudo apt-get install -y git
git clone https://github.com/maattisc/maos ~/maos-repo   # not ~/maos: the Dock's shell goes there
cd ~/maos-repo
sudo sh tools/dock/install-dock.sh
sudo reboot
```

`tools/dock/install-dock.sh` installs and sets up everything (it says what at
its top): the packages, the login on the TV by itself and the kiosk on it,
maOS's shell (`maos-dock`) and the starter (`console-on-tv`: the
console's network), the key and the network's password
(drawn there), Bluetooth with an address that changes, no sleep. It can run
again (after a `git pull`) without changing the key or the network.

After the restart, the TV (plugged in by HDMI) shows maOS: the Dock is a
console of its own. To link it to the family's server: Paramètres › Serveur,
the server's address, then the QR code with a phone signed in to maOS Admin.
With an empty file `~/dock/dock-only`, it shows "En attente de la console"
instead, and is the screen of the portable console only.

## 3. The console knows its Dock (from the PC)

The console on USB, rooted (Magisk: allow the shell when asked):

```powershell
powershell -ExecutionPolicy Bypass -File tools/dock/pair-console.ps1 -Dock dock@kubb.local
```

With another device in `adb devices`, name the console first:
`$env:ANDROID_SERIAL = "..."`. It copies the Kubb's `~/dock/console-dock.cfg` (the network's name and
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
| 1 | On the console: Diffusion, Dock, "Diffuser" | within about 15 s, maOS on the TV; "Diffusion" on the console | Kubb: `journalctl --user -u console-on-tv -u maos-dock -f`; console: `adb logcat -s maOS` |
| 2 | The controller: move, open the Bibliothèque | the ring moves at once on the TV | `curl -s 127.0.0.1:8480/state` on the Kubb: `calls.median_ms` (a few ms expected, under 20 fine) |
| 3 | Sound: a game, a menu sound | from the TV | `pactl list short sinks` (the HDMI one must be the default: `pactl set-default-sink …`) |
| 4 | A NES game | "Préparation du jeu…", then the game in front, full screen | `~/dock/kiosk.log`; the `game:` lines in `journalctl --user -u maos-dock` |
| 5 | Home in the game | the pause menu in front of the frozen game | the window stacking in cage (see below) |
| 6 | "Sauvegarder la partie", then "Quitter le jeu" | back on maOS; the save on the console (the game shows "Reprendre la sauvegarde" next time) | `journalctl --user -u maos-dock` (`put`) |
| 7 | An app carried in its package | it opens, the controller works in it | |
| 8 | "Arrêter" in Diffusion on the TV, or on the console after a touch; then Diffusion, Dock, "Diffuser" | the console back in hand, the TV on the waiting page; then maOS on the TV again | |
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

## Sleep and power

`tools/dock/power.sh` (run by `install-dock.sh`) lets maOS ask for sleep, off and
restart, makes the button sleep, and lets a controller wake the Kubb. Before it
sleeps, the game goes behind its menu; before it goes off, the game ends; its
save is on the disk and sent in both cases (`dock/power.py`, 20 s at most).

By itself: a game that no longer answers ends 6 s after Home; a TV page that
crashed comes back in about 90 s; maOS's shell that no longer answers starts
again after 90 s. After a power cut, the PC starts by itself only if its BIOS
says so ("AC power recovery").

## Where things are on the Kubb

| What | Where |
|---|---|
| The home Wi-Fi, before the script (if it was there) | `/etc/network/interfaces.before-maos` |
| maOS's shell (updates itself; the one before, to come back) | `~/maos/dock/`, `~/maos/dock-before/` |
| Its own console: players, games, saves, the server's key (secret) | `~/.local/share/maos-console/` |
| The starter, the kiosk | `~/dock/console-on-tv.py`, `~/dock/session.sh`, `~/dock/kiosk.sh`, `~/dock/full-range.py` (the TV's colours) |
| Their services | `~/.config/systemd/user/maos-dock.service`, `console-on-tv.service` |
| The key, the network (secret) | `~/dock/link.key`, `~/dock/direct.cfg`, `~/dock/console-dock.cfg` |
| The cores (nobody's, from the console) | `~/.cache/maos-dock/cores/` |
| Logs | `journalctl --user -u maos-dock -u console-on-tv`, `~/dock/kiosk.log` |
