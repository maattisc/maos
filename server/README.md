# maOS server

Optional. A household's consoles keep their game saves on it, so a reset or
replaced console gets its players and their progress back. Without a server,
maOS works the same and saves stay on the console.

Each household runs its own: it only answers the consoles it knows (one key
per console) and never serves anything to anyone else.

Everything is done by the server itself: its web page, **maOS Admin**
(`https://<server>/admin/`, a phone too), its `maos-server` command (over
SSH) and its owner API (127.0.0.1:8788, through an SSH tunnel, for scripts).
The same maOS Admin, at https://maattisc.github.io/maos/admin/, reaches a
console by cable without a server (installs maOS, sends games and apps).

## Install on a server alone (Ubuntu or Debian, no PC needed)

The installer fetches the server from GitHub by itself. On the server:

```sh
curl -fsSL -o install.sh https://raw.githubusercontent.com/maattisc/maos/main/server/install.sh
sudo sh install.sh saves.example.org   # with HTTPS by Caddy (the name must point to the server)
sudo sh install.sh                     # without: a web server must send https to 127.0.0.1:8787
```

It runs as the `maos-server` service (Python 3, nothing else to install),
with its data in `/var/lib/maos-server`. Where it comes from is kept in
`/etc/maos-server/source` (`MAOS_REPO`, `MAOS_REF` at install: another copy
or branch).

With a copy of this folder instead, `sudo sh
install.sh [domain]` uses the `maos-server.py` beside it.

## Update

```sh
sudo maos-server update           # the newest version whose tests passed (tag server-v<version>): installed, or the one before put back if it does not start
sudo maos-server update --force   # even if not newer
```

Nothing else changes: data, keys and Caddy stay.

From the web page: État › Serveur shows the version and the newest on
GitHub, and **Mettre à jour** when there is one. The service has no rights
over its own files: it leaves a request that `maos-server-update.path` (a
root unit set up by `install.sh`) picks up to run `maos-server update
--record`; the page waits and comes back on the new version, or shows the
log when it failed. A server installed before version 10 needs one
`sudo maos-server update` by hand to get the unit.

## Link a console with its camera (no cable)

On the server's web page: **Consoles › Ajouter une console**, give it a name
(`salon`); a QR code shows. On the console, with the admin profile:
**Paramètres › Serveur › Relier avec un QR code › Scanner**, and show it the
code. The console trades the code for its key: nothing to type, and the key
is never shown anywhere. The code works once, for 10 minutes. Without the
page, on the server:

```sh
sudo maos-server pair salon          # the QR code in the terminal
```

A name already known gets a new key (its saves stay): "Relier à nouveau" on
the console's page.

A console on a TV has no camera: it shows the QR code itself (Paramètres ›
Serveur, the server's address), and a phone signed in to maOS Admin opens it.
Paramètres › Serveur (admin) on the console shows the server, its name and the
last backup.

## The commands

On the server (over SSH):

```sh
sudo maos-server add salon        # a console: prints its key, once
sudo maos-server list
sudo maos-server remove salon     # it leaves; its saves kept aside in consoles-removed/ for a year

sudo maos-server library add ~/Zelda.nes           # a game file (or a zip holding one): made into a .mgame
sudo maos-server library add ~/Zelda.nes --name "Zelda" --cover ~/zelda.png
sudo maos-server library add ~/elon.mapp           # a package, as it is
sudo maos-server library list
sudo maos-server library remove zelda.mgame        # kept aside in library-removed/ for 30 days

sudo maos-server saves salon                       # its saves, and those deleted on the console
sudo maos-server undelete salon 20261130-201500/leo/zelda.srm
```

A game file is made into a `.mgame` (`docs/PACKAGES.md`):
recognised by its CRC32 in the libretro database (its exact title, year and
players), its box art, title screen and screenshot from libretro-thumbnails.
The database lists are downloaded once into `/var/lib/maos-server/cache`.
Not recognised (a homebrew, a hack): `--title` (the exact No-Intro title, for
the pictures) and `--name`. Files can sit anywhere, a home folder too.

The owner API takes a bare game too, for a script through the
tunnel: `PUT /api/library/rom/<file name>[?id=&name=&title=]`, body the game
file, header `X-Maos-Admin: 1`.

## How it is going

```sh
sudo maos-server status           # service, consoles, library, disk, in one screen
sudo maos-server status --json    # the same, for a script
sudo maos-server check            # health checks; exit code 1 if one fails
sudo maos-server logs             # the service's last 100 lines (-f to follow)
sudo maos-server update           # see above
```

`status` shows each console's saves, profiles, last contact ("seen") and
last save received ("backup"), both by the server's clock, so a console
that stopped backing up stands out. It also says when the running service
is older than the installed file (restart it).

`check` goes through: the data folder and `consoles.json` (readable only by
the service), free disk space, the service under systemd, both ports
(consoles' 8787, owner's 8788) and the running version, the HTTPS address
as the consoles reach it (the Caddy site that sends to 8787: DNS,
certificate, firewall), linked consoles that never backed up, unfinished
uploads left behind and `library/` files that are not valid packages (with
why). `OK` works, `WARN` works but deserves a look, `FAIL` does not work.
It also warns about a linked console not seen for more than 7 days.

## From a phone: the web page

The server has its own page, `https://<your server>/admin/`, made for a
phone: the server's state, the consoles (last contact, saves, delete one, put a deleted
one back, remove a console), the games (add one from the phone's files,
remove one) and the settings (alerts, the copy on Google Drive, signed-in devices).

To sign a phone in, on the server:

```sh
sudo maos-server admin-link        # a QR code: scan it with the phone, within 10 minutes
```

The link works once and gives that phone a session of its own (kept a
year): no password to type or remember. Then "Add to home screen" (Android:
⋮ menu; iPhone: Share) and it opens like an app. The first install prints
this QR code by itself.

```sh
sudo maos-server admin-web         # on or off, and the signed-in devices
sudo maos-server admin-web <id>    # sign one device out (also from the page)
sudo maos-server admin-web off     # the page off, every device signed out
```

The page is off until the first `admin-link`. A console is
linked from it: a console with a camera reads the page's QR code, a TV shows its
own, which opens the page (its key never shows on a screen). Sessions are
stored hashed in `admin.json`; after 10 refused tries, an address waits 10
minutes.

## Alerts

Every hour, a timer (`maos-server-check.timer`, set up by `install.sh`)
runs `check --notify`: when something goes wrong, and when it comes back,
the server sends a short message. Never twice for the same thing.

They go to a **Discord channel**, through its webhook. In Discord: the
channel's Paramètres (Settings) › Intégrations › Webhooks › Nouveau webhook ›
Copier l'URL. Then, in maOS Admin, Réglages › Alertes: paste it, "Enregistrer"
(a first message arrives in the channel). Or on the server:

```sh
sudo maos-server notify https://discord.com/api/webhooks/...   # sends a first message straight away
sudo maos-server notify test
sudo maos-server notify            # shows it
sudo maos-server notify off
```

A problem (`FAIL`) arrives in red, a point to look at in orange, good news
(fixed) in green; the title opens maOS Admin. Nobody is mentioned. The
webhook stays on the server (whoever has it can post in the channel): the
page only knows there is one. An alert that could not be sent is tried
again at the next run. Alerts are in French.

## A copy on Google Drive

The server can be lost too. Each night, from 4:00, it sends a copy of
everything but the games (`.mgame`, `.mapp`: they can be added again) to the owner's Google
Drive, folder "Sauvegardes maOS": `maos-server-<date>.tar.gz`. Nothing is sent
when nothing changed. **11 copies at most** stay: the last one of each of the 7
newest days, then one a week for 4 weeks; the others are erased for good (not
in Drive's trash), and only once the new one has arrived whole.

Set it in maOS Admin, Réglages › Sauvegarde sur Google Drive: the page says
what to do once at Google (a project, the Google Drive API, an access of type
"TVs and Limited Input devices" ("Périphériques d'entrée TV et limitée"),
published: Google cuts an access left in
"Testing" after 7 days), then shows a code to type on google.com/device. The
access opens only the files the server made, never the rest of the Drive. It
stays on the server (`drive.json`, which is not in the copies); the page only
knows there is one. The folder can be renamed or moved in Drive.

A copy that fails is tried again every hour; `check` (so the alerts) says when
Google refuses the access, the Drive is full, or none arrived for 36 hours.
A file the server cannot read (put in its folder by another account) is left
out, and `check` names it.

The copies are not encrypted: whoever opens that Google account can read them
(the family's names, photos and saves; the consoles' keys only as hashes; the
Discord webhook).

**To put one back**, on a server just installed (`install.sh`) or on this one:
download it from Drive, copy it to the server, then

```sh
sudo systemctl stop maos-server
sudo tar xzf maos-server-<date>.tar.gz -C /var/lib
sudo chown -R maos-server:maos-server /var/lib/maos-server
sudo systemctl start maos-server
```

The consoles stay linked (their keys are in it). Then add the games again, and
link Google Drive again.

`tools/backup-server.ps1` makes the same copy on a Windows PC, through SSH.

## What it does

- **Backup:** after each game, at maOS start and with "Sauvegarder", every
  save file the server does not have, or has older, is sent; the profiles
  (names, colours) too. A save deleted on the console is deleted on the
  server, which keeps it aside in `deleted/`. Each upload keeps the copy it
  replaces in `previous/`. A save deleted in maOS Admin (server 26+) is kept
  aside the same way, and the console deletes its copy at its next backup
  (shell 0.4.85+), unless it was played since; an older console keeps its
  copy, which the server does not take again.
- **Library:** every linked console sees the server's games and apps in its
  Bibliothèque, under "Sur le serveur" (the ones it does not have), and
  installs them over Wi-Fi (shell 0.4.49+). Packages: `library/`.
- **Restore** ("Récupérer", admin): the saves the console does not have come
  back, with the profiles they belong to. Nothing on the console is
  overwritten.

- **The family's saves** (server 30): a member's saves, the same for every
  console, with their past versions. When two consoles both moved on in a game,
  both versions are kept until one is chosen in maOS Admin (Famille › the
  member › the game). `docs/PLAN-DEUX-CONSOLES.md`. Data: `family-saves/<member>/<system>/<file>/`.
- **A deleted profile** is put back in maOS Admin (Consoles › the console);
  it returns with "Récupérer".

Data: `/var/lib/maos-server/consoles/<console>/` (`saves/<profile>/`,
`previous/`, `deleted/`, `gone.json`, `profiles.json`, `seen.json`). The keys are stored hashed in
`consoles.json`.

The APIs are described at the top of `maos-server.py`.
