# The Dock (design, not built yet)

Status: agreed with the owner (2026-12-21), nothing of maOS built yet. The
device is chosen and tested: the Raspberry Pi 3B ("The device" below);
HDMI-CEC is still to test on the family TV. Decision entries:
`docs/DECISIONS.md`, "The Dock" and "The Dock's device".

The Dock is **optional**: maOS and its apps work entirely without it.

## What it is

A small device plugged into the TV by HDMI. It does **not** copy the
console's screen: it opens the shared screen itself (a web page, such as a
maPlay game's big screen) and follows the game through the family's
server. So there is **no lag**, unlike Miracast.

It is wireless: the console is not put on it. The console stays in the
hands of the player who holds the controller, and its screen becomes that
player's own (their private part and the controls). The TV becomes the
screen everyone looks at.

It needs the family's server (`docs/MEMBERS.md`).

## How it works

- **Paired once**: the Dock shows a code on the TV, the owner validates it
  in maOS Admin. The Dock becomes a device the server knows, with its own
  key, removable like a console.
- **It never talks to the console directly**: both go through the server.
  (Revisited 2026-12-24: for the whole console on the TV they meet with no
  network at all, below; `docs/DECISIONS.md`, "The Dock needs no network".)
- **Docking is a choice, never automatic** (otherwise someone playing in
  their bedroom on the same Wi-Fi would turn the living room's TV on):
  - in maOS, the **Diffusion** page offers **Dock** (apps that support it)
    and **Diffusion** (Miracast, for retro games, as today);
  - an app may also offer to go to the TV when the Dock is on;
  - each app says in its `.mapp` whether it supports the Dock (one line).
- **Docking**: the Dock turns the TV on and switches to its input (HDMI-CEC),
  then shows the shared screen.
- **Switching any time**, both ways, even mid-game: the game does not stop,
  since it lives on the server; only the place of the shared screen
  changes. Phones see no difference.
- **Undocking**: the shared screen comes back to the console. The Dock goes
  to standby, and turns the TV off after a few idle minutes.

## Limits

- The Dock's own screens are web screens. Retro games run on the console:
  they reach the TV with Diffusion (Miracast), or with scrcpy (below, on
  trial). The Redmi Note 7's USB-C has no video output, and the port is the
  GameSir G8's.
- The shared screen stays light (still pictures, text, simple fades),
  above all on a small device.

## The whole console on the TV (scrcpy, on trial since 2026-12-22)

Coming after it: **maOS on the Dock** (`docs/DOCKED.md`): the Dock runs
maOS itself and no video is sent; this section stays as the fallback.

The Dock can show the console itself, games included, with its sound:
`scrcpy` on the Pi receives the console's screen over ADB. **Nothing to
start**: when the console's screen is on and a TV is plugged into the Dock, it
is on the TV about 8 s later, **anywhere**: no router, no home Wi-Fi, no
Internet (since 2026-12-24). When the console sleeps, the web
kiosk comes back (6 s).

### Setting it up

1. **Console**: `tools/dock/maos-adb-tcp.sh` in `/data/adb/service.d/`
   (executable) opens ADB on port 5555 at every start. It stays protected by
   its key; `ro.adb.secure` is never touched. The Pi's public key
   (`~/.android/adbkey.pub`) goes in `/data/misc/adb/adb_keys`.
2. **Console**: the module `tools/wifi/maos-wifi` (`docs/CRDROID.md`, "Wi-Fi:
   no scan while connected"). Without it, picture and sound break up.
3. **Pi**: scrcpy 5.1, built from its source (the official Linux build is
   x86 only): `meson setup x --buildtype=release -Dprebuilt_server=...`, with
   the official server file, its SHA-256 checked. It needs SDL3
   (`libsdl3-dev`).
4. **Pi**: `sudo sh tools/dock/direct-on.sh`, once. Then
   `console-on-tv.py` in `~/scrcpy/`, `console-on-tv.service` in
   `~/.config/systemd/user/`, and `systemctl --user enable --now
   console-on-tv`. The screen while no console is shown:
   `tools/dock/waiting.html` in `~/dock/`, `ui/fonts/Inter-Medium.woff2` in
   `~/dock/fonts/`, and `echo "file://$HOME/dock/waiting.html" > ~/dock/url`.
   It shows the maOS logo, its blue dot pulsing, and "Recherche de la
   console". No clock: the Pi has none of its own, and away from home no
   network to set it.
5. **Pi**: Bluetooth on, with an address that changes (Raspberry Pi OS
   blocks it at first): `sudo rfkill unblock bluetooth`, then
   `Privacy = device` in `/etc/bluetooth/main.conf` and
   `sudo systemctl restart bluetooth`.
6. **Console**: `/data/adb/maos/dock.cfg` (root only, 600) with the `SSID=`
   and `PASS=` lines of the Pi's `~/scrcpy/direct.cfg`. maOS (shell 0.4.74 or
   later) does the rest (`Dock.java`). The old `maos-dock.sh` must go from
   `/data/adb/service.d/`: while it is there, maOS leaves the Dock to it.
   maOS turns Bluetooth on (once per start) if it is off.

### How it runs

- **The Dock announces itself** (`console-on-tv.py`): while a TV is plugged
  in and it is not linked to the console, it sends a Bluetooth Low Energy
  announcement, like a beacon: maOS's service id, not connectable, no name,
  and an address that changes. Meanwhile it looks for the console's network
  every 4 s (by itself NetworkManager may wait 2 minutes) and joins it as
  soon as it is seen. The announcement stops once linked: the Pi 3B's chip
  shares its radio between Bluetooth and 2.4 GHz Wi-Fi, and the picture
  comes first.
- **The console decides** (`Dock.java` in maOS): only with its screen on and
  its network down, it listens for that announcement (Android's low power
  scan, filtered on the id by the Bluetooth chip itself). When it hears it, it
  makes a Wi-Fi network for the Dock alone (`cmd wifi start-softap`, as
  root), and keeps it while the Dock is on it (`iw dev <ap> station dump`).
  It takes it down at screen off, when the Dock has been gone 10 s, or when
  the Dock never joined within 45 s (then it waits 30 s before trying again).
- **The Dock follows**: it shows the console over the kiosk, which keeps
  running underneath. When the network goes, the TV's mode and the kiosk come
  back. TV unplugged: the Dock leaves the network, so the console takes it
  down.
- The Dock never calls the console: that would wake it in standby. Only the
  console acts.
- To turn it off: remove `/data/adb/maos/dock.cfg` and restart maOS.

### The direct network's channel

The Pi 3B has 2.4 GHz Wi-Fi only, so the network is always 2.4 GHz:

- **console on a 2.4 GHz router**: the router's channel, as before, so one
  radio and no hopping between two channels;
- **console on nothing**: channel 6;
- **console on a 5 GHz router**: asked on channel 6, *to test*. Android may
  move the network to the router's 5 GHz channel instead (one channel at a
  time); the Pi would never see it. maOS checks the channel it got, takes such
  a network down and logs it (`dock: Android moved the network...`), then
  waits 2 minutes.

The Pi's chip can hold two channels at once (`iw list`: two `managed`
interfaces, `#channels <= 2`): it can stay on its router and join the
console on another channel, by switching between the two.

### The Pi without a network

- It starts as usual: the kiosk waits for NetworkManager to start (about 20 s
  after power), not for a connection; only cloud-init waits for the network.
- `direct0` is added at every start, before NetworkManager, whatever `wlan0`
  does (`direct-on.sh`).
- *To test*: both with the router off.

### What was found (from worst to least)

Gaps between two pictures on the TV, over about 24 s of a retro game:

| | Over 55 ms | Worst |
|---|---|---|
| Through the router, scrcpy's own bit rate mode | 16 | 258 ms |
| Constant bit rate | 3 | 80 to 123 ms |
| and lost packets sent again after 30 ms, not 200 | 2 | 159 ms |
| and the direct network | 3 | 71 ms |

One run each, on different moments of the game: only the first step is large
enough to be sure of.

- **crDroid's Wi-Fi scans** every 10 s: see `docs/CRDROID.md`.
- **Bursts**: at each change of scene the encoder sent up to 15 Mbit/s for 4
  asked, and choked the Wi-Fi. `bitrate-mode=2` (constant) stops it.
- **The Pi keeps up**: 60 pictures a second with the TV at 1280×720. At
  1920×1200 it dropped a third of them; `--render-driver=opengles2` showed
  only 19 a second.
- **Direct against the router**, pings at the same time while streaming: mean
  4.7 ms against 10.3; over 33 ms, 0 of 90 against 5.
- **Sound** went to the headphone jack: `ALSA_CARD=vc4hdmi`.

### Limits

- **1024×472** at most: the phone's H.264 encoder refuses more. Fine for
  games, a little soft for maOS's menus.
- A delay remains, from 50 ms of buffer plus encoding, decoding and the TV
  itself. It was not measured, nor compared with Miracast. The TV's game mode
  helps.
- In some passages 2 to 3 % of the pictures are skipped at the source; the
  cause is not known.
- The Pi reaches 68 °C without a heatsink.
- Making the network and encoding use the console's battery, also when one
  plays in hand with a TV plugged into the Dock.
- Some TVs still look plugged in when they are off: the console would then
  show its screen to nobody. The test TV is seen as gone after some seconds,
  and gets the kiosk's mode again when it comes back. To be checked on each
  TV.
- After a cold start: 12 s for the Pi, 50 s for the console.
- The Pi needs a wall plug (a real 2.5 A supply): a TV's USB port is not
  enough.
- The future web screens (maPlay) will need the Internet through the console
  when there is no router.
- Bluetooth stays on, on the console (maOS turns it on if a Dock is set up).
- *Not measured yet*: the BLE scan's cost on the console's battery (screen on,
  no Dock near), and the frame gaps again (the announcement is off while the
  picture is sent: it should change nothing).
- Not tested: the family TV.

## The device

**The Kubb** (x86-64) for maOS on the Dock: set up by `docs/KUBB.md`
(`tools/dock/install-dock.sh`); `console-on-tv.py` runs there too, and hands
the TV to maOS when the console links to it, scrcpy standing in only for a
console without the key. Set up on 2026-12-25: a Bleujour Kubb
(`KUBB-OCTO`, Intel Core i7-8559U, 16 GB), an LG TV on its first screen
output (seen as DisplayPort, 1920x1080). No HDMI-CEC adapter (`cec-client
-l`): the TV is turned on by hand. A call to the console takes 7.8 ms
(median of 25; slowest 33.8 ms). Tried with the console that day: maOS, the
controller, "Arrêter" then "Diffuser", and a NES game (picture and sound).
Still to try: the pause menu, its save, an app from its package, the TV off
and on.

Before it, **the Raspberry Pi 3B** already at home (1 GB of memory), tested on
2026-12-21 on a test TV.

**Set aside: the Fire TV Stick** (a Lite, 2020). Its remote is dead, and
its Fire OS is most likely too recent for the unofficial LineageOS, which
needs old enough firmware. On stock Fire OS, Amazon keeps its home screen
and an app cannot turn the TV on reliably.

### How it runs

- Raspberry Pi OS Lite, 64-bit (Debian 13), **no desktop**.
- The user logs in by itself on the Pi's screen (console autologin); its
  login starts the kiosk there only, never over SSH.
- The kiosk waits until a screen is plugged in by HDMI, then starts
  **`cage`** (a minimal Wayland kiosk: one app, full screen) with
  **Chromium `--kiosk`** on the page to show.
- Chromium starts from an empty profile each time, so it never offers to
  restore tabs after a power cut. The profile goes on the SD card, not in
  `/tmp`, which is in memory on this system.
- **Resolution**: some TVs announce a wrong preferred mode (the test TV
  says 1920×1200 on a 16:9 panel, so the picture is squeezed). `cage`
  takes that mode as is and ignores `video=` on the kernel command line;
  **`wlr-randr`** sets 1920×1080 inside the kiosk before Chromium starts.

### What was measured

On a light test page (a clock, a fade), full screen:

- **1920×1080 at 60 frames a second**, nothing cut at the edges.
- **Memory**: about 350 MB free out of 904 MB, no swap used.
- **Processor**: about 40 % of the four cores, mostly for redrawing the
  animation 60 times a second; a mostly still screen needs less.
- **Heat**: 65 °C after 5 minutes without a heatsink, and rising (the
  Pi 3B slows down at 80 °C): a **heatsink or a ventilated case** is
  advised for long games or a closed cabinet.
- **Power**: no under-voltage with a proper supply. The Pi had dropped
  voltage before: use a real 2.5 A supply (the official one).
- Chromium asks the GPU for OpenGL ES 3.0, which the Pi 3B lacks, and falls
  back by itself: errors in its log, nothing on screen.
- **Network**: Wi-Fi works (2.4 GHz only, about 130 Mbit/s with a good
  signal); Ethernet is still better where there is a cable.

### HDMI-CEC

- The Pi's side works: it declares itself as a player ("Dock maOS") and
  sees the other CEC devices on the TV.
- **The test TV does not answer at all** (a generic panel from 2008): it
  most likely has no CEC. Waking the TV, switching it to the Dock's input
  and standby are **still to test on the family TV** (LG, where CEC is
  called **SIMPLINK**).
- CEC must be turned on **once** in the TV's settings (often on already).
  A TV without CEC still shows the Dock, but must be turned on by hand.

### Other devices

A Raspberry Pi 4 or 5, or an Android box for enthusiasts, would do too;
never a no-name Android box (several were sold with malware). The Dock is
only a web page on a device: changing device changes nothing else.

Another lead: the LG TV itself may turn on over the network, or even show
the shared screen in its own browser, depending on its model.

## Revisits

"Orientations" (2026-12-01) kept casting as Miracast, no maOS TV. The Dock
revisits it for web screens; retro games stay on Miracast, with scrcpy on
trial since 2026-12-22.
