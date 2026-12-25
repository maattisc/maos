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
  ].filter(function (item) { return item.id !== 'sleep' || M.place !== 'dock' || (M.alone && M.powerOptions().screen); });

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
  var IDLE_MS = M.alone ? 300000 : 10000;   // the TV and a controller take their time to come back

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
    setTaps(0);
    lockEl.hidden = true;
    sleepEl.classList.remove('unlocking');
    sleepEl.hidden = false;
    M.shellBrightness(0.02);
    // On the Dock the screen stays on, dark: Android gives an app no button of
    // the controller while the screen is off.
    if (screenStays !== true && dockedEl.hidden && bridge && bridge.power && M.powerOptions().screen) {
      bridge.power(window.maosKey, 'screen');
    }
  }

  // quiet: the screen is going off (power button, sleep): no buzz, no brightness change.
  function showLock(quiet) {
    var d = new Date();
    $('lock-time').textContent = $('clock').textContent;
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
  // The admin profile also types its code; giving up shows the lock again.
  function unlock() {
    clearTimeout(idleTimer);
    clearTimeout(tapTimer);
    unlocking = true;
    M.sfx.select();
    M.haptic(8);
    if (M.currentProfile().admin && M.hasAdminCode()) {
      setTimeout(function () {
        M.askAdminUnlock(function () { reveal(0); }, function () { unlocking = false; lockNow(); });
      }, 300);
      return;
    }
    reveal(200);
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
    idleTimer = setTimeout(sleep, IDLE_MS);
    if (lockEl.hidden) { showLock(); return; }
    clearTimeout(tapTimer);
    setTaps(taps + 1);
    if (taps >= 3) { unlock(); return; }
    M.sfx.select();
    M.haptic(8);
    tapTimer = setTimeout(function () { setTaps(0); }, 1200);
  }
  sleepEl.addEventListener('click', sleepTap);

  // Phone's power button (sent by the shell, 0.4.0+): the screen comes back on
  // the lock screen, even over an open app.
  // The 10 s before going back to sleep start when the screen comes on, not
  // when it goes off: the page is paused meanwhile, and a countdown started
  // then ran out the instant the screen came back (it went off again at once).
  function lockNow(screenOff) {
    if (unlocking) return;
    sleep(true);
    showLock(screenOff === true);
    if (screenOff !== true) idleTimer = setTimeout(sleep, IDLE_MS);
  }
  // ------------------------------------------------------ A game on the TV ----
  // On the Dock, a game plays in the Dock's own player over this page
  // (docs/DOCKED.md, "Games on the Dock"); the page shows its preparation and
  // its pause menu, the console's: Reprendre, Sauvegarder la partie,
  // Reprendre la sauvegarde, Quitter le jeu.
  var gameEl = $('dockgame');
  var savedTimer = null;
  function gameMenu(action) {
    M.haptic(10);
    if (bridge && bridge.gameMenu) bridge.gameMenu(window.maosKey, action);
  }
  gameEl.addEventListener('click', function (e) {
    var b = e.target.closest('[data-game]');
    if (b) gameMenu(b.dataset.game);
  });
  window.maosDockGame = function (json) {
    var g;
    try { g = JSON.parse(json); } catch (e) { return; }
    var paused = g.state === 'paused';
    gameEl.hidden = g.state === 'ended';
    $('dockgame-load').hidden = g.state !== 'loading';
    $('dockgame-menu').hidden = !paused;
    $('dockgame-name').textContent = $('dockgame-menu-name').textContent = g.name || '';
    var frame = $('dockgame-frame');
    if (paused && g.frame) frame.src = g.frame; else if (!paused) frame.removeAttribute('src');
    frame.hidden = !(paused && g.frame);
    if (g.state === 'loading') $('dockgame-text').textContent = (g.copy ? 'Premier lancement : copie sur le Dock…' : 'Préparation du jeu…') + (g.progress ? ' ' + g.progress + ' %' : '');
    if (paused) {
      $('dockgame-reload').hidden = !g.has_state;
      $('dockgame-menu').querySelector('[data-game="save"]').hidden = g.can_save === false;   // it saves by itself (GameCube)
      // As on the console: a short notice, and the menu again from its first choice.
      clearTimeout(savedTimer);
      $('dockgame-saved').hidden = !g.state_saved;
      if (g.state_saved) savedTimer = setTimeout(function () { $('dockgame-saved').hidden = true; }, 2000);
      document.body.classList.add('pad-mode');         // the TV is played with the controller
      M.padSettle($('dockgame-menu').querySelector('.dockgame-btn'));
    }
    if (g.state === 'ended' && g.error) M.showToast('<span>' + M.esc(g.error) + '</span>');
  };

  // ------------------------------------------------------- On the Dock ----
  // The console went on the Dock (shell 0.4.78+): the TV shows maOS, this
  // page waits, black but on: the controller needs it (sleep, above). A touch
  // shows "Arrêter" for a few seconds, which leaves the Dock (the way out when
  // the TV or the controller is off; else Diffusion on the TV, cast.js); the
  // shell then loads this page again.
  var dockedEl = $('docked');
  function docked() {
    if (M.place === 'dock' || !dockedEl.hidden) return;
    dockedEl.hidden = false;
    M.dropApp();
    dockedShow();                      // what is going on, then black
  }
  var dockedTimer = null;
  function dockedShow() {
    dockedEl.classList.add('shown');
    M.shellBrightness(0.2);
    clearTimeout(dockedTimer);
    dockedTimer = setTimeout(function () {
      dockedEl.classList.remove('shown');
      M.shellBrightness(0.02);
    }, 5000);
  }
  // Black, the button is not there: the first touch never stops anything.
  dockedEl.addEventListener('click', dockedShow);
  $('docked-leave').addEventListener('click', function () {
    M.haptic(18);
    $('docked-leave').disabled = true;
    if (bridge && bridge.leaveDock) bridge.leaveDock(window.maosKey);
  });
  window.maosDocked = function (on) { if (on) docked(); };
  if (bridge && bridge.isDocked && bridge.isDocked()) docked();

  window.maosScreenOff = function () {
    if (M.alone) { if (gameEl.hidden) sleep(true); return; }   // the Kubb sleeps: black; a game waits behind its menu
    lockNow(true);
  };
  window.maosScreenOn = function () { if (!M.alone || gameEl.hidden) lockNow(false); };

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
  M.onAutoSleepChange = resetAutoSleep;
  resetAutoSleep();

  // ---------------------------------------------------------- Status bar ----

  function updateClock() {
    var d = new Date();
    $('clock').textContent = M.hhmm(d);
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

  // Android back button (sent by the shell): close what's on top, never leave maOS.
  window.maosBack = function () {
    if (!$('dockgame').hidden) { if (!$('dockgame-menu').hidden) gameMenu('resume'); return; }   // the TV's game
    if (M.isKeysOpen()) { M.closeKeys(); return; }
    if (M.isUnlockPadOpen()) { M.profilesBack(); return; }   // admin code over the lock: give up
    if (!sleepEl.hidden) { sleepTap(); return; }   // counts as a tap on the lock screen
    if (M.isRemoteOpen()) { M.closeRemote(); return; }
    if (M.isAppOpen()) { M.closeApp(); return; }
    if (M.isProfilesOpen()) { M.profilesBack(); return; }
    if (M.isCodeOpen && M.isCodeOpen()) { M.closeCode(); return; }   // above the Bibliothèque
    if (M.isSavesOpen()) { M.closeSaves(); return; }      // above the Bibliothèque
    if (M.isLibraryOpen()) { M.libraryBack(); return; }
    if (M.isCastOpen()) { M.closeCast(); return; }
    if (M.isControllersOpen()) { M.closeControllers(); return; }
    if (M.isSettingsOpen()) { M.closeSettings(); }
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

