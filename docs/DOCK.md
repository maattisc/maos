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

- Web screens only. Retro games run on the console: for them it is still
  Diffusion (Miracast), with its lag. The Redmi Note 7's USB-C has no video
  output, and the port is the GameSir G8's.
- The shared screen stays light (still pictures, text, simple fades),
  above all on a small device.

## The device

**The Raspberry Pi 3B** already at home (1 GB of memory), tested on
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
revisits it for web screens only; retro games stay on Miracast.
