// main.js: dock, sleep screen, status bar, Android back button and boot.
// Loaded last: every other part is ready.

(function () {
  'use strict';

  var M = window.maos;
  var $ = M.$;
  var bridge = M.bridge;

  // ---------------------------------------------------------------- Dock ----

  var DOCK = [
    { id: 'settings', label: 'Paramètres', icon: M.ICONS.settings, action: M.openSettings },
    { id: 'sleep', label: 'Veille', icon: M.ICONS.sleep, action: sleep },
  ].filter(function (item) { return item.id !== 'sleep' || M.place !== 'dock' || M.powerOptions().screen; });

  function renderDock() {
    var dock = $('dock');
    DOCK.forEach(function (item) {
      var b = document.createElement('button');
      b.className = 'dock-btn';
      b.id = 'dock-' + item.id;
      b.setAttribute('aria-label', item.label);
      b.innerHTML = item.icon;
      b.addEventListener('click', function () { M.haptic(10); M.origin = b; item.action(); });   // a page grows from its button
      dock.appendChild(b);
    });
  }

  // --------------------------------------------------------------- Sleep ----
  // Black screen, lowest brightness. Like the Switch, a tap shows the lock
  // screen, then three quick taps unlock maOS. Left alone, it goes dark again.

  var sleepEl = $('sleep');
  var lockEl = $('lock');
  var dots = $('lock-dots').children;
  var taps = 0;
  var tapTimer = null;               // taps must follow each other quickly
  var idleTimer = null;              // lock screen left alone: back to black
  var IDLE_MS = M.place === 'dock' ? 300000 : 10000;   // the TV and a controller take their time to come back
  // The console sleeps again; the Kubb only goes black: it may be at work with the TV off.
  function leftAlone() { sleep(M.place === 'dock'); }

  var DAYS = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
  var MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet',
    'août', 'septembre', 'octobre', 'novembre', 'décembre'];

  function setTaps(n) {
    taps = n;
    for (var i = 0; i < dots.length; i++) dots[i].classList.toggle('on', i < n);
  }

  // On the rooted console (shell 0.4.14+) sleep really turns the screen off;
  // the power button then brings back the lock screen (like the Switch).
  // `screenStays`: the screen just came on (power button), keep it on.
  function sleep(screenStays) {
    clearTimeout(idleTimer);
    clearTimeout(tapTimer);
    if (M.isKeysOpen()) M.closeKeys();
    setTaps(0);
    lockEl.hidden = true;
    sleepEl.classList.remove('unlocking');
    sleepEl.hidden = false;
    M.shellBrightness(0.02);
    if (screenStays !== true && bridge && bridge.power && M.powerOptions().screen) {
      bridge.power(window.maosKey, 'screen');
    }
  }

  // quiet: the screen is going off (power button, sleep): no buzz, no brightness change.
  function showLock(quiet) {
    var d = new Date();
    updateClock();
    $('lock-date').textContent = DAYS[d.getDay()] + ' ' + d.getDate() + ' ' + MONTHS[d.getMonth()];
    var p = M.currentProfile();
    $('lock-avatar').style.background = M.profileGradient(p);
    $('lock-avatar').innerHTML = M.avatarInner(p);   // its member's picture, else its initial
    $('lock-user-name').textContent = p.name;
    var app = M.currentApp();          // locked while an app is open: show it too
    var lockApp = $('lock-app');
    lockApp.hidden = !app;
    if (app) {
      lockApp.style.background = M.gradient(app);
      lockApp.innerHTML = '<span class="tile-icon">' + app.icon + '</span>' + M.appArt(app);
    }
    setTaps(0);
    lockEl.hidden = false;
    if (quiet) return;
    M.applyBrightness();             // back to the brightness chosen in Settings
    M.haptic(10);
  }

  // A short pause first, so the third dot is seen filling (like the Switch).
  var unlocking = false;
  // The admin profile also types its code; giving up shows the lock again. A
  // player goes on without it, on their own profile: what the admin left open
  // is closed first.
  function unlock() {
    clearTimeout(idleTimer);
    clearTimeout(tapTimer);
    unlocking = true;
    M.sfx.select();
    M.haptic(8);
    if (M.currentProfile().admin && M.hasAdminCode()) {
      setTimeout(function () {
        // Left alone: the lock again, then black.
        idleTimer = setTimeout(function () { while (M.isUnlockPadOpen()) M.profilesBack(); }, 60000);
        M.askAdminUnlock(function () { clearTimeout(idleTimer); reveal(0); }, function () { unlocking = false; lockNow(); },
          function () { clearTimeout(idleTimer); closeAll(); reveal(0); });
      }, 300);
      return;
    }
    reveal(200);
  }
  function closeAll() {
    if (M.isKeysOpen()) M.closeKeys();
    M.closeApp();
    M.closePages();
  }
  function reveal(delay) {
    setTimeout(function () {
      M.sfx.open();
      M.haptic(18);
      sleepEl.classList.add('unlocking');
    }, delay);
    setTimeout(function () {
      sleepEl.hidden = true;
      sleepEl.classList.remove('unlocking');
      lockEl.hidden = true;
      setTaps(0);
      unlocking = false;
    }, delay + 200);
  }

  function sleepTap() {
    if (unlocking) return;
    clearTimeout(idleTimer);
    idleTimer = setTimeout(leftAlone, IDLE_MS);
    if (lockEl.hidden) { showLock(); return; }
    clearTimeout(tapTimer);
    setTaps(taps + 1);
    if (taps >= 3) { unlock(); return; }
    M.sfx.select();
    M.haptic(8);
    tapTimer = setTimeout(function () { setTaps(0); }, 1200);
  }
  sleepEl.addEventListener('click', sleepTap);
  // Retour counts as a tap on the lock screen.
  M.addLayer('sleep', { isOpen: function () { return !sleepEl.hidden; }, back: sleepTap, ring: function () { return sleepEl; } });

  // Phone's power button (sent by the shell, 0.4.0+): the screen comes back on
  // the lock screen, even over an open app.
  // The 10 s before going back to sleep start when the screen comes on, not
  // when it goes off: the page is paused meanwhile, and a countdown started
  // then ran out the instant the screen came back (it went off again at once).
  function lockNow(screenOff) {
    if (unlocking) return;
    sleep(true);
    showLock(screenOff === true);
    if (screenOff !== true) idleTimer = setTimeout(leftAlone, IDLE_MS);
  }
  // ------------------------------------------------------ A game on the TV ----
  // On the Kubb, a game plays in the shell's own player over this page; the page shows its preparation and
  // its pause menu, the console's: Reprendre, Sauvegarder la partie,
  // Reprendre la sauvegarde, Quitter le jeu.
  var gameEl = $('dockgame');
  function gameMenu(action) {
    M.haptic(10);
    if (bridge && bridge.gameMenu) bridge.gameMenu(window.maosKey, action);
  }
  gameEl.addEventListener('click', function (e) {
    var b = e.target.closest('[data-game]');
    if (b) gameMenu(b.dataset.game);
  });
  // Its pause menu, else the game has every button.
  function menuOpen() { return !$('dockgame-menu').hidden; }
  M.addLayer('game', { isOpen: function () { return !gameEl.hidden; },
    back: function () { if (menuOpen()) gameMenu('resume'); },
    ring: function () { return menuOpen() ? gameEl : null; } });
  window.maosDockGame = function (json) {
    var g;
    try { g = JSON.parse(json); } catch (e) { return; }
    var paused = g.state === 'paused', writing = g.state === 'writing';
    if (g.state === 'ended' && !gameEl.hidden) M.closeKeys();
    gameEl.hidden = g.state === 'ended';
    $('dockgame-load').hidden = g.state !== 'loading';
    $('dockgame-menu').hidden = !paused && !writing;
    gameEl.classList.toggle('writing', writing);
    $('dockgame-name').textContent = $('dockgame-menu-name').textContent = g.name || '';
    var frame = $('dockgame-frame');
    var behind = (paused || writing) && g.frame;
    if (behind) frame.src = g.frame; else if (!paused) frame.removeAttribute('src');
    frame.hidden = !behind;
    if (g.state === 'loading') $('dockgame-text').textContent = g.program ? 'Ouverture…' : 'Préparation du jeu…';
    if (paused) {
      $('dockgame-reload').hidden = !g.has_state;
      $('dockgame-menu').querySelector('[data-game="save"]').hidden = g.can_save === false;   // it saves by itself (GameCube)
      // As on the console: a short notice, and the menu again from its first choice.
      if (g.save_failed || g.state_saved) M.showSave(g.save_failed ? 'failed' : 'saved');
      document.body.classList.add('pad-mode');         // the TV is played with the controller
      M.padSettle($('dockgame-menu').querySelector('.dockgame-btn'));
    }
    // A text for the program (dock/internet.py), written with maOS's keyboard.
    if (writing) {
      var field = $('dockgame-field');
      field.type = g.password ? 'password' : 'text';
      field.value = g.value || '';
      $('dockgame-label').textContent = g.label || '';
      document.body.classList.add('pad-mode');
      M.openKeys(field, function (text, ok) { bridge.writeText(window.maosKey, text, ok); });
    }
    if (g.state === 'ended' && lockLater) { lockLater = false; lockNow(false); }
    if (g.state === 'ended' && g.error) M.showToast('<span>' + M.esc(g.error) + '</span>');
    if (g.state === 'ended' && cloud) serverHas(cloud);
  };

  // After a backup (settings.js): the server has the new saves, or not yet.
  // A game on the TV hides this page: said when it ends. Asleep: not said.
  var cloud = null;
  function serverHas(what) {
    cloud = gameEl.hidden ? null : what;
    if (!cloud && sleepEl.hidden) M.showSave(what);
  }
  M.serverHas = serverHas;

  window.maosScreenOff = function () {
    if (M.place === 'dock') {          // the Kubb sleeps: black; a game waits behind its menu, the admin's profile locked once it is left
      if (gameEl.hidden) sleep(true); else lockLater = M.currentProfile().admin && M.hasAdminCode();
      return;
    }
    if (M.isRemoteOpen()) { lockLater = true; return; }   // a controller: back at once, locked when it is left
    lockNow(true);
  };
  window.maosScreenOn = function () {
    if (M.isRemoteOpen()) return;
    if (M.place !== 'dock' || gameEl.hidden) lockNow(false);
  };
  var lockLater = false;
  M.remoteLeft = function () {
    if (lockLater) lockNow(false);
    lockLater = false;
  };

  // Auto sleep (Paramètres > Écran): after that long without a touch, sleep.
  // Never over an open app: its touches stay inside its frame, unseen here.
  var autoSleepTimer = null;
  function resetAutoSleep() {
    clearTimeout(autoSleepTimer);
    var min = M.getAutoSleep();
    if (!min || M.place === 'dock') return;   // the console's screen only
    autoSleepTimer = setTimeout(function () {
      if (!sleepEl.hidden || M.isAppOpen() || M.isRemoteOpen()) { resetAutoSleep(); return; }
      sleep();
    }, min * 60000);
  }
  document.addEventListener('pointerdown', resetAutoSleep, true);
  document.addEventListener('visibilitychange', resetAutoSleep);   // back from a game: its time does not count
  M.used = resetAutoSleep;             // the controller (pad.js)
  M.onAutoSleepChange = resetAutoSleep;
  resetAutoSleep();

  // ---------------------------------------------------------- Status bar ----

  function updateClock() {
    var d = new Date();
    $('clock').textContent = $('lock-time').textContent = M.hhmm(d);
  }

  var webBattery = null;
  if (!bridge && navigator.getBattery) {
    navigator.getBattery().then(function (b) { webBattery = b; updateStatus(); });
  }
  function readBattery() {
    if (bridge && bridge.getBattery) {
      try { return JSON.parse(bridge.getBattery()); } catch (e) { return null; }
    }
    if (webBattery) return { level: Math.round(webBattery.level * 100), charging: webBattery.charging };
    return null;
  }

  // Every 30 s; the DOM is touched only when something changed.
  var lastBattery = '', lastWifi = -1;
  function updateStatus() {
    var bat = readBattery();
    var key = bat ? bat.level + '/' + !!bat.charging : 'none';
    if (key !== lastBattery) {
      lastBattery = key;
      var el = $('battery');
      el.hidden = !bat;
      if (bat) {
        $('battery-fill').style.width = Math.max(6, bat.level) + '%';
        $('battery-text').textContent = bat.level + '%';
        el.classList.toggle('low', bat.level <= 15 && !bat.charging);
        el.classList.toggle('charging', !!bat.charging);
      }
    }
    var level = bridge && bridge.getWifiLevel ? bridge.getWifiLevel() : (navigator.onLine ? 3 : 0);
    if (level !== lastWifi) {
      lastWifi = level;
      $('wifi').innerHTML = M.ICONS.wifi(level);
    }
  }


  // ---------------------------------------------------------------- Boot ----

  M.renderShelf();
  M.applyBrightness();
  renderDock();
  updateClock();
  updateStatus();
  setInterval(updateClock, 10000);
  setInterval(updateStatus, 30000);
  // Started again on the admin profile: locked, or a restart would go round its code.
  if (M.currentProfile().admin && M.hasAdminCode()) lockNow();

  // Android back button (sent by the shell): close what's on top, never leave maOS.
  window.maosBack = function () {
    var top = M.top();
    if (top) top.back();
  };

  setTimeout(function () {
    $('boot').classList.add('done');
    setTimeout(function () { $('boot').hidden = true; }, 700);   // gone for good
    $('home').classList.add('ready');
    // maOS started: a new version is kept (shell 0.4.44+). A version that
    // breaks before this line is replaced by the previous one (Updater, "Trial").
    if (bridge && bridge.ready) bridge.ready();
  }, 1900);                            // the logo's start animation (maos.css, "Boot") ends at 1.6 s
})();

