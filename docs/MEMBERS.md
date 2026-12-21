# Family members, unlocks and protected apps (design, not built yet)

Status: agreed with the owner (2026-12-21), nothing built yet.
Decision entry: `docs/DECISIONS.md`, "Family members, unlocks and protected
apps".

maOS, maPlay and the apps that come with them (MCU Visions, a story game
for the family made with maPlay, among the first) should work as **one
ecosystem**: clean, integrated and flexible. This document sets the base
they share. One rule above all:

**Everything works without a server, as today.** A console alone keeps its
profiles, games and saves. The family's server only adds what needs one:
here, an identity shared by the whole family, things unlocked in one place
and used in another, and apps whose content must stay private.

## One role per brick

| Brick | Its role | What it keeps |
|-------|----------|---------------|
| **maOS** | The console: screen, controller, its key | What it keeps today |
| **The family's server** | The vault and the identity | Family members, private pictures, unlocks, the state of private apps |
| **maPlay** | The game room: QR code, phones, live play | Only the game being played, never anything private |
| **An app** (MCU Visions…) | Uses the above | Its private content lives in the vault |

**Bricks never talk to each other directly: they all go through the
family's server.** (Controlling a device, such as turning a TV on, is not
talking between bricks.)

## Family members

Today a profile belongs to one console (first name, colour, initial
avatar; the admin profile behind a 4-digit code). A **member** is one
person of the family, kept on the server, the same on every console, in
maPlay and in apps.

- **The owner makes the members in maOS Admin**: a page "Membres de la
  famille" (first name, colour, avatar).
- **A maOS profile can be linked to a member**: in the profile editor, by
  the admin, when the console is linked to a server. A profile left
  unlinked stays a local profile, as today (a guest, a console without a
  server). Nothing changes for a console without a server.
- **Members are optional in every maPlay game**: when a game is opened from
  a family console, phones may pick their member; otherwise maPlay works as
  today, with a plain name. An app may require it (in MCU Visions, your member
  is your character).
- No password: picking your face is enough. It is a family console.

## Unlocks

An **unlock** is one line on the server: which member, which kind (avatar,
badge, box art…), which item, which brick gave it, and when.

- Any brick may write one (MCU Visions unlocks an avatar for a member); any
  brick may read them (maOS offers that avatar in the member's profile).
- **Each brick ignores the kinds it does not know**: new kinds of unlocks
  never require touching the other bricks.

## Protected apps and passes

A `.mapp` is only an address: whoever knows it can open it. An app whose
content must stay private (pictures of the family) is **protected**: its
content lives in the vault, on the family's server, and is given only to
screens holding a valid **pass**.

- **Console pass**: when maOS opens a protected app (a line in its
  `.mapp`), the console proves who it is to the server with the key it
  already has (the one used for saves, never shown on a screen). A console
  removed in maOS Admin loses its access at once.
- **Phone pass**: a phone has no key. The QR code of a game session gives
  it a pass for that session only: the console vouches for the phone.
- **Dock pass**: the Dock (`docs/DOCK.md`) is paired once, like a console,
  and holds its own key.
- **Private pictures arrive by short-lived links**: the server gives them
  only to a screen holding a valid pass, and the links expire quickly.
  Links rather than cookies, because phones' browsers block cookies from a
  site other than the page's (maPlay's pages are on another site).
- The owner reaches the vault from a computer or a phone with maOS Admin's
  session, which already exists.
- Avatars showing a face are private pictures: they stay in the vault and
  are served only with a pass. A console may keep them, as it belongs to
  the family.
- A pack's code (`docs/MPACK.md`) is not a protection: it only hides a
  tile.
- This repository is public: never any private picture or private address
  in it.

## To check

- How maOS opens a `.mapp` (in a frame of maOS's page?), and what that
  means for the pass.
- The exact routes on the server, the format of the pass and of an unlock.

## Steps

1. This document and its decision entry, agreed.
2. Server: members, unlocks, passes, short-lived links (maOS Admin:
   "Membres de la famille").
3. Console: link a profile to a member, protected apps, avatars from
   unlocks.
4. maPlay: members as an option in every game; the vault's links for
   private pictures.
