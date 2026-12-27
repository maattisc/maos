# Packages: adding games and apps

Everything a console gets beyond maOS itself (your games, custom apps like the
home server's) is a package, one file that holds it and everything about it:

- a game, `<id>.mgame`: the family's server makes it from the bare game file
  (maOS Admin, Jeux › Ajouter un jeu; or `maos-server library add`);
- a custom app, `<id>.mapp`: made on the PC by `tools/pack-app.ps1`, in
  `packages/` (git-ignored).

**It reaches a console** from the server (its Bibliothèque lists it; "From the
family's server" below), or by cable: maOS Admin at
https://maattisc.github.io/maos/admin/, "Envoyer sur la console" (a bare game
file too: its name comes from the file, without pictures). **It is removed**
from the console in the Bibliothèque.

A package is a zip, flat (no folders), named after its id: lowercase letters,
digits and dashes.

## Game package (.mgame)

| Entry        | What                                                              |
|--------------|-------------------------------------------------------------------|
| `game.json`  | the game's info (below), required                                 |
| `<id>.<ext>` | the game itself: `.nes`, `.gb`, `.gbc`, `.gba`, `.sfc`, `.smc`, `.md`, `.sms`, `.gg`, `.nds`, `.z64`, `.n64` and `.v64` (Nintendo 64, on the Kubb only), `.rvz` and `.iso` (GameCube and Wii, on the Kubb only); required |
| `cover.png`  | its box art (jaquette); the title screen when there is no box art |
| `title.png`  | its title screen (optional)                                       |
| `snap.png`   | a screenshot (optional)                                           |

```json
{
  "format": 1,
  "id": "zelda",
  "name": "The Legend of Zelda",
  "platform": "nes",
  "rom": "zelda.nes",
  "year": "1987",
  "players": "1",
  "artPosition": "50%"
}
```

Only `format`, `id`, `name`, `platform` and `rom` are required. `rom` must be
`<id>.<ext>`. `artPosition` (optional) is the vertical crop of the box art
in the square home tile (CSS %).

The server recognises the game by its checksum (CRC32) in the libretro
database's No-Intro list, takes its year and number of players from the same
database, and its box art, title screen and screenshot from
libretro-thumbnails. A game it does not know (a hack, a homebrew):
`maos-server library add <file> --name ... --title <exact No-Intro title>
--cover <png>` (`server/README.md`).

On the console (`GamePackages.java`, shell 0.4.41+): packages arrive in
`files/roms`; when maOS lists its games, each is opened: the game to
`roms/<id>.<ext>`, the pictures to `art/<id>.png`, `art/<id>.title.png`,
`art/<id>.snap.png`, the info to `info/<id>.json`; then the package is
deleted. A newer package of the same game replaces it; the saves stay (they
are per profile). Uninstalling removes the game, its pictures and its info.

The home shows the box art in the game's square tile; the Bibliothèque shows
it whole, and in the panel of the game in focus its name, console, year,
players, title screen and screenshot.

## App package (.mapp)

A custom app is a web app of this console, opened full screen with its own
tile: either an address (the home server's page, a site), or the app itself
carried in its package (below).

| Entry       | What                                                          |
|-------------|---------------------------------------------------------------|
| `app.json`  | the app's info (below), required                              |
| `icon.svg` or `icon.png` | the drawing in the middle of its tile (optional; white on the tile's colours looks best) |
| `cover.png` | a picture over the whole tile instead (optional)              |
| `web/...`   | the app itself, when it is carried in the package (its pages, scripts, pictures, sounds) |

```json
{
  "format": 1,
  "id": "elon",
  "name": "Elon",
  "url": "http://192.168.1.36:8080/console/",
  "colors": ["#ff8a8a", "#ff5d73"],
  "icon": "smile"
}
```

`url` (http or https), or `start` (below), is required. `icon` names one
of maOS's drawings (`smile`, `globe`); with neither `icon` nor a picture,
the tile shows the name's first letter. `pad` gives the app the controller
(`docs/CONTROLLERS.md`, "In apps"): `"menu"` or `"game"`; without it, the
controller only does back and home there. `"dock": true` (UI 0.9.101+) keeps
the app for the Kubb: the portable console does not offer it. `"profiles": true` (UI 0.9.102+)
gives it the console's players, names and colours only
(`docs/CONTROLLERS.md`, "In apps"): for the family's own apps, since the
names leave the console when the app is an address.

**An app carried in its package** (shell 0.4.68+, UI 0.9.85+): instead of
`url`, `"start": "index.html"` names its first page in `web/`, and the
package holds the whole app under `web/`. maOS serves it from the console
itself, at `https://<id>.apps.maos.invalid/` (`.invalid` never exists on
the network: `AppPackages.serve` answers every request, from
`apps/<id>/web/`), so it **works without Wi-Fi** and nothing of it is
online. Its links may be relative (`img/a.png`) or from the root
(`/img/a.png`): the app is the whole site. That address is the app's own origin, not
maOS's (`file://`): it cannot read maOS's page nor its key, and its saves
(`localStorage`, IndexedDB) are its own. Paths: folders apart by `/`, no
name starting with a dot (hidden files are left out), no `\` or `:`; up to
64 MB a file, 512 MB and 10,000 files in all. For the MCU fighting game
(`maattisc/mcu`), whose pictures of the family must never be public: such a
package holds private pictures, so it goes by cable or through the
family's server, never through a public place.

```json
{ "format": 1, "id": "mcu", "name": "MCU", "start": "index.html", "pad": "game" }
```

```powershell
powershell -ExecutionPolicy Bypass -File tools/pack-app.ps1 -Name "Elon" -Url "http://192.168.1.36:8080/console/" -Colors "#ff8a8a,#ff5d73" -Icon smile
```

```powershell
powershell -ExecutionPolicy Bypass -File tools/pack-app.ps1 -Name "MCU" -Web ..\mcu\dist -Pad game
```

Options: `-Id` (default: from the name), `-Colors` (two colours), `-Icon`
(`smile`, `globe`, or a `.svg` / `.png` file), `-Cover` (a `.png`), `-Pad`
(`menu` or `game`). `-Web` (a folder: the app carried in the package,
instead of `-Url`), `-Dock` (for the TV only), `-Profiles` (told the players) and `-Start` (its first page, default `index.html`).

On the console (`AppPackages.java`, shell 0.4.42+): packages arrive in
`files/apps`; when maOS lists its apps, each becomes the folder
`apps/<id>/` (the same files), then the package is deleted. A newer package
of the same app replaces it. The app is on the home at once (like a game on
the console) and listed in the Bibliothèque under "Sur la console", where
Désinstaller removes its folder. Without Wi-Fi, maOS says so instead of
opening an address; an app carried in its package opens all the same.

Leaving an app: the round Accueil button in the bottom left corner, the
gamepad's back or home. An app may offer its own way out: it sends
`parent.postMessage({ maos: 'close' }, '*')` and maOS closes it (UI 0.9.83+).

## From the family's server

With a maOS server (`server/README.md`), packages can also be put on the
server from its web page, maOS Admin (Jeux › Ajouter un jeu; a bare
game file is wrapped into a `.mgame` there). Every linked console lists them
in its Bibliothèque and installs them over Wi-Fi: the
shell (`ServerLibrary.java`, 0.4.49+) downloads the package into `files/roms`
or `files/apps`, where it is opened as if it came by cable.
