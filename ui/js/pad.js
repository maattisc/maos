// pad.js: maOS with a controller (docs/CONTROLLERS.md). The shell turns the
// controller's buttons into words (android Pads.java) and calls
// window.maosPad(word): up, down, left, right, ok, back, home, menu.
//
// The directions move a ring from one button to the nearest one that way,
// on whatever is on top (the home, a page, the lock screen); ok taps it,
// back is the Android back button, home goes back to the home, menu opens
// Paramètres. On the home and in the Bibliothèque the ring and the
// selection are one: moving onto a game selects it, ok plays it. In the
// Bibliothèque, ok on a game to install and menu on any game go to its panel
// on the right; back or left return to that game. A touch on the screen puts
// the ring away until the controller is used again.

(function () {
  'use strict';

  var M = window.maos;
  var $ = M.$;
  var current = null;                  // the element with the ring
  var FOCUSABLE = 'button, [data-action], [data-select], input[type="range"], .text-field, .row-button';

  // What is on top now: where the ring may go.
  function open(page) { return page.isOpen !== undefined ? page.isOpen : !page.hidden; }   // closing counts as closed
  function layer() {
    // A game on the TV: its pause menu, else the game has every button.
    if (!$('dockgame').hidden) return $('dockgame-menu').hidden ? null : $('dockgame');
    if (M.isKeysOpen()) return $('keys');
    if (M.isUnlockPadOpen()) return $('profiles');   // the admin's code, over the lock screen
    if (!$('sleep').hidden) return $('sleep');
    if (M.isAppOpen()) return null;     // an app's own page: only back and home
    var pages = ['profiles', 'code', 'saves', 'library', 'controllers', 'settings'];   // the one opened last is on top
    for (var i = 0; i < pages.length; i++) { if (open($(pages[i]))) return $(pages[i]); }
    return $('home');
  }

  // The notification's button counts as part of what is on top.
  function inLayer(el, root) {
    return root.contains(el) || (!$('toast').hidden && $('toast').contains(el));
  }

  function visible(el) {
    if (el.disabled || el.closest('[hidden]')) return false;
    var r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }
  function candidates(root) {
    var els = Array.prototype.slice.call(root.querySelectorAll(FOCUSABLE));
    if (!$('toast').hidden) els = els.concat(Array.prototype.slice.call($('toast').querySelectorAll('button')));   // "Redémarrer"...
    return els.filter(function (el) {
      // A button inside a row that is itself a target: the row is enough.
      // A page's Retour is the right button's job (Circle, B): never ringed.
      return visible(el) && !el.classList.contains('back-btn') &&
        !(el.parentNode.closest && el.parentNode.closest('.row-button, [data-select]'));
    });
  }
  // Where the ring starts on a layer: what is selected there, else the first.
  function start(root) {
    var all = candidates(root);
    var picked = root.querySelector(PICKED);
    return picked && all.indexOf(picked) !== -1 ? picked : all[0] || null;
  }
  // What is selected on a shelf, in a menu, among the profiles; the code's first key.
  var PICKED = '.tile.selected, .lib-card.selected, .menu-item.active, .profile-item.current, .code-key[data-key="1"]';

  function ring(el) {
    if (current) current.classList.remove('pad-focus');
    current = el;
    if (!el) return;
    el.classList.add('pad-focus');
    place = el.getBoundingClientRect();
    onPanel = !!el.closest('.lib-panel');
    var root = layer();
    if (root && root.contains(el)) root.padAt = el;   // found again when what opens over it closes
    reveal(el);
    // On the shelves, being on a game is selecting it (its panel, its name);
    // in Paramètres, being on a section shows it.
    if (el.matches('.tile, .lib-card') && !el.classList.contains('selected')) el.click();
    if (el.matches('.menu-item') && !el.classList.contains('active')) el.click();
  }

  // Scrolls so that el has room around it: never against an edge, a bit of the
  // next row (or tile) showing, and the title of its list with its first row.
  function reveal(el) {
    var air = window.innerHeight * 0.06;
    var r = el.getBoundingClientRect();
    var box = { top: r.top, bottom: r.bottom, left: r.left, right: r.right };
    for (var p = el.parentElement, child = el; p && p !== document.body; child = p, p = p.parentElement) {
      var title = child.previousElementSibling;
      if (title && title.matches('.section-title') && r.top - child.getBoundingClientRect().top < 2) {
        box.top = title.getBoundingClientRect().top;
      }
      var css = getComputedStyle(p);
      var down = /auto|scroll/.test(css.overflowY) && p.scrollHeight > p.clientHeight + 1;
      var across = /auto|scroll/.test(css.overflowX) && p.scrollWidth > p.clientWidth + 1;
      if (!down && !across) continue;
      var v = p.getBoundingClientRect();
      p.scrollTo({
        top: down ? along(p.scrollTop, box.top, box.bottom, v.top, v.bottom, css.paddingTop, css.paddingBottom, air) : p.scrollTop,
        left: across ? along(p.scrollLeft, box.left, box.right, v.left, v.right, css.paddingLeft, css.paddingRight, air) : p.scrollLeft,
        behavior: 'smooth' });
      return;                          // one scroller per screen part
    }
  }
  // The scroll that shows a..b between v1 and v2, each side keeping its
  // padding and some air; too big for that: its start.
  function along(now, a, b, v1, v2, pad1, pad2, air) {
    v1 += parseFloat(pad1) + air;
    v2 -= parseFloat(pad2) + air;
    if (a < v1 || b - a > v2 - v1) return now + a - v1;
    return b > v2 ? now + b - v2 : now;
  }

  // A page redrawn under the ring (a game installed, a setting changed): the
  // ring goes to the same button, else to the selected game, else to what is
  // now nearest to where it was.
  var place = null, onPanel = false;
  function twin(old, root) {
    var all = candidates(root);
    var data = JSON.stringify(old.dataset);
    if (data !== '{}') {
      var same = all.filter(function (el) { return JSON.stringify(el.dataset) === data; })[0];
      if (same) return same;
    }
    if (onPanel || old.matches('.lib-card')) return start(root);
    var far = function (el) {
      var r = el.getBoundingClientRect();
      return Math.abs(r.left + r.width / 2 - place.left - place.width / 2) + Math.abs(r.top + r.height / 2 - place.top - place.height / 2);
    };
    return all.sort(function (p, q) { return far(p) - far(q); })[0] || null;
  }
  new MutationObserver(function () {
    if (!current || current.isConnected || !document.body.classList.contains('pad-mode')) return;
    var root = layer();
    if (root) ring(twin(current, root));
  }).observe(document.body, { childList: true, subtree: true });

  // Columns of a screen: the ring goes up and down inside one, left and
  // right from one to the next (Paramètres: menu | section; Bibliothèque:
  // covers | game panel). On the home they are stacked (top bar, tiles,
  // bottom row), so up and down go from one to the other.
  var ZONES = '.page-menu, .page-content, .lib-list, .lib-panel, .page-scroll, .topbar, .tiles, .home-foot, .page-bar, .toast';
  function zoneOf(el, root) { return el.closest(ZONES) || root; }
  function overlap(a1, a2, b1, b2) { return Math.min(a2, b2) - Math.max(a1, b1) > 1; }

  // The next element that way: the nearest row (or column) first, then the
  // closest one in it; never into a column beside this one by up or down.
  function nearest(from, dx, dy, all, root) {
    var a = from.getBoundingClientRect();
    var ax = a.left + a.width / 2, ay = a.top + a.height / 2;
    var zone = zoneOf(from, root);
    var z = zone.getBoundingClientRect();
    var ways = all.map(function (el) {
      var b = el.getBoundingClientRect();
      var bx = b.left + b.width / 2, by = b.top + b.height / 2;
      return { el: el, b: b,
        ahead: dx ? (bx - ax) * dx : (by - ay) * dy,
        aside: dx ? Math.abs(by - ay) : Math.abs(bx - ax),
        zone: zoneOf(el, root) };
    }).filter(function (w) {
      if (w.el === from || w.ahead <= 1) return false;
      if (w.zone === zone) return true;
      if (dx) {   // sideways: only into a column beside this one, not one above or below
        var o = w.zone.getBoundingClientRect();
        return !overlap(z.left, z.right, o.left, o.right);
      }
      // Up or down into another column only if it is above or below this one.
      // A page's bar is above all of its columns.
      return w.el.closest('.page-bar') || overlap(z.left, z.right, w.b.left, w.b.right);
    });
    if (!ways.length) return null;
    if (dy) {
      // The end of this column first: while it still scrolls, the page's bar
      // is nearer than the row hidden above.
      var inside = ways.filter(function (w) { return w.zone === zone; });
      if (inside.length) ways = inside;
      // Down: the next row, wherever its buttons sit in it; then the closest.
      var row = Math.min.apply(null, ways.map(function (w) { return w.ahead; }));
      var near = ways.filter(function (w) { return w.ahead <= row + Math.max(8, a.height / 2); });
      near.sort(function (p, q) { return p.aside - q.aside; });
      return near[0].el;
    }
    // Left / right: the same row first (in this column, else the next one),
    // else the nearest that way.
    var sameRow = ways.filter(function (w) { return overlap(a.top, a.bottom, w.b.top, w.b.bottom); });
    var pool = sameRow.filter(function (w) { return w.zone === zone; });
    if (!pool.length && dx > 0 && zone.matches('.lib-list')) return candidates(root.querySelector('.lib-panel'))[0] || null;   // the end of a row of games: the panel
    if (!pool.length) pool = sameRow;
    if (!pool.length) pool = ways;
    pool.sort(function (p, q) { return (p.ahead + p.aside * 2) - (q.ahead + q.aside * 2); });
    return pool[0].el;
  }

  function move(dx, dy) {
    var root = layer();
    if (!root) return;
    if (!current || !inLayer(current, root) || !visible(current)) { ring(start(root)); return; }
    // A slider: left and right change its value.
    if (dx && current.matches('input[type="range"]')) {
      var step = Number(current.step) || 1;
      current.value = Math.max(Number(current.min), Math.min(Number(current.max), Number(current.value) + dx * step * 5));
      current.dispatchEvent(new Event('input', { bubbles: true }));
      current.dispatchEvent(new Event('change', { bubbles: true }));
      return;
    }
    var next = nearest(current, dx, dy, candidates(root), root);
    // Pressing up fast stops at the top of a list that scrolls: out of it
    // only once it is still, by a press of its own.
    var quick = Date.now() - lastUp < 300;
    if (dy < 0) lastUp = Date.now();
    var list = zoneOf(current, root);
    if (dy < 0 && next && !list.contains(next) && list.scrollHeight > list.clientHeight + 1 && (quick || list.scrollTop > 1)) {
      ring(current);                   // and shown whole, its title with it
      return;
    }
    // Coming back to a shelf or a menu from elsewhere: on what is selected
    // there, never on another one that happens to be nearer.
    if (next && next.matches(SHELVED) && !current.matches(SHELVED)) next = next.parentNode.closest(ZONES).querySelector(PICKED) || next;
    go(next);
  }
  var lastUp = 0;
  var SHELVED = '.tile, .lib-card, .menu-item';
  function go(el) {
    if (!el) return;
    var picks = el.matches(SHELVED) && !el.matches(PICKED);   // selecting it already makes the sound
    ring(el);
    if (!picks) M.sfx.select();
  }

  // Bibliothèque: from a game to its panel (Installer, Désinstaller, its
  // saves), and back to that game.
  function toPanel() { go(candidates($('library').querySelector('.lib-panel'))[0]); }
  function toGame() { go($('library').querySelector('.lib-card.selected')); }
  function inPanel(root) { return root === $('library') && !!current && current.isConnected && !!current.closest('.lib-panel'); }

  // After something opens or closes, the ring finds its place on the new
  // layer: where it was there, else its start. A page still opening has
  // nothing to ring yet: again right after.
  function settleSoon(tries) {
    setTimeout(function () {
      var root = layer();
      if (!document.body.classList.contains('pad-mode') || !root || (current && inLayer(current, root) && visible(current))) return;
      var was = root.padAt;
      ring(was && root.contains(was) && visible(was) ? was : start(root));
      if (!current && tries !== 0) settleSoon((tries || 30) - 1);
    }, 40);
  }

  // Something opened outside pad.js; `at`: the ring there.
  M.padSettle = function (at) {
    if (at && document.body.classList.contains('pad-mode')) { ring(at); return; }
    settleSoon();
  };

  function goHome() {
    for (var i = 0; i < 6 && layer() !== $('home') && !(layer() === $('sleep')); i++) window.maosBack();
  }

  window.maosPad = function (word) {
    var root = layer();
    // An app for menus (MCU Visions...): its words, but home (docs/CONTROLLERS.md, "In apps").
    if (!root && M.openAppPad() === 'menu' && word !== 'home') { M.toApp({ maos: 'pad', word: word }); return; }
    document.body.classList.add('pad-mode');
    switch (word) {
      case 'up': move(0, -1); break;
      case 'down': move(0, 1); break;
      case 'left': move(-1, 0); break;
      case 'right': move(1, 0); break;
      case 'ok':
        if (root === $('sleep')) { $('sleep').click(); break; }   // a tap on the lock screen
        if (!root) break;
        if (!current || !inLayer(current, root) || !visible(current)) { ring(start(root)); break; }
        if (current.matches('.lib-card')) { toPanel(); break; }   // Installer, or Désinstaller and its saves
        if (current.matches('.text-field')) { M.openKeys(current); break; }
        current.click();
        settleSoon();
        break;
      case 'back':
        if (current && $('toast').contains(current)) { M.hideToast(); break; }   // the notification, not the page
        if (inPanel(root)) { toGame(); break; }
        window.maosBack(); settleSoon(); break;
      case 'home': goHome(); settleSoon(); break;
      case 'menu':
        if (root === $('home')) { M.openSettings(); settleSoon(); }
        else if (inPanel(root)) toGame();
        else if (root === $('library')) toPanel();
        break;
    }
  };

  // A game app (shell: every button of every controller, MainActivity):
  // { maos: 'pad', player: 0-3, button, pressed } to the app. The lock
  // screen over it still answers the controller as maOS's menus do.
  var APP_WORDS = { south: 'ok', east: 'back', up: 'up', down: 'down', left: 'left', right: 'right', start: 'menu' };
  window.maosAppPad = function (player, button, pressed) {
    if (layer()) { if (pressed && APP_WORDS[button]) window.maosPad(APP_WORDS[button]); return; }
    M.toApp({ maos: 'pad', player: player, button: button, pressed: !!pressed });
  };

  // A notification with a button ("Redémarrer", "Wi-Fi"...): the ring goes
  // to its button, and back to where it was when the notification goes.
  var beforeToast = null;
  M.onToast = function (toast) {
    var b = toast.querySelector('.toast-btn');
    if (!b || !document.body.classList.contains('pad-mode') || !layer()) return;
    if (!current || !toast.contains(current)) beforeToast = current;
    ring(b);
    M.sfx.select();
  };
  new MutationObserver(function () {
    if (!$('toast').hidden || !current || current.isConnected && !$('toast').contains(current)) return;
    var root = layer();
    if (!root) return;
    var was = beforeToast;
    beforeToast = null;
    ring(was && was.isConnected && root.contains(was) && visible(was) ? was : start(root));
  }).observe($('toast'), { attributes: true, attributeFilter: ['hidden'] });

  // A finger on the screen: the ring goes away until the controller is used again.
  document.addEventListener('pointerdown', function (e) {
    if (M.isKeysOpen()) { if ($('keys').contains(e.target)) return; M.closeKeys(); }   // its keys answer a finger too
    document.body.classList.remove('pad-mode');
    if (current) current.classList.remove('pad-focus');
    current = null;
    ['profiles', 'code', 'saves', 'library', 'controllers', 'settings', 'home'].forEach(function (id) { $(id).padAt = null; });
  }, true);
})();
