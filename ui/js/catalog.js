// catalog.js: the games and apps of this console: where they come from, which
// are installed, turned off, on the home and in what order, and their pictures.

(function () {
  'use strict';

  var M = window.maos;

  // What this console offers comes from three places:
  //   - js/apps.js: maOS's own apps;
  //   - the console's config (/sdcard/maOS/config.json, written by maOS
  //     Admin by cable): modules on or off, personal apps (a web address),
  //     names of personal games;
  //   - the automatic library: every game file in /sdcard/maOS/roms
  //     (shell 0.4.22+), its platform from its extension.
  // Like on the Switch, apps are installed for the whole console: every
  // profile sees them. System apps (Bibliothèque, Manettes) come after the others.

  M.config = (function () {
    try {
      var text = M.bridge && M.bridge.getConfig ? M.bridge.getConfig() : '';
      var c = text ? JSON.parse(text) : {};
      return c && typeof c === 'object' ? c : {};
    } catch (e) { return {}; }
  })();
  // Modules: retro (retro games), apps (personal web apps). All on unless the
  // config says no.
  M.hasModule = function (name) { return !M.config.modules || M.config.modules[name] !== false; };

  var PLATFORMS = {
    nes: { name: 'NES', core: 'fceumm', colors: ['#ff8f7a', '#e2453b'] },
    gb: { name: 'Game Boy', core: 'gambatte', colors: ['#a8b5a0', '#5f7360'] },
    gbc: { name: 'Game Boy', core: 'gambatte', colors: ['#b18cff', '#7a55e6'] },
    gba: { name: 'Game Boy Advance', core: 'mgba', colors: ['#9aa6ff', '#4b4fd6'] },
    sfc: { name: 'Super Nintendo', core: 'snes9x', colors: ['#c9c3d8', '#7f6fa8'] },
    smc: { name: 'Super Nintendo', core: 'snes9x', colors: ['#c9c3d8', '#7f6fa8'] },
    snes: { name: 'Super Nintendo', core: 'snes9x', colors: ['#c9c3d8', '#7f6fa8'] },   // the platform in a package
    md: { name: 'Mega Drive', core: 'genesis_plus_gx', colors: ['#6aa8ff', '#2f5fd0'] },
    gen: { name: 'Mega Drive', core: 'genesis_plus_gx', colors: ['#6aa8ff', '#2f5fd0'] },
    bin: { name: 'Mega Drive', core: 'genesis_plus_gx', colors: ['#6aa8ff', '#2f5fd0'] },
    sms: { name: 'Master System', core: 'genesis_plus_gx', colors: ['#ff8a8a', '#d93a4a'] },
    gg: { name: 'Game Gear', core: 'genesis_plus_gx', colors: ['#7fd3a8', '#2e9e6e'] },
    nds: { name: 'Nintendo DS', core: 'melondsds', colors: ['#b8c2d4', '#6c7a94'] },
    wii: { name: 'Wii', core: 'dolphin', dock: true, disc: true, colors: ['#8fd3f0', '#3a9cc8'] },            // the platform in a package
    // dock: the Kubb plays it, the portable console is too slow for it (the discs: dock/dolphin.py) or not tried yet (N64).
    n64: { name: 'Nintendo 64', core: 'mupen64plus_next', dock: true, colors: ['#7fc98a', '#2f8f4e'] },
    z64: { name: 'Nintendo 64', core: 'mupen64plus_next', dock: true, colors: ['#7fc98a', '#2f8f4e'] },
    v64: { name: 'Nintendo 64', core: 'mupen64plus_next', dock: true, colors: ['#7fc98a', '#2f8f4e'] },
    gc: { name: 'GameCube', core: 'dolphin', dock: true, disc: true, colors: ['#8f86e0', '#5a4fb5'] },
    rvz: { name: 'GameCube', core: 'dolphin', dock: true, disc: true, colors: ['#8f86e0', '#5a4fb5'] },
    iso: { name: 'GameCube', core: 'dolphin', dock: true, disc: true, colors: ['#8f86e0', '#5a4fb5'] },
  };
  // A cartridge, for games without box art.
  var CARTRIDGE = '<svg viewBox="-3 -3 46 46" fill="none"><path d="M6 4a4 4 0 0 1 4-4h20a4 4 0 0 1 4 4v32a4 4 0 0 1-4 4H10a4 4 0 0 1-4-4z" fill="white" opacity=".95"/><rect x="11" y="6" width="18" height="14" rx="2.5" fill="currentColor" opacity=".35"/><path d="M12 31h16" stroke="currentColor" stroke-width="3" stroke-linecap="round" opacity=".35"/></svg>';
  // Personal apps: a few drawings to pick from (config "icon"), else the first letter.
  var APP_ICONS = {
    smile: '<svg viewBox="6 6 52 52" fill="none"><rect x="10" y="10" width="44" height="44" rx="14" fill="white" opacity=".95"/><rect x="20" y="22" width="8" height="9" rx="3" fill="currentColor"/><rect x="36" y="22" width="8" height="9" rx="3" fill="currentColor"/><path d="M22 40c3 4 7 6 10 6s7-2 10-6" stroke="currentColor" stroke-width="4" stroke-linecap="round"/></svg>',
    globe: '<svg viewBox="-3 -3 46 46" fill="none" stroke="white" stroke-width="3.4"><circle cx="20" cy="20" r="17"/><path d="M3 20h34M20 3c-6 6-6 28 0 34M20 3c6 6 6 28 0 34"/></svg>',
  };
  function letterIcon(name) {
    return '<svg viewBox="0 0 40 40"><text x="20" y="29" text-anchor="middle" font-family="Inter, sans-serif" font-size="28" font-weight="600" fill="white">' +
      M.esc((name || '?').charAt(0).toUpperCase()) + '</text></svg>';
  }
  function slug(s) { return String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''); }
  // "super-mario_bros" -> "Super Mario Bros"
  function prettyName(base) {
    return base.replace(/[-_.]+/g, ' ').replace(/\s+/g, ' ').trim().replace(/\b\w/g, function (c) { return c.toUpperCase(); });
  }
  function sizeLabel(bytes) {
    if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + ' Ko';
    var mo = bytes / 1024 / 1024;
    return (mo < 1024 ? mo.toFixed(1) + ' Mo' : (mo / 1024).toFixed(1) + ' Go').replace('.', ',');
  }
  M.sizeLabel = sizeLabel;              // also for Paramètres › Stockage

  // Custom apps of this console (web apps, like the home server's): from
  // their packages (.mapp, docs/PACKAGES.md), on the console like its games,
  // so installed at once and removed from the Bibliothèque; or, the older
  // way, listed in the console's config ("apps"). A package may carry the
  // app itself ("start"): the shell serves it at https://<id>.apps.maos.invalid/
  // (android AppPackages), without Wi-Fi.
  M.APPS_DIR = M.FILES + 'apps/';
  M.APPS_HOST = '.apps.maos.invalid';
  // On the Kubb, its shell serves them at its own address for each (window.maosAppOrigin).
  function startUrl(id, start) {
    var origin = window.maosAppOrigin ? window.maosAppOrigin(id) : 'https://' + id + M.APPS_HOST;
    return origin + '/' + String(start).split('/').map(encodeURIComponent).join('/');
  }
  function personalApps(builtIn) {
    if (!M.hasModule('apps')) return [];
    var taken = {};
    builtIn.forEach(function (a) { taken[a.id] = true; });
    function make(a, extra) {
      var colors = Array.isArray(a.colors) && a.colors.length === 2 ? a.colors : ['#8fa3bf', '#5b6f8f'];
      var icon = (APP_ICONS[a.icon] || letterIcon(a.name)).replace(/currentColor/g, colors[1]);
      var app = { id: slug(a.id || a.name), name: String(a.name), category: 'Application', open: 'url', url: a.url,
        colors: colors, icon: icon, pad: a.pad === 'menu' || a.pad === 'game' ? a.pad : '', dock: a.dock === true, profiles: a.profiles === true };
      Object.keys(extra || {}).forEach(function (k) { app[k] = extra[k]; });
      return app;
    }
    var out = [];
    var packaged = [];
    if (M.bridge && M.bridge.listApps) {
      try { packaged = JSON.parse(M.bridge.listApps()) || []; } catch (e) { packaged = []; }
    }
    packaged.forEach(function (a) {
      var carried = !!(a && a.start && /^[a-z0-9-]{1,64}$/.test(a.id || ''));   // the app itself is in its package
      if (!a || !a.name || !(carried || /^https?:\/\//.test(a.url || '')) || taken[a.id]) return;
      var files = a.files || [];
      var dir = M.APPS_DIR + a.id + '/';
      var picture = files.indexOf('icon.svg') !== -1 ? 'icon.svg' : files.indexOf('icon.png') !== -1 ? 'icon.png' : '';
      var app = make(a, carried ? { library: true, appPackage: true, carried: true, url: startUrl(a.id, a.start) }
                                : { library: true, appPackage: true });
      if (picture) app.icon = '<img alt="" src="' + M.esc(dir + picture) + '">';   // its own drawing
      if (files.indexOf('cover.png') !== -1) app.cover = dir + 'cover.png';         // a picture over the whole tile
      taken[app.id] = true;
      out.push(app);
    });
    (Array.isArray(M.config.apps) ? M.config.apps : []).forEach(function (a) {
      if (!a || !a.name || !/^https?:\/\//.test(a.url || '') || taken[slug(a.id || a.name)]) return;
      out.push(make(a));
    });
    return out;
  }

  function library(builtIn) {
    if (!M.hasModule('retro') || !M.bridge || !M.bridge.listGames) return [];
    var files;
    try { files = JSON.parse(M.bridge.listGames()) || []; } catch (e) { return []; }
    var taken = {};
    builtIn.forEach(function (a) { taken[a.id] = true; });
    var names = M.config.games || {};
    return files.map(function (f) {
      var ext = f.file.split('.').pop().toLowerCase();
      var base = f.file.slice(0, -(ext.length + 1));
      var p = PLATFORMS[ext];
      if (!p) return null;
      // A game added as a package (.mgame, docs/PACKAGES.md) brings its
      // own info and images; the console's config can still rename it.
      var pkg = f.info && typeof f.info === 'object' ? f.info : {};
      if (p.dock && pkg.platform === 'wii') p = PLATFORMS.wii;          // a disc file says nothing of its console
      var info = names[base] || {};
      var id = taken[slug(base)] ? 'rom-' + slug(base) : slug(base);
      return { id: id, name: info.name || pkg.name || prettyName(base), category: p.name, size: sizeLabel(f.size || 0),
        year: pkg.year, players: pkg.players,
        library: true, open: 'game', game: { core: p.core, rom: f.file }, dock: p.dock, disc: p.disc,
        art: base + '.png', artPosition: info.artPosition || pkg.artPosition,
        colors: p.colors, icon: CARTRIDGE.replace(/currentColor/g, p.colors[1]) };
    }).filter(Boolean);
  }

  // The games Steam has installed on the Kubb (dock/steam.py), for every profile.
  function steamGames(builtIn) {
    if (M.place !== 'dock' || !M.bridge.listSteam) return [];           // shell 0.7.28+
    var store = builtIn.filter(function (a) { return a.id === 'steam'; })[0], list;
    try { list = JSON.parse(M.bridge.listSteam()) || []; } catch (e) { return []; }
    return list.map(function (g) {
      return { id: 'steam-' + g.id, name: g.name, category: 'Steam', size: sizeLabel(g.size || 0), library: true,
        open: 'program', steam: true, dock: true, cover: '/dock/steam/' + g.id, colors: store.colors, icon: store.icon };
    });
  }

  var builtIn = (window.MAOS_APPS || []).filter(function (a) {
    if (a.open === 'program') return M.place === 'dock' && !!M.bridge.openProgram;   // shell 0.7.19+
    if (a.open === 'controllers') return M.place === 'dock' && !!M.bridge.movePlayer;
    if (a.open === 'remote') return M.place !== 'dock' && !!(M.bridge && M.bridge.startRemotePad);   // shell 0.4.94+
    return true;
  });
  M.CATALOG = builtIn.concat(personalApps(builtIn), library(builtIn), steamGames(builtIn));
  M.appById = function (id) { return M.CATALOG.filter(function (a) { return a.id === id; })[0]; };
  // A game or an app for the Kubb only: not on the portable console's home, nor offered to it.
  // One for the admin: in that profile only.
  M.canRun = function (a) { return (!a.dock || M.place === 'dock') && (!a.admin || !!M.currentProfile().admin); };
  function isUserApp(id) { var a = M.appById(id); return !!a && !a.system; }
  var systemApps = M.CATALOG.filter(function (a) { return a.system; });

  var installed = M.getGlobal('installed', []).filter(isUserApp);   // in install order; drops apps removed from the catalog
  // The library's games are on the console, so installed (new ones go last).
  M.CATALOG.forEach(function (a) { if (a.library && installed.indexOf(a.id) === -1) installed.push(a.id); });
  M.isInstalled = function (id) {
    var a = M.appById(id);
    return !!a && (a.system || installed.indexOf(id) !== -1);
  };
  // A package just arrived (installed from the server): the console's games
  // and apps are read again, the new ones installed (last on the shelf).
  M.refreshCatalog = function () {
    M.CATALOG = builtIn.concat(personalApps(builtIn), library(builtIn), steamGames(builtIn));
    M.CATALOG.forEach(function (a) { if (a.library && installed.indexOf(a.id) === -1) installed.push(a.id); });
    installed = installed.filter(isUserApp);
    M.setGlobal('installed', installed);
  };

  // A game or app of the family's server (Bibliothèque, "Disponible"),
  // drawn like the console's own: its platform's colours and cartridge, or
  // the app's colours and drawing; its cover once the shell has fetched it.
  M.SERVER_ART_DIR = M.FILES + 'server-art/';
  M.serverApp = function (it) {
    var app = { id: slug(it.id), name: String(it.name), server: { file: it.file }, year: it.year, players: it.players };
    if (it.kind === 'game') {
      var p = PLATFORMS[it.platform] || PLATFORMS.gb;
      app.category = p.name;
      app.open = 'game';
      app.dock = p.dock;
      app.colors = p.colors;
      app.icon = CARTRIDGE.replace(/currentColor/g, p.colors[1]);
    } else {
      app.category = 'Application';
      app.open = 'url';
      app.dock = it.dock === true;
      app.colors = Array.isArray(it.colors) && it.colors.length === 2 ? it.colors : ['#8fa3bf', '#5b6f8f'];
      app.icon = (APP_ICONS[it.icon] || letterIcon(app.name)).replace(/currentColor/g, app.colors[1]);
    }
    if (it.art) app.cover = M.SERVER_ART_DIR + app.id + '.png?' + (it.cover || 0);
    return app;
  };
  // Turned off in the Bibliothèque: on the console still, not on the home. Only a
  // disc the server does not have, or a program of the Kubb's: the rest is deleted there and installed again.
  var onServer = M.getGlobal('server', []);              // its last list
  M.setServerList = function (ids) {
    if (ids.join() === onServer.join()) return;
    onServer = ids;
    M.setGlobal('server', ids);
    M.renderShelf();
  };
  M.canTurnOff = function (app) { return !!app && (app.open === 'program' || !!app.disc && onServer.indexOf(app.id) === -1); };
  var off = M.getGlobal('off', []);
  M.isOff = function (id) { return off.indexOf(id) !== -1 && M.canTurnOff(M.appById(id)); };
  M.setOff = function (id, yes) {
    off = off.filter(function (x) { return x !== id && installed.indexOf(x) !== -1; });   // forget uninstalled apps
    if (yes) off.push(id);
    M.setGlobal('off', off);
  };
  // Most recently launched by this profile first (like the Switch), never
  // launched ones next in install order; system apps last.
  M.installedApps = function () {
    var played = M.getSetting('played') || {};
    return installed.map(function (id, i) { return { app: M.appById(id), i: i, t: played[id] || 0 }; })
      .sort(function (a, b) { return b.t - a.t || a.i - b.i; })
      .map(function (x) { return x.app; })
      .concat(systemApps);
  };
  // An app was just launched: it moves to the front of this profile's shelf.
  M.markPlayed = function (id) {
    var played = {};
    var old = M.getSetting('played') || {};
    Object.keys(old).forEach(function (k) { if (installed.indexOf(k) !== -1) played[k] = old[k]; });   // forget uninstalled apps
    played[id] = Date.now();
    M.setSetting('played', played);
  };
  M.setInstalled = function (id, yes) {
    if (!isUserApp(id)) return;
    installed = installed.filter(function (x) { return x !== id; });
    if (yes) installed.push(id);
    M.setGlobal('installed', installed);
    M.setOff(id, false);               // installed again: on the home
  };
  // Uninstalling, from the Bibliothèque.
  M.uninstallApp = function (app) {
    if (app.system) return;
    var gone = true;
    // A game: its file goes too (the profiles' saves stay).
    if (app.library && app.game && M.bridge && M.bridge.deleteGame) gone = M.bridge.deleteGame(window.maosKey, app.game.rom);
    // A packaged app: its folder goes.
    if (app.appPackage && M.bridge && M.bridge.deleteApp) gone = M.bridge.deleteApp(window.maosKey, app.id);
    if (gone === false) {
      M.haptic(30);
      M.showToast('<span>Impossible de supprimer <b>' + M.esc(app.name) + '</b></span>');
      return;
    }
    M.setInstalled(app.id, false);
    // A library game or packaged app is its files: gone from the console, gone from the catalog.
    if (app.library) M.CATALOG = M.CATALOG.filter(function (a) { return a.id !== app.id; });
    M.renderShelf();
    M.sfx.back();
    M.haptic(15);
    M.showToast('<span><b>' + M.esc(app.name) + '</b> a été désinstallé</span>');
  };

  // An app's icon: its gradient tile with the white drawing, at any size.
  M.gradient = function (app) { return 'linear-gradient(145deg, ' + app.colors[0] + ', ' + app.colors[1] + ')'; };
  // A game's picture (its cover, "jaquette"):
  //   - `cover`: an app's own picture, or the server's of a game to install;
  //   - `art`: an image kept on the console only, like the games: in maOS's
  //     own folder (art/, written by a game package), or the old shared
  //     /sdcard/maOS/art (consoles set up by cable before).
  // If it is missing (or in a desktop browser for `art`) the drawn icon shows.
  M.ART_DIR = M.FILES + 'art/';
  M.OLD_ART_DIR = M.place === 'dock' ? M.FILES + 'old-art/' : 'file:///storage/emulated/0/maOS/art/';
  M.artUrl = function (app) {
    if (app.cover) return app.cover;
    if (!app.art || !M.bridge) return '';
    return M.ART_DIR + app.art;
  };
  M.appArt = function (app, cls) {
    var url = M.artUrl(app);
    if (!url) return '';
    return '<img class="' + (cls || 'tile-art') + '" alt="" src="' + M.esc(url) + '"' +
      (app.artPosition ? ' style="object-position:50% ' + M.esc(app.artPosition) + '"' : '') +
      ' onerror="maos.artMissing(this)">';
  };
  // Not in maOS's folder: the old one; not there either: the drawn icon.
  M.artMissing = function (img) {
    if (img.src.indexOf(M.ART_DIR) === 0) { img.src = M.OLD_ART_DIR + img.src.slice(M.ART_DIR.length); return; }
    var box = img.parentNode;
    if (box) box.removeChild(img);
  };
})();
