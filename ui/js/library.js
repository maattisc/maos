// library.js: the Bibliothèque page, the one place to manage games and apps.
// On the left, the covers: the games on the console first ("Sur la console"),
// then those to install ("Disponible": the server's), then the apps. On the right, a
// third of the screen for the game in focus: install it, its details and
// pictures, its saves for the profile playing now, uninstall it. Games are
// played from the home only; one turned off is not on it.
//
// Installing a free game downloads it (the shell, maosDownloadEvent below);
// apps that ship with maOS play a short progress animation.
// Saves are in maOS's folder, saves/<profile>/ (android Games.java and
// GameActivity): "<rom>.srm" (the game's own save) and "<rom>.state" (the
// pause menu's save; older consoles' RetroArch slots ".state<n>" too).

(function () {
  'use strict';

  var M = window.maos;
  var $ = M.$;
  var bridge = M.bridge;

  var page = $('library');
  var content = $('library-content');
  var selectedId = null;               // id of the game in focus (the panel on the right)
  var installing = {};                 // app id -> progress 0..100

  // The family's server (shell 0.4.49+): its games and apps that this console
  // does not have, under "Disponible". Asked for at each opening.
  var serverApps = [];
  window.maosLibraryEvent = function (json) {
    var e;
    try { e = JSON.parse(json); } catch (err) { return; }
    M.serverSpaceChanged(e.items ? e.space : null);
    if (!e.items) return;              // unreachable: the last list stays
    serverApps = e.items.map(M.serverApp);
    if (!page.hidden) render(true);
  };
  // An app of the catalog, or one of the server's.
  function find(id) {
    return M.appById(id) || serverApps.filter(function (a) { return a.id === id; })[0];
  }

  // ------------------------------------------------------ Install button ----
  // Several buttons can show the same app (card and its page): each carries
  // data-get="<id>" and is refreshed from the app's state.

  function buttonState(app) { return installing[app.id] != null ? 'busy' : ''; }
  function buttonInner(app) {
    var p = installing[app.id];
    if (p != null) {
      return '<span class="get-fill" style="width:' + p + '%"></span><span class="get-label">' + p + ' %</span>';
    }
    return '<span class="get-label">Installer</span>';
  }
  function getButton(app, extraClass) {
    return '<button class="get-btn ' + buttonState(app) + ' ' + (extraClass || '') + '" data-get="' + app.id + '">' +
      buttonInner(app) + '</button>';
  }
  // During an install only the fills and the percentage change (no rebuild).
  function progress(app) {
    var p = installing[app.id];
    var bars = page.querySelectorAll('[data-progress="' + app.id + '"]');
    for (var j = 0; j < bars.length; j++) { bars[j].hidden = false; bars[j].firstChild.style.width = p + '%'; }
    var btns = page.querySelectorAll('[data-get="' + app.id + '"]');
    for (var i = 0; i < btns.length; i++) {
      var fill = btns[i].querySelector('.get-fill');
      if (!fill) { render(true); return; }   // a button drawn since (page changed)
      fill.style.width = p + '%';
      btns[i].querySelector('.get-label').textContent = p + ' %';
    }
  }

  // -------------------------------------------------- Install / uninstall ----

  function install(app) {
    if (M.isInstalled(app.id) || installing[app.id] != null) return;
    if (app.server) {                  // from the family's server, over Wi-Fi
      if (M.needsWifi()) return;
      if (!bridge.installFromServer(window.maosKey, app.id, app.server.file)) {
        M.showToast('<span>Impossible d\x27installer <b>' + M.esc(app.name) + '</b></span>');
        return;
      }
      M.sfx.select();
      M.haptic(10);
      installing[app.id] = 0;
      render(true);
      return;
    }
    if (app.download) {
      if (M.needsWifi()) return;       // downloads need the network
      if (!bridge || !bridge.downloadGame) { M.showToast('<span>Les jeux se téléchargent sur la <b>console</b></span>'); return; }
      if (!bridge.downloadGame(window.maosKey, app.id, app.download.url, app.game.rom, app.download.sha256 || '')) {
        M.showToast('<span>Impossible de télécharger <b>' + M.esc(app.name) + '</b></span>');
        return;
      }
      M.sfx.select();
      M.haptic(10);
      installing[app.id] = 0;
      render(true);
      return;
    }
    M.sfx.select();
    M.haptic(10);
    var start = Date.now();
    var duration = 2600 + Math.random() * 1200;
    installing[app.id] = 0;
    render(true);
    (function step() {
      var t = Math.min(1, (Date.now() - start) / duration);
      installing[app.id] = Math.round(100 * (1 - Math.pow(1 - t, 2.2)));   // fast, then slows down
      progress(app);
      if (t < 1) { setTimeout(step, 80); return; }
      installed(app);
    })();
  }

  function installed(app) {
    delete installing[app.id];
    M.setInstalled(app.id, true);
    M.renderShelf();
    render(true);
    M.sfx.installed();
    M.haptic(25);
    M.showToast('<span><b>' + M.esc(app.name) + '</b> est installé</span>');
  }

  // The shell's download progress for a free game.
  window.maosDownloadEvent = function (json) {
    var e;
    try { e = JSON.parse(json); } catch (err) { return; }
    var app = find(e.id);
    if (!app || installing[app.id] == null) return;
    if (e.state === 'progress') {
      if (e.percent >= 0) { installing[app.id] = e.percent; progress(app); }
    } else if (e.state === 'done') {
      if (app.server) {                // its package is on the console: read the games and apps again
        M.refreshCatalog();
        serverApps = serverApps.filter(function (a) { return a.id !== app.id; });
        app = M.appById(app.id) || app;
      }
      installed(app);
    } else {
      delete installing[app.id];
      render(true);
      M.haptic(30);
      M.showToast('<span>Échec du téléchargement de <b>' + M.esc(app.name) + '</b></span>');
    }
  };

  function uninstall(app) {
    M.uninstallApp(app);               // redraws the home shelf
    render(true);
  }

  // ---------------------------------------------------------- Activer un code ----
  // A pack's code (docs/MPACK.md), typed (shell 0.4.60+):
  // the shell checks it against the packs on the console (Packs.redeem) and
  // answers with maosCodeEvent. The console never makes codes.

  var codePage = $('code'), codeContent = $('code-content'), codeBusy = false;
  var CODE_ERRORS = {
    format: 'Code incorrect',
    unknown: 'Code incorrect',
    used: 'Code déjà utilisé',
    expired: 'Code expiré',
    wait: 'Trop d\'essais : réessayer dans 10 minutes',
    network: 'Serveur injoignable'
  };
  function renderCode(error) {
    var locked = [];
    try { locked = JSON.parse(bridge.listLockedPacks()); } catch (e) { /* none */ }
    codeContent.innerHTML = '<div class="code-page">' +
      '<input class="text-field" id="code-input" type="text" aria-label="Code" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="XXXX-XXXX-XXXX">' +
      '<div class="code-actions"><button class="pill-btn" id="code-go"' + (codeBusy ? ' disabled' : '') + '>' + (codeBusy ? 'Vérification…' : 'Activer') + '</button></div>' +
      (error ? '<p class="code-result">' + error + '</p>' : '') +
      (locked.length ? '<h2 class="section-title">À débloquer</h2>' + locked.map(function (p) {
        return '<div class="locked-pack">' + M.ICONS.lock + '<span>' + M.esc(p.name) + '</span></div>';
      }).join('') : '') +
      '</div>';
  }
  function activate(code) {
    if (codeBusy) return;
    codeBusy = true;
    M.sfx.select();
    M.haptic(10);
    renderCode();
    bridge.activateCode(window.maosKey, code);
  }
  window.maosCodeEvent = function (json) {
    var e;
    try { e = JSON.parse(json); } catch (err) { return; }
    codeBusy = false;
    if (e.state === 'unlocked') {
      M.refreshCatalog();
      M.renderShelf();
      M.sfx.installed();
      M.haptic(25);
      M.showToast('<span><b>' + M.esc(e.name) + '</b> est débloqué</span>');
      // From the server: its games now show under "Disponible", to install.
      if (e.server && bridge.serverLibrary) bridge.serverLibrary(window.maosKey);
      if (!codePage.hidden) renderCode();
      render(true);
    } else {
      M.haptic(30);
      if (!codePage.hidden) renderCode(CODE_ERRORS[e.error] || CODE_ERRORS.unknown);
    }
  };
  M.isCodeOpen = function () { return !codePage.hidden; };
  M.closeCode = function () { M.closePage(codePage); };
  M.setupBackButton('code-back', M.closeCode);
  var codeButton = $('library-code');
  codeButton.hidden = !(bridge && bridge.activateCode);
  codeButton.addEventListener('click', function () {
    M.sfx.select();
    M.haptic(10);
    renderCode();
    M.origin = codeButton;
    M.openPage(codePage);
  });
  codeContent.addEventListener('click', function (e) {
    if (e.target.closest('#code-go')) {
      var v = $('code-input').value;
      if (!v.trim()) { $('code-input').focus(); return; }
      activate(v);
    }
  });
  codeContent.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && e.target.id === 'code-input' && e.target.value.trim()) activate(e.target.value);
  });

  // --------------------------------------------------------------- Saves ----

  var SHORT_MONTHS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
  function romBase(rom) { return rom.replace(/\.[^.]+$/, '').toLowerCase(); }

  // This game's saves for the current profile: its own save first, then quick
  // saves by slot (auto last). null: not on a console.
  function savesOf(game) {
    if (!bridge || !bridge.listSaves) return null;
    var all;
    try { all = JSON.parse(bridge.listSaves(M.currentProfile().id)) || []; } catch (e) { all = []; }
    var base = romBase(game.game.rom);
    return all.filter(function (s) { return s.rom.toLowerCase() === base; }).sort(function (a, b) {
      if (a.kind !== b.kind) return a.kind === 'save' ? -1 : 1;
      return (a.slot < 0 ? 1e9 : a.slot) - (b.slot < 0 ? 1e9 : b.slot);
    });
  }
  function saveLabel(s) {
    return s.kind === 'save' ? 'Sauvegarde du jeu' : 'Sauvegarde rapide ' + (s.slot < 0 ? 'auto' : 'n° ' + s.slot);
  }
  function when(t) {
    var d = new Date(t);
    var now = new Date();
    var hm = M.hhmm(d);
    if (d.toDateString() === now.toDateString()) return 'Aujourd\'hui ' + hm;
    var y = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
    if (d.toDateString() === y.toDateString()) return 'Hier ' + hm;
    return d.getDate() + ' ' + SHORT_MONTHS[d.getMonth()] + (d.getFullYear() !== now.getFullYear() ? ' ' + d.getFullYear() : '') + ' ' + hm;
  }
  M.when = when;                        // also for Paramètres › Serveur
  function fileSize(bytes) {
    if (bytes < 1024) return bytes + ' o';
    if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + ' Ko';
    return (bytes / 1024 / 1024).toFixed(1).replace('.', ',') + ' Mo';
  }
  // The Sauvegardes page of one game: its saves for the profile playing now,
  // each can be deleted (a second tap confirms). Opened from the round button
  // of the game's panel; Retour goes back to the Bibliothèque.
  var savesPage = $('saves');
  var savesContent = $('saves-content');
  var savesGame = null;

  function renderSaves() {
    var app = savesGame;
    var saves = savesOf(app) || [];
    $('saves-title').textContent = 'Sauvegardes';
    savesContent.innerHTML =
      '<div class="saves-head">' + cover(app, 'saves-cover') +
        '<div><small class="detail-cat">' + M.esc(app.category || '') + '</small>' +
        '<h2 class="saves-name">' + M.esc(app.name) + '</h2>' +
        '<span class="saves-who">' + M.avatar(M.currentProfile(), 'small') + M.esc(M.currentProfile().name) + '</span></div>' +
      '</div>' +
      '<div class="saves-list">' +
      (saves.length
        ? saves.map(function (s) {
            return '<div class="row"><span class="save-info">' + saveLabel(s) +
                '<small>' + when(s.time) + ' · ' + fileSize(s.size || 0) + '</small></span>' +
              '<button class="pill-btn row-btn" data-delete-save="' + M.esc(s.path) + '">Supprimer</button></div>';
          }).join('')
        : '<div class="row"><span class="row-value">Aucune sauvegarde pour l\'instant</span></div>') +
      '</div>';
    paint(savesContent);
  }

  // Two consoles moved on in this game (shell 0.4.93+): the game starts once
  // one of the saves is chosen; the other stays in the server's history.
  var choice = null;                   // {rom, from, versions}, while asked

  function renderChoice() {
    var app = savesGame;
    $('saves-title').textContent = 'Deux parties';
    savesContent.innerHTML =
      '<div class="saves-head">' + cover(app, 'saves-cover') +
        '<div><small class="detail-cat">' + M.esc(app.category || '') + '</small>' +
        '<h2 class="saves-name">' + M.esc(app.name) + '</h2>' +
        '<span class="saves-who">' + M.avatar(M.currentProfile(), 'small') + M.esc(M.currentProfile().name) + '</span></div>' +
      '</div>' +
      '<div class="saves-list">' + choice.versions.map(function (v) {
        return '<div class="row"><span class="save-info">' + (v.here ? 'Cette console' : M.esc(v.console || 'Autre console')) +
            '<small>' + when(v.time) + ' · ' + fileSize(v.size || 0) + '</small></span>' +
          '<button class="pill-btn row-btn" data-choose-save="' + M.esc(v.id) + '">Continuer</button></div>';
      }).join('') + '</div>';
    paint(savesContent);
  }

  window.maosSaveChoice = function (json) {
    var c;
    try { c = JSON.parse(json); } catch (e) { return; }
    var app = M.CATALOG.filter(function (a) { return a.game && a.game.rom === c.rom; })[0];
    if (!app) return;
    if (c.versions) {
      choice = c;
      savesGame = app;
      renderChoice();
      if (savesPage.hidden) M.openPage(savesPage);
    } else if (choice && choice.rom === c.rom) {        // else the page was left meanwhile
      if (c.error) {
        M.haptic(30);
        M.showToast('<span>Impossible de joindre le <b>serveur</b></span>');
        renderChoice();
        return;
      }
      M.closeSaves();
      M.openApp(app);
    }
  };

  function openSaves(app, from) {
    choice = null;
    savesGame = app;
    renderSaves();
    M.origin = from;                   // grows from the round button
    M.openPage(savesPage);
  }
  M.isSavesOpen = function () { return !savesPage.hidden; };
  M.closeSaves = function () { choice = null; M.closePage(savesPage); };
  M.setupBackButton('saves-back', M.closeSaves);

  savesContent.addEventListener('click', function (e) {
    var pick = e.target.closest('[data-choose-save]');
    if (pick && choice) {
      M.sfx.select();
      M.haptic(10);
      savesContent.querySelectorAll('[data-choose-save]').forEach(function (b) { b.disabled = true; });
      bridge.chooseSave(window.maosKey, M.currentProfile().id, choice.rom, pick.getAttribute('data-choose-save'), choice.from);
      return;
    }
    var del = e.target.closest('[data-delete-save]');
    if (!del) return;
    if (confirmFirst(del)) return;
    if (!bridge.deleteSave(window.maosKey, M.currentProfile().id, del.getAttribute('data-delete-save'))) {
      M.haptic(30);
      M.showToast('<span>Impossible de supprimer cette sauvegarde</span>');
      return;
    }
    M.sfx.back();
    M.haptic(15);
    renderSaves();
  });

  // ----------------------------------------------------------- Rendering ----

  // A game's cover (jaquette), at any size: the picture whole in front of a
  // blurred copy of itself (a box art fills it, a wide title screen gets
  // soft bands), on the game's colours. No picture: its drawn icon.
  //
  // Each cover is drawn once, at the size of a card, and kept: a blur filter
  // on every card was computed again for every image of a scroll, and the
  // pictures (up to 1000 px) decoded again at each size and each redraw.
  var pics = {};                       // picture's address -> its canvas, 'loading' or 'missing'
  var waiting = [];                    // addresses to load, one at a time
  var loading = false;
  var opening = 0;                     // the page opens until then: the covers after it

  function compose(img, w) {
    var h = Math.round(w * 4 / 3);
    var out = document.createElement('canvas');
    out.width = w; out.height = h;
    var g = out.getContext('2d');
    var iw = img.naturalWidth, ih = img.naturalHeight;
    // The blurred copy: the picture shrunk to a few pixels, then enlarged.
    var small = document.createElement('canvas');
    small.width = 9; small.height = 12;
    var fill = Math.max(9 / iw, 12 / ih) * 1.3;
    var s = small.getContext('2d');
    s.imageSmoothingQuality = 'high';
    s.filter = 'saturate(1.3)';
    s.drawImage(img, (9 - iw * fill) / 2, (12 - ih * fill) / 2, iw * fill, ih * fill);
    var mid = document.createElement('canvas');
    mid.width = 54; mid.height = 72;
    var m = mid.getContext('2d');
    m.imageSmoothingQuality = 'high';
    m.filter = 'blur(5px)';            // once, on 54 x 72 pixels
    m.drawImage(small, -6, -8, 66, 88);   // past the edges, or they would fade
    g.imageSmoothingQuality = 'high';
    g.globalAlpha = 0.85;
    g.drawImage(mid, 0, 0, w, h);
    g.globalAlpha = 1;
    var fit = Math.min(w / iw, h / ih);
    g.imageSmoothingEnabled = fit < 1;   // enlarged title screens stay crisp
    g.drawImage(img, (w - iw * fit) / 2, (h - ih * fit) / 2, iw * fit, ih * fit);
    out.className = 'lib-cover-pic';
    return out;
  }

  // Puts the covers in place: the kept one in its card, a copy elsewhere (the
  // panel, the saves' page). Those not drawn yet come one by one.
  function paint(root) {
    var holes = root.querySelectorAll('[data-pic]');
    for (var i = 0; i < holes.length; i++) {
      var url = holes[i].getAttribute('data-pic');
      var pic = pics[url];
      if (!pic) { if (waiting.indexOf(url) === -1) waiting.push(url); continue; }
      if (pic === 'loading') continue;
      var box = holes[i].parentNode;
      if (pic === 'missing') { holes[i].remove(); box.classList.add('no-art'); continue; }
      if (!box.closest('.lib-card')) {
        var copy = pic.cloneNode();
        copy.getContext('2d').drawImage(pic, 0, 0);
        pic = copy;
      }
      holes[i].replaceWith(pic);
    }
    loadNext();
  }
  function loadNext() {
    if (loading || !waiting.length) return;
    var wait = opening - Date.now();
    if (wait > 0) { loading = true; setTimeout(function () { loading = false; loadNext(); }, wait); return; }
    loading = true;
    var url = waiting.shift();
    pics[url] = 'loading';
    var img = new Image();
    img.decoding = 'async';
    function done(pic) {
      pics[url] = pic;
      loading = false;
      paint(page);
      if (!savesPage.hidden) paint(savesPage);
      loadNext();
    }
    img.onload = function () {
      var ready = function () {
        var card = content.querySelector('.lib-card .lib-cover');
        done(compose(img, Math.round((card && card.clientWidth || 110) * (window.devicePixelRatio || 1))));
      };
      if (img.decode) img.decode().then(ready, ready); else ready();
    };
    img.onerror = function () {        // not in maOS's folder: the old one (M.artMissing)
      if (img.src.indexOf(M.ART_DIR) === 0) img.src = M.OLD_ART_DIR + img.src.slice(M.ART_DIR.length);
      else done('missing');
    };
    img.src = url;
  }

  function cover(app, cls) {
    var art = M.artUrl(app);
    return '<div class="lib-cover ' + (cls || '') + (art ? '' : ' no-art') + '" style="background:' + M.gradient(app) + '">' +
      '<span class="tile-icon">' + app.icon + '</span>' +
      (art ? '<span data-pic="' + M.esc(art) + '"></span>' : '') +
      '<span class="lib-progress" data-progress="' + app.id + '"' + (installing[app.id] == null ? ' hidden' : '') + '>' +
        '<i style="width:' + (installing[app.id] || 0) + '%"></i></span>' +
      '</div>';
  }


  // A card: the cover, the name, the console under it. A tap shows the game
  // in the panel on the right.
  function card(app) {
    var off = M.isInstalled(app.id) && M.isOff(app.id);
    return '<button class="lib-card' + (off ? ' off' : '') + (app.id === selectedId ? ' selected' : '') + '" data-select="' + app.id + '">' + cover(app) +
      '<strong class="lib-name">' + M.esc(app.name) + '</strong>' +
      '<small class="lib-sub">' + (off ? 'Désactivé' : M.esc(app.category || 'Application')) + '</small>' +
      '</button>';
  }

  function meta(label, value) {
    return value ? '<span>' + label + '<b>' + M.esc(String(value)) + '</b></span>' : '';
  }

  // A floppy disk: the saves.
  var SAVES_ICON = '<svg viewBox="0 0 24 24" fill="currentColor" fill-rule="evenodd">' +
    '<path d="M5.5 3h10.6a2 2 0 0 1 1.4.6l2.9 2.9a2 2 0 0 1 .6 1.4v10.6a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 18.5v-13A2.5 2.5 0 0 1 5.5 3z' +
    'M8 5.5v3a1 1 0 0 0 1 1h5.5a1 1 0 0 0 1-1v-3zM12 12.5a3 3 0 1 0 0 6 3 3 0 0 0 0-6z"/></svg>';

  var REMOVE_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l.8 12.5h9.4L17.5 7M10.2 10.5v5.5M13.8 10.5v5.5"/></svg>';

  // The panel: the game in focus, whole on the screen (it never scrolls).
  // Its cover, console, name, year and players; one button that installs it;
  // once installed, one that takes it off the home or puts it back, and
  // two round ones: its saves (a game's, their own page), uninstall it (not a
  // disc: it comes from the computer only, tools/dock/add-game.sh).
  function panel(app) {
    var on = M.isInstalled(app.id);
    var busy = installing[app.id] != null;
    var details = meta('Année', app.year) + meta('Joueurs', app.players);
    return '<div class="panel-head">' + cover(app, 'panel-cover') +
        '<div class="panel-title">' +
          '<small class="detail-cat">' + M.esc(app.category || 'Application') + '</small>' +
          '<h2 class="panel-name">' + M.esc(app.name) + '</h2>' +
        '</div>' +
      '</div>' +
      (details ? '<div class="panel-meta">' + details + '</div>' : '') +
      '<div class="panel-actions">' +
        (on && !busy
          ? '<button class="get-btn wide toggle" data-off="' + app.id + '">' + (M.isOff(app.id) ? 'Activer' : 'Désactiver') + '</button>'
          : getButton(app, 'wide')) +
        (on && app.open === 'game' && bridge && bridge.listSaves
          ? '<button class="round-btn" data-saves="' + app.id + '" aria-label="Sauvegardes">' + SAVES_ICON + '</button>'
          : '') +
        (on && !busy && !(app.open === 'game' && app.dock) ? '<button class="round-btn uninstall" data-uninstall="' + app.id + '" aria-label="Désinstaller">' + REMOVE_ICON + '</button>' : '') +
      '</div>';
  }

  // Groups of the list: what is on the console (last played first, like the
  // home), then what can be installed, by console, in catalog order; the apps
  // last, those on the console first.
  function isGame(a) { return a.open === 'game'; }
  function groups() {
    var mine = M.installedApps().filter(function (a) { return !a.system; });
    var others = [];
    M.CATALOG.forEach(function (a) {
      if (a.system || M.isInstalled(a.id) || !isGame(a)) return;
      var name = a.category || 'Jeux';
      var g = others.filter(function (x) { return x.name === name; })[0];
      if (!g) others.push(g = { name: name, apps: [] });
      g.apps.push(a);
    });
    var fromServer = serverApps.filter(function (a) { return M.canRun(a) && (!M.isInstalled(a.id) || installing[a.id] != null); });
    var apps = mine.concat(fromServer, M.CATALOG.filter(function (a) { return !a.system && !M.isInstalled(a.id); }))
      .filter(function (a) { return !isGame(a); });
    return [{ name: 'Sur la console', apps: mine.filter(isGame) }, { name: 'Disponible', apps: fromServer.filter(isGame) }]
      .concat(others, [{ name: 'Applications', apps: apps }])
      .filter(function (g) { return g.apps.length; });
  }

  // Two columns that each scroll down (never sideways): the covers on the
  // left, the game in focus on the right (a third of the screen).
  // keep: a redraw after a change (install, uninstall), both places stay.
  function render(keep) {
    var list = content.querySelector('.lib-list');
    var side = content.querySelector('.lib-panel');
    if (!list) {
      content.innerHTML = '<div class="lib-list"></div><aside class="lib-panel"></aside>';
      list = content.querySelector('.lib-list');
      side = content.querySelector('.lib-panel');
    }
    var y = keep ? list.scrollTop : 0;
    var py = keep ? side.scrollTop : 0;
    var gs = groups();
    var first = gs.length ? gs[0].apps[0] : null;
    if (!selectedId || !find(selectedId)) selectedId = first ? first.id : null;   // gone (uninstalled): the first game
    list.innerHTML = gs.length
      ? gs.map(function (g) {
          return '<section class="lib-group"><h2 class="section-title">' + M.esc(g.name) + '</h2>' +
            '<div class="lib-grid">' + g.apps.map(card).join('') + '</div></section>';
        }).join('')
      : '<p class="lib-empty">Aucun jeu pour l\'instant</p>';
    var app = selectedId && find(selectedId);
    side.hidden = !app;
    side.innerHTML = app ? panel(app) : '';
    paint(content);
    list.scrollTop = y;
    side.scrollTop = py;
  }

  function select(id) {
    selectedId = id;
    var cards = content.querySelectorAll('.lib-card');
    for (var i = 0; i < cards.length; i++) cards[i].classList.toggle('selected', cards[i].getAttribute('data-select') === id);
    var side = content.querySelector('.lib-panel');
    side.hidden = false;
    side.innerHTML = panel(find(id));
    paint(side);
    side.scrollTop = 0;
  }

  // ---------------------------------------------------------------- Taps ----

  // A button that deletes something asks first: its second tap does it.
  M.confirmFirst = confirmFirst;
  function confirmFirst(btn) {
    if (btn.classList.contains('confirm')) return false;
    M.sfx.select();
    M.haptic(10);
    btn.classList.add('confirm');
    btn.textContent = 'Confirmer';
    return true;
  }

  content.addEventListener('click', function (e) {
    var get = e.target.closest('[data-get]');
    if (get) {
      var app = find(get.getAttribute('data-get'));
      install(app);
      return;
    }
    var un = e.target.closest('[data-uninstall]');
    if (un) {
      if (!confirmFirst(un)) { uninstall(M.appById(un.getAttribute('data-uninstall'))); return; }
      setTimeout(function () {         // not confirmed: its icon again
        if (!un.isConnected) return;
        un.classList.remove('confirm');
        un.innerHTML = REMOVE_ICON;
      }, 4000);
      return;
    }
    var sw = e.target.closest('[data-off]');
    if (sw) {
      var target = sw.getAttribute('data-off');
      M.setOff(target, !M.isOff(target));
      M.sfx.select();
      M.haptic(10);
      M.renderShelf();
      render(true);
      M.padSettle(content.querySelector('[data-off]'));   // the ring stays on it
      return;
    }
    var sv = e.target.closest('[data-saves]');
    if (sv) {
      M.sfx.select();
      M.haptic(10);
      openSaves(M.appById(sv.getAttribute('data-saves')), sv);
      return;
    }
    var c = e.target.closest('[data-select]');
    if (c) {
      var id = c.getAttribute('data-select');
      if (id === selectedId) return;
      M.sfx.select();
      M.haptic(10);
      select(id);
    }
  });

  M.openLibrary = function () {
    selectedId = null;                 // the first game in focus
    if (bridge && bridge.serverLibrary) bridge.serverLibrary(window.maosKey);   // no server or no network: no section
    Object.keys(pics).forEach(function (u) { if (pics[u] === 'missing') delete pics[u]; });   // it may have come since
    opening = Date.now() + 300;
    content.innerHTML = '';
    render();
    M.openPage(page);
  };
  M.isLibraryOpen = function () { return !page.hidden; };
  M.libraryBack = function () { M.closePage(page); };
  M.setupBackButton('library-back', M.libraryBack);
})();
