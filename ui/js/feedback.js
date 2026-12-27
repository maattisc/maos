// feedback.js: how maOS answers: its sounds, the vibration, the notices, the
// save pill. And its icons.

(function () {
  'use strict';

  var M = window.maos;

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
})();
