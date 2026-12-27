# Family members and protected apps

**Built**: the members, their photo, a profile linked to a member, and the
saves a member shares between consoles (`docs/PLAN-DEUX-CONSOLES.md`). **Not
built yet**: phone and Kubb passes, short-lived links, protected apps; they come
with maPlay, which uses them. Avatars and badges to unlock were built, then
removed (`docs/DECISIONS.md`, 2026-12-27, "What the family does not use is gone").

maOS, maPlay and the apps that come with them (MCU Visions, a story game for
the family made with maPlay, among the first) should work as **one ecosystem**.
One rule above all:

**Everything works without a server.** A console alone keeps its profiles, games
and saves. The family's server only adds what needs one: here, an identity
shared by the whole family, and apps whose content must stay private.

## One role per brick

| Brick | Its role | What it keeps |
|-------|----------|---------------|
| **maOS** | The console: screen, controller, its key | Its profiles, games and saves |
| **The family's server** | The vault and the identity | Family members, their photos and saves, the state of private apps |
| **maPlay** | The game room: QR code, phones, live play | Only the game being played, never anything private |
| **An app** (MCU Visions…) | Uses the above | Its private content lives in the vault |

**Bricks never talk to each other directly: they all go through the
family's server.** (Controlling a device, such as turning a TV on, is not
talking between bricks.)

## Members (built)

A **member** is one person of the family, kept on the server, the same on every
console: a first name, a colour, maybe a photo.

- **On the server** (`server/maos-server.py`): `members.json`,
  `{"id": "m-3fa2c1", "name", "color", "created"}`. The colour is one of maOS's
  profile colours. The id never changes, the name may. Their photo is
  `avatars/<id>.png|jpg|webp`: only the owner and the family's consoles (their
  key is their pass) get it; never public, never in a repository.
- **In maOS Admin**, the Famille tab: the members (photo, first name, colour,
  the profiles linked to each, on which console, their saves), adding one,
  changing their photo (squared and made 512 px in the browser: the server
  never keeps the original), removing one (their photo goes with them, their
  saves are kept aside; their profiles stay, without a member).
- **On a console**: with each backup (and when the profile editor opens), the
  shell copies the family (`family.json` and the photos), so a linked profile
  shows its member's photo even without a network. A console that leaves its
  server forgets them. In the profile editor, the admin links a profile, their
  own too, to a member (Membre de la famille). A profile left unlinked stays a
  local one (a guest).
- No password: picking your face is enough. It is a family console.
- In maPlay (not built yet), members are optional in every game: phones may
  pick their member; an app may require it (in MCU Visions, your member is your
  character).

## Protected apps and passes (not built yet)

A `.mapp` with an address can be opened by whoever knows the address. An app
whose content must stay private (pictures of the family) is **protected**: its
content lives in the vault, on the family's server, and is given only to
screens holding a valid **pass**.

- **Console pass**: when maOS opens a protected app (a line in its
  `.mapp`), the console proves who it is to the server with the key it
  already has (the one used for saves, never shown on a screen). A console
  removed in maOS Admin loses its access at once.
- **Phone pass**: a phone has no key. The QR code of a game session gives
  it a pass for that session only: the console vouches for the phone.
- **Private pictures arrive by short-lived links**: the server gives them
  only to a screen holding a valid pass, and the links expire quickly.
  Links rather than cookies, because phones' browsers block cookies from a
  site other than the page's (maPlay's pages are on another site).
- The owner reaches the vault from a computer or a phone with maOS Admin's
  session, which already exists.
- This repository is public: never any private picture or private address
  in it.

To check: the format of the phone's pass (from the session's QR code) and of
the short-lived links, with maPlay.
