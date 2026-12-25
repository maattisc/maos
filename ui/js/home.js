// home.js: the home shelf (installed apps; installing, uninstalling and
// saves are in the Bibliothèque) and the full-screen app view.

(function () {
  'use strict';

  var M = window.maos;
  var $ = M.$;

  // -------------------------------------------------------------- Shelf ----

  var tilesEl = $('tiles');
  var titleEl = $('shelf-title');
  var selected = null;

  M.renderShelf = function (fromStart) {
    var apps = M.installedApps();
    var scroll = fromStart ? 0 : tilesEl.scrollLeft;   // a redraw (uninstall, profile) keeps the place
    tilesEl.innerHTML = '';
    selected = null;
    apps.forEach(function (app, i) {
      var tile = document.createElement('button');
      tile.className = 'tile';
      tile.setAttribute('role', 'option');
      tile.dataset.id = app.id;         // found again after a redraw (an app closing back into it)
      tile.setAttribute('aria-label', app.name);
      tile.style.background = M.gradient(app);
      tile.innerHTML = '<span class="tile-icon">' + app.icon + '</span>' + M.appArt(app);
      tile.addEventListener('click', function () {
        if (selected === tile) M.openApp(app, tile); else select(tile, app.name);
      });
      tilesEl.appendChild(tile);
      if (i === 0) select(tile, app.name, true);
    });
    // Empty slots: room for MAOS_EMPTY_SLOTS more apps, and always enough
    // columns to reach the right edge of the screen (two rows, full columns).
    var probe = tilesEl.firstChild ? tilesEl.firstChild.getBoundingClientRect().width : 0;
    var gap = parseFloat(getComputedStyle(tilesEl).columnGap) || 0;
    var screenCols = probe ? Math.ceil(window.innerWidth / (probe + gap)) : 5;
    var cells = Math.max(apps.length + (window.MAOS_EMPTY_SLOTS || 0), 2 * screenCols);
    if (cells % 2) cells++;
    for (var k = apps.length; k < cells; k++) {
      var empty = document.createElement('div');
      empty.className = 'tile empty';
      empty.setAttribute('aria-hidden', 'true');
      tilesEl.appendChild(empty);
    }
    var end = document.createElement('div');
    end.className = 'tiles-end';
    tilesEl.appendChild(end);
    tilesEl.scrollLeft = scroll;
  };

  function select(tile, name, silent) {
    if (selected) selected.classList.remove('selected');
    selected = tile;
    tile.classList.add('selected');
    titleEl.textContent = name;
    if (!silent) { M.sfx.select(); M.haptic(10); }
  }
  // The play mark opens the selected app, like a second tap on its tile.
  $('now-play').addEventListener('click', function () {
    if (selected) selected.click();
  });

  // ----------------------------------------------------- Logos far behind ----
  // [depth, across (%), size (vh), seconds to rise, already risen (0-1), sway (vh), seconds to sway, turn (deg)]
  var DRIFT = [
    ['far', 9, 4.5, 170, 0.18, 2, 19, 40], ['far', 23, 3.5, 190, 0.66, 1.5, 23, -50], ['far', 37, 5, 160, 0.42, 2, 17, 35], ['far', 52, 4, 180, 0.88, 1.5, 21, -40],
    ['far', 66, 5.5, 155, 0.27, 2, 18, 45], ['far', 79, 3.5, 195, 0.55, 1.5, 24, -35], ['far', 93, 4.5, 172, 0.78, 2, 20, 50],
    ['mid', 4, 10, 112, 0.7, 4, 15, -45], ['mid', 30, 12, 100, 0.12, 5, 14, 55], ['mid', 47, 9, 118, 0.6, 4, 16, -60], ['mid', 71, 13, 96, 0.84, 5, 13, 40], ['mid', 88, 10, 108, 0.36, 4, 15, -50],
    ['near', 15, 30, 74, 0.45, 8, 18, 30], ['near', 58, 36, 68, 0.05, 9, 20, -28], ['near', 82, 27, 80, 0.62, 7, 17, 34]];
  var STOPS = { far: [0.3, 0.8], mid: [0.9, 1], near: [0.05, 1] };      // where each dot starts to fade, and is gone (of its radius)
  var LIGHT = { far: 0.13, mid: 0.075, near: 0.09 };
  function dot(depth, cls, color) {
    return '<radialGradient id="drift-' + depth + cls + '"><stop offset="' + STOPS[depth][0] + '" stop-color="' + color + '"/>' +
      '<stop offset="' + STOPS[depth][1] + '" stop-color="' + color + '" stop-opacity="0"/></radialGradient>';
  }
  $('drift').innerHTML = '<svg width="0" height="0" style="position:absolute"><defs>' + Object.keys(STOPS).map(function (k) {
    return dot(k, 'a', '#1fa8e0') + dot(k, 'b', '#3c4a6b');
  }).join('') + '</defs></svg>' + DRIFT.map(function (d, i) {
    var k = d[0], r = k === 'mid' ? 6.2 : 8, b = ' r="' + r + '" fill="url(#drift-' + k + 'b)"/>', from = i * 47 % 90 - 45;
    return '<div class="drift-rise" style="left:' + d[1] + '%;width:' + d[2] + 'vh;height:' + d[2] + 'vh;opacity:' + LIGHT[k] +
      ';animation-duration:' + d[3] + 's;animation-delay:-' + Math.round(d[3] * d[4]) + 's">' +
      '<svg class="maos-logo" viewBox="0 0 40 40" style="--sway:' + d[5] + 'vh;--from:' + from + 'deg;--to:' + (from + d[7]) + 'deg;animation-duration:' + d[6] + 's;animation-delay:-' + (i * 5 % d[6]) + 's">' +
      '<circle cx="20" cy="8" r="' + r + '" fill="url(#drift-' + k + 'a)" style="opacity:1"/><circle cx="8" cy="20"' + b + '<circle cx="32" cy="20"' + b + '<circle cx="20" cy="32"' + b + '</svg></div>';
  }).join('');

  // ------------------------------------------------------------ App view ----
  // Opens above everything, growing from the element that was tapped.

  var appView = $('app-view');
  var appFrame = $('app-frame');
  var placeholder = $('app-placeholder');

  M.openApp = function (app, fromEl) {
    M.origin = fromEl;                  // its page or view grows from this tile (M.morph)
    if (app.open === 'library') { M.haptic(18); M.openLibrary(); return; }
    if (app.open === 'cast') { M.haptic(18); M.openCast(); return; }
    if (app.open === 'controllers') { M.haptic(18); M.openControllers(); return; }
    if (app.open === 'game') { launchGame(app); return; }
    if (app.open === 'url' && !app.carried && M.needsWifi()) return;   // web apps (Elon) need Wi-Fi; not one carried in its package
    var r = fromEl.getBoundingClientRect();
    appView.style.setProperty('--ox', (r.left + r.width / 2) + 'px');
    appView.style.setProperty('--oy', (r.top + r.height / 2) + 'px');
    if (app.open === 'url' && app.url) {
      placeholder.hidden = true;
      appFrame.hidden = false;
      appFrame.src = app.url;
    } else {
      appFrame.hidden = true;
      placeholder.hidden = false;
      placeholder.innerHTML = '<strong>' + M.esc(app.name) + '</strong>Bientôt disponible';
    }
    clearTimeout(closeTimer);           // reopened while closing: keep it open
    openedApp = app;
    setAppOpen(true);
    var b = M.bridge;
    if (b && b.setAppPad) b.setAppPad(window.maosKey, app.pad || '');   // a game: every button (shell 0.4.68+)
    showPill();
    appView.classList.remove('closing', 'morphing');   // its own entrance plays unless it morphs
    appOpen = true;                     // decided now; the animation catches up (see M.openPage)
    appOrigin = M.origin;
    M.origin = null;
    M.morph(appOrigin, appView, settleApp);
    M.markPlayed(app.id);
    setTimeout(function () { M.renderShelf(true); }, 600);   // reordered behind the open app
    M.sfx.open();
    M.haptic(18);
  };
  var appOrigin = null;
  var appOpen = false;
  function settleApp() {
    appView.hidden = !appOpen;
    if (!appOpen) appFrame.src = 'about:blank';
  }

  // Retro games run in the shell's own game screen (android GameActivity);
  // quitting the game comes back here.
  var GAME_ERRORS = {
    'no-rom': 'Ce jeu ne peut pas être lancé',
    'denied': 'maOS doit redémarrer pour lancer ce jeu',
  };
  function launchGame(app) {
    var b = M.bridge;
    if (app.dock && M.place !== 'dock') {
      M.haptic(30);
      M.showToast('<span><b>' + M.esc(app.name) + '</b> : jouable sur Dock</span>');
      return;
    }
    if (!b || !b.launchGame) {
      M.showToast('<span>Les jeux se lancent sur la <b>console</b></span>');
      return;
    }
    // Saves per profile; the game's name for the pause menu (shell 0.4.47+).
    var res = b.playGame
      ? b.playGame(window.maosKey, app.game.core, app.game.rom, M.currentProfile().id, app.name)
      : b.launchGame(window.maosKey, app.game.core, app.game.rom, M.currentProfile().id);
    if (res === 'ok') { M.sfx.open(); M.haptic(18); M.markPlayed(app.id); setTimeout(function () { M.renderShelf(true); }, 600); return; }   // reordered behind the game
    M.haptic(30);
    M.showToast('<span>' + (GAME_ERRORS[res] || 'Impossible de lancer <b>' + M.esc(app.name) + '</b>') + '</span>');
  }

  var openedApp = null;
  var closeTimer = null;
  // The shell is told: while an app is open, no update restarts maOS (shell 0.4.63+).
  function setAppOpen(open) {
    var b = M.bridge;
    if (b && b.setAppOpen) b.setAppOpen(window.maosKey, open);
    if (!open) { var later = afterApp; afterApp = []; later.forEach(function (f) { f(); }); }
  }
  // What waits for the app to close (a notice: nothing over an app in use).
  var afterApp = [];
  M.afterApp = function (f) { if (appOpen) afterApp.push(f); else f(); };

  // The Accueil button: shown with its word when the app opens, then folded
  // into a small round button in the bottom left corner; one tap goes home.
  var pill = $('home-pill');
  var pillTimer = null;
  function showPill() {
    pill.classList.remove('folded');
    clearTimeout(pillTimer);
    pillTimer = setTimeout(function () { pill.classList.add('folded'); }, 3000);
  }
  M.isAppOpen = function () { return appOpen; };
  M.currentApp = function () { return M.isAppOpen() ? openedApp : null; };
  M.closeApp = function () {
    if (!appOpen) return;
    appOpen = false;
    clearTimeout(pillTimer);
    setAppOpen(false);
    M.sfx.back();
    if (appView.hidden) { settleApp(); return; }   // still opening: it stays closed
    // Back into its tile (re-rendered meanwhile: find it again by its app).
    var tile = openedApp && document.querySelector('.tile[data-id="' + CSS.escape(openedApp.id) + '"]');
    if (tile && M.morph(appView, tile, settleApp)) return;
    appView.classList.remove('morphing');
    appView.classList.add('closing');
    closeTimer = setTimeout(settleApp, 180);
  };
  pill.addEventListener('click', M.closeApp);

  // Messages to the open app (docs/CONTROLLERS.md, "In apps"): the
  // controller, for an app that asks for it ("pad" in its package).
  M.toApp = function (message) {
    if (!appOpen || !openedApp || !openedApp.pad || appFrame.hidden || !appFrame.contentWindow) return;
    var origin;
    try { origin = new URL(openedApp.url).origin; } catch (e) { return; }
    appFrame.contentWindow.postMessage(message, origin);
  };
  M.openAppPad = function () { return appOpen && openedApp ? openedApp.pad || '' : ''; };
  // How many controllers are there (players): told when the app says it is
  // ready, and whenever one comes or goes.
  M.tellAppPads = function () {
    var count = 0;
    try { count = JSON.parse(M.bridge.listControllers()).connected.length; } catch (e) { count = 0; }
    M.toApp({ maos: 'pads', count: Math.min(count, 4), mode: M.openAppPad() });
  };

  // From the open app: { maos: 'close' } (its own "Quitter") closes it;
  // { maos: 'ready' } (its page loaded) is answered with the controllers.
  window.addEventListener('message', function (e) {
    if (!appOpen || e.source !== appFrame.contentWindow || !e.data) return;
    if (e.data.maos === 'close') M.closeApp();
    else if (e.data.maos === 'ready') M.tellAppPads();
  });
})();
