# Controllers

maOS works with a physical controller: a DualShock 4 over Bluetooth, the
GameSir G8 Galileo over USB-C, any standard Android gamepad (Android gives
them all the same key codes and axes). Shell 0.4.43+, UI 0.9.50+.

## Pairing (Bluetooth), on the Kubb

The app **Manettes** on the TV (`ui/js/controllers.js`, UI 0.9.100, Dock
0.5.8): "Associer une manette" looks for 30 s. DualShock 4: hold **Share +
PS**; DualSense (DualShock 5): hold **Create + PS**; until the light flashes,
then choose it in the list. Xbox: hold the small **pairing button** on its top
edge until its logo flashes fast. The Xbox controllers since 2020, and the older
ones updated, speak only Bluetooth low energy: the search listens to it for 8 s
in its middle, for them alone (Dock 0.7.3), and the pairing waits until its
buttons are read, up to 30 s (Dock 0.7.4). By USB,
nothing to do. Pressing PS (or the Xbox button) later reconnects it by itself. "Déconnecter" (Dock
0.5.9+) turns it off, still paired; "Oublier" (two taps) unpairs it.

The app also shows the players in their order, each controller's battery when
it says it (a DualShock 4 does; the G8 has none), and "Passer joueur 1": a
controller changes places with the one before. The order is remembered.

The portable console has no such page: several controllers are for the TV, and
one plugged in by USB (the G8) needs nothing. A toast says
when one connects. Only external devices count: the Redmi's fingerprint
sensor also says "joystick" to Android.

The DualSense (DualShock 5): the console's kernel (SouthWest-NG, 4.19) has
the `playstation` driver backported (upstream since 5.12), and crDroid
ships Android's key map for it
(`/system/usr/keylayout/Vendor_054c_Product_0ce6_fallback.kl`). The G8
says it is one over USB (Sony's ids `054c:0ce6`) and goes through that
driver, so a real DualSense should work too; not tested yet. Its light,
rumble and touchpad are not used. maOS shows the two Sony pads as "DualShock 4" and "DualSense"
(they call themselves "Wireless Controller" and "DualSense Wireless
Controller").

Linked by Bluetooth, a controller shows "Connexion…" until its buttons are read.

## The portable console as a controller (Manette)

The app **Manette** on the Redmi (`RemotePad.java`, `ui/js/remote.js`) makes it a
standard Bluetooth gamepad of the Kubb: paired once in Manettes, on the TV, then
it calls the Kubb by itself. Home, short: the TV's; held: it is a console again.
Its screen is black, not off: Android gives an app no button while it is off. If
the power button turns it off, Android also takes the role of controller back:
maOS asks for it again when the screen comes back on, still in Manette (the lock
screen waits until it is left).

## Standby (USB controllers)

Shell 0.4.70+, UI 0.9.87+, and maOS's kernel on the console
(`docs/CRDROID.md`, "The kernel"). The G8 has no battery: the phone powers
it through its USB-C port, and kept doing so with the screen off, about
200 mA, the phone never really asleep.

- **Screen off** (power button, auto sleep, in a game too): if a USB
  controller is plugged in and the phone is not charging, maOS cuts the
  port's power and the USB host (`PadPower`, root). The G8's lights go out;
  the console sleeps at about 30 mA, as without the G8 (21 mA).
- **Screen on**: maOS powers it again; the G8 is back within a second,
  without the "connectée" toast. A game is paused while the screen is off
  (its save kept, as before) and goes on; players follow the order Android
  lists controllers, so with a second pad (a DualShock over Bluetooth) the
  G8, back last, may become player 2.
- **The trade-off: the G8 no longer wakes the console**: the phone's power
  button does. Before, a button on the G8 turned the screen on, because
  the G8's power kept the phone half awake (that was the 200 mA). The G8
  has no USB remote wakeup, so it cannot wake a phone that really sleeps.
  Kept as is for now (2026-12-22); a way back, if missed: cut only after
  some minutes with the screen off.
- **Charging** (a charger on the G8's own port): nothing is cut.
- Without root, or with crDroid's own kernel (after an update, until maOS's
  kernel is put back), maOS does nothing and the G8 stays powered, as
  before. maOS writes 0 at every start, so a stop between the two never
  leaves the port cut.

## In maOS's menus

`MainActivity` turns controller input into words and calls
`window.maosPad(word)` (`ui/js/pad.js`); the page never receives them as
keys.

| Controller                 | Word  | In maOS                                   |
|----------------------------|-------|-------------------------------------------|
| Cross, left stick          | up, down, left, right | moves the blue ring to the nearest button that way (held: repeats; the stick from 0.55, until back under 0.35) |
| Bottom button (Cross, A)   | ok    | taps what the ring is on                  |
| Right button (Circle, B)   | back  | the Android back button                   |
| PS / Home                  | home  | back to the home                          |
| Options / Start            | menu  | Paramètres (from the home); in the Bibliothèque, from a game to its panel and back |

On the home and in the Bibliothèque the ring is the selection: moving onto
a game selects it. On the home, ok plays it. In the Bibliothèque, ok (or menu)
goes to its panel: Installer, or Supprimer and its saves; nothing is played
from there. Right (Circle, B), left or menu come back to that game. In Paramètres, moving onto a section shows
it; on a slider, left and right change it. The lock screen takes ok as a
tap. A touch on the screen puts the ring away until the controller is used
again.

How the ring moves (`nearest` in pad.js):
- **Columns.** Up and down stay in the column the ring is in (Paramètres:
  menu, section; Bibliothèque: covers, game panel), so the end of a column
  stops the ring instead of dropping it into the next one. Left and right go
  from column to column. On the home the columns are stacked (top bar,
  tiles, bottom row), so up and down go from one to the other.
- **Rows first.** Down goes to the next row wherever its button sits (a
  switch on the far right, a slider in the middle), then to the closest one
  in that row; left and right stay on the same row when they can.
- **Back to what is selected.** Entering a shelf or a menu from elsewhere
  (the dock, a panel, a section) lands on what is selected there, never on a
  nearer neighbour. A closed page gives the ring back to the button that
  opened it, and a redrawn page (a game installed) to the same button.
- **Room around.** The page scrolls so that a bit of the next row shows, and
  the first row brings its title (`reveal`).
- **A notification's button.** A notification with a button ("Redémarrer",
  "Wi-Fi") takes the ring to it: OK presses it, back closes the notification,
  and the ring goes back to where it was. It stays 8 s instead of 4.
- **The shape of what it is on** (`maos.css`, "A controller's ring"): a
  game's cover, a profile's avatar, a slider's knob, the inside of a row.
  While the ring is elsewhere, the selection stays in grey: one blue ring.
- **No Retour.** A page's back button never gets the ring: the right button
  (Circle, B) is "back".

## In apps

Shell 0.4.68+, UI 0.9.85+. An app (`.mapp`) says in its `app.json` whether
it wants the controller (`"pad"`, `docs/PACKAGES.md`); without it, the
controller only does back and home there, as before. maOS sends it
messages (`postMessage`) in its frame; the app checks they come from
`parent` (their origin reads `null`: maOS's page is a file):

- **`"pad": "menu"`**: maOS's words, `{ maos: 'pad', word }`: up, down,
  left, right (held: repeat), ok, back, menu, prev, next, erase (held: repeat), space. Home is not
  passed: it closes the app. For an app such as MCU Visions (maplay
  `docs/MCU-VISIONS.md`).
- **`"pad": "game"`**: **every button of every controller, pressed and
  released**, each controller a player, as `GameActivity` does for the
  emulators: `{ maos: 'pad', player, button, pressed }`, player 0 to 3
  (in the order the controllers are listed), `pressed` true then false.
  Buttons by place: `south`, `east`, `west`, `north` (Cross, Circle,
  Square, Triangle; A, B, X, Y on an Xbox pad), `l1`, `r1`, `l2`, `r2`,
  `l3`, `r3`, `start`, `select`, and `up`, `down`, `left`, `right` (the
  cross or the left stick). PS / Home still goes home (closes the app);
  the Android back key, if the pad has one, too. For a game such as the
  MCU fighting game (`maattisc/mcu`), two players on one console. The lock
  screen over the app still takes the controller as in maOS's menus.

Both kinds: the app sends `{ maos: 'ready' }` once its page is loaded,
and maOS answers `{ maos: 'pads', count, mode }`: how many controllers
are connected (up to 4), and again whenever one comes or goes. `{ maos:
'close' }` closes the app (its own "Quitter"). An app whose package says
`"profiles": true` is also told `{ maos: 'players', players: [{ name, color
}] }`, then and at every change: the console's profiles, the admin's too,
never a picture nor a save (UI 0.9.102+).

```js
addEventListener('message', (e) => {
  if (e.source !== parent || !e.data || e.data.maos !== 'pad') return;
  const { player, button, pressed } = e.data;   // "game"; "menu": e.data.word
});
parent.postMessage({ maos: 'ready' }, '*');
```

## In games

`GameActivity` sends the controller to the emulator (LibretroDroid):

- **Buttons by position.** Android names face buttons like an Xbox pad
  (A at the bottom), libretro like a Super Nintendo (B at the bottom):
  maOS swaps A/B and X/Y so the bottom button is B on the NES and Game Boy,
  and the Mega Drive's A/B/C are left, bottom, right.
- **Cross and left stick** both drive the console's cross; the sticks are
  also sent as analog sticks.
- **Players**: "Players", below.
- **Touch controls** step aside as soon as the controller is used, and come
  back when the screen is touched.
- **PS / Home** opens the pause menu; the cross moves in it, the bottom
  button chooses, the right one (or PS again) resumes.

## Code

- `android/.../Pads.java`: what is a controller, player numbers, buttons by
  position, menu words, held-direction repeat.
- `android/.../Controllers.java`: connected and paired controllers,
  Bluetooth search, pair, forget (`removeBond`, a hidden Android method).
- `android/.../GameActivity.java`, `MainActivity.java`: where the input goes.
- `dock/pads.py`, `dock/bluetooth.py`: the same on the Kubb, and the players' order.
- `ui/js/pad.js`, `ui/js/controllers.js` (the app "Manettes").

## Players

One rule for every game and app, on the portable console (`Seats.java`) and on the TV
(`dock/pads.py`, `seated`), checked against the same list (`tools/ci/seats.tsv`):

- A controller is known **by what it is** (its address, Android's descriptor),
  never by its place in a list.
- **The portable's own controller is player 1** there, always: the one it wears, on
  its USB port (the G8). In a game its seat waits for it, nobody takes it. A
  game started without it goes on as it is when it comes back.
- Out of a game, the others follow the list (on the TV, the order chosen).
- **During a game everyone keeps their seat**, even cut or empty: back, it is
  the same player. A newcomer takes the first seat nobody here has.
- A controller that is nobody's (a fifth one, one not said) is ignored: never
  given to player 1.
- **Games do not manage controllers**: they are always given four, and never
  open or count any. A controller may come at any time; a game that asks for
  the number of players in its own menu takes a late one when it asks again.
- One that goes lets its buttons go.
- A new engine on the Kubb is one more class in `tools/ci/dock-players-test.py`,
  and goes through the same scenes.

## Writing

A text field (a player's name, a code, the Wi-Fi's password) takes the ring
like a button. OK on it opens maOS's own keyboard (`ui/js/keys.js`), on the
console and on the TV: Android's only answers a finger. Back, or its OK,
closes it; what is written stays. It is drawn and driven in one place,
`ui/js/keyboard.js`, for the pages of the Navigateur too (`docs/KUBB.md`):

| While writing | |
|---|---|
| Square (X), held too | Erases |
| Triangle (Y) | A space |
| L1 | Capital |
| R1 | The next keys: letters, digits and signs, accents and rare signs |
| Options (Start) | OK |
| L2, R3, R2 | In the Navigateur: the word offered there |

These are said on the sides, in place of keys: three rows are enough, and the page stays in sight. What is written
is said in the keyboard only when its field is not seen, and for a password.
Its ring goes round the edges. An address or a password has `@ / - .` among its letters.
