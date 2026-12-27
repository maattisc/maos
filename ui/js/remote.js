// remote.js: the Manette app of the portable console (a system app): it becomes
// a controller of the Kubb over Bluetooth (RemotePad.java). The screen says how
// the link is, then goes black; a touch shows it again, with "Arrêter".

(function () {
  'use strict';

  var M = window.maos;
  var bridge = M.bridge;
  var el = M.$('remote');
  var STATES = { pairing: 'À associer dans Manettes, sur la télé', connecting: 'Connexion…', connected: 'Connectée', error: 'Le Bluetooth ne répond pas' };
  var timer = null;
  var state = '';

  function show() {
    M.$('remote-state').textContent = STATES[state] || '';
    el.classList.add('shown');
    M.applyBrightness();
    clearTimeout(timer);
    if (state !== 'connected') return;
    timer = setTimeout(function () {
      el.classList.remove('shown');
      M.shellBrightness(0.02);
    }, 4000);
  }
  function close() {
    clearTimeout(timer);
    el.hidden = true;
    M.applyBrightness();
    M.remoteLeft();
  }

  M.isRemoteOpen = function () { return !el.hidden; };
  M.openRemote = function () {
    state = 'connecting';
    el.hidden = false;
    show();
    bridge.startRemotePad(window.maosKey);
  };
  M.closeRemote = function () {
    bridge.stopRemotePad(window.maosKey);
    M.sfx.back();
    close();
  };

  M.addLayer('remote', { isOpen: M.isRemoteOpen, back: M.closeRemote, ring: function () { return null; } });   // its buttons play on the TV

  // From the shell. "off": left with Home held.
  window.maosRemotePad = function (s) {
    if (el.hidden) return;
    if (s === 'off') { M.sfx.back(); close(); return; }
    state = s;
    show();
  };

  el.addEventListener('click', show);
  M.$('remote-leave').addEventListener('click', function (e) {
    e.stopPropagation();
    M.closeRemote();
  });
})();
