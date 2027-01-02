// core.js: what every part of maOS shares. Loaded first.
//
// maOS runs inside the Android shell (WebView). The shell exposes a
// `window.MaOS` bridge for hardware info; without it (in a desktop browser),
// maOS falls back to web APIs so the UI can be previewed anywhere.
//
// A WebView cannot load ES modules from local files, so the scripts
// share one object, `window.maos`, and are loaded in order by index.html:
// version, apps, core, feedback, pages, catalog, then one for each screen, pad and main.

(function () {
  'use strict';

  var M = window.maos = {};

  M.VERSION = window.MAOS_VERSION || '0.0.0';
  M.bridge = window.MaOS || null;
  // Where the interface runs: "hand" (the console) or "dock" (the Kubb runs
  // it, docs/KUBB.md). Shells before 0.4.76 have no getPlace: in hand.
  M.place = M.bridge && M.bridge.getPlace ? String(M.bridge.getPlace()) : 'hand';
  document.documentElement.dataset.place = M.place;   // the rings' width (maos.css, --px)
  // The console's own files (covers, app icons, the family's pictures): its
  // folder in hand; on the Kubb, given by its shell.
  M.FILES = M.place === 'dock' ? location.origin + '/files/'
    : 'file:///storage/emulated/0/Android/data/com.maos.launcher/files/';
  M.$ = function (id) { return document.getElementById(id); };

  // Text placed in HTML built from strings.
  M.esc = function (s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  };

  // -------------------------------------------------------------- Storage ----
  // The WebView's local storage survives reboots and updates. Never throws.
  // Values are kept in memory once read: settings are read on every tap
  // (sounds, auto sleep), and only maOS writes them.

  var cache = {};
  // On the Kubb, the storage is the shell's: read once, every change written to it.
  var onDock = M.place === 'dock';
  document.documentElement.classList.toggle('on-dock', onDock);
  if (onDock) {                         // the mouse's arrow, put back by the display: hidden again (maos.css)
    var hiddenAt = 0;
    document.addEventListener('mousemove', function () {
      if (Date.now() - hiddenAt < 200) return;
      hiddenAt = Date.now();
      document.documentElement.classList.toggle('no-mouse');
    }, true);
  }
  if (onDock) {
    // A console always has profiles: without them it did not answer, it is not
    // a new one. Asked again; never started with nothing, which would be
    // written over the family's profiles.
    var all = null;
    for (var tries = 0; tries < 10 && !(all && all['maos.profiles']); tries++) {
      try { all = JSON.parse(M.bridge.getStorage(window.maosKey) || 'null'); } catch (e) { all = null; }
    }
    if (!(all && all['maos.profiles'])) {
      setTimeout(function () { location.reload(); }, 1000);
      throw new Error('no storage from the console');
    }
    Object.keys(all).forEach(function (k) {
      try { cache[k] = JSON.parse(all[k]); } catch (e) { cache[k] = undefined; }
    });
  }
  function load(key, fallback) {
    if (onDock) return cache[key] === undefined ? fallback : cache[key];
    if (!(key in cache)) {
      try {
        var v = localStorage.getItem(key);
        cache[key] = v === null ? undefined : JSON.parse(v);
      } catch (e) { cache[key] = undefined; }
    }
    return cache[key] === undefined ? fallback : cache[key];
  }
  function store(key, value) {
    cache[key] = value;
    if (onDock) { M.bridge.setStorage(window.maosKey, key, JSON.stringify(value)); return; }
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* ignore */ }
  }
  function forget(key) {
    cache[key] = undefined;
    if (onDock) { M.bridge.setStorage(window.maosKey, key, null); return; }
    try { localStorage.removeItem(key); } catch (e) { /* ignore */ }
  }

  // ------------------------------------------------------------- Profiles ----
  // Everyone has a profile: a first name and a colour. Installed apps and
  // settings belong to the profile in use ("maos.p.<id>.<key>"). The list and
  // the last profile used are kept on the console.

  M.PROFILE_COLORS = {
    blue: ['#5ccbf2', '#2f8fe0'],
    pink: ['#ff9ac2', '#f0568f'],
    orange: ['#ffc06b', '#ff8a3d'],
    green: ['#7fe0a6', '#2fb879'],
    purple: ['#b9a2ff', '#7a5cf0'],
    red: ['#ff9a8a', '#ef5a5a'],
    teal: ['#7ce8dc', '#16b3a3'],
    black: ['#5b606e', '#1d2028'],
  };

  var profiles = load('maos.profiles', null);
  if (!Array.isArray(profiles) || !profiles.length) {
    profiles = [{ id: 'p' + Date.now().toString(36), name: 'Joueur 1', color: 'blue' }];   // a new console
    store('maos.profiles', profiles);
  }
  // The admin profile (the console owner's) is built in: always there, never
  // deleted, and entering it asks for a code (see profiles.js).
  if (!profiles.some(function (p) { return p.admin; })) {
    profiles.push({ id: 'admin', name: 'Admin', color: 'purple', admin: true });
    store('maos.profiles', profiles);
  }
  var currentId = load('maos.profile', null);
  if (!profiles.some(function (p) { return p.id === currentId; })) currentId = profiles[0].id;

  function profileKey(key) { return 'maos.p.' + currentId + '.' + key; }
  function saveProfiles() { store('maos.profiles', profiles); sendProfiles(); }
  // The profiles also go to the household's server with the saves (shell
  // 0.4.48+, if linked), so a reset console finds its players back.
  // Names and colours only (not the time each was last used).
  function sendProfiles() {
    if (!M.bridge || !M.bridge.setServerProfiles) return;
    if (!window.maosKey) { setTimeout(sendProfiles, 1000); return; }   // given by the shell once the page loaded
    M.bridge.setServerProfiles(window.maosKey, JSON.stringify(profiles.map(function (p) {
      var out = { id: p.id, name: p.name, color: p.color, admin: !!p.admin };
      if (p.member) out.member = p.member;             // the family's member it is (docs/MEMBERS.md)
      return out;
    })));
  }
  setTimeout(sendProfiles, 0);           // at start
  // After a restore from the server: its players that this console does not
  // have come back (their saves are under their id). Returns how many.
  M.addServerProfiles = function (list) {
    var added = 0, linked = false;
    (list || []).forEach(function (p) {
      if (p && p.admin) {                            // always here: only its member comes back
        var mine = profiles.filter(function (x) { return x.admin; })[0];
        if (mine && !mine.member && typeof p.member === 'string') { mine.member = p.member; linked = true; }
        return;
      }
      if (!p || p.admin || typeof p.id !== 'string' || typeof p.name !== 'string' || M.profileById(p.id)) return;
      var back = { id: p.id, name: p.name, color: M.PROFILE_COLORS[p.color] ? p.color : 'blue' };
      if (typeof p.member === 'string') back.member = p.member;
      profiles.push(back);
      added++;
    });
    if (added || linked) { saveProfiles(); profileChanged(); }
    return added;
  };

  // Most recently used first (lastUsed: time of the last switch to it).
  M.profiles = function () {
    return profiles.map(function (p, i) { return { p: p, i: i }; }).sort(function (a, b) {
      return (b.p.lastUsed || 0) - (a.p.lastUsed || 0) || a.i - b.i;   // stable for never-used ones
    }).map(function (x) { return x.p; });
  };
  M.profileById = function (id) { return profiles.filter(function (p) { return p.id === id; })[0]; };
  M.currentProfile = function () { return M.profileById(currentId); };
  M.profileGradient = function (p) {
    var c = M.PROFILE_COLORS[p.color] || M.PROFILE_COLORS.blue;
    return 'linear-gradient(135deg, ' + c[0] + ', ' + c[1] + ')';
  };
  M.profileInitial = function (p) { return (p.name.trim().charAt(0) || '?').toUpperCase(); };
  // What a profile's round avatar holds: its member's photo (docs/MEMBERS.md),
  // else its initial.
  M.avatarInner = function (p) {
    var m = M.memberOf(p);
    var src = m && M.avatarSrc(m.id);
    return src ? '<img alt="" src="' + M.esc(src) + '">' : M.esc(M.profileInitial(p));
  };
  // A profile's round avatar (its picture or initial on its colour); cls: small, big, huge.
  M.avatar = function (p, cls) {
    return '<span class="avatar ' + (cls || '') + '" style="background:' + M.profileGradient(p) + '">' +
      M.avatarInner(p) + '</span>';
  };

  // ------------------------------------------------------------- Family ----
  // With a server, the family's members (docs/MEMBERS.md): the same people on
  // every console, made in maOS Admin. A profile may be linked to one
  // (profile.member): it shows their picture. The shell keeps a copy of the
  // family and its pictures on the console (android Backup, shell 0.4.69+).

  M.FAMILY_DIR = M.FILES + 'members/avatars/';
  var family = { members: [], avatars: [] };
  function loadFamily() {
    if (!M.bridge || !M.bridge.getFamily) return;
    if (!window.maosKey) { setTimeout(function () { loadFamily(); profileChanged(); }, 1000); return; }
    var f;
    try { f = JSON.parse(M.bridge.getFamily(window.maosKey)) || {}; } catch (e) { f = {}; }
    family = { members: Array.isArray(f.members) ? f.members : [], avatars: Array.isArray(f.avatars) ? f.avatars : [] };
  }
  M.family = function () { return family; };
  M.memberById = function (id) { return family.members.filter(function (m) { return m.id === id; })[0] || null; };
  M.memberOf = function (p) { return p && p.member ? M.memberById(p.member) : null; };
  // A member's photo on the console, kept under the member's id.
  M.avatarSrc = function (id) {
    var a = family.avatars.filter(function (x) { return x.id === id; })[0];
    return a && a.file ? M.FAMILY_DIR + encodeURIComponent(a.file) : '';
  };
  M.refreshFamily = function () { if (M.bridge && M.bridge.refreshFamily && window.maosKey) M.bridge.refreshFamily(window.maosKey); };
  // The shell got a new family (maosServerEvent "family"): everything showing a profile redraws.
  M.familyChanged = function () { loadFamily(); profileChanged(); };
  setTimeout(function () { loadFamily(); profileChanged(); }, 0);   // at start: the copy on the console
  // Parts of maOS that show profile data redraw on this event.
  var listeners = [];
  M.onProfileChange = function (fn) { listeners.push(fn); };
  function profileChanged() { listeners.forEach(function (fn) { fn(); }); }

  // Adds the profile when its id is new, otherwise updates it. Returns it.
  M.saveProfile = function (p) {
    var existing = M.profileById(p.id);
    if (existing) {
      existing.name = p.name; existing.color = p.color;
      if ('member' in p) { if (p.member) existing.member = p.member; else delete existing.member; }
    }
    else {
      p.id = p.id || 'p' + Date.now().toString(36);
      profiles.push(p);
    }
    saveProfiles();
    profileChanged();
    return M.profileById(p.id);
  };
  M.deleteProfile = function (id) {
    if (M.profileById(id) && M.profileById(id).admin) return;   // the admin profile stays
    var players = profiles.filter(function (p) { return !p.admin; });
    if (players.length < 2) return;                                // keep at least one player
    profiles = profiles.filter(function (p) { return p.id !== id; });
    Object.keys(DEFAULTS).forEach(function (k) { forget('maos.p.' + id + '.' + k); });
    saveProfiles();
    if (id === currentId) M.switchProfile(profiles.filter(function (p) { return !p.admin; })[0].id);   // never into admin without the code
    else profileChanged();
  };
  M.switchProfile = function (id) {
    if (!M.profileById(id)) return;
    currentId = id;
    M.profileById(id).lastUsed = Date.now();
    saveProfiles();
    store('maos.profile', id);
    profileChanged();
  };

  // Admin code: 4 digits, kept on the console. It keeps players out of the
  // admin profile; it is not a real security barrier (anyone with adb could read it).
  M.hasAdminCode = function () { return typeof load('maos.adminCode', null) === 'string'; };
  M.checkAdminCode = function (code) { return load('maos.adminCode', null) === code; };
  M.setAdminCode = function (code) { store('maos.adminCode', code); };

  // ------------------------------------------------------------ Settings ----
  // Per profile.

  var DEFAULTS = { sound: true, volume: 60, played: null };   // volume: 10 to 100 %, 60 = the original level; played: { appId: time of last launch }
  M.getSetting = function (key) { return load(profileKey(key), DEFAULTS[key]); };
  // keep: false while a slider moves (used right away, saved on release).
  M.setSetting = function (key, value, keep) {
    if (keep === false) cache[profileKey(key)] = value; else store(profileKey(key), value);
  };

  // Console-wide (same for every profile).
  M.getGlobal = function (key, fallback) { return load('maos.' + key, fallback); };
  M.setGlobal = function (key, value) { store('maos.' + key, value); };

  // --------------------------------------------------------- Brightness ----
  // Screen brightness for maOS, 0.05 to 1, kept for the whole console. Until
  // it is set, the phone's own brightness is used. Shell 0.4.20+ takes the key
  // (then sets the phone's brightness, games included); older shells don't.

  M.BRIGHTNESS_MIN = 0.05;
  M.getBrightness = function () { return M.getGlobal('brightness', null); };
  // -1: the phone's own level; under 0.05: only maOS's window is dimmed (sleep).
  M.shellBrightness = function (v) {
    if (!M.bridge || !M.bridge.setBrightness) return;
    try { M.bridge.setBrightness(window.maosKey, v); } catch (e) { M.bridge.setBrightness(v); }
  };
  // keep: false while the slider moves (shown, not saved yet).
  M.setBrightness = function (value, keep) {
    var v = Math.max(M.BRIGHTNESS_MIN, Math.min(1, value));
    if (keep !== false) M.setGlobal('brightness', v);
    M.shellBrightness(v);
  };
  M.applyBrightness = function () {
    var v = M.getBrightness();
    M.shellBrightness(v === null ? -1 : v);
  };

  // A rooted console (Magisk): TV, battery limit, power, real sleep.
  // "09:05"
  M.hhmm = function (d) { return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };

  // Power options this console has (shell 0.4.26+): screen off and restart as
  // device owner, switch off with root only. Older shells: root only.
  M.powerOptions = function () {
    var b = M.bridge;
    if (b && b.powerOptions) { try { return JSON.parse(b.powerOptions()); } catch (e) { /* below */ } }
    var r = M.isRooted();
    return { screen: r, reboot: r, off: r };
  };

  M.isRooted = function () { return !!(M.bridge && M.bridge.isRooted && M.bridge.isRooted()); };

  // ------------------------------------------------------------ Wi-Fi ----
  // Last Wi-Fi status from the shell (updated by its events, see settings.js).
  // In a browser (preview), the connection is the browser's.

  var wifi = null;
  M.wifiStatus = function () {
    if (!wifi || M.place === 'dock') {                     // the Kubb says no event when its network comes or goes: asked each time
      try { wifi = JSON.parse(M.bridge.getWifiStatus()); } catch (e) { wifi = { connected: navigator.onLine, ssid: '' }; }
    }
    return wifi;
  };
  M.setWifiStatus = function (s) { wifi = s; };
  M.wifiConnected = function () { var s = M.wifiStatus(); return !!(s.connected || s.wired); };   // wired: the Kubb's cable

  // Apps that need the network: without Wi-Fi, say so and offer the settings.
  M.needsWifi = function () {
    if (M.wifiConnected()) return false;
    M.haptic(30);
    M.showToast('<span>maOS a besoin du <b>Wi-Fi</b></span><button class="toast-btn" id="toast-wifi">Wi-Fi</button>');
    M.$('toast-wifi').addEventListener('click', function () { M.hideToast(); M.openSettings('wifi'); });
    return true;
  };

  // --------------------------------------------------------- Auto sleep ----
  // Minutes without a touch before maOS goes to sleep (0 = never), kept for
  // the whole console. main.js counts the time.

  M.AUTO_SLEEP_CHOICES = [0, 2, 5, 10];
  M.getAutoSleep = function () { return M.getGlobal('autoSleep', 0); };
  M.setAutoSleep = function (min) { M.setGlobal('autoSleep', min); if (M.onAutoSleepChange) M.onAutoSleepChange(); };

  // --------------------------------------------------------------- Volume ----
  // The console's volume: maOS's sounds and the games play on it, so Paramètres > Écran et son sets it for real.
  // Older shells and browsers only have the interface sounds' own volume.

  M.systemVolume = function () { return !!(M.bridge && M.bridge.getVolume && M.bridge.setVolume); };
  M.getVolume = function () { return M.systemVolume() ? M.bridge.getVolume() : M.getSetting('volume'); };
  // keep: false while the slider moves (the phone's volume follows anyway).
  M.setVolume = function (pct, keep) {
    if (M.systemVolume()) M.bridge.setVolume(window.maosKey, pct);
    else M.setSetting('volume', pct, keep);
  };
})();
