// core.js: what every part of maOS shares. Loaded first.
//
// maOS runs inside the Android shell (WebView). The shell exposes a
// `window.MaOS` bridge for hardware info; without it (in a desktop browser),
// maOS falls back to web APIs so the UI can be previewed anywhere.
//
// A WebView cannot load ES modules from local files, so the scripts
// share one object, `window.maos`, and are loaded in order by index.html:
// version, apps, core, home, library, controllers, profiles, settings, pad, main.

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
  // What a profile's round avatar holds: its member's picture (docs/MEMBERS.md),
  // else its initial.
  M.avatarInner = function (p) {
    var m = M.memberOf(p);
    var src = m && m.avatar && M.avatarSrc(m.avatar);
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
  var family = { members: [], unlocks: [], avatars: [] };
  function loadFamily() {
    if (!M.bridge || !M.bridge.getFamily) return;
    if (!window.maosKey) { setTimeout(function () { loadFamily(); profileChanged(); }, 1000); return; }
    var f;
    try { f = JSON.parse(M.bridge.getFamily(window.maosKey)) || {}; } catch (e) { f = {}; }
    family = { members: Array.isArray(f.members) ? f.members : [], unlocks: Array.isArray(f.unlocks) ? f.unlocks : [],
      avatars: Array.isArray(f.avatars) ? f.avatars : [] };
  }
  M.family = function () { return family; };
  M.memberById = function (id) { return family.members.filter(function (m) { return m.id === id; })[0] || null; };
  M.memberOf = function (p) { return p && p.member ? M.memberById(p.member) : null; };
  M.avatarSrc = function (id) {
    var a = family.avatars.filter(function (x) { return x.id === id; })[0];
    return a && a.file ? M.FAMILY_DIR + encodeURIComponent(a.file) : '';
  };
  // The avatars a member may wear: their own picture, then those unlocked for them.
  M.memberAvatars = function (m) {
    var ids = [m.id];
    family.unlocks.forEach(function (u) { if (u.member === m.id && u.kind === 'avatar' && ids.indexOf(u.item) === -1) ids.push(u.item); });
    return ids.filter(function (id) { return M.avatarSrc(id); });
  };
  M.refreshFamily = function () { if (M.bridge && M.bridge.refreshFamily && window.maosKey) M.bridge.refreshFamily(window.maosKey); };
  // The shell got a new family (maosServerEvent "family"): everything showing a profile redraws.
  M.familyChanged = function () { loadFamily(); profileChanged(); };
  setTimeout(function () { loadFamily(); profileChanged(); }, 0);   // at start: the copy on the console
  M.wearAvatar = function (memberId, avatarId) {
    var m = M.memberById(memberId);
    if (!m || !M.bridge || !M.bridge.setMemberAvatar) return;
    m.avatar = avatarId || null;                     // at once here; the server says it for every console
    M.bridge.setMemberAvatar(window.maosKey, memberId, avatarId || '');
    profileChanged();
  };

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
  // The phone's media volume (shell 0.4.17+): maOS sounds, RetroArch games
  // and casting all play on it, so Paramètres > Écran et son sets it for real.
  // Older shells and browsers only have the interface sounds' own volume.

  M.systemVolume = function () { return !!(M.bridge && M.bridge.getVolume && M.bridge.setVolume); };
  M.getVolume = function () { return M.systemVolume() ? M.bridge.getVolume() : M.getSetting('volume'); };
  // keep: false while the slider moves (the phone's volume follows anyway).
  M.setVolume = function (pct, keep) {
    if (M.systemVolume()) M.bridge.setVolume(window.maosKey, pct);
    else M.setSetting('volume', pct, keep);
  };

  // --------------------------------------------------------------- Sounds ----
  // Soft UI sounds made with the Web Audio API (no audio files to ship).
  // A running AudioContext keeps the phone's audio output open, and with it
  // a wake lock: it is suspended again once the sounds are over.

  var audio = null;
  var audioIdle = null;
  function tone(freq, ms, type, volume, glideTo) {
    if (!M.getSetting('sound')) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      if (audio.state === 'suspended') audio.resume();
      clearTimeout(audioIdle);
      audioIdle = setTimeout(function () { if (audio && audio.state === 'running') audio.suspend(); }, 2000);
      var t = audio.currentTime;
      var osc = audio.createOscillator();
      var gain = audio.createGain();
      osc.type = type || 'sine';
      osc.frequency.setValueAtTime(freq, t);
      if (glideTo) osc.frequency.exponentialRampToValueAtTime(glideTo, t + ms / 1000);
      gain.gain.setValueAtTime(0.0001, t);
      // On the console (shell 0.4.17+) the phone's media volume sets the level;
      // in a browser (older shells too) the profile's own volume scales it.
      var level = (volume || 0.05) * (M.systemVolume() ? 1 : M.getSetting('volume') / 60);
      gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, level), t + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + ms / 1000);
      osc.connect(gain);
      gain.connect(audio.destination);
      osc.start(t);
      osc.stop(t + ms / 1000 + 0.02);
    } catch (e) { /* audio unavailable */ }
  }
  M.sfx = {
    select: function () { tone(1046, 60, 'sine', 0.04); },
    open: function () { tone(523, 200, 'sine', 0.06, 1046); },
    back: function () { tone(880, 150, 'sine', 0.04, 440); },
    toggle: function () { tone(784, 50, 'triangle', 0.04); setTimeout(function () { tone(1175, 70, 'triangle', 0.04); }, 60); },
    installed: function () {
      [784, 988, 1319].forEach(function (f, i) { setTimeout(function () { tone(f, 140, 'sine', 0.05); }, i * 90); });
    },
  };
  M.haptic = function (ms) { if (M.bridge && M.bridge.vibrate) M.bridge.vibrate(ms || 12); };

  // ---------------------------------------------------------------- Icons ----

  M.ICONS = {
    settings: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3.2"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>',
    sleep: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 3v8"/><path d="M6.3 6.8a7.5 7.5 0 1 0 11.4 0"/></svg>',
    back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 5l-7 7 7 7"/></svg>',
    lock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="11" width="14" height="10" rx="2.6"/><path d="M8.5 11V8a3.5 3.5 0 0 1 7 0v3"/></svg>',
    wifi: function (level) {
      var c = function (i) { return i <= level ? 'currentColor' : 'rgba(127,127,127,.3)'; };
      return '<svg viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round">' +
        '<path d="M2.5 9a14 14 0 0 1 19 0" stroke="' + c(3) + '"/>' +
        '<path d="M5.5 12.5a9.5 9.5 0 0 1 13 0" stroke="' + c(2) + '"/>' +
        '<path d="M8.6 16a5 5 0 0 1 6.8 0" stroke="' + c(1) + '"/>' +
        '<circle cx="12" cy="19.4" r="1.4" fill="' + c(1) + '" stroke="none"/></svg>';
    },
  };

  // ---------------------------------------------------------------- Toast ----

  // A pill at the bottom: an accent dot, the message, and optionally one
  // button (class "toast-btn"), which makes the toast hug it on the right.
  var toastTimer = null;
  M.showToast = function (html, sticky) {
    var t = M.$('toast');
    t.innerHTML = '<span class="toast-dot"></span>' + html;
    t.classList.toggle('with-action', html.indexOf('toast-btn') !== -1);
    t.hidden = true;
    void t.offsetWidth;                // restart the entrance animation
    t.hidden = false;
    clearTimeout(toastTimer);
    // With a button: longer, the time to reach it with the controller.
    var action = html.indexOf('toast-btn') !== -1;
    if (!sticky) toastTimer = setTimeout(function () { t.hidden = true; }, action ? 8000 : 4000);
    if (M.onToast) M.onToast(t);         // the controller's ring (pad.js)
  };
  M.hideToast = function () { clearTimeout(toastTimer); M.$('toast').hidden = true; };

  // ------------------------------------------------------------ Save pill ----

  // At the top, for a moment: "Sauvegarde" and where it is. The console: a
  // green check; the server: a blue cloud, or a grey one struck out while the
  // save waits for it. In a game, the shells draw the same one (GameActivity.
  // showSaved; dock/save-*.png, made from this one by tools/dock/save-pill.mjs).
  var CLOUD = 'M7 19.5a5 5 0 0 1-.9-9.9 6.3 6.3 0 0 1 12.1 1.3 4.35 4.35 0 0 1-.7 8.6z';
  var SAVES = {
    saved: ['Sauvegarde', 'sur la console', '<circle cx="12" cy="12" r="10.5" fill="var(--ok)"/><path d="M7.4 12.4l3.1 3.1 6.2-6.6" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'],
    server: ['Sauvegarde', 'sur le serveur', '<path d="' + CLOUD + '" fill="var(--accent)"/>'],
    waiting: ['Sauvegarde', 'pas encore sur le serveur', '<path d="' + CLOUD + '" fill="var(--text-3)"/><path d="M4 4l16 17" stroke="var(--surface)" stroke-width="5"/><path d="M4 4l16 17" stroke="var(--text-3)" stroke-width="2.2" stroke-linecap="round"/>'],
    failed: ['Sauvegarde impossible', '', '<circle cx="12" cy="12" r="10.5" fill="var(--danger)"/><path d="M12 6.8v6.4M12 17v.1" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>'],
  };
  var saveTimer = null;
  M.showSave = function (what) {
    var s = SAVES[what], p = M.$('save-pill');
    if (!s) return;
    p.innerHTML = '<span>' + s[0] + '</span><svg viewBox="0 0 24 24" role="img" aria-label="' + s[1] + '">' + s[2] + '</svg>';
    p.dataset.what = what;
    p.hidden = true;
    void p.offsetWidth;                // restart the entrance animation
    p.hidden = false;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(function () { p.hidden = true; }, what === 'failed' ? 5000 : 2400);
  };

  // ---------------------------------------------------------------- Morph ----
  // The tapped tile (or dock button) becomes the page or app it opens, and the
  // page shrinks back into it when it closes: the browser's view transitions
  // (document.startViewTransition) move one shared snapshot between the two.
  // M.origin is the element that was tapped, set just before opening.
  // Without an origin still on screen (or on an engine without the API), the
  // page's own entrance or exit animation plays instead.

  M.origin = null;
  var MORPH = 'maos-morph';
  function onScreen(el) { return !!el && el.isConnected && el.getClientRects().length > 0; }

  // from: the element that morphs; to: the one it becomes; change(): the DOM
  // change (show or hide). Returns true when it morphed.
  M.morph = function (from, to, change) {
    if (!document.startViewTransition || !onScreen(from)) { change(); return false; }
    to.classList.add('morphing');                       // its own CSS animation off
    from.style.viewTransitionName = MORPH;
    var t = document.startViewTransition(function () {
      from.style.viewTransitionName = '';
      change();
      to.style.viewTransitionName = MORPH;
    });
    t.ready.catch(function () { /* skipped by a newer transition: fine */ });
    t.finished.finally(function () {
      to.style.viewTransitionName = '';
      // A page or app keeps its entrance animation off while it stays open:
      // turning it back on would replay it (the page would fade out and in).
      // M.openPage / M.closePage (and the app view) clear it themselves.
      if (!to.matches('.page, .app-view')) to.classList.remove('morphing');
    });
    return true;
  };

  // ---------------------------------------------------------------- Pages ----
  // Full pages (Bibliothèque, settings, profiles) open and close the same way.

  // A page's state is decided at once (page.isOpen); the animations only
  // catch up with it, so closing a page while it still opens (a quick double
  // tap) always ends closed.
  function settle(page) { page.hidden = !page.isOpen; }
  M.isOpen = function (page) { return !!page.isOpen; };    // one that is closing counts as closed

  M.openPage = function (page) {
    clearTimeout(page.closeTimer);
    page.classList.remove('closing', 'morphing');      // its own entrance plays unless it morphs
    page.isOpen = true;
    page.origin = M.origin;                             // to shrink back into on close
    M.origin = null;
    M.morph(page.origin, page, function () { settle(page); });
    M.sfx.open();
  };
  M.closePage = function (page, silent) {
    if (!page.isOpen && page.hidden) return;
    page.isOpen = false;
    if (!silent) M.sfx.back();
    if (page.hidden) return;                            // still opening: it stays closed
    // Back into the tile it came from (if that tile is still there).
    if (page.origin && page.origin.isConnected &&
        M.morph(page, page.origin, function () { settle(page); })) return;
    page.classList.remove('morphing');                  // or its exit animation would be off
    page.classList.add('closing');
    page.closeTimer = setTimeout(function () { settle(page); }, 140);
  };
  M.setupBackButton = function (id, action) {
    var b = M.$(id);
    b.innerHTML = M.ICONS.back;
    b.addEventListener('click', action);
  };

  // ------------------------------------------------------------ Catalog ----
  // What this console offers comes from three places:
  //   - js/apps.js: maOS's own apps and the free games of the Bibliothèque;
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
  // Modules: retro (retro games), freeGames (Bibliothèque downloads),
  // apps (personal web apps). All on unless the config says no.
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
  var CARTRIDGE = '<svg viewBox="0 0 40 40" fill="none"><path d="M6 4a4 4 0 0 1 4-4h20a4 4 0 0 1 4 4v32a4 4 0 0 1-4 4H10a4 4 0 0 1-4-4z" fill="white" opacity=".95"/><rect x="11" y="6" width="18" height="14" rx="2.5" fill="currentColor" opacity=".35"/><path d="M12 31h16" stroke="currentColor" stroke-width="3" stroke-linecap="round" opacity=".35"/></svg>';
  // Personal apps: a few drawings to pick from (config "icon"), else the first letter.
  var APP_ICONS = {
    smile: '<svg viewBox="10 10 44 44" fill="none"><rect x="10" y="10" width="44" height="44" rx="14" fill="white" opacity=".95"/><rect x="20" y="22" width="8" height="9" rx="3" fill="currentColor"/><rect x="36" y="22" width="8" height="9" rx="3" fill="currentColor"/><path d="M22 40c3 4 7 6 10 6s7-2 10-6" stroke="currentColor" stroke-width="4" stroke-linecap="round"/></svg>',
    globe: '<svg viewBox="0 0 40 40" fill="none" stroke="white" stroke-width="3.4"><circle cx="20" cy="20" r="17"/><path d="M3 20h34M20 3c-6 6-6 28 0 34M20 3c6 6 6 28 0 34"/></svg>',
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
    builtIn.forEach(function (a) { taken[a.id] = true; if (a.game) taken['rom:' + a.game.rom.toLowerCase()] = true; });
    var names = M.config.games || {};
    return files.filter(function (f) { return !taken['rom:' + f.file.toLowerCase()]; }).map(function (f) {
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
      var shots = (f.images || []).filter(function (k) { return k === 'title' || k === 'snap'; })
        .map(function (k) { return base + '.' + k + '.png'; });
      return { id: id, name: info.name || pkg.name || prettyName(base), category: p.name, size: sizeLabel(f.size || 0),
        year: pkg.year, players: pkg.players,
        library: true, open: 'game', game: { core: p.core, rom: f.file }, dock: p.dock, disc: p.disc,
        art: base + '.png', artPosition: info.artPosition || pkg.artPosition, shots: shots,
        colors: p.colors, icon: CARTRIDGE.replace(/currentColor/g, p.colors[1]) };
    }).filter(Boolean);
  }

  var builtIn = (window.MAOS_APPS || []).filter(function (a) {
    if (a.open === 'controllers') return M.place === 'dock' && !!M.bridge.movePlayer;
    if (a.open === 'remote') return M.place !== 'dock' && !!(M.bridge && M.bridge.startRemotePad);   // shell 0.4.94+
    if (a.download) return M.hasModule('freeGames') && M.hasModule('retro');
    if (a.open === 'game') return M.hasModule('retro');
    return true;
  });
  M.CATALOG = builtIn.concat(personalApps(builtIn), library(builtIn));
  M.appById = function (id) { return M.CATALOG.filter(function (a) { return a.id === id; })[0]; };
  // A game or an app for the Kubb only: not on the portable console's home, nor offered to it.
  M.canRun = function (a) { return !a.dock || M.place === 'dock'; };
  function isUserApp(id) { var a = M.appById(id); return !!a && !a.system; }
  var systemApps = M.CATALOG.filter(function (a) { return a.system; });

  // Before maOS 0.9.11 each profile had its own list: they are merged once,
  // so nobody loses an app.
  if (!Array.isArray(load('maos.installed', null))) {
    var merged = M.CATALOG.filter(function (a) { return a.preinstalled; }).map(function (a) { return a.id; });
    profiles.forEach(function (p) {
      var key = 'maos.p.' + p.id + '.installed';
      (load(key, []) || []).forEach(function (id) { if (merged.indexOf(id) === -1) merged.push(id); });
      forget(key);
    });
    store('maos.installed', merged);
  }
  var installed = load('maos.installed', []).filter(isUserApp);   // in install order; drops apps removed from the catalog
  // The library's games are on the console, so installed (new ones go last).
  M.CATALOG.forEach(function (a) { if (a.library && installed.indexOf(a.id) === -1) installed.push(a.id); });
  M.isInstalled = function (id) {
    var a = M.appById(id);
    return !!a && (a.system || installed.indexOf(id) !== -1);
  };
  // A package just arrived (installed from the server): the console's games
  // and apps are read again, the new ones installed (last on the shelf).
  M.refreshCatalog = function () {
    M.CATALOG = builtIn.concat(personalApps(builtIn), library(builtIn));
    M.CATALOG.forEach(function (a) { if (a.library && installed.indexOf(a.id) === -1) installed.push(a.id); });
    installed = installed.filter(isUserApp);
    store('maos.installed', installed);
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
  // disc the server does not have: the rest is deleted there and installed again.
  var onServer = load('maos.server', []);              // its last list
  M.setServerList = function (ids) {
    if (ids.join() === onServer.join()) return;
    onServer = ids;
    store('maos.server', ids);
    M.renderShelf();
  };
  M.canTurnOff = function (app) { return !!app && !!app.disc && onServer.indexOf(app.id) === -1; };
  var off = load('maos.off', []);
  M.isOff = function (id) { return off.indexOf(id) !== -1 && M.canTurnOff(M.appById(id)); };
  M.setOff = function (id, yes) {
    off = off.filter(function (x) { return x !== id && installed.indexOf(x) !== -1; });   // forget uninstalled apps
    if (yes) off.push(id);
    store('maos.off', off);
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
    store('maos.installed', installed);
    M.setOff(id, false);               // installed again: on the home
  };
  // Uninstalling, from the Bibliothèque.
  M.uninstallApp = function (app) {
    if (app.system) return;
    var gone = true;
    // A downloaded game: its file goes too (the profiles' saves stay).
    if ((app.download || app.library) && app.game && M.bridge && M.bridge.deleteGame) gone = M.bridge.deleteGame(window.maosKey, app.game.rom) || !app.library;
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
  //   - `cover`: an image shipped with maOS (ui/art/, the free games);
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
  // Another image of the game from the console's art folder (its title
  // screen, a screenshot: see `shots`).
  M.shotUrl = function (file) { return M.bridge ? M.ART_DIR + file : ''; };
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
  M.appIcon = function (app, cls) {
    return '<span class="app-icon ' + (cls || '') + '" style="background:' + M.gradient(app) + '">' +
      '<span class="tile-icon">' + app.icon + '</span>' + M.appArt(app) + '</span>';
  };
})();
