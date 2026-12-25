// controllers.js: the Manettes app, on the Dock only (a system app, like the
// Bibliothèque): who is player 1, 2, 3, 4, each controller's battery when it
// says it, and pairing one with the Dock (dock/pads.py, dock/bluetooth.py).
// On the console alone there is none of it: a controller plugged in is there.

(function () {
  'use strict';

  var M = window.maos;
  var bridge = M.bridge;
  var page = M.$('controllers');
  var content = M.$('controllers-content');

  // Sony's pads call themselves "Wireless Controller" (DualShock 4) and
  // "DualSense Wireless Controller" (DualShock 5).
  function padName(n) { return n === 'Wireless Controller' ? 'DualShock 4' : /^DualSense/.test(n) ? 'DualSense' : n || 'Manette'; }

  function state() {
    try { return JSON.parse(bridge.listControllers()) || {}; } catch (e) { return {}; }
  }

  function player(p, i, all) {
    var about = (p.where === 'console' ? 'Sur la console' : 'Sur le Dock') +
      (p.battery === undefined ? '' : ' · ' + (p.charging ? 'En charge ' : 'Batterie ') + p.battery + ' %');
    return '<div class="row"><span class="save-info">' + M.esc(padName(p.name)) + '<small>' + about + '</small></span>' +
      (i && !all[i - 1].own ? '<button class="pill-btn row-btn" data-action="up" data-player="' + M.esc(p.id) + '">Passer joueur ' + i + '</button>' : '') +
      (p.player ? '<span class="row-value">Joueur ' + p.player + '</span>' : '') + '</div>';
  }

  function render() {
    var c = state();
    var players = c.players || [], paired = c.paired || [], found = c.found || [];
    content.innerHTML = '<h2 class="section-title">Joueurs</h2>' +
      (players.map(player).join('') || '<div class="row"><span class="row-value">Aucune manette connectée</span></div>') +
      '<h2 class="section-title section-gap">Bluetooth du Dock</h2>' +
      (paired.map(function (p) {
        return '<div class="row"><span>' + M.esc(padName(p.name)) + '</span>' +
          (p.connected && p.ready === false ? '<span class="row-value">Connexion…</span>' : '') +
          (p.connected && bridge.disconnectController
            ? '<button class="pill-btn row-btn" data-action="disconnect" data-address="' + M.esc(p.address) + '" data-name="' + M.esc(padName(p.name)) + '">Déconnecter</button>' : '') +
          '<button class="pill-btn row-btn" data-action="forget" data-address="' + M.esc(p.address) + '">Oublier</button></div>';
      }).join('') || '<div class="row"><span class="row-value">Aucune manette associée</span></div>') +
      (c.searching
        ? '<div class="row"><span class="save-info">Recherche…<small>Share + PS (DualShock 4) ou Create + PS (DualSense), maintenus jusqu\'au clignotement</small></span></div>'
        : '') +
      // Found controllers stay listed after the search, so a pairing can finish.
      found.map(function (f) {
        return f.pairing
          ? '<div class="row"><span>' + M.esc(padName(f.name)) + '</span><span class="row-value">Association…</span></div>'
          : '<div class="row row-button" data-action="pair" data-address="' + M.esc(f.address) + '"><span>' + M.esc(padName(f.name)) + '</span>' +
              '<span class="row-value">Associer</span></div>';
      }).join('') +
      (c.searching || c.bluetooth === false ? '' : '<button class="pill-btn" data-action="search">Associer une manette</button>');
  }
  function refresh() { if (!page.hidden) render(); }

  function failed(text) { M.haptic(30); M.showToast('<span>' + text + '</span>'); }

  var ACTIONS = {
    up: function (btn) {
      if (!bridge.movePlayer(window.maosKey, btn.getAttribute('data-player'))) { M.haptic(30); refresh(); return; }
      M.sfx.select();
      render();
      if (M.tellAppPads) M.tellAppPads();
    },
    search: function () {
      M.sfx.select();
      if (!bridge.searchControllers(window.maosKey)) failed('Le <b>Bluetooth</b> ne répond pas');
      render();
    },
    pair: function (row) {
      M.sfx.select();
      if (!bridge.pairController(window.maosKey, row.getAttribute('data-address'))) failed('L\'association n\'a pas marché : réessayer');
      render();
    },
    // Off, but still paired (Dock 0.5.9+).
    disconnect: function (btn) {
      if (!bridge.disconnectController(window.maosKey, btn.getAttribute('data-address'))) { failed('La manette ne répond pas'); render(); return; }
      M.sfx.back();
      M.showToast('<span><b>' + M.esc(btn.getAttribute('data-name')) + '</b> est déconnectée</span>');
      render();
    },
    forget: function (btn) {
      if (!btn.classList.contains('confirm')) {   // a second tap forgets it
        M.sfx.select();
        btn.classList.add('confirm');
        btn.textContent = 'Confirmer';
        return;
      }
      bridge.forgetController(window.maosKey, btn.getAttribute('data-address'));
      M.sfx.back();
      render();
    },
  };
  content.addEventListener('click', function (e) {
    var b = e.target.closest('[data-action]');
    if (b) ACTIONS[b.getAttribute('data-action')](b);
  });

  // From the shell: controllers coming and going, on the console too; pairing steps.
  window.maosControllerEvent = function (json) {
    var e;
    try { e = JSON.parse(json); } catch (err) { return; }
    // quiet: a USB controller back after standby (its power was cut), not news.
    if (e.state === 'connected' && !e.quiet) { M.sfx.installed(); M.showToast('<span><b>' + M.esc(padName(e.name)) + '</b> est connectée</span>'); }
    else if (e.state === 'paired') M.showToast('<span>Manette <b>associée</b></span>');
    else if (e.state === 'failed') failed('L\'association n\'a pas marché : réessayer');
    refresh();
    if ((e.state === 'connected' || e.state === 'disconnected') && M.tellAppPads) M.tellAppPads();   // an app's players
  };

  M.openControllers = function () { render(); M.openPage(page); };
  M.isControllersOpen = function () { return !page.hidden; };
  M.closeControllers = function () { M.closePage(page); };
  M.setupBackButton('controllers-back', M.closeControllers);
})();
