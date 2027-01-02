# maOS decisions

Why maOS is the way it is. One entry per decision, newest first: what was
decided, why, what it replaces. Add an entry whenever the project changes
direction; never rewrite an old one (mark it superseded instead).

## 2027-01-02 — No mouse pointer in maOS on the TV

**Decided** (UI 0.9.138, Dock 0.7.27): hidden over the home and every menu; shown in the Navigateur only. The shell
keeps its own mouse and keyboard plugged in, and moves the mouse aside when maOS's page opens, a program ends or a
controller comes: the display puts its arrow back then, and asks the page only when the mouse moves.
**Replaces:** a mouse and a keyboard for the Navigateur only, unplugged after it: the display had no keyboard left, and
YouTube stopped as it opened.
**Why:** asked for by the owner. The PS4 controller's touchpad is a mouse for the display: its pointer stayed over maOS.

## 2027-01-02 — Steam's games at 60 images a second

**Decided** (Dock 0.7.29): DXVK and VKD3D, which draw Windows' games, hold them at 60. A game for Linux keeps its own setting.
**Why:** Alba, without a limit, held the Kubb at 100 °C, where the processor and the graphics slow down by themselves, and
its images came unevenly (11 to 38 ms each). The TV takes 120: VSync alone would not hold them.

## 2027-01-02 — Steam's games in the library

**Decided** (Dock 0.7.28, UI 0.9.140): a game Steam has installed is in the Bibliothèque and on the home by itself, for
every profile. Steam starts behind it, out of sight (`-silent`) and without the controllers (`-nojoy`); the pause menu
stops the game and everything it started.
**Why:** asked for by the owner. Deaf to the controllers, Steam does not open its store when Home is pushed.
**Accepted:** leaving from the pause menu stops the game where it is, with its last own save; one save for all the profiles.

## 2027-01-02 — Steam on the Kubb

**Decided** (Dock 0.7.26, UI 0.9.137): Steam's own full-screen interface behind a tile of the admin's profile, run as
YouTube is. Debian's package, installed by hand once. Home closes it, except in one of its games.
**Why:** the owner wants their Steam games from maOS. Steam's interface signs in by a phone and installs with the
controller: nothing of it to remake.
**Not done:** gamescope, Valve's own display: not in Debian 13, and cage shows Steam well. Epic Games: put off by the owner.

## 2027-01-02 — Internet is called Navigateur

**Decided** (UI 0.9.136, Dock 0.7.25): its tile is mint green instead of violet. Its place on the home stays.
**Why:** asked for by the owner, who wanted a fresher, happier colour; no other app of maOS is green.

## 2027-01-02 — A page scrolled aslant no longer stops the display

**Decided** (Dock 0.7.25): Internet's mouse says one way of scrolling at a time.
**Why:** the display stopped, and maOS with it, when the right stick went aslant. Its kept trace names the check that
failed (`wlr_seat_pointer_send_axis`): wlroots 0.18 gives the source of a scroll to one way only, and refuses two ways
from two sources in the same frame.

## 2027-01-02 — A low keyboard that offers words

**Decided** (UI 0.9.135, Dock 0.7.24): three rows of letters. The digits, the signs and the accents come in their
place with R1; erasing, the space, the capital and OK are buttons of the controller, said on the sides. What is
written is said in the keyboard only when its field is not seen above it. In Internet, three words are offered
for the one being written, each taken with one button (L2, R3, R2): 15,000 French words, kept in the console.
**Why:** the owner found that it took the whole screen: 57 % of its height; now 24 %, 31 % with the words.
Steps and presses for a letter, over the 20,000 most used French words: AZERTY in three rows 3.99; with the digits
beside the letters 4.56 to 4.69, above them 4.32; in two rows 4.51; alphabetical 4.22; with three words offered 2.08
(2.57 for what one searches, 3.59 without).
**Not done:** words learnt from what is written: everyone in the house shares Internet.

## 2027-01-02 — Google without its AI Mode

**Decided** (Dock 0.7.23): in Internet, our extension hides Google's AI Mode: its button, tab, history, and the
buttons that open it under the search bar. The answers above the results stay.
**Why:** asked for by the owner.
**Not done:** the blocker's own filters, which did not take ours from its settings file.

## 2027-01-02 — Firefox speaks to the display itself

**Decided** (Dock 0.7.22): Firefox runs on Wayland, no longer through X11. The display's last crash is kept
on the Kubb (`~/dock/crash`).
**Why:** the display (cage 0.2.0) stopped while the owner was searching, and maOS with it. Its trace: a click
when no window has the keyboard (`press_cursor_button` asks nothing first). That comes when an X11 window is
hidden without being closed. Through X11, each menu of Firefox was also such a window, out of its place.
**Not done:** our own build of cage: one more program to keep up to date.

## 2027-01-02 — One keyboard, for maOS and for Internet's pages

**Decided** (Dock 0.7.21, UI 0.9.134, shell 0.4.103): `ui/js/keyboard.js` draws and drives the keyboard. maOS
uses it for its fields; the browser's extension draws the same one over the page. Square erases,
held too, Triangle is a space, L1 and R1 the capital and the signs, Options is OK; the ring goes round.
**Why:** the owner found it tiresome. And for Internet, Firefox was put away to show maOS's page behind:
on the TV the display stopped once in doing so, and maOS with it.
**Also:** a button that closes a menu is no longer given to the game behind it while it stays down.

## 2027-01-02 — Internet on the Kubb, without ads, with the controller

**Decided** (Dock 0.7.20, UI 0.9.133): an Internet tile on the Kubb: Debian's Firefox with uBlock Origin, a
program over maOS's page. The left stick is the mouse; texts are written with maOS's own keyboard.
One browser for the whole home, closed by Home, its pages kept.
**Why:** the owner wants to browse from the sofa, without ads. Chrome now limits what its blockers may do;
Firefox takes the whole uBlock Origin, and was on the Kubb already.
**Not done:** the portable console: Firefox there would be another program, and it has a touch screen.

## 2027-01-02 — maOS's own icons, one family; four covers in a row

**Decided** (UI 0.9.131): the same drawings, one size to the eye, centred: three equal books, a taller
controller. A service keeps its own logo, as it is, on a white tile: YouTube.
The Bibliothèque shows four covers in a row, on both consoles: one rule, whatever the screen.
**Why:** the owner saw the triangle off its middle, books of different sizes, a controller smaller than
the rest, and three covers in a row too big on the TV. Chosen among four families (cartridge, outline,
two objects).

## 2027-01-02 — YouTube on the Kubb, without ads

**Decided** (Dock 0.7.19, UI 0.9.130): a YouTube tile on the Kubb, played by VacuumTube, a program
over maOS's page like the games. One account for the home, kept on the Kubb. Home closes it.
**Why:** the owner wants YouTube without ads from maOS. It refuses to be shown in a frame, as web
apps are here; its page for televisions is made for a controller.
**Known:** YouTube may break it at any time (protected videos, seen once as a guest), and leaving
its ads out is against its terms: an account of its own.
The same day, Manettes and Manette go from green to orange, as the owner asked: more cheerful.
**Not done:** Netflix, Disney+, Prime Video and Canal+: poor picture on Linux, sites made for a
mouse, and nothing solid against their ads.

## 2027-01-02 — The Kubb no longer sleeps by itself

**Decided** (UI 0.9.128): the lock screen left alone for 5 minutes goes black on the Kubb, and no
longer puts it to sleep. Sleep comes from its button or from maOS's. The console keeps its 10 seconds.
**Why:** the owner works on it with the TV off. Nobody unlocks it then, so it went to sleep 5 minutes
after each start and each wake, over an update or a measure.

## 2027-01-02 — The processor held at 3.0 GHz during games

**Decided** (Dock 0.7.18): for the time of a game the Kubb's processor still wakes up at once,
but goes no faster than 3.0 GHz. `tools/dock/speed.sh` gives the right to (run again once, with sudo).
**Why:** the owner saw small jerks in Double Dash. The processor ran at 4.4 GHz for half a core of
work, reached 100 °C and held itself back. Held at 3.0, 53 °C and pictures as even.
**Tried instead:** waking up slower: cooler too, but more pictures came late.

## 2027-01-02 — GameCube games at 60, wide where it suits them

**Decided** (Dock 0.7.17): 60 pictures a second is the aim for every game; 120 is not
sought. European GameCube games get "60 Hz" from the console's own settings, all of them;
the wide picture is said game by game (`"wide": true`, `add-game.sh --wide`), Double Dash first.
**Why:** each start emptied those settings, so Double Dash offered 50 each time. Wide is
Dolphin's trick: right in some games, wrong in others.
**Tried instead:** Double Dash rebuilt for computers (QilinRecomp 0.10.2). Same race, same 60
and same width, 5 to 10 °C cooler; but its European version is experimental, and 120 took the
Kubb to 100 °C. Not worth a second program for what Dolphin does.

## 2027-01-02 — Ocarina of Time rebuilt for computers, not emulated

**Decided** (Dock 0.7.16): on the Kubb, this one game runs in Ship of Harkinian, at 60
pictures a second, in place of the emulator. Same game in the library, same rom.
- Found by the rom's checksum: no new field in the packages, nothing for the server to know.
- Run by Dolphin's own code (`dolphin.py`): a program with a window, a save made of files.
- Fetched from its own release, never copied in ours: it has no licence that allows it.
- The emulator's save cannot follow: put aside, the game begins again.
**Why:** the owner found it jerky. The Kubb was not late: the game itself draws 17 pictures
a second. No setting of the emulator changes that.
**Cost:** one more program, for one game. Worth it only for games this much played.

## 2027-01-01 — The right stick the other way round, game by game

**Decided** (Dock 0.7.15): a GameCube game says `"invert": "x"`, `"y"` or `"xy"` in its info
(`add-game.sh --invert`, also for a game already there), and its right stick is turned round
in Dolphin. The other games keep theirs.
**Why:** Tak's camera turns the opposite way to today's games. maOS writes Dolphin's controllers
again at each start, so a change made in Dolphin itself is lost.

## 2026-12-28 — The server sends its own copy to Google Drive

**Decided** (server 38): each night the server sends everything but the games to the
owner's Google Drive, 11 copies at most (7 days, then 4 weeks). Set in maOS Admin ›
Réglages, by a code typed at Google.
- Written with Python's standard library, like the rest: no rclone to install and update.
- The access is limited to the files it made (`drive.file`), made by the owner in their own
  Google project: no secret of ours in a public repository.
- An old copy is erased only after the new one arrived whole (checked by its MD5), and by the
  copies there are, not by the date: a house away for two months loses none.
- Not encrypted: a lost password would make every copy useless. The owner was told.
- Copies have the shape of `tools/backup-server.ps1`'s, put back the same way.
**Why:** the only copy outside the server needed a PC switched on, and nobody knew whether it ran.

## 2026-12-27 — One place says what is on top

**Decided** (UI 0.9.127, shell 0.4.102): `ui/js/pages.js` keeps the open pages, the last one
on top, and the order of what covers them (the lock, an app, a game's menu). Retour, Home, the
controller's ring and the lock ask it; before, three lists of names had to agree.
Found on the way: Paramètres opened from a notice in the Bibliothèque was over it, but Retour
and the ring acted on the Bibliothèque behind.
- `core.js` is cut in four: `core`, `feedback`, `pages`, `catalog`.
- The portable's interface files, their swap and the way back are apart (`UiFiles`), tested with
  real files. The portable's page has its own test (`hand-test.mjs`). The Kubb's sleep is
  also tested with a server that does not answer, a disk that refuses, a page that crashed.
- The plan for two consoles is built: its document says what is left.
**Why:** the last step of the audit: a page added later cannot be forgotten by Retour.

## 2026-12-27 — What the family does not use is gone

**Decided** (UI 0.9.126, Dock 0.7.14, shell 0.4.101, server 37). Removed:
- Avatars and badges to unlock. A member keeps their photo, and it is all they wear: on
  the server's first start, an avatar they wore becomes their photo.
- Packs and codes ("Activer un code"). The games still in a pack go back to the library.
- The free games the console downloaded by itself, and installing a phone by QR code
  (`installer/`, the shell's provisioning).
- The Windows tools that did what maOS Admin or GitHub do: `release.ps1`,
  `build.ps1 -Publish`, `pack-game.ps1`, `push.ps1`, `link-server.ps1`, `make-pack.py`.
- The GitHub key (the repository is public), the phones that are not ours (MIUI, 32-bit
  processors), RetroArch's and ntfy's leftovers, the Wi-Fi held on 2.4 GHz.

Kept: DS games on the Kubb; members, since they carry the shared saves; the old
`/sdcard/maOS` folder, still read; `pack-app.ps1`, the only way to make a `.mapp`.
What the server put aside (`packs-removed/` 30 days, `avatars-removed/` a year) is erased
later. A console not updated yet still works with this server: a code or an avatar is
refused, nothing else. Supersedes "Family members, unlocks and protected apps" for the
unlocks, and all that is said of packs below.
**Why:** the owner wants fewer things, each of the highest quality.

## 2026-12-27 — maOS Admin opens whatever it kept

**Decided** (server 36): a screen kept on the device by an older version of maOS Admin and
no longer readable is dropped, and the fresh one loaded; an answer that fails is said.
**Why:** on the owner's phone the Jeux tab did nothing: its kept screen dated from before
"Stockage" and stopped the page before it asked the server.

## 2026-12-27 — Twelve faults found by the audit

**Decided** (UI 0.9.125, Dock 0.7.13, shell 0.4.100, server 35), each with its test:
- Portable: only the interface on the screen is on trial (`Trial`), not one that waits for
  "Redémarrer". A game that cannot start is left by a touch, Retour or Home. A save that is
  there and cannot be read stops the game from starting (`SaveFile`): never taken for none.
- Kubb: asleep in the admin's game, the lock comes once the game is left. Sleep and off
  wait for the saves to be sent (7 s at most). A connection cut in the middle is only "no
  network" (`server.ask`); the updates' loop survives anything and looks again after a
  sleep. A GameCube save that cannot be written is tried again, said, and found at the next
  start. The network is asked each time; its cable counts.
- Both: Home closes every page, one over another; notices show over the lock.
- Server: a game named as another console's gets its own id (`tetris-gb`). What is removed
  is erased after 30 days (games, packs) or a year (saves). An update takes only a version
  whose tests passed (tag `server-v<version>`, release.yml) and puts the one before back
  if it does not answer.
**Why:** the owner wants maOS of the highest quality before anything is removed from it.

## 2026-12-27 — The admin's lock lets the players through, and holds at a restart

**Decided** (UI 0.9.124, Dock 0.7.12): over the lock screen, the admin's code pad has
"Changer de profil": the players, without the code; what the admin left open is closed.
maOS started (or loaded) again on the admin profile opens on the lock screen, its code asked.
The Kubb's shell changes its version only to start again, so that the new interface
is on the TV without anyone pressing "Redémarrer".
**Why:** a console left on the admin profile kept everyone else out, and a
restart let anyone in as the admin. The owner is away from the Kubb.

## 2026-12-27 — The Kubb faster for a game only

**Decided** (Dock 0.7.11): the graphics chip's slowest pace and the processor's wake-up
are raised at a game's start and put back at its end, not for good.
Nintendo 64 games stay the Kubb's: the owner does not want them on the portable console.
**Why:** games were late one picture in ten with the machine almost idle (KUBB.md,
"Speed"); always on, it would be 18 °C hotter for nothing.

## 2026-12-27 — The Wii Remote, by a controller

**Decided** (Dock 0.7.10): a Wii game that does not take the GameCube's controllers says
`"controller": "wiimote"` in its info (`add-game.sh --controller wiimote`). Dolphin then
imitates a Remote and its Nunchuk: right stick to point (it stays on the screen), left
stick for the Nunchuk's and its lean, Cross A, R2 B, L1 C, L2 Z, Circle and R1 to swing.
An NKit image is taken when its checksum is the whole disc's in the public list.
A core that draws with OpenGL has its picture taken a frame later, without waiting.
**Why:** Avatar, asked by the owner. Waiting for the graphics chip made Ocarina of Time
late one frame in five.

## 2026-12-27 — On/off for the discs only, Supprimer for the rest

**Decided** (UI 0.9.123): Désactiver / Activer is for what the server has not: the discs, on
the Kubb alone (one the server has is deleted, as the rest). All the rest (small games, N64, apps) has Supprimer, confirmed: it is
installed again from the server. One of them turned off before is on the home again.
Takes back part of "A game may be turned off without leaving the console".
**Why:** said by the owner, who turned the app Cadeau off when they meant to delete it.

## 2026-12-27 — The Nintendo 64, on the Kubb

**Decided** (UI 0.9.123, Dock 0.7.9, server 33): N64 games (`.z64`, `.n64`, `.v64`)
are the server's as the other small ones, and played on the Kubb by
`mupen64plus_next`. Our player lets a core draw with OpenGL, out of sight, and reads
its picture back: the pause menu and the save pill stay the same for all. The sticks
reach the cores that know them. The core is added to the pinned release, the others
untouched, for the save states kept. The portable console is not offered them until
they are tried on it.
**Why:** asked by the owner, for Ocarina of Time. Drawn by the processor instead, the
picture would keep the N64's few lines on a large TV.

## 2026-12-27 — The Wii, on the Kubb, with GameCube controllers first

**Decided** (UI 0.9.122, Dock 0.7.8): a Wii disc is sent, installed, played and saved
as a GameCube one is, by the same Dolphin. Its save is the game's files in the Wii's
memory, in the same zip. The controllers are the GameCube's, which some Wii games take
(Mario Kart Wii), with the buttons of Double Dash; the Wii Remote comes with the first
game that needs it.
**Why:** asked by the owner. Said by step 8 of the plan to begin with the Classic
Controller: the GameCube's was there already, and has the same games' buttons.

## 2026-12-27 — A Wi-Fi known is joined again without its password

**Decided** (UI 0.9.121, Dock 0.7.7): after "Déconnecter", the Kubb joins a network it
keeps in one tap. A new password is tried apart, and replaces the one kept only once it
works; else the Kubb goes back on the network that worked. "Mot de passe incorrect" is
said only when the network refuses it (before: for any failure after typing one); the
real reason is in the journal. The Wi-Fi's power saving is off on the networks joined
from maOS: the Kubb is on the mains.
**Why:** the owner's right password was called wrong on the TV, and the Kubb stayed cut
off until it restarted.

## 2026-12-27 — No uninstall button on a disc

**Decided** (UI 0.9.120): a GameCube game has Désactiver / Activer and its saves, no
Désinstaller: it is on no server to install it again from, only on the computer. The
small games and the apps keep theirs.
**Why:** asked by the owner, who had asked for on/off instead of uninstalling.

## 2026-12-27 — A game may be turned off without leaving the console

**Decided** (UI 0.9.119): the Bibliothèque's panel has Désactiver / Activer, for a
game or an app. Turned off, it is not on the home, and stays installed with its saves,
dimmed in the Bibliothèque. Désinstaller is a round button beside it, still confirmed. For the console, every player, as installing is.
**Why:** asked by the owner: a disc sent to the Kubb is long to send again.

## 2026-12-27 — The discs live on the Kubb, not on the server

**Decided** (Dock 0.7.6): a GameCube game goes from the computer straight to the
Kubb (`tools/dock/add-game.sh`), the only console that plays it. The server keeps
its saves, and the small games, which every console installs from anywhere. A game
may have several discs. Nothing of it is listed on the server: the portable shows
only what it can run.
**Why:** four discs took 3.7 of the library's 4.4 GB on a 20 GB server, and the
Kubb has 190 GB free. The Wii's discs are larger still.
**The price:** one copy; the originals stay on the computer.

## 2026-12-26 — The checks, shorter, and the same ones

**Decided**: no check removed. On main, a merge with exactly the files of a branch
whose checks passed is not checked again (`.github/already-checked.sh`; in doubt,
everything runs). maOS Admin's screens: phone and computer at once. The Kubb's: two
jobs at once. A release took about 6 minutes, mostly waiting.
The Kubb's installer also stops Chromium's "Save password?" bubble.

## 2026-12-26 — The game's green check: once in 2 minutes at most

**Decided** (shell 0.4.99, Dock 0.7.5): 2 minutes at least between two checks for the
game's own saves (10 s before): a game that saves by itself all the time would show up
to six a minute. Every save is still written, and a failure still said. The pause
menu's save is always said. A second save within 2 minutes says nothing.
**Why:** asked by the owner.

## 2026-12-26 — An Xbox controller's pairing is held until its buttons are read

**Decided** (Dock 0.7.4): paired from the TV, a real Xbox Series controller (firmware
5.09, BlueZ 5.82) stayed on "Connexion…": connected, no buttons. maOS sent "connect"
and closed bluetoothctl as soon as it was paired. Paired by hand with bluetoothctl kept
open, Linux read its services and made it a controller. So for low energy maOS answers
BlueZ's question, sends no "connect", and keeps it open until the buttons are read
(30 s at most). Classic controllers: unchanged.
The installer also writes the delays set on that Kubb (`/etc/bluetooth/main.conf`);
alone they were not enough, and whether they are needed is not known.

## 2026-12-26 — Xbox controllers on the Kubb, by low energy

**Decided** (UI 0.9.118, Dock 0.7.3): the Xbox controllers of today speak only
Bluetooth low energy, which the search left out for the Redmi's sake. It now listens
to it in turn, never together, and takes only an Xbox controller from it. A classic
one that low energy also showed is forgotten by BlueZ before it is paired, so the
Redmi still pairs by classic Bluetooth alone.

## 2026-12-26 — Every save is confirmed: a check, then a cloud

**Decided** (UI 0.9.117, shell 0.4.98, Dock 0.7.2): one small pill at the top, "Sauvegarde" and an icon, the same on both
consoles. Green check: on the console, during the game. Blue cloud: the server has
it, back on the home (saves still leave after the game). Grey struck cloud: made in
this game and not on the server yet; it goes at the next backup. Before, only the
pause menu's save said anything, and a save that failed on the TV said nothing.
- Said only once true: the Kubb's player draws the check when the shell answers that
  the save is written; the cloud counts what the server took, not what another
  console made, and nothing on the first backup after linking.
- The game's own save is looked at every 2 s (30 s before). The same for two looks:
  the player saved. A game that writes there all the time is kept every 30 s without
  a word, and there are 10 s at least between two checks.
- Not yet: the check during a GameCube game (Dolphin has its own window). Its cloud works.

## 2026-12-26 — What served other homes is gone

**Decided**: maOS is one household's. Removed: the showcase site (its address now
opens maOS Admin by cable), the old installer's page and design, the list of
Xiaomi's own apps to bring back when maOS is removed (the console is on crDroid),
the Linux way to link a console. Kept: all that sets up the Redmi, the Kubb and
the server again.

## 2026-12-26 — Diffusion and the link to the Dock are gone

**Decided** (UI 0.9.115, shell 0.4.96, Dock 0.7.0; step 7 of
`docs/PLAN-DEUX-CONSOLES.md`): the two consoles share the family's server and
nothing else. Removed: the portable's own Wi-Fi network, the link and its key, the
interface and the games sent over it, Miracast, "Jouable sur Dock". This ends
"maOS on the Dock" and "The whole console on the TV".
- Each console shows only what it can run: a GameCube game is neither on the
  Redmi's home nor offered to it.
- The word "Dock" leaves the interface. It stays in names that updates depend on:
  the folder `dock/`, the releases `dock-v…`, the service `maos-dock`.
- Manette comes back after the screen went off: Android takes the role of
  controller from an app that is not in front, so maOS asks for it again, and the
  lock screen waits until Manette is left.

## 2026-12-25 — The Redmi is a Bluetooth controller of the Kubb

**Decided** (shell 0.4.94, UI 0.9.113, Dock 0.6.4): a "Manette" app on the Redmi
makes it a standard Bluetooth gamepad (Android's HID device profile, which its
crDroid has). The Kubb needs nothing of its own for it: one more controller,
paired once in Manettes, that comes back by itself. A short press on Home is the
controller's, a long one leaves. The screen is black, not off: Android gives an
app no button while it is off. No waiting time before Diffusion goes.

## 2026-12-25 — The Kubb puts the TV's mode back itself

**Seen**: the first real sleep. The controller woke the Kubb, but the TV stayed
black. The screen was in the TV's preferred 4K at 60 Hz, and still black once back
in 1080p; the picture came when the output was switched off and on (the owner
pressed Cross at about the same time, so this is likely, not proven).
**Decided** (Dock 0.6.3): 2 s after waking, the shell switches the output off and
on; and it looks at the mode every 5 s and puts 1080p (or `dock/mode`) back.

## 2026-12-25 — Games are played from the home only

**Decided** (UI 0.9.111): in the Bibliothèque, ok or a second tap on an
installed game no longer plays it. ok goes to its panel (Désinstaller, its
saves), as it goes to Installer for the others; the "Options" sign on the panel
is gone. The Bibliothèque manages, the home plays.

## 2026-12-25 — The Kubb sleeps, for this household only

**Decided** (Dock 0.6.1, UI 0.9.110; step 5 of `docs/PLAN-DEUX-CONSOLES.md`):
- The Kubb sleeps (it was forbidden: "The Dock never sleeps"), from maOS and by
  its button. All the ways to sleep or go off pass by logind, which waits for
  maOS: one place puts the game away (`dock/power.py`).
- A game sleeps where it is, in memory; its own save is written and sent first.
  The save state is not touched: it is the player's.
- maOS is made for one household. No first installation guided on the TV; what
  serves other homes or devices leaves the repository, in a change of its own.

## 2026-12-25 — The Dock is a console of its own

**Decided** (Dock 0.6.0, UI 0.9.109, server 31; step 4 of
`docs/PLAN-DEUX-CONSOLES.md`): with no portable console on it, the Dock no
longer waits: it is a maOS console, with its players, games, apps, saves and
link with the server on its own disk. This replaces "the Dock keeps nothing of
the family" of the entry "maOS on the Dock".
- The same interface and the same bridge: `dock/local.py` answers what the
  portable's shell answers over the link. While a portable is on the Dock
  (Diffusion, unchanged) the portable answers, and the Dock's own data is not
  shown; when it leaves, the Dock is itself again. A game of the Dock's own is
  never cut by a portable that arrives: it waits.
- Linked without a camera: the server's address is typed once on the TV, which
  shows a QR code and four letters; maOS Admin, opened by the code, shows the
  same letters and says yes. The key goes once, to the machine that asked. A
  console's name already taken by another machine is refused.
- A new Dock takes the family's members as its players; one that has players
  keeps them.
- Its updates come from this repository's releases, checked against the SHA-256
  GitHub gives. An interface that does not say `ready` in 40 s, or a shell that
  does not stay up, gives its place back to the previous one (`dock/updates.py`,
  `tools/dock/keep.sh`) and is not taken again. Never during a game.
- `~/dock/dock-only` (an empty file) makes it the screen of the console only, as
  before.

**Not covered:** the programs that start the display (`session.sh`, `kiosk.sh`)
still change with `install-dock.sh` only. Packs stay on the server.

**Tested** with the real server: `tools/ci/dock-local-test.py`,
`dock-alone-test.mjs` (Chromium), and `family-test.py`, where the two
consoles' own programs play against each other.

## 2026-12-25 — The console's profiles play their member's saves

**Decided** (shell 0.4.93, UI 0.9.108; step 3 of `docs/PLAN-DEUX-CONSOLES.md`):
a profile linked to a member has its games' own saves in step with the
family's server (`FamilySaves.java`). Nothing moves on the console: the same
files in the same folders, and the copy each console sends stays as before.
- The newest save is taken when a game starts (2.5 s at most: no network, no
  waiting, it plays with the one it has), at maOS's start, when the screen
  comes on and after a game.
- Taken only over a save the server already has, never the one of the game being
  played, never while the console is on the Dock (a game there has read it).
- When two consoles moved on, the game's start asks which save goes on, on one
  page with the two; Retour leaves both as they are.
- Only the games installed are concerned: the game's file says its system.

**Tested** with the shell's own code against the real server, two consoles,
cuts and restarts (`tools/ci/family-test.py`).

## 2026-12-25 — A save belongs to a member, and no console wins over another

**Decided** (server 30; step 2 of `docs/PLAN-DEUX-CONSOLES.md`): beside each
console's own saves, untouched, the server keeps the members' saves, the same
for every console: `/v1/family/saves/<member>/<system>/<file>`.
- A console says which version it started from. When another one moved on
  meanwhile, both are kept: the first to arrive stays the current one, the
  other waits, and one is chosen in maOS Admin (or on a console). Never by the
  clock: two consoles' clocks may disagree, and a later save is not a better one.
- An answer lost on the way is not a conflict: the same save sent again is
  known by its content and the version it came from.
- Past versions are thinned like the others (10 newest, hourly, daily for 30
  days); the current one and those that wait never are. Any can be put back.
- Deleting is refused to a console that does not know the newest version, and
  a save played since comes back. A member removed: their saves are kept aside.
- Save states stay with their console: they are one emulator's.
- A profile deleted on a console can be given back, from the lists it sent before.

**Not yet:** no console uses it. The Redmi comes first (step 3).

## 2026-12-25 — A sound base before two consoles

**Decided** (the owner): the Dock's PC becomes a console of its own, joined to
the handheld by the family's server (`docs/PLAN-DEUX-CONSOLES.md`, a plan).
First, what an audit found that matters either way (server 29, shell 0.4.92,
UI 0.9.107, Dock 0.5.12):
- **No answer is not "nothing".** On the TV, a console slow to give its storage
  passed for a new one, and "Joueur 1" was written over the family's profiles.
  The page asks again, and never starts from nothing.
- A console linked again keeps the players the server knew for "Récupérer",
  before its own list replaces them there. Deleting a profile asks twice.
- The server keeps past versions of saves (not of save states) and of the
  profiles: the 10 newest, one an hour for a day, one a day for 30 days.
- Saves are on the disk before they replace the last one, on the console and
  on the server; one that fails is said on the screen. A damaged GameCube card
  is put aside. 200 MB always stay free; a game that does not fit leaves nothing.
- Releases are published after main's checks, not beside them. A shell waits
  for the TV too, and is tried 3 times. An interface older than a broken one is
  never taken; its trial does not run while the screen is off.
- The page's process dying gives a new page, not the end of maOS; a root
  command that hangs is given up after 3 minutes.

**Left as is:** the link's own faults (a cut not seen, a frozen retro game): the
link goes away with the second console.

## 2026-12-25 — The console's own controller is player 1; the made-up console refuses too

**Decided** (shell 0.4.91, UI 0.9.106, Dock 0.5.11): the G8 is always player 1
and its seat waits for it (the owner). Forgetting a controller forgets its
place.
**Found:** the Dock had never known the console's controllers. It asked
`listControllers`, which the console refuses (kind "screen": the screen's own
answer), so every game started with the Dock's only: the G8 became player 1
beside the first of them, then, with the entry below, player 2 at its first
button. It now asks `listPads`.
**Why the tests missed it:** the made-up console answered everything. It now
refuses what the real one refuses, `bridge-check.py` checks what the Dock's
shell asks by itself, and a refusal is written in the console's log.

## 2026-12-25 — One list of players, for every game

**Decided** (shell 0.4.90, UI 0.9.105, Dock 0.5.10): maOS alone says who is
player 1 to 4 (`docs/CONTROLLERS.md`, "Players"); games are always given four
controllers and neither count nor open any; a controller is known by what it
is, and one that is nobody's is ignored.
**Why:** each part had its own idea of it. A GameCube game counted the
controllers once, at its start: a late one did nothing. The console named its
own by their place in a list, and when the Dock had lost that list they all
became player 1, beside the one already there. The retro player also opened the
Dock's controllers itself, all as player 1.
**Not** a fix per game (the owner): every engine goes through the same scenes
in the tests, and the next one will too.

## 2026-12-25 — The Dock's PC starts with the least it needs

**Decided**: `tools/dock/fast-boot.sh`, part of the installation: no start-up
menu, the machine's own drivers only in the initramfs, no wait for the network
nor for the other services before the kiosk. About 14 s less on the Kubb.
**Why:** a console on the TV should not feel like a PC starting. The initramfs
is checked for the disk's drivers before it is kept, and `undo` exists: a
start that fails cannot be repaired from the console.

## 2026-12-25 — The Dock only when asked; the interface speaks for itself

**Decided** (shell 0.4.89, UI 0.9.104, server 28): the console goes on the
Dock only by "Diffuser" in Diffusion. No Bluetooth announcement any more, nor
the look at the TV of the entry below. Going there closes the app open on the
console: it played on under the black page, its sound beside the TV's.
**Why:** the owner: a console that leaves by itself is a surprise.
**Also:** no QR code for the packs' codes (they are typed), and no sentence
that explains where things are or what a page is for: a label, a state, an
error, nothing else.

## 2026-12-25 — A TV that is off does not get the console (superseded the same day)

**Decided:** the Dock announces itself only while the TV is on
(`tools/dock/tv_on.py`). **Why:** an LG TV that is off stays "connected" on
the cable, and the console went to a black TV. No CEC on the Kubb, and nothing
else on the cable changes: what tells is a one second cut when it goes on, and
its answer on the home network. **When in doubt, on:** a Dock that calls for
nothing is a nuisance, one that never calls is broken.

## 2026-12-25 — An app may know the console's players

**Decided** (UI 0.9.102): `"profiles": true` in an app's package gives it the
profiles' names and colours. **Why:** the owner: a game of Z3RO is joined as
one of the console's players, not under a name typed on each phone.
**Limits:** only an app that asks, only names and colours: Z3RO is on the
Internet, the family's pictures stay at home.

## 2026-12-25 — Apps for the TV only; the Dock reaches the Internet through the console

**Decided** (UI 0.9.101, server 27): an app may say `"dock": true` in its
package, as GameCube games are: played on the TV, "jouable sur Dock" on the
console alone. And the Dock's connection to the console takes its route and
its names (`ipv4.never-default no`, `ipv4.ignore-auto-dns no`).
**Why:** Z3RO (maPlay), a game on one big screen and everybody's phone, lives
on the Internet: docked, the Dock had no way out and showed nothing. The
console was already sharing its Wi-Fi; the Dock refused it. Rule 4 stands:
maOS, the retro games and the saves never need it.
**Rejected:** passing the pages through the link (its live connections too:
much code for what Android already does).

## 2026-12-25 — The TV gets the whole range of colours

**Decided:** before the kiosk starts, `tools/dock/full-range.py` has the
Dock's graphics driver send every level (0 to 255) to a TV whose EDID says it
can choose, and tells it so. **Why:** the owner found the colours dull; Intel's
driver sends 16 to 235 at a TV's modes, and many TVs show that duller. Only
possible while nothing draws on the screen, so not in the kiosk itself.

## 2026-12-25 — Controllers are managed on the Dock only

**Decided** (UI 0.9.100, Dock 0.5.8, shell 0.4.87): an app "Manettes" on the
TV: the players' order (can be changed, and is remembered), the batteries,
pairing with the Dock. "Manettes" leaves the console's Paramètres.
**Why:** the owner: several controllers are for playing together, on the TV.
Paired with the console, a controller was the TV's only while the console was
there. The shell keeps its methods: an older interface still calls them.

## 2026-12-25 — Every controller does the same; GameCube on the Dock; no save lost

**Decided** (Dock 0.5.7, shell 0.4.86, UI 0.9.99, server 26): a controller linked to the
Dock itself (a DualShock 4 by Bluetooth) is read by the Dock's shell
(`dock/pads.py`), kept from every other program, and said in the console's own
words. The menus, the games and the apps cannot tell where a controller is
linked: same buttons, same players' list (the console's first), and Home or PS
opens the same pause menu from any of them. The mapping goes by place, as on
the console.
**GameCube:** Mario Kart: Double Dash!! runs on the Kubb in Dolphin (a program
beside maOS, from Debian), two players tried, one with the console. The phone
is too slow for it: such games say "Jouable sur Dock". The console now
says how far its sticks and triggers are pushed (`maosAppAxes`), and Dolphin
takes every controller by a named pipe. For the pause menu, Dolphin is stopped
where it is (SIGSTOP) and its window put away: it offers no way to ask it from
outside. In the library like the others (the owner: "tout est un écosystème"):
on the server, installed on the console, copied to the Dock at the first
launch (4 MB/s: two minutes for this one) and kept there while installed. The
server knows a compressed disc by its number and the Redump list, having no
checksum of it. Packages: up to 1.5 GB.
**Saves:** the Dock now does what rule 3 said (`docs/DOCKED.md`, "Saves"):
until now, a save made as the console left was lost, and one it could not read
passed for none.

## 2026-12-25 — Saves deleted in maOS Admin

**Decided** (server version 26, shell 0.4.85): a console's page in maOS Admin
deletes a save. The console keeps its own copy, and would send it again after
the next game: the server therefore remembers what was deleted (`gone.json`:
its size and time) and gives the list with the saves; the console deletes
that very copy at its next backup. A save played since is another one: kept,
and sent. Nothing is lost: the server keeps the deleted save aside, and
"Remettre" puts it back.

## 2026-12-25 — The Kubb's first real installation: what it changed

**Built** (shell 0.4.85, Dock 0.5.2): the repository is cloned in
`~/maos-repo` (`~/maos` is the Dock's shell's own place, and the script now
refuses it); the installer keeps the clock right (systemd-timesyncd), as a
Kubb that had forgotten the date refused Debian's packages;
`pair-console.ps1` takes down the console's network and kills maOS as root:
Android refuses `am force-stop` for it, and the network made with the old
password stayed up, so the Dock could never join it. Chromium no longer
offers to translate maOS. maOS is exempt from Android's battery saving, which
cut the link 5 s after the console's screen went off, and a screen going off
while the Dock is being joined no longer stops it. The controller's buttons are sent to
the Dock from a thread of their own: Android refuses the network on its main
thread, so none ever arrived (CI, on a PC, could not see it). While on the Dock, the console's screen stays on, dark,
instead of going off after a minute (UI 0.9.98): Android gives an app no
button while the screen is off. It is black: a touch
shows "Arrêter" (no longer "Reprendre") for 5 s, so that there is a way out
when the TV or the controller is off, and taking the console in hand stops
nothing. The usual way is "Arrêter" in the Diffusion app on the TV, and the Diffusion page brings it back to the Dock ("Diffuser").
The rings are as thick on the TV, for its
size, as on the console.
**Decided:** the TV's waiting page says "En attente de la console", no
longer "Allumez la console près du Dock". **Why:** the owner's choice: the
interface does not give orders.

## 2026-12-24 — The Kubb set up by one script, its Wi-Fi card the console's

**Built** (`docs/KUBB.md`, `tools/dock/install-dock.sh`,
`pair-console.ps1`; shell 0.4.84, Dock 0.5.1): Debian 13 without a desktop,
cage and Chromium on maOS's page, maOS's shell and the starter as user
services; the key and the network's password drawn on the Kubb, given to the
console over USB, never through the repository. The console now fetches the
Dock's cores as soon as a Dock is set up, not only once on it (it may have
no Internet then).
**Why this way:** the Kubb needs no home network after its installation, so
its one Wi-Fi card is the console's (the Pi needed a second interface beside
its home Wi-Fi). The starter of the Pi is kept, the same file: it hands the
TV to maOS when the console links, scrcpy only standing in.

## 2026-12-24 — Apps on the TV: their own origin on the Dock too

**Built** (`docs/DOCKED.md`, "Apps on the Dock"; UI 0.9.97, shell 0.4.83,
Dock 0.5.0): an app carried in its package opens on the TV from the
console's files, at `http://<id>.apps.localhost:8480/`.
**Why this way:** the same rule as on the console: an app is its own origin,
apart from the interface's key. `*.localhost` never leaves the machine in
Chromium, so no name to set up and nothing reachable from the network. The
app's files stay on the console (rule 2: the Dock keeps nothing), read when
asked, the small ones kept in memory while it is there.

## 2026-12-24 — Games on the TV: the console's game and saves, a megabyte at a time

**Built** (`docs/DOCKED.md`, "Games on the Dock"; UI 0.9.95, shell 0.4.81,
Dock 0.4.0): a game started on the TV takes its core, its game and its saves
from the console over the link, plays in the Dock's player, and gives every
save back at once. The TV's pause menu is the console's, in the page.
**Why this way:** rule 2 and 3: the Dock keeps nothing of the family (the
game and its saves live in memory for the game's length), and a save has one
home, the console. The cores are kept on the Dock: they are nobody's, and
the Dock has no Internet to fetch them again.
**New kind in the bridge, "dock":** what only the Dock answers (its game's
menu), checked against its shell, never looked for on the console.

## 2026-12-24 — The Dock's games: maOS's own small player

**Decided** (the family's choice, against RetroArch): the Dock runs games
with its own small libretro frontend, `dock/maos-play.py`, so that the TV
has the same thing as the console: the same pinned cores, the same saves
byte for byte, the same buttons, and maOS's pause menu (in the Dock's page).
RetroArch would have been quicker, with its own menu.
**How:** Python 3 and the system's SDL2 through ctypes, like the rest of
the Dock's shell (no build, brought by the console). Software video: the
cores maOS uses need no more.

## 2026-12-24 — The console updates the Dock's shell

**Built** (`docs/DOCKED.md`, "The Dock updated by the console"; shell
0.4.79, Dock 0.2.0): the APK carries `dock/`; a Dock older than it takes the
console's shell at its arrival, checks it, and starts again.
**Why:** rule 4, the Dock never needs the Internet; and one release holds
both shells, so they cannot drift apart.
**The key is the boundary:** whoever holds it can run code on the Dock;
it stays root-only on the console and private on the Dock.

## 2026-12-24 — On the Dock, two screens: the TV's and "Diffusion"

**Built** (`docs/DOCKED.md`, "The two screens"; UI 0.9.94, shell 0.4.78):
the TV hides what only concerns the console in hand (Diffusion, sleep,
brightness, power, Maintenance); the console shows "Diffusion" and may
sleep without dropping the link or the controller's power.
**Leaving** is "Reprendre", or simply taking the console away; the
console does not go back to the Dock until its screen goes off and on, so a
choice to leave holds.

## 2026-12-24 — The console's half of the Dock's link (built, not tried on the console)

**Built** (`docs/DOCKED.md`, "The console's half"; shell 0.4.77):
`DockLink.java` links to the Dock once it is on the direct network, proves
the key of `dock.cfg` (`KEY=`), gives the interface and answers only the
console's methods of the bridge, its own key in the key's place.
**Also:** every event of maOS goes through `MainActivity.emit`; while
linked, the controller's go to the Dock only, so maOS's own page never
moves (or starts a game) behind it.
**Why plain Java:** the same file runs on a PC against the Dock's shell in
CI (22 checks), since neither the console nor the Kubb is reachable from
there.

## 2026-12-24 — The Dock's shell, and the console's storage (step 3, the Dock's half)

**Built** (`docs/DOCKED.md`, "The Dock's shell"; UI 0.9.93, shell 0.4.76):
`dock/maos-dock.py` meets the console on the direct link (a key shared at
pairing, proved both ways), shows the interface the console gives it, and
offers it the bridge of `docs/BRIDGE.md`; tested in CI with a made-up
console.
**Found:** the interface keeps the profiles and settings in its page's
storage, not in the shell. On the Dock that storage would be the Dock's,
against rule 2. **Decided:** two bridge methods of the console's,
`getStorage` and `setStorage`; on the Dock the interface reads the
console's storage once and writes each change back, and never uses its own.
`getPlace` (`hand` or `dock`) also tells the interface where the console's
files are.

## 2026-12-24 — The emulators are pinned (built; the first pin still to run)

**Decided** (`docs/EMULATORS.md`, "Pinned cores"; shell 0.4.75): maOS keeps
its own copy of each libretro core it uses, in a GitHub release of this
repository (`cores-<date>`), listed with its version and SHA-256 in
`tools/cores/cores.json`. The console downloads a missing core from there
and checks it; the Dock will take the same list.
**Why:** libretro's nightly builds change every night at the same address,
so two devices could run two builds; in-game saves must stay readable on
the console and the Dock (`docs/DOCKED.md`, rule 3). The builds of one night
carry the same commit on every ABI: `pin-cores.py` checks it.
**Kept:** a core already on a console is not replaced (its save states keep
working); a core not pinned, or a pinned copy out of reach, comes from the
nightly builds as before.
**Hosting:** a public release, as the owner chose; each core's licence and
source are in its notes.

## 2026-12-24 — maOS on the Dock (design, not built)

**Decided** (`docs/DOCKED.md`): on the Dock, the console no longer sends its
screen as video. The Dock runs the same maOS (its interface and its games)
at the TV's size; only the controller's buttons and the bridge's calls cross
the direct link. Device: the Kubb mini PC (model to note).
**How, cleanly:** one interface and two shells that keep the same written
bridge (`docs/BRIDGE.md`, to write); the console owns all the data and
answers the Dock's calls, forwarded the same way for every method; the Dock
keeps nothing of the family; a save is never in two places; the console
brings the Dock its interface, shell and pinned cores, so the Dock never
needs the Internet.
**Why:** video costs picture (1024×472 at most), delay and battery. The
interface is a web page and the games are libretro cores: a PC runs both.
**Rejected:** the Kubb as a second console (its own games and saves: no
longer "the console on the TV"); the Kubb as the family's server (the
server runs all the time, the Dock does not, and travels).
**Revisits** "The Dock shows the whole console, by itself" (2026-12-22):
scrcpy stays as the fallback until this is built.

## 2026-12-24 — The Dock needs no network (built; console side not tested yet)

**Decided** (`docs/DOCK.md`, "The whole console on the TV"; shell 0.4.74,
UI 0.9.92): the console and the Dock meet with no network at all, neither
the router nor the Internet. Plugged into any TV, anywhere, the Dock shows
the console as soon as its screen is on.
**How:** the Dock announces itself by Bluetooth Low Energy while a TV is
plugged in and it is not linked (maOS's service id only, no name, an address
that changes), and stops once linked (its chip shares the radio with 2.4 GHz
Wi-Fi). Screen on and network down, maOS listens (low power scan, filtered
by the chip) and makes the direct network; the Dock looks for it every 4 s.
The network is always 2.4 GHz: the router's channel if the console is on a
2.4 GHz router, channel 6 otherwise. The console side moves from
`maos-dock.sh` into the shell (`Dock.java`); `dock.cfg` loses `DOCK=`, and
the Dock's port 8471 is gone.
**Why BLE:** the console used to ask the Dock by its name, through the
router, and took the router's channel; away from home it had neither. A
network made for 30 s at each screen on would miss a TV plugged in later;
a network made by the Dock cannot be seen (crDroid's scans are off while
connected) nor joined (one Wi-Fi connection only). BLE is apart from all
that, and a filtered scan costs little.
**The rule stays:** the Dock never calls the console (it would wake it in
standby); only the console acts.
**Revisits** "The Dock" (2026-12-21): "It never talks to the console
directly: both go through the server" still holds for web screens; the
whole console on the TV now goes over the direct link only. **For later:**
the console could give the Dock the page to open over that link, so web
screens need no server pairing either.
**Limits:** the Pi needs a wall plug (2.5 A); maPlay's web screens will need
the Internet through the console; Bluetooth stays on on the console. A
console on a 5 GHz router, the battery and the frame gaps are still to
measure.

## 2026-12-22 — A quicker interface (UI 0.9.90, shell 0.4.73)

**Measured** on the console, screen on the TV, with controller keys sent by
`input gamepad keyevent` and the frames read from `dumpsys gfxinfo framestats`
(from the press to the last frame): opening or closing a page took 0.8 s,
moving in the Bibliothèque left holes of 70 ms.

**Decided**:
- Animations take 0.12 to 0.24 s (0.35 to 0.5 before); the ring, the
  selection and the selected app's name change at once, without a fade
  (a fading ring or shadow is repainted for every frame).
- A cover is composed once in a canvas at the size of a card (`compose` in
  library.js), not with a CSS blur on each card and pictures decoded again at
  each size. On the first opening the covers come after the page.
- A direction held on the cross or the stick repeats after 300 ms, then every
  90 ms (400 and 130 before); vibrating no longer makes the page wait.

**Result**: Paramètres open in 0.34 s (0.86 before), the Bibliothèque in
0.55 s once its covers are composed and 0.9 s the first time after a start,
covers included (1.9 before); scrolling the covers has no hole above 26 ms.

## 2026-12-22 — The Dock shows the whole console, by itself (built)

**Decided** (built; `docs/DOCK.md`, "The whole console on the TV"): the Dock
no longer shows web screens only. When the console is on, at home, with a TV
on the Dock, its screen and sound go to the TV with scrcpy; asleep, the web
kiosk comes back. No command and no button: the family has nothing to start.
**Why:** retro games run on the console, and the Redmi has no video output.
The first trials stuttered badly; the causes were found one by one (crDroid's
Wi-Fi scans, bursts of data at each change of scene, a slow resend of lost
packets) and most freezes are gone.
**How the two talk:** a Wi-Fi network the console makes for the Dock alone,
since no cable can reach the router. The console starts everything: a Dock
that called the console would wake it in standby.
**The cost:** the console's battery while its picture is sent; 1024×472 at
most; a small delay. Miracast stays for TVs without a Dock.

## 2026-12-22 — The family console runs maOS's own kernel; USB controllers sleep with the screen (built)

**Decided** (built; `docs/CRDROID.md` "The kernel", `docs/CONTROLLERS.md`
"Standby"; shell 0.4.70, UI 0.9.87): the family console runs crDroid's own
kernel with one change, `tools/kernel/vbus_hold_off.patch`: a switch that
cuts the USB-C port's 5 V and the USB host. maOS cuts them when the screen
goes off with a USB controller plugged in (not while charging), and brings
them back when it comes on and at every start.
**Why:** the GameSir G8 has no battery and the phone kept powering it in
standby: about 200 mA, the phone never asleep, a full battery gone in a
day. Measured with the switch: 27–43 mA, as without the G8 (21 mA).
Everything short of the kernel was tried first and fails: the Type-C sink
role (the driver undoes it within 0.4 s), Android's port roles (need USB
PD), the charger's settings (read-only), Xiaomi's `pd_vbus` (a pulse
only), USB suspend (the G8 ignores it); no kernel modules; turning the
console off was refused (too slow to come back), so was a switch on a
cable (nothing to buy).
**The cost:** a controller no longer wakes the console (the power button
does; correction, same day: the G8 did wake it before, its power keeping
the phone half awake, see `docs/CONTROLLERS.md` "Standby"); each crDroid update needs the kernel
built and put back (`docs/CRDROID.md`, "Updating crDroid", step 5); until
then maOS does nothing and the G8 drains as before. maOS itself stays a
layer on Android: without the switch it behaves as before.

## 2026-12-21 — The Dock's device: the Raspberry Pi 3B (tested)

**Decided** (`docs/DOCK.md`, "The device"; nothing of maOS built): the
Raspberry Pi 3B at home becomes the Dock, and the Fire TV Stick is set
aside. A kiosk (`cage` and Chromium full screen, no desktop) shows a web
page at 1080p and 60 frames a second, with about 350 MB of memory to
spare.
**Why:** the Fire TV Stick Lite (2020) has a dead remote and a Fire OS most
likely too recent for LineageOS; the Pi was at hand, runs a plain browser
full screen, and drives HDMI-CEC itself. It gives up its previous job at
home for it.
**Still open:** HDMI-CEC on the family TV (the test TV has none); the
pairing with the server, how the server tells the Dock which page to open
and the `.mapp` line stay as in "The Dock" below, not built.

## 2026-12-21 — Family members and unlocks (built)

**Decided** (built; `docs/MEMBERS.md`; server 25, UI 0.9.86, shell
0.4.69): the first part of "Family members, unlocks and protected apps"
below. The server keeps the members, their pictures in a vault and their
unlocks; maOS Admin makes them (Famille); a console's admin links a
profile to a member, and the console keeps a copy of the family to show
their pictures offline.
**Why** this way: a console's key is already its pass, so consoles get the
vault's pictures with nothing new to pair; the photos are made small in
the owner's browser, so the original never leaves their device; a member's
id never changes, so renaming someone breaks no link; a console that
leaves its server forgets the faces.
**Left for maPlay** (step 4): phone and Dock passes, short-lived links,
protected apps: built with the game that uses them, not before.

## 2026-12-21 — Apps carried in their package; every button for games (built)

**Decided** (built; `docs/PACKAGES.md`, `docs/CONTROLLERS.md`; UI 0.9.85,
shell 0.4.68): the proposal below. An app package may carry the app in
`web/` (`"start"` instead of `"url"`); the shell serves it from the
console at `https://<id>.apps.maos.invalid/`, and an app asks for the
controller with `"pad": "menu"` (maOS's words) or `"game"` (every button
pressed and released, with its player), as messages in its frame.
**Why** this address: an app served from `file://` would share maOS's
origin and could read its key (`parent.maosKey`) and use the whole bridge;
its own `https` origin keeps it apart, gives it its own saves, and
`.invalid` never reaches the network, even if a request were not answered
by maOS. Buttons by place (south, east...) rather than by letter, as the
pads disagree on letters. Home and the Android back stay maOS's, so a game
never holds the console.

## 2026-12-21 — Apps carried in their package; every button for games (proposed)

**Proposed** (built since: see the entry above; `docs/PACKAGES.md`, `docs/CONTROLLERS.md`):
an app package (`.mapp`) may carry the web app itself, opened full screen
from the console, working without Wi-Fi, nothing of it online. And apps
get the controller: its words for menus, or, for a game, every button
pressed and released of every controller, each controller a player.
**Why:** the owner's first MCU is a fighting game for two players on one
console (`maattisc/mcu`), whose pictures of the family must never be
public; its story game, renamed MCU Visions, comes later.
**Planned with** the GameSir G8 Galileo work.

## 2026-12-21 — The Dock (proposed)

**Proposed** (design in `docs/DOCK.md`, not built yet; device to test):
an optional device plugged into the TV that opens the shared screen of a
web app itself (a maPlay game's big screen), through the family's server:
no lag, unlike Miracast. The console stays in hand and becomes the screen
of the player holding the controller. Docking is a choice in Diffusion
("Dock" or "Diffusion"), never automatic; switching any time does not stop
the game. First device to try: the Fire TV Stick at home (LineageOS if its
firmware allows), else the Raspberry Pi 3B.
**Why:** the owner wanted the TV without Miracast's lag for the family's
games; the Redmi Note 7 has no video out by cable.
**Revisits:** "Orientations" (2026-12-01, no maOS TV), for web screens
only; retro games stay on Miracast.

## 2026-12-21 — Family members, unlocks and protected apps (proposed)

**Proposed** (design in `docs/MEMBERS.md`, not built yet): with a server,
maOS, maPlay and their apps form one ecosystem, one role per brick, and
bricks only talk through the family's server. **Members** (one person of
the family, made in maOS Admin) to which a console's profiles may be
linked; optional in every maPlay game. **Unlocks** (member, kind, item,
from which brick, when), each brick ignoring kinds it does not know (an
app unlocks an avatar, maOS offers it). **Protected apps**: private content
kept on the server, given only with a pass (console key, a phone's pass
from the session's QR code, the Dock's key) by short-lived links.
**Why:** the owner's MCU, a story game for the family made with maPlay,
shows pictures of the family that must never be public, and the owner
wants clean integrations between maOS, maPlay and their apps.
**Kept:** everything works without a server; a profile not linked to a
member stays a local profile, as today.
**Also planned:** the controller passed to apps (`docs/CONTROLLERS.md`),
with the GameSir G8 Galileo work.

## 2026-12-21 — A removed console leaves; a pack opens from the list

**Decided** (server version 24): in maOS Admin, "Retirer cette console"
makes the console leave the list: its key stops working and its folder
(saves, profiles, its phone) is kept aside in `consoles-removed/`, like a
removed game in `library-removed/`. The button is on every console's page,
those already "(retirée)" included. A phone linked again by QR code takes
its console back only while the console is there ("Relier à nouveau"); after
"Retirer", it starts as a new console. Also fixed: clicking a pack did
nothing when the pack was not among those the page last remembered (a pack
made since): each pack's page now remembers only itself.
**Why:** the owner could remove neither a pack nor a console: a removed
console stayed listed, with no way to take it out.

## 2026-12-21 — A code's letters and digits are exactly as written

**Decided:** `O` is no longer read as `0`, nor `I` or `L` as `1`: a code
opens only with its letters and digits as written, like a password; the
case, dashes and spaces stay free. Codes drawn by "Générer" never had those
letters, so they open as before; a code someone typed with `O`, `I` or `L`
must be made again. Server version 23, shell 0.4.67.

**Why:** the owner's ask: a code is what one chose, so a puzzle can end on
`EL0N` and `ELON` not open it; reading look-alikes as one only helped drawn
codes, which never carry them.

## 2026-12-21 — A code is what one types, or one drawn

**Decided:** a pack's code is any 12 letters or digits, written
`XXXX-XXXX-XXXX`. Whoever makes it types it, or "Générer" draws one (as a
password field would); one code at a time: a pack is made with its code,
more are added on its page (`maos-server pack code`). Nothing else: no
`MAOS-` prefix, and a code with it is not read any more (cards printed
with it: type their 12 symbols, or make new codes); no count of codes to
draw at once. `O`, `I` and `L` are still read as `0` and `1`, so a code
opens however it is typed. The server refuses a code a pack already takes.
Server version 22, UI 0.9.84, shell 0.4.66.

**Why:** the owner's ask: the prefix carried nothing, and a code should be
what one wants (maPlay's Z3RO ends the code its puzzle gives), simply: a
field and a button, not options.

## 2026-12-03 — maOS Admin loads again after a server update

**Decided:** when the server runs a newer version than the page was loaded
with (updated from the page, or with `maos-server update`), the page loads
again on its own, then says "Serveur mis à jour : version N". Before, it
kept the old page's code: after the update to version 20 it still offered
ntfy, which the server refused. Server version 21.

## 2026-12-03 — Alerts in a Discord channel, ntfy gone

**Decided:** the server's alerts go to a Discord channel through its webhook,
and only there (ntfy is removed). A message per change: red for a problem,
orange for a point to look at, green once fixed; its title opens maOS Admin;
nobody is mentioned. Set in maOS Admin (Réglages › Alertes: paste the
webhook) or with `maos-server notify <webhook>`; the page never gets the
webhook back (whoever has it posts in the channel), only whether there is
one. A wrong webhook is refused at once (the first message fails). An ntfy
topic left from before is no longer used, and the check says so. Server
version 20.

**Why:** the family already reads Discord; one app less to install.

## 2026-12-02 — One restart for a whole update

**Decided:** when both the interface and the shell have a new version, the
interface is downloaded and put in place first (that restarts nothing), then
the shell is installed: its one restart starts maOS on the new interface.
Before, the shell came first, and the interface only at the next check, with
its own "Redémarrer": two restarts in a row. While a new shell waits for
nothing to be in use, no "Redémarrer" is offered for the interface either.
Shell 0.4.65 (its own update still comes the old way, the last time).

## 2026-12-02 — A way back from maintenance that always works

**Decided:** while the console is in maintenance (Paramètres › Maintenance ›
Basculer, Android's settings in front), maOS shows a notification that stays,
"Maintenance en cours · Toucher pour revenir à maOS". Touching it brings maOS
back and ends the maintenance (the kiosk is on again). Shell 0.4.64.

**Why:** in crDroid's settings, Android's own back did not lead back to maOS
(its navigation can be hidden, or its gestures need the ROM's own home
screen): the console was stuck there. The status bar is open during
maintenance, so the notification is always within reach; maOS, device owner,
grants itself the permission to post it.

## 2026-12-02 — Nothing restarts maOS while something is in use

**Decided:** while a game or an app is open, no update restarts maOS.

- A new shell (the Android app) is downloaded as usual, but installed (which
  restarts maOS) only once no game runs and no app is open. Meanwhile
  Paramètres says "Système X prêt : installé dès que rien n'est ouvert";
  closing the app or the game installs it a few seconds later. The page
  tells the shell with `setAppOpen` (shell 0.4.63).
- A new interface still installs in the background (it never restarts
  anything); its "Redémarrer" notice waits for the app to be closed.
- The Accueil button over an app sits in the bottom left corner (the one
  apps use least) and folds into a small round button after 3 seconds; one
  tap goes home. (A first try folded it into a faint dot top left: it sat on
  Shove's logo and nobody could see how to leave.) The gamepad's back and
  home still close the app at once, and an app may close itself with
  `parent.postMessage({ maos: 'close' }, '*')`.

**Why:** maPlay (party games in an app) and long games cannot be cut by an
update; and the button hid the corner of every app's page.

## 2026-12-02 — maOS Admin does not jump

**Decided:** nothing already shown in maOS Admin moves or changes size while
data comes.

- Every screen of the server's page shows at once what it showed last (kept
  in the browser), then the fresh data, in place and only if it changed. No
  more "Chargement…" line replaced by the screen.
- The first time, a skeleton holds only what is sure to be there, at its
  final size; what depends on the data comes below it.
- État is painted once (checks and update together); "Vérifier à nouveau"
  keeps the page and says "Vérification…" on its button.
- Messages that come and go have their line kept (by cable: "Connexion…";
  during an install, the phone's request takes the place of "Garder le
  téléphone branché."). The QR code's square is kept while it comes.
- The scrollbar's room is kept (`scrollbar-gutter`).

**Checked by the CI:** `tools/ci/admin-steady.mjs` opens every screen, by
server and by cable, on a phone and a computer, with every answer slowed
down, and fails on any shift (the browser's own measure, and every block
followed frame by frame). Server version 19.

**Why:** a page that jumps while it loads makes people tap the wrong thing,
and looks broken.

## 2026-12-02 — Wording of maOS Admin and the install

**Decided:** every text in maOS Admin (server page, cable mode, install
steps) and in the server's checks follows six rules:

1. Never address the reader (updated the same day: no *vous*, no *tu*,
   anywhere: console, maOS Admin, install, server, site). A step is an
   infinitive ("Brancher le téléphone à l'ordinateur."), a state is a noun
   phrase ("Session terminée.", "Codes affichés une seule fois."), a missing
   field says what is missing ("Il manque le prénom"). Never "Veuillez…".
2. One word per thing: console, jeu / appli, pack, code, sauvegarde,
   serveur, relier (never "appairer", "lier", "connecter" for the same act).
3. No jargon on screen: no adb, device owner, slug, token. Commands only as
   the fix under a check, for the person who owns the server.
4. Buttons are verbs: Relier, Mettre à jour, Créer un pack, Réparer.
5. Show only what needs attention: the État tab lists problems, the full
   list is one tap away; no paragraph that repeats the title.
6. Plurals and dates in French ("1 jeu", "2 codes", "Jamais vue",
   "hier 20:15"); server errors shown in French ("Ce nom est déjà pris.").

The page is named **maOS Admin** everywhere (title, home screen, pairing
page). Server version 16; with rule 1 everywhere: server 17, shell
0.4.62, UI 0.9.81.

"Vérifier à nouveau" also asks GitHub for the newest server version again
(at most every 30 seconds; otherwise every 10 minutes). GitHub itself can
take 5 more minutes to serve a new version. Server 18.

**Why:** the people using it are not technical; extra text was skipped
anyway and hid the one line that mattered.

## 2026-12-02 — maOS Admin, step 4d: one tool; the Windows app goes

**Decided** (server version 15): maOS Admin is the one tool to set up and
look after consoles: by cable at https://maattisc.github.io/maos/admin/ (any
computer with Chrome or Edge), and on the server at `/admin/` (a phone too).
The old installer page now points to it (`installer/index.html`); its code
went (`installer.js`; `adb.js` and `brands.js` live in `server/admin/js`).
`installer/qr.html` (installing from a reset phone's welcome screen) and the
APK it points to stay. The Windows app maOS Serveur (`tools/server-app`) is
removed with its CI job: linking (QR code), the library, saves, packs and
updating the server are all on the page. The owner API on 127.0.0.1:8788
stays, for scripts through SSH.
**Supersedes:** "maOS Serveur, a PC app for the server" (2026-11-30).

## 2026-12-02 — maOS Admin, step 4c-2: installing maOS by cable

**Decided:** maOS Admin by cable installs, repairs and removes maOS, as the
installer did (`server/admin/js/install.js`, its steps without its page;
`brands.js` moved beside it). Not plugged in yet: how to prepare the phone,
per brand. A phone without maOS: what stops the install (Android before 10,
accounts left with the kiosk on), then the choices (old games, free games,
TV, the phone shows only maOS, the family server) and the steps ticked one
by one; a refusal says why and "Reprendre" goes on from that step. A phone
with maOS: Maintenance › Réparer (the newest maOS again, settings put back,
nothing lost) or Retirer (games and saves kept for later, or not). The APK
is published beside the page (`/maos/admin/files/maos.apk`). Also found: the
install deleted the APK even when Android refused it, so "Reprendre" could
not install it again (the installer has it too): it is deleted once in.
**Not tested with a real phone:** driven in Chromium with a stand-in.

## 2026-12-02 — maOS Admin, step 4c-1: by cable, on GitHub Pages

**Decided** (server version 14): the owner's page (`server/admin.html`) is
also published at https://maattisc.github.io/maos/admin/. Where no maOS
server answers its API (GitHub Pages, a file), it opens in its cable mode
(`server/admin/js/cable.js`): a console plugged into the computer over USB
(WebUSB; Chrome or Edge), no server: its state (model, Android, maOS, kiosk,
games, apps, packs, unlocked), sending games, apps, packs and game files
where maOS opens them, making a pack with its codes (shown once; sent to the
console or saved as a `.mpack` for a server or other consoles), and linking
the console to a server (its address and key). `adb.js` moved to
`server/admin/js/` (the installer takes it from there when the site is
built). Installing maOS on a new phone stays with the installer for now
(step 4c-2 brings its wizard in; 4d retires the installer page and the
Windows app).
**Not tested with a real phone** (no WebUSB here): the page was driven in
Chromium with a stand-in for the phone (its adb answers, the files pushed).

## 2026-12-02 — maOS Admin, step 4b: the browser's bricks; the server comes as a folder

**Decided** (server version 13): maOS Admin's own scripts, `server/admin/js/`
(ES modules, no build): `codes.js` (the code rules, Web Crypto PBKDF2),
`zip.js` (zips read and written with the browser's compression streams) and
`mpack.js` (packs made in the browser, as `tools/make-pack.py`). Served by the
server at `/admin/js/<name>.js`; checked by the CI with Node
(`tools/ci/js-test.mjs`): the same code vectors as Python and Java, and a
pack made in JavaScript read by Python's zipfile and the server's rules (and
the other way). The server now installs and updates as a folder: `install.sh`
and `maos-server update` take the repository's archive from GitHub
(`/tarball/<ref>`) and use its `server/` folder, so a new file never breaks
an update again; an older `update` (three files) gets the rest through the
new `install.sh`.

## 2026-12-02 — maOS Admin, step 4a: the page is a file

**Decided** (server version 12): the owner's web page leaves
`maos-server.py` (where it was a string) for `server/admin.html`, served from
beside the server (`/opt/maos-server/admin.html`, read at each call) and
installed by `install.sh`, which fetches it when it is not beside it (an
older `maos-server update` brings only two files). `update` brings three.
Nothing changes for the owner. It is the ground for maOS Admin (step 4 of
`docs/MPACK.md`): the same page published on GitHub Pages too, reaching a
console by cable. Next: 4b (codes and packs made in the browser), 4c (the
cable road: the installer's work moves in), 4d (the old installer points
there; the Windows app goes).

## 2026-12-02 — Packs and codes on the server

**Decided** (server version 11, shell 0.4.61, UI 0.9.80; step 3 of
`docs/MPACK.md`): the server keeps packs in `packs/<id>/`, made on the admin
page (Jeux › Créer un pack: the chosen games leave the list every console
sees) or by `maos-server pack create`, or sent whole (`.mpack`). A locked
pack's games are listed and served only to the consoles that gave a code
(`consoles/<name>/unlocked.json`): here the code is real protection, and a
reset console finds them again. `POST /v1/redeem`: uses counted across every
console (the same console twice is one use), expiry by the server's date,
revoked codes refused, wrong codes limited like sign-ins. The codes are
shown once (QR codes, cards to print); the pack's page says who used which
code. The console asks the server when no pack of its own takes a code; the
games then show under "Sur le serveur".
**Not tested on the console** (no device here): the server's side has 75
tests and was tried in a browser.

## 2026-12-02 — The web page updates the server

**Decided** (server version 10): État › Serveur on the web page shows the
version, the newest on GitHub (read at most every 10 minutes, where
`/etc/maos-server/source` says, now readable by the service; the token stays
root-only), and "Mettre à jour". The service runs without rights over its
files, so it only leaves `update-request`; `maos-server-update.path` (root,
from `install.sh`) runs `maos-server update --record`, which keeps
`update.log` and `update.json` for the page. The page waits for the server
to come back on the new version. `check` says a newer version (OK, no
alert). Also: `install.sh` writes the `maos-server` command beside and moves
it in place, as `update` runs that very script while it is replaced.
**Why:** the owner asked to update from the admin page, not only on the
server. The consoles still update themselves (at start, every 6 hours,
Vérifier); asking them from the page needs them to poll the server, the
same piece as a remote lock (later).

## 2026-12-02 — Packs and codes on the console

**Decided** (shell 0.4.60, UI 0.9.79; step 2 of `docs/MPACK.md`): the
console reads packs (`Packs.java`, `files/packs`): without a lock their
packages are opened at once, locked ones wait unseen (or as a padlock under
"À débloquer") until a code opens them. Bibliothèque › "Activer un code"
(top right): typed, or "Scanner son QR code" (`ScanActivity` in its code
mode); checked off the UI thread (PBKDF2), uses and expiry counted on the
console (`files/unlocked.json`). The code rules live three times, held
together by one file of test vectors (`server/tests/codes.tsv`): Python
(`normalize_code`, `code_hash` in the server, its tests), Java (`Codes.java`,
run by the CI through `tools/ci/CodesTest.java`) and, later, maOS Admin.
`tools/make-pack.py` makes packs and prints the codes once; `tools/push.ps1`
sends `.mpack` too.
**Not yet:** references (a package named in a pack without being carried)
are not fetched; the server's side (step 3).
**Not tested on the console** (no device here): the CI compiles it; the UI
was tried in a browser with a stand-in for the shell.

## 2026-12-02 — Packs and codes; one maOS Admin (proposed)

**Proposed** (design in `docs/MPACK.md`, not built yet): games and apps can
be given behind a code, like a key on Steam, through a new format on top of
`.mgame` and `.mapp`: the **pack**, `.mpack` (its packages embedded or
referenced, and an optional lock: code hashes, uses, expiry, hidden or
shown with a padlock). The console never makes codes: it receives packs and
checks codes (Boutique › Activer un code, keyboard or QR). The web installer
and the server's admin page become **one interface, maOS Admin**, reaching
a console by cable (WebUSB) or through the server; the Windows app goes
once it does all the PC app does.
**Principle written down:** every maOS feature works without a server; the
server only adds what needs one (limits across consoles, content held back
until the code, backups).
**Why:** the owner's idea: codes deposited by the installer or the admin
page, never made on the console, and a pack format above the packages.

## 2026-12-01 — A phone linked again takes its console back

**Decided** (server version 9, shell 0.4.59): each console tells the server
which phone it is (header `X-Maos-Device` on every call, and in the QR
pairing): a hash of the serial number (readable by maOS as the device owner,
it survives a reset), else of Android's id for maOS, never the number itself.
The server keeps it in the console's own folder (`consoles/<name>/device`),
so it outlives a removed key. When a QR code is redeemed by a phone already
known, the server gives that console its entry back (name, saves, profiles)
with the new key, whatever name the code was made for; the admin page then
says "Déjà connue : « … » est reliée à nouveau". Server version 9 also fixes
`maos-server update`: the QR linking had come without a new version number,
so servers on 8 kept the older code.
**Why:** the owner added the family console a second time (as
`maos-redmi-note-7`, next to `maos-1`). They kept `maos-redmi-note-7` and
removed `maos-1`'s key (its saves stay on the server).

## 2026-12-01 — The signing key in the repository's secrets; the domain stays in history

**Decided:** the owner put maOS's signing key in the repository's secrets
(`MAOS_KEYSTORE_B64`, `MAOS_KEYSTORE_PASSWORD`, set from the PC without
showing them): `release.yml` published `shell-v0.4.58`, and its certificate
(SHA-256 `55720e0c…e501`) is the same as `shell-v0.4.57`'s, signed on the
PC, so consoles accept it; the family console installed it. Whoever controls
the owner's GitHub account can now publish an update consoles accept.
The family server's domain, written in an entry of this morning while the
repository was private, stays in the public history (removed from the
files since): rewriting the history would break every copy and open pull
request, and the domain alone opens nothing (one key per console, one-time
QR codes for the admin page).
**Why:** the owner's choices, to publish without the PC.

## 2026-12-01 — Releases without a PC

**Decided:** `.github/workflows/release.yml` publishes from main: a version
in `ui/version.json`/`ui/version.js` with no `v<version>` release yet is
zipped and published (as `release.ps1`); a `versionName` in
`android/AndroidManifest.xml` with no `shell-v<version>` release is built on
Linux (`tools/ci-android.sh --apk`: the same packaging as `build.ps1`), signed
with the maOS key from two repository secrets (`MAOS_KEYSTORE_B64`,
`MAOS_KEYSTORE_PASSWORD`), published, and the site's installer rebuilt. The 5
newest releases of each kind stay (`.github/prune-releases.sh`). Every pull
request now also packages the APK (unsigned). UI 0.9.78 carries the "Relier
avec un QR code" button (a console runs the interface it downloaded, not the
one inside its APK, so the button needs a UI release).
**Why:** the owner wants maOS not to depend on the Windows PC.
**Cost:** the signing key is stored (encrypted) by GitHub: whoever can push
to main can publish a shell that consoles install. `release.ps1` and
`build.ps1 -Publish` still work from the PC.

## 2026-12-01 — A console links itself by reading the server's QR code

**Decided** (shell 0.4.58, server version 8): the server's web page
(Consoles › Ajouter une console, or "Relier à nouveau") and `maos-server
pair <console>` show a QR code of `https://<server>/pair#<code>`: a
one-time code, 10 minutes, stored hashed (`pairing.json`). On the console,
Paramètres › Serveur › "Relier avec un QR code" opens `ScanActivity` (the
camera full screen, back or front with Y, B cancels; ZXing core 3.5.3,
Apache-2.0, in `tools/fetch-libs.ps1`), which reads it; `Backup.pairAsync`
trades the code for the console's key (`POST /v1/pair`, no key needed,
sign-in tries limited like the page's) and links as by cable. A name
already known gets a new key, its saves stay. The page waits and says when
the console is linked. A device owner maOS gives itself the camera
permission (`Owner.prepare`).
**Why:** the owner asked to link a console without a computer. The key
still never shows on any screen (only a code that works once); linking by
cable stays.
**Replaces:** "linking by cable only" (2026-11-30, server CLI).
**Not tested yet** on the console (no Windows here to build and install the
APK): the CI compiles it; the camera, the decoding and the pairing round
trip need a try on the Redmi.

## 2026-12-01 — Automatic checks (CI) and the server's tests

**Decided:** `.github/workflows/ci.yml` runs on every pull request and on
main: the server's tests (`server/tests/test_server.py`: 42 tests, Python's
standard library, a server of its own on free ports, nothing on the
internet; on Python 3.10, Ubuntu 22.04's, and 3.13) and ruff's error rules; shellcheck on the
shell scripts; the JavaScript's syntax with Node (`tools/check-js.sh`: the
console's interface, the installer, the scripts inside the pages, the
server's web page included); the PC app compiled with Mono as C# 5 (what
Windows' own compiler takes); the Android shell compiled on Linux up to d8
(`tools/ci-android.sh`: the same libraries, checked against
`tools/libs.sha256`, and the privileged-permission guard of `build.ps1`).
The server takes `MAOS_PORT`/`MAOS_ADMIN_PORT` (its checks, for the tests).
**Found by the tests:** the web page's API answered its "page off" HTML with
200 when the page was off; now 404 with a JSON error.
**Found by a code review** (fixed, each with a test): a body the server did
not read (a GET with one, a refused upload, a chunked body) was read as the
next request on the connection, whose answer could reach another client
behind Caddy: a request with a body is now the last on its connection, and
chunked bodies get 411. HEAD sent the package or save anyway. A console name
in the owner API was not checked (`..` reached files outside `consoles/`).
The web page counted a revoked device's cookie as a failed try, so a house
sharing one address could be locked out, new sign-in included: only sign-in
links count now, a stale cookie is cleared. A bare game was held twice in
memory while wrapped (a big DS game could get the service killed on a 1 GB
server): it is now streamed from files. The installer ignored the server
fields on a phone that already had maOS and checked them only half-way
through an install: they are checked before anything runs and sent by
"Enregistrer" too. `link-server` said "linked" when the console had not
received it, and now says how to start again when the key was made but no
console was plugged in.
**Why:** the owner asked for quality. Until now everything was tested by
hand, then thrown away: nothing stopped a change from breaking the rest.

## 2026-12-01 — Public again: the site and the web installer come back

**Decided:** the repository is public again; the showcase (`site/`, the
console in 3D, now with an "Installer maOS" button) and the web installer
(`installer/`, WebUSB with its own adb client) are back on GitHub Pages
(`.github/workflows/installer.yml`, with the newest `shell-v*` APK), restored
from history. The installer follows today's `build.ps1 -Install`: games
up to `.gba`, `.sfc`/`.smc`, `.nds`; `wm set-fix-to-user-rotation` may be
gone (harmless); lightening stays off. New: "Serveur de la famille" in
Plus d'options: the server's address and the console's key go to the
console over the cable (`maos_server_url`, `maos_server_key`), never on its
screen. Updates (consoles, `maos-server update`) need no key any more; a
private copy still can use one. The family server's domain is no longer
named in the docs.
**Why:** the owner asked for it. The family console stays the priority
("The family first"): the public side is offered as it is, without chasing
every brand's obstacles.
**Supersedes:** "Private repository, no public installer" (2026-11-30).
**Not tested yet:** the installer on a real phone since the move to crDroid
(WebUSB cannot run here).

## 2026-12-01 — The owner's web page, for a phone

**Decided** (server version 8): the server serves its own page at
`https://<server>/admin/` (through Caddy, like the consoles' API): state
(the checks, in French), consoles (last contact, saves, previous copy, put a
deleted one back, remove), games (add from the phone's files: a bare game is
made into a `.mgame` by the server; remove), settings (alerts set up in one
tap: the server picks an ntfy topic; signed-in devices). Installable on the
home screen (manifest, maOS icons drawn by the server). Sign-in by a
one-time link valid 10 minutes, printed as a QR code by `maos-server
admin-link` (and by the first install): it gives the browser its own session
(HttpOnly, Secure, SameSite=Strict cookie, a year; hashed in `admin.json`,
revocable one by one, `admin-web off` for all). No password. Changes need
the `X-Maos-Admin` header; 10 refused tries block an address 10 minutes.
Linking a console is refused there (its key never shows on a screen).
Alerts are now in French, and tapping one opens the page.
**Why:** the owner wanted to manage the server from a phone, with as little
to do as possible. A page served by the server works on Android and iPhone,
needs no app to build, sign or update (`maos-server update` updates it), and
ntfy already brings notifications without Google or keys.
**Replaces:** in part, the 2026-11-30 choice that the owner API is reached
only by SSH: the page reaches the same routes from the internet, behind its
own sessions. The SSH route (PC app) stays as it was.

## 2026-12-01 — The server warns its owner; the PC app shows each console's last contact

**Decided** (server version 7): a systemd timer runs `maos-server check
--notify` every hour; when the problems change (new, or fixed), the server
POSTs a short text to the address of `maos-server notify <url>` (ntfy by
default: free, no account, the phone app; any address taking a POST works),
urgent for a failure. Never twice for the same thing (`check-state.json`);
an alert not sent is tried again next hour. `check` also warns about a
linked console not seen for 7 days. Times in `seen.json` now carry their
offset (a server is often on UTC). The PC app's Sauvegardes shows, per
console, the last contact and last save received (red after 7 days).
**Why:** the owner wanted to hear from the server when something breaks
rather than looking; ntfy needs no mail server, no account and no key.

## 2026-12-01 — The server does everything; the PC app is one way to drive it

**Decided** (server version 6): every job of the PC app can be done on the
server with `maos-server`, over SSH from any computer: `library add` (a
package as it is, or a bare game file made into a `.mgame` on the server:
CRC32 in the libretro database, year, players, box art, title screen,
screenshot, the same way as `tools/pack-game.ps1`; database lists cached in
`/var/lib/maos-server/cache`), `library list`, `library remove`, `saves
<console>`, `undelete <console> <path>`. The installed command reads the
files given to `library add` as root and hands them over, so they can sit in
a home folder. The owner API gains `PUT /api/library/rom/<file name>`: the
server wraps the bare game itself. `tools/link-server.sh` links a console
from Linux or macOS, or from the server itself with the console plugged in
(`maos-server add <console> | tail -n 1 | sh tools/link-server.sh <url>`:
the key is never shown).
**Why:** the owner asked how someone with only a server and no Windows would
manage it. The logic lives in one place, the server; the app and the
commands are two ways to reach it.
**Kept:** linking by cable only (the key never goes through the console's
screen). **Next:** the PC app can send bare games to the new route and
drop its own wrapping.
Tested here against a local copy of the database: a recognised Game Boy
game (title, year through another region, players, box art, title screen),
an unknown one with `--name`, a cover of its own, files in a folder the
service user cannot read, the API route, saves and undelete.

## 2026-12-01 — The server installs and updates itself from GitHub

**Decided** (server version 5): `install.sh` alone (no `maos-server.py`
beside it) fetches the server from GitHub (contents API, `main`), with a
read-only token as the repository is private (`MAOS_GITHUB_TOKEN`, kept in
`/etc/maos-server/github-token`, root only; repository and branch in
`/etc/maos-server/source`). `sudo maos-server update` fetches `install.sh`
and `maos-server.py`, runs that `install.sh` when the version is newer
(`--force`: anyway), then `maos-server check`. The PC app keeps its own way
(copies the files it carries over SSH).
**Why:** someone with only a server and no Windows was stuck at the
install and the updates. With the server's commands (library and saves,
`link-server.sh`, entry above), nothing needs Windows any more.

## 2026-12-01 — The server says how it is going

**Decided** (server version 5): `maos-server status` (service, each
console's saves, profiles, last contact and last save received, library,
disk; `--json` for a script), `maos-server check` (data permissions, disk,
service, both ports, running against installed version, the HTTPS address
as the consoles reach it, consoles that never backed up, unfinished uploads,
invalid library files; exit code 1 on a failure) and `maos-server logs`
(journalctl). The server now notes, per console, when it last called and
last sent a save (`seen.json`, by the server's clock: a save's own time is
the console's); the owner API's console list carries them too (`seen`,
`upload`, `profiles`, `deleted`), unused by the PC app for now.
**Why:** the owner asked for commands to see the server's state on the
server itself. `saves` and `library` came with PR #2 (server version 6,
entry above).

## 2026-12-01 — The logo's start animation

**Decided** (UI 0.9.77): at maOS's start, a little like the Switch's
"click": the three dark buttons spin in (three quarters of a turn, growing)
and settle, the blue one drops from above into its place with a small
bounce, the logo gives a short press, then "maOS" slides in beside it
(about 1.6 s; the boot screen stays 1.9 s instead of 1.4 s). Replaces the
blue button's pulse. No animation when the system asks for reduced motion.
**Why:** the owner asked for it.

## 2026-12-01 — Game Boy Advance and Super Nintendo

**Decided** (shell 0.4.57, UI 0.9.76): `.gba` games run with libretro's
mGBA, `.sfc` and `.smc` with Snes9x (both downloaded by the console like
the other cores; both light enough for the Snapdragon 660, unlike the DS).
Touch controls: Game Boy Advance B, A with L and R at the top; Super
Nintendo X, A, B, Y in a diamond with L and R (the DS's layout, without its
touch screen). The PC app and `pack-game.ps1` know them (libretro's "Game
Boy Advance" and "Super Nintendo Entertainment System" lists; a `.smc`'s
512-byte copier header is skipped for the checksum). Platform in a package:
`gba`, `snes`.
**Why:** the owner chose them next: a bigger family catalogue that runs
smoothly. Not tested with a game yet (none on the PC).

## 2026-12-01 — Game profile (root) and tools/perf.ps1

**Decided** (shell 0.4.55–0.4.56): `tools/perf.ps1` measures a game while it
is played (images per second and frames dropped from SurfaceFlinger's
timestats, sound underruns, the game's busiest threads, clocks,
temperatures, memory). While a game runs, maOS applies a root "game
profile" and undoes it when back (and at its start): the app in front
(the game) gets a minimum boost (`top-app` uclamp 40), the GPU keeps at
least its middle power level, the schedulers climb without delay. crDroid's
power service (libperfmgr) writes its own values back after every touch,
so the profile locks the few files it sets (read-only for that service,
not for root) and unlocks them in the undo. Its "sustained performance"
mode would cap the big cores at 1.4 GHz on this phone: not used. The
kernel ignores minimum clocks written by hand (they stay at 633/1113 MHz);
the boost does that job for the game's threads.
In-game saves (SRAM) are also written every 30 s when they changed, as
melonDS DS keeps them in memory until the pause menu or quitting.
**Measured** (SoulSilver, 5 min of play): 61.4 images/s on average, lowest
54 over 10 s, the emulation thread at 60–89 % of a big core at its top
clock (2.2 GHz), 47–58 °C (no thermal throttling). The dips are the
emulation itself reaching the limit of one core in heavier moments: clocks
are already at their maximum, so the profile cannot add much there. The
sound counter stayed at 0 although cuts are heard: LibretroDroid's own
buffer hides them from Android's count, so that column does not catch them.
**Next levers:** the emulator's own cost (melonDS DS against the old core,
its options), not the phone's settings.

## 2026-12-01 — Orientations (discussion with the owner)

**Decided** (directions, not built yet unless said): maOS turns old phones
into a retro console **with no required extra cost**. It stays a layer on
Android (no rebuilt crDroid); Magisk stays the root brick. Root's goal: an
optimised, reproducible setup, the hard-coded `SystemSetup` settings to
become data profiles (common, per processor family, per device such as
`lavender`), with a "game" profile applied while `GameActivity` is open and
undone after. Casting stays Miracast (no maOS TV; PR #3 to test on the LG
TV). maOS stays the retro console: new multiplayer games would be a web app
hosted apart, opened as a `.mapp` and offered by the family server; retro
for two stays in maOS (Game Boy link over the local network, Gambatte's
link options, to check on the Android build). The server holds the logic,
the PC app is a remote (PR #2). The key never goes through the console's
screen. Phone-as-controller by QR code: later, only with a working TV.
**Open pull requests** (from that discussion, not merged): #1 screen
capture for the showcase, #2 server CLI (server version 5), #3 game alone
on the TV (shell 0.4.53): its version numbers now collide with main (shell
0.4.54, server 4) and must be renumbered when merged.

## 2026-12-01 — DS games on melonDS DS; one process per game

**Decided** (shell 0.4.52–0.4.54, UI 0.9.75): DS games run on libretro's
**melonDS DS** core (`melondsds`) instead of the old `melonds`. With the old
one, Pokémon SoulSilver showed "erreur de communication" at Start as soon as
a save existed: its save was intact (checked: both blocks' CRC16 right), but
the old core, finding a `.sav`, set the cartridge up from the file's size and
lost the infrared chip HeartGold/SoulSilver carts carry (Pokéwalker), which
the game talks to over the save's line. melonDS DS emulates it (the game
offers "Connexion au Pokéwalker") and loads the save. melonDS DS gives the
save to maOS like the other cores (`.srm`); a `.sav` left by the old core is
used when there is no `.srm` yet (the owner's was copied by hand). Also, the
game's process now ends with the game (two seconds after, for the core to
close): a core loaded twice in one process can keep state from the first
game. `.sav` counts as a save (listed, backed up).
**Why:** the owner's SoulSilver save would not load.
**Left:** melonDS DS has its own option names (`melonds_screen_layout1`,
`melonds_firmware_language`...): the defaults fit (screens one above the
other); the old core's options are still passed and ignored. The pause
menu's save made with the old core (`.state`) cannot be loaded by melonDS
DS. DS speed on melonDS DS still to be felt in play.

## 2026-11-30 — DS speed: melonDS's options really on; no free games left

**Decided** (shell 0.4.51, UI 0.9.74): the DS options were given as
"Enabled" while melonDS spells them "enabled": the JIT and the threaded
renderer were most likely off, hence the slow Pokémon Blanche and its
broken sound. Now lowercase (checked: the core's options are logged at
each game start, `adb logcat -s maOS`). The DS also gets the normal sound
buffer instead of the low-latency one (a late frame no longer starves the
sound), and French as the DS language (games in several languages).
Measured on the title screen: the emulation thread at about 66 % of one
core, no new sound underrun in 20 s. To confirm in real play.
Concentration Room, robotfindskitten and Thwaite leave the catalog too:
maOS ships no free game any more, the family's games come from the server.
**Why:** the owner found Pokémon Blanche choppy, sound and picture, and
asked to remove the last free games.
**If still slow:** the Redmi has little free memory during a DS game
(about 100 MB free, swap in use); next levers are closing what the home
keeps in memory while a game runs, and the newer "melonDS DS" core.

## 2026-11-30 — The family's games come from the server; five free games go

**Decided** (UI 0.9.73): the owner's games are on the family server
(Super Mario Bros., Pac-Man, Sonic, Tetris, Zelda, Pokémon SoulSilver, and
the Elon app), installed from the Bibliothèque's "Sur le serveur". Tobu
Tobu Girl, Libbet, 2048, Waternet and µCity leave maOS's catalog (and
their pictures, `ui/art/`); Concentration Room, robotfindskitten and
Thwaite stay. Saves already made in them are left where they are.
**Why:** the owner wants only a few chosen games to start with.

## 2026-11-30 — Nintendo DS (melonDS), and Accès root in Maintenance

**Decided** (shell 0.4.50, UI 0.9.72, server version 4): `.nds` games run
with libretro's melonDS core (downloaded by the console like the others).
Its two screens sit one above the other in the middle of the landscape
screen (`melonds_screen_layout` Top/Bottom), so maOS's controls keep the
sides: the pad, X A B Y in a diamond, L and R above them, Select and Start.
A finger off the controls goes to the game: the lower screen is touched
directly (`melonds_touch_mode` Touch). Started straight into the game, no
DS BIOS or firmware. A DS game is up to 512 MB: packages up to 512 MB on
the server and the console, and the console writes a package's game file
straight to disk (it was read into memory, 64 MB at most). The PC app and
`pack-game.ps1` know `.nds` (libretro's "Nintendo - Nintendo DS" lists).
"Accès root" moves from Système to Maintenance (admin only).
**Why:** the owner asked for the DS core, to try a DS game, and for root
under Maintenance.
**Tested** with the owner's Pokémon SoulSilver (128 MB): added from the PC
app (recognised, box art), installed over Wi-Fi from "Sur le serveur" in
about 20 s, the melonDS core fetched at first launch; intro, title screen
and the first dialogues run, a tap on the lower screen works, the pause
menu's save works (a 7 MB `.state`). The game process uses about one core.
**Not checked yet:** the in-game save (whether melonDS gives it to maOS as
`.srm` or writes its own `.sav`, which the server backup would not know),
and the speed over a long session.

## 2026-11-30 — maOS Serveur finds a game's box art by itself

**Decided:** before wrapping a bare game file, the PC app looks it up the
way `tools/pack-game.ps1` does: its CRC32 (and without the NES header) in
the libretro database's No-Intro list gives the exact title; the year and
players come from the same database; box art, title screen and screenshot
from libretro-thumbnails (the title screen stands in when there is no box
art). Unknown checksum: the file's name is tried against the list (World,
Europe or USA first). The name window shows the box art found, what was
recognised, and the name to check. The lists are cached in
`%LOCALAPPDATA%\maOS\cache`; without network the game goes without.
**Why:** the owner asked for the thumbnail to be found automatically.
Tested: `tetris.gb` recognised as "Tetris (World) (Rev 1)", 1989, with its
three pictures. The name fallback is not tested yet.

## 2026-11-30 — The family library on the maOS server

**Decided** (server version 3, shell 0.4.49, UI 0.9.71): the server keeps
the family's games and apps (`library/`, one `.mgame` or `.mapp` each,
checked when added: valid zip, its json's id matching the file name, the
game file present). Every linked console sees them in its Bibliothèque
under "Sur le serveur" (only those it does not have) and installs them
over Wi-Fi; the shell (`ServerLibrary`) drops the package where maOS opens
packages, so it ends up exactly as if it came by cable. Covers are fetched
once into `files/server-art/`. The PC app gains a Bibliothèque tab: "Ajouter
un jeu" takes a package, or a bare game file that it wraps into a `.mgame`
after asking the game's name; "Retirer" keeps the package aside on the
server. One catalog for the whole family, no per-console choice.
**Why:** the owner asked to manage the Bibliothèque from the PC tool, with
ROMs or packages, for every console.
**Never:** the library is only for the household's own consoles (their key);
it is not a store and nothing points to where games come from.
**Also:** `build.ps1` hands the compiled classes to d8 as one jar (listed one
by one, the command line passed Windows's limit); the PC app's buttons
trigger on their own release (a standard click was lost inside card rows).
Tested: server updated from the app, a .mapp and a bare ROM added, Elon
uninstalled on the console and installed back from the server over Wi-Fi.

## 2026-11-30 — A showcase page, not published

**Decided:** `site/index.html`, one page: the console in 3D (Three.js from
jsDelivr: a Redmi Note 7 in landscape, its drop notch on the left, in a
GameSir G8 Galileo), its screen drawn like maOS with three views
(Accueil, Bibliothèque, En jeu), four short points and the hardware. It
is not published: GitHub Pages needs a public repository (free plan) and
the repository stays private ("Private repository, no public installer").
Open it from the repository root (`tools/serve.ps1 -Root .`, then
`/site/`), as it uses `ui/fonts`.
**Why:** the owner asked for a quick project page, and chose to keep it
unpublished for now.

## 2026-11-30 — maOS Serveur looks like maOS, and says little

**Decided:** the PC app is drawn like the console: brand.css colours, the
logo in its corner and as its icon (made by build.ps1 from
ic_launcher.xml's shapes), white rounded cards with hairlines, pill
buttons, a segmented control for its three parts (Console, Sauvegardes,
Serveur). Segoe UI stands in for Inter (Windows Forms cannot load the
woff2 files). Words cut to the minimum: no explanations under fields, a
state in two or three words ("Branche la console", "À jour"). The
console is found by itself (no "Actualiser"); its name is typed freely
and made valid ("Salon de Léa" → salon-de-lea); the server page shows one
action only when one is needed (Installer, Mettre à jour, Redémarrer).
Sharp on scaled screens (DPI aware), centred above the taskbar.
**Why:** the owner wants it to look like maOS and to be very simple for
people who know little about computers.

## 2026-11-30 — maOS Serveur, a PC app for the server

**Decided** (server version 2): one Windows app, `maOS-Serveur.exe`
(`tools/server-app`, C# 5 and Windows Forms, built with the compiler that
comes with Windows), does the three jobs: link the console plugged in (the
key is made on the server over SSH and sent over adb, never shown), look
after the consoles and their saves (download, previous copy, put a
deleted one back, remove a key), install and update the server (its files
are inside the app; it says when the server is older). The server gained
an owner API on 127.0.0.1:8788 only, reached by an SSH tunnel: SSH is its
lock, and it refuses other host names and changes without its header (a
web page on the PC cannot use the tunnel). Settings in
`%APPDATA%\maOS\serveur.json`, no key in them.
**Why:** the owner asked for one utility, as an .exe, that sets up a
console for a server, automates the server side and administers it.
**Replaces:** the browser admin page and `tools/server-admin.ps1`, written
and dropped the same evening before release. `tools/link-server.ps1`
stays, for a console whose owner has a key but no SSH access.
Tested on the PC against the family VPS: update, relink of `maos-1` with
a new key, saves listed and downloaded.

## 2026-11-30 — The maOS server: saves backup, linked by cable

**Decided** (shell 0.4.48, UI 0.9.70): our own small server
(`server/maos-server.py`, Python standard library, behind Caddy for
HTTPS; `server/install.sh` for Ubuntu). One key per console, made on the
server (`maos-server add <console>`) and sent to the console by cable
(`tools/link-server.ps1`); the console never shows or asks for it.
Backup after each game, at start and on demand: what the server lacks
or has older is sent, with the profiles. Restore (admin, Paramètres ›
Serveur) brings back what the console lacks, never overwriting. The
server keeps the copy each upload replaces and every deleted save.
Packages (.mgame, .mapp) on the server: later.
**Why:** the owner chose linking by cable only (no key typed on the
console, nothing to pair on screen), our own server over a generic file
server (one key per console, revocable), and the backup with the link.
Tested end to end on the console against a local server, then for real:
the family's server is the owner's VPS (Ubuntu 26.04) at
its own domain, a block added to the Caddy that already serves
another site there; the family console is `maos-1`.

## 2026-11-30 — A server per household, optional (not built yet)

**Decided:** saves backup, and later the Bibliothèque's packages (.mgame,
.mapp), may come from a server that each maOS setup configures for
itself: its address and a per-console key. The owner's VPS is one such
server, for the owner's family only. It is never a shared or public
store. Without a server, maOS works as today: packages come by cable
(`tools/push.ps1`), and saves stay on the console.
**Why:** the owner has a small VPS for their family's consoles. Other
households would bring their own server. Commercial games must never be
distributed, so a server only serves the consoles it knows, over HTTPS.
**Does not replace** "For non-technical people, open source, no server":
maOS still needs no server; this one is optional.

## 2026-11-30 — Game names, title screens for every free game, Mega Drive checked

**Decided** (shell 0.4.47, UI 0.9.67–0.9.69): the pause menu shows the
game's name from its package (`playGame`, with the name; older shells
keep the file name). The four free games without a picture (Libbet,
2048, Waternet, µCity) get their title screen, captured on the console
and scaled back to the Game Boy's 160×144. The Bibliothèque panel's
head no longer runs into the details: a two-line name takes its room
from the cover, which shrinks, and the buttons stay on the screen.
Sonic (Mega Drive) was played on the console: picture, sound and
controls work. The touch A button overlaps the right edge of the
Mega Drive picture (wider than the Game Boy's); left as is for now.
**Why:** the owner asked for the three; every game in the Bibliothèque
now has a picture.

## 2026-11-30 — Room for the camera notch

**Decided** (shell 0.4.46, UI 0.9.65–0.9.66): the front camera sits in the
left edge in landscape (80 px wide on the console, rows 460–620). The
shell measures the notch (`DisplayCutout`) and gives the page
`--cutout-left`; every screen's content moves right by it (home, pages,
open app, lock screen), while backgrounds and separator lines run under
the camera to the edge. 0 on a screen without notch.
**Why:** the owner found the interface too close to the camera.

## 2026-11-30 — No location dot; landscape that never flips

**Decided** (shell 0.4.45):
- Android's location indicator (a blue dot top right, always on since maOS
  uses location for Wi-Fi names) is turned off: `device_config put privacy
  location_indicators_enabled false`, applied by maOS at every start
  (`SystemSetup`), turned back on by `undo()`.
- maOS and its games ask for fixed landscape (`screenOrientation=
  "landscape"`) instead of landscape following the sensor: turning the
  console upside down no longer flips the screen. It stays the way the
  start-up screens are drawn (rotation 90°).
**Why:** asked by the owner.

## 2026-11-30 — Switches keep their own size

**Decided** (UI 0.9.64): the on/off switches go back to 6.4vh (69 px): at
button height they looked disproportionate (owner). The sleep choice stays
at `--h-btn-s`.
**Supersedes:** the switches part of the entry below.

## 2026-11-30 — Every control in a row is as tall as its buttons

**Decided** (UI 0.9.62–0.9.63): the sleep choice (segmented control) and
the on/off switches take `--h-btn-s` too (91 px on the console), like the
buttons in a row; they were about 85 and 69 px.

## 2026-11-30 — Taller buttons

**Decided** (UI 0.9.61): the owner found the buttons too thin. `--h-btn`
8.4vh → 10vh (standalone and round buttons), `--h-btn-s` 7vh → 8.4vh
(buttons in a row); list rows 11.5vh → 12.8vh to keep room around them.

## 2026-11-30 — One margin for the four screen edges

**Decided** (UI 0.9.60): the screen's edge margin `--m` is the same on the
four sides, 6.4vh (69 px on the console), instead of 5.5vw on the sides
(129 px) and 3.4vh / 5vh at the top and bottom (37 / 54 px). The gaps
between elements were already the same across and down (the spacing
scale is in vh).
**Why:** the owner asked for horizontal and vertical spacing to match.

## 2026-11-30 — Separators back

**Decided** (UI 0.9.59): the owner preferred the hairlines. All four are
back: under the home's top bar and under every page bar, between the
Paramètres menu and its section, between the clock, Wi-Fi and battery,
and between the rows inside a card. The rest of the design pass stays
(cards, radii, button sizes, actions as buttons, quiet empty places).
**Supersedes:** the "No lines" rule of the entry below.

## 2026-11-30 — Design pass: the rules of maOS's look

**Decided** (UI 0.9.56–0.9.58; replaces the brief `docs/DESIGN-PASS.md`):
the look stays "Doux" (a more colourful direction was shown and set
aside); its finish follows these rules, in `ui/css/maos.css`:
- **No lines.** Space and surfaces separate things: no hairline under the
  bars, between the Paramètres columns, in the status bar, or between rows.
  Rows that follow each other make one white rounded card.
- **Three radii and the pill**: `--r-s` (menu items, fields), `--r-m`
  (cards, covers), `--r-l` (tiles, panels); `--radius-pill` for pills and
  round buttons. A selection ring follows the shape it surrounds.
- **Two button heights**: `--h-btn` for every standalone button, round ones
  included (Retour, dock, Lancer, profile chip, saves); `--h-btn-s` for a
  button inside a row (grey fill on the white card, red to confirm).
- **One page header**, the same everywhere, and the content starting
  `--s4` below it (Paramètres menu and section, Bibliothèque, pages).
- **Actions are buttons**, never grey values: Vérifier, Redémarrer and
  Éteindre (one "Console" row), Rechercher / Recommencer (Diffusion).
- **Empty places are quiet**: an empty home slot and "Ajouter un profil"
  are a light fill without outline; the admin's lock sits beside its name,
  off the avatar.
**Why:** the owner asked for consistent radii, sizes and spacing and an
overall cleaner feel, not new features.

## 2026-11-30 — Bibliothèque panel without scrolling; saves on their own page

**Decided** (UI 0.9.55): the panel of the game in focus never scrolls. It
shows the cover, console, name, year and players, then one button that
installs the game or, once installed, uninstalls it (a second tap
confirms), and for an installed game a round button (a floppy disk) that
opens its **Sauvegardes** page (the profile's saves, each can be deleted;
Retour or B back to the Bibliothèque). Playing from the Bibliothèque: a
second tap on the cover, as on the home. The title screen and screenshot
are no longer shown in the panel.
**Why:** the owner found a scrolling panel unclear; one place per task.

## 2026-11-30 — Safety nets for a console that updates itself

**Decided** (shell 0.4.44, UI 0.9.54), after an outside review of maOS's
layers:
- **Interface rollback**: a new interface is on trial until its page calls
  `MaOS.ready()`; 15 s without it and maOS goes back to the previous one (or
  the APK's) and never installs that version again (`Updater`, "Trial").
  Tested on the console (`maos_trial_test`).
- **Games in their own process** (`:game`): an emulator core that crashes no
  longer takes maOS down.
- **Crash log** `files/logs/maos.log` (readable over the cable): Java
  crashes, native crashes read from Android's crash buffer as root,
  rollbacks, root lost.
- **Root**: maOS remembers root worked; "Accès root: Perdu" in Système and a
  notice at start if it goes. crDroid's updater is frozen (an update would
  replace boot.img and Magisk); crDroid is updated by hand
  (docs/CRDROID.md). Restart tested.
- **System app, prepared**: the Magisk module `maos-system` makes maOS a
  privileged system app (docs/SYSTEM-APP.md), first for
  `BLUETOOTH_PRIVILEGED` (pairing without Android's window). crDroid refuses
  to boot if a system app asks for an unlisted privileged permission, so
  `build.ps1` checks the list. Installed the same evening and restart
  tested; as a system app maOS's SELinux domain (`priv_app_36`) could not
  reach Magisk, so the module also carries `sepolicy.rule`
  (docs/SYSTEM-APP.md, "Root and SELinux").
**Why:** the console updates itself at the family's, where nobody can repair
a white page or notice silent losses.

## 2026-11-30 — Physical controllers, in games and in maOS

**Decided:** maOS supports physical controllers everywhere
(docs/CONTROLLERS.md; shell 0.4.43, UI 0.9.50): in games (buttons by
position, a player per controller, touch controls step aside, PS/Home opens
the pause menu), in every maOS screen (a blue ring moved with the cross,
ok / back / home / menu), and Paramètres > Manettes to pair Bluetooth
controllers, since Android's settings are out of reach behind maOS.
**Why:** prepares the GameSir G8 Galileo (USB-C); a DualShock 4 is the same
kind of device for Android, so it is the test controller now. DualShock 4
first: the phone's kernel (4.19) has no DualSense driver; the DualSense is
prepared too (named, pairing hint) and should work through Android's
fallback key map, to be tested.

## 2026-11-30 — One packages/ folder; Elon is back as a package

**Decided:** `tools/pack-game.ps1` and `tools/pack-app.ps1` both write to
one git-ignored folder, `packages/` (was `games/` and `apps/`);
`tools/push.ps1` sends each kind where maOS expects it on the console.
Elon (the robot's web app on the home server) returns as `elon.mapp`, its
tile drawn from its own pixel face (`website/console/icon.svg` in the elon
repository). Its page now shows only Elon's face, retro (dark screen,
square pixels), and its six mood buttons, each with its mood's own little
face; "Parler" and the status pill are gone (a message shows only when Elon
does not answer).

## 2026-11-30 — Custom apps are packages too (.mapp); one way to add things

**Decided:** a custom app (a web app: the home server's page, a site) is an
app package, `<id>.mapp` (`app.json` with name, address, two colours, a
built-in drawing; optional `icon.svg`/`icon.png` or `cover.png`), made by
`tools/pack-app.ps1`, opened by the shell into `files/apps/<id>/`
(`AppPackages.java`, shell 0.4.42, UI 0.9.49). Like a game on the console,
it is installed at once and uninstalled from the Bibliothèque.
**One way for everything:** make the package on the PC, send it with
`tools/push.ps1` (renamed from `games.ps1`; it sends games, apps and the
console's config), remove it in the Bibliothèque. Documented in
`docs/PACKAGES.md` (was `GAME-PACKAGE.md`).
**Kept:** the config's older `apps` list is still read, so nothing breaks.
**Tested on the console:** a test app packaged, sent, shown on the home and
in the Bibliothèque, then uninstalled (its folder removed).

## 2026-11-30 — Elon off the console; custom apps to be made like games

**Decided:** the Elon web app is removed from the family console's
`console/config.json`. Custom apps like Elon will get one harmonised way to
be made and added (next piece of work), as games now have their package.
**Also:** `tools/games.ps1` sends `console/config.json` to the console (it
was lost when the phone moved to crDroid, so names and box art crops were
missing), and reloads maOS's page instead of a force-stop that never reached
it.

## 2026-11-30 — Box art, game packages, and a Bibliothèque in two columns

**Decided:**
- **Game package** (`<id>.mgame`, docs/GAME-PACKAGE.md): the game, a
  `game.json` (name, console, year, players) and its pictures (box art, title
  screen, screenshot) in one file, made on the PC by `tools/pack-game.ps1`
  from the libretro database (recognised by checksum) and libretro-thumbnails.
  The shell opens it in maOS's games folder (`GamePackages.java`, shell
  0.4.41); `tools/games.ps1` copies packages and no longer deletes anything on
  the console (uninstalling is the Bibliothèque's job).
- **Home**: the square tile stays, showing the box art.
- **Bibliothèque**: two columns that only scroll down: the covers on the
  left (box shape, 3:4, the picture whole over a blurred copy of itself), and
  a third of the screen on the right for the game in focus (first tap
  focuses, second tap plays, like the home). The panel shows only what is
  needed: name, console, year, players, the play/install button, title
  screen and screenshot, the profile's saves, uninstall. Authors, licences,
  sizes are no longer shown (kept in `apps.js`).
- **Nothing scrolls sideways** except the home shelf.
- **Free games**: libretro-thumbnails has no box art for these homebrews,
  only title screens for some: Concentration Room, robotfindskitten, Thwaite
  and Tobu Tobu Girl ship theirs in `ui/art/`; the others keep their drawn
  icon.
**Why:** the owner wanted games with real covers, packages prepared on the
PC that maOS reads by itself, and a library with the selected game always
visible.
**Supersedes:** the game page of the previous entry (now the panel), and
copying ROMs and box art by hand (still read).

## 2026-11-30 — The Boutique becomes the Bibliothèque; no manage mode on the home

**Decided:** the Boutique app is now the **Bibliothèque** (`ui/js/library.js`,
app id `library`), the one place to manage games and apps: "Sur la console"
first (installed, last played first), then what can be installed, by
console. A game's page has Jouer / Installer, Désinstaller (a second tap
confirms) and, once installed, the saves of the profile playing now (each can
be deleted, a second tap confirms). The page opens without Wi-Fi; only a
download asks for it.
**Removed:** the dock's "Gérer" button and the home's manage mode (remove
badges, the game sheet `gamesheet.js`): the home is only for playing.
**Why:** the owner found one place for install, uninstall and saves simpler
and more relevant than a mode hidden in the dock.
**Also:** the library cards keep their name and button at the bottom left
and the icon in the top right corner, so a long name never runs over the
drawing (item 7 of docs/DESIGN-PASS.md).
**Next, asked by the owner:** a fresher, more colourful and original look,
games with box art.

## 2026-11-30 — The interface is written for a modern web engine

**Decided:** maOS's interface targets the family console's engine (crDroid,
WebView 156), no longer MIUI's WebView 83: `gap` and `inset` instead of
hand-placed margins, `:focus-visible` (an outline for a pad or keyboard, none
after a tap), and view transitions: the tapped tile becomes the page or app it
opens and the page shrinks back into it (`M.morph` in core.js; a page's state
is decided at once and the animation catches up, so a quick double tap never
leaves a page half open). Without the API, the old entrance animations play.
The UI still loads as classic scripts (a WebView cannot load ES modules from
local files).
**Also:** the MIUI-only tools are gone (`tools/root.ps1`, `phone/debloat.ps1`);
`docs/REBUILD.md` is rewritten for crDroid, `tools/games.ps1` copies into
maOS's own folder, `build.ps1 -Install` works on Android 17.

## 2026-11-30 — Private repository, no public installer

**Decided:** following "The family first", the public side is removed: the
web installer and its QR code page (`installer/`), the showcase site
(`site/`), the GitHub Pages workflow and site, the web emulator lab (`labs/`)
and `docs/INSTALLER.md`. The repository is private again.
**Why:** they only served other people's phones; the family console is set up
by cable (docs/CRDROID.md). Kept in git history if the public project comes
back.
**Consequence:** a private repository answers releases only with a key, so the
console has the read-only GitHub key again (sent by cable, `maos_github_token`,
as before); `Updater` uses it when set.
**Supersedes:** "Public repository, site on GitHub Pages", "Install by QR code
at the phone's welcome screen", "Plain words" installer work.

## 2026-11-30 — crDroid replaces MIUI on the family console

**Decided:** the Redmi Note 7 runs crDroid 13.1 (Android 17, based on
LineageOS, official for lavender, maintained monthly by ganx0000, OTA updates)
instead of MIUI; maOS on top as device owner, set up by cable (no MIUI
restrictions any more).
**Why:** MIUI stays underneath even when hidden: its weight, its security
center refusing installs, its pop-ups, a frozen Android 10 and web engine 83.
Compared: LineageOS 18.1 (Android 11, proven, kernel 4.4, no repartitioning,
but unmaintained since February 2024, only an unofficial continuation);
LineageOS 21/22.2 (abandoned; 22.2 reports of Novatek touchscreens not
responding, and this phone's is Novatek); crDroid 13.1 (the only living,
official system for this phone). crDroid won.
**Cost:** it moves the phone to dynamic partitions; going back (MIUI or
LineageOS 18.1) needs Xiaomi's full fastboot ROM. Accepted.
**Files** (verified against the official checksums, kept in git-ignored
`root/crdroid/`): `crDroidAndroid-17.0-20261110-lavender-v13.1.zip`
(SHA-256 faf36101…1d50e6), `OrangeFox-R11.3_1_kernel_419-lavender.zip`
(the recovery crDroid points to), firmware
`fw_lavender_miui_LAVENDERGlobal_V12.5.3.0.QFGMIXM_0baf420181_10.0.zip`
(crDroid asks for V12.5.3.0; the phone had V12.0.3).

## 2026-11-30 — The family first, all the way

**Decided:** maOS is now built first as an exceptional console for the
family, on the Redmi Note 7, with no restraint: root, anything the phone
allows, possibly a custom system base instead of MIUI. Work that only serves
other people's phones is paused: per-brand guides, Xiaomi workarounds for
QR-installed consoles (shell updates while "MIUI optimization" is on), the
showcase's install journey.
**Why:** a public product means fighting every brand's and Android version's
obstacles, testing on many phones and supporting strangers: another job than
building a great console. That was spending the energy on other people's
constraints instead of on the experience.
**Kept:** the code stays free (GPL-3.0), clean and documented; what is good
for the family (UI, built-in emulators, touch controls, saves) works for
anyone later. The showcase, the QR install and the installer stay online and
documented, ready to resume.
**Supersedes, for now:** "For non-technical people" and "Install by QR code"
as the project's priority (both stay valid, paused).

## 2026-11-30 — Our own bricks where they make maOS; proven ones underneath

**Decided:** maOS builds itself everything that makes the experience (UI,
touch controls, pause menu, saves per profile, installer, its USB adb client)
and reuses proven open source bricks for the deep technical layers (libretro
cores, LibretroDroid's video/audio/input plumbing). A reused brick that
blocks us gets replaced by our own, as `installer/adb.js` replaced the Tango
libraries when they lost packets.
**License:** maOS is GPL-3.0 (`LICENSE`), as LibretroDroid requires.
**Libraries:** fetched by `tools/fetch-libs.ps1` from their official
repositories, checked against `tools/libs.sha256`, not committed.

## 2026-11-29 — Emulators built into maOS (like Lemuroid)

**Decided:** retro games run inside maOS itself, with the libretro cores
(the emulators RetroArch uses) embedded through LibretroDroid, the open
source library behind the Lemuroid app. maOS draws its own touch controls,
pause menu and saves per profile.

**Why:** every evening's problem had one cause: maOS borrowed what the phone
had, and each phone refused it a different way.
- RetroArch is a separate app: MIUI refuses to let maOS install it silently
  on a console set up by QR code ("Permission Denied" from its security
  center), and its screens flash on top of maOS.
- A shared `/sdcard/maOS` folder needs Android 10's legacy storage, which a
  QR-installed maOS does not get.
- Web emulators (EmulatorJS) were tried: the current versions need a newer
  web engine than the phone's (Chrome/WebView 83: `??=`, `replaceAll`); the
  old 3.1.5 starts but barely shows anything. Fighting the phone's engine.
**Principle that came out of it:** maOS ships what it needs instead of
borrowing it from the phone.
**Replaces:** RetroArch launched as a separate app. Done in shell 0.4.37:
the RetroArch code is removed, games and saves live in maOS's own folder.

## 2026-11-29 — maOS stays a layer on Android (not a separate OS, for now)

**Decided:** maOS remains a layer over Android on phones (device owner,
"kiosk"), not a ROM/GSI.
**Why:** replacing Android needs an unlocked bootloader (Xiaomi: Windows
tool, account, days of waiting) and maintaining a whole system per device.
For the user, a phone that starts on maOS and never leaves it *is* maOS.
**Door left open:** the UI is a web page and the emulators become maOS's own,
so the same maOS could later be a full edition (GSI) for unlocked phones, or
a PC / Raspberry Pi edition booting from USB (like Batocera).

## 2026-11-29 — Install by QR code at the phone's welcome screen

**Decided:** the main way to install maOS is Android's own setup (device owner
provisioning): reset the phone, touch the welcome screen 6 times, scan the QR
code from the site (`installer/qr.html`). The cable installer stays for adding
games, repairing and removing.
**Why:** the cable path needed developer options, USB debugging and, on
Xiaomi, a Mi account and a SIM card just to allow USB installs. The QR path
needs none of that (5 screens about "your organisation", then maOS).
Tested on the Redmi Note 7.
**Consequences:** maOS is no longer `testOnly` (provisioning refuses it); it
leaves device owner itself on uninstall (`Kiosk.release`); it grants itself
its permissions (auto-grant policy, `Owner.prepare`); what only adb could
give (overlay over other apps, fixed rotation) is missing in that mode.

## 2026-11-29 — Tiers: try, console, complete

**Decided:** maOS comes in levels: try it (app installed from the phone, no
reset), the real console (QR code, phone dedicated to maOS), maOS complet
(root, for the curious). No technical word is ever shown to the user.

## 2026-11-29 — Look: "Doux", one shared style

**Decided:** the calm, light, one-colour look (the logo's blue), Inter, very
rounded. Colours, fonts and motion live in one file, `ui/css/brand.css`,
used by the console, the installer and the showcase site (`site/`).
**Rejected:** "Jouet" (four-colour logo), "Salon" (dark; may come back as a
dark mode).

## 2026-11-29 — Public repository, site on GitHub Pages

**Decided:** `maattisc/maos` is public; the showcase and installer are on
https://maattisc.github.io/maos/, built by `.github/workflows/installer.yml`
with the newest maOS app. Updates need no key.
**Releases:** only the 5 newest of each kind are kept after every publish
(`tools/prune-releases.ps1`); git tags stay. Consoles read every page of
releases (GitHub lists them by tag name: all `v...` before `shell-v...`).

## 2026-11-29 — Lightening: only the tested list

**Decided:** the installer removes only the 72 apps of `phone/debloat.ps1`,
and lightening stays off until a restart test passes.
**Why:** adding 9 apps that maOS had only ever *frozen* (Play Store, camera,
Find device, Xiaomi cloud and push…) left a Redmi in an endless recovery loop
after a restart; it had to be wiped. Rule: no change to that list ships
without restarting a phone with it.

## 2026-11-29 — Uninstaller and reversibility

**Decided:** the installer can remove maOS and give back a normal phone
(kiosk released, settings, apps put away, optional game files kept).

## 2026-11-29 — For non-technical people, open source, no server

**Decided:** maOS aims at giving old phones a second life for anyone: free,
open source, no account, no server of its own (GitHub hosts releases and the
site), data stays on the phone.
