# The Dock (design, not built yet)

Status: agreed with the owner (2026-12-21), nothing built yet; the device
is still to test. Decision entry: `docs/DECISIONS.md`, "The Dock".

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

## The device (to test)

1. The **Fire TV Stick** already at home (probably a Lite, 2020). On stock
   Fire OS, Amazon keeps its home screen and an app cannot turn the TV on
   reliably; it can be replaced by an unofficial LineageOS (Android TV 11)
   on the 3rd-gen stick, the Lite (2020) and the 4K (2018), only with old
   enough firmware, at the risk of bricking it. **Check it without
   Wi-Fi first** (Paramètres › Mon Fire TV › À propos), or it updates and
   may close that door.
2. Otherwise the **Raspberry Pi 3B** already at home: a browser full screen
   at start, turning the TV on by HDMI-CEC reliably; Ethernet advised
   (2.4 GHz Wi-Fi only), light screens (1 GB of memory).
3. Otherwise a Raspberry Pi 4 or 5, or an Android box for enthusiasts;
   never a no-name Android box (several were sold with malware).

The Dock is only a web page on a device: changing device changes nothing
else.

Another lead: the LG TV itself may turn on over the network, or even show
the shared screen in its own browser, depending on its model.

## Revisits

"Orientations" (2026-12-01) kept casting as Miracast, no maOS TV. The Dock
revisits it for web screens only; retro games stay on Miracast.
