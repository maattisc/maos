// pages.js: what opens over what, and how: the pages, and the parts above them
// (an app, the lock, a game's menu). How a tile becomes the page it opens.

(function () {
  'use strict';

  var M = window.maos;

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
  // Full pages (Bibliothèque, Paramètres, profiles...), one over another: the
  // one opened last is on top. A page says at the start how it is left:
  //   M.addPage('saves', { back: ..., closed: ... })
  // back (Retour: its button, the controller's, Android's) closes it if not
  // given; closed is called whichever way it closes.

  var pages = {};                                       // by id
  var open = [];                                        // the elements, the last on top
  // Decided at once; the animations only catch up with it, so closing a page
  // while it still opens (a quick double tap) always ends closed.
  M.isOpen = function (page) { return open.indexOf(page) !== -1; };    // one that is closing counts as closed
  function settle(page) { page.hidden = !M.isOpen(page); }
  function leave(page) { open = open.filter(function (p) { return p !== page; }); }

  M.addPage = function (id, how) {
    var el = M.$(id);
    var page = pages[id] = {
      back: how && how.back || function () { M.closePage(el); },
      closed: how && how.closed || function () { },
    };
    var button = M.$(id + '-back');
    button.innerHTML = M.ICONS.back;
    button.addEventListener('click', page.back);
    return el;
  };
  M.openPage = function (page) {
    clearTimeout(page.closeTimer);
    page.classList.remove('closing', 'morphing');      // its own entrance plays unless it morphs
    leave(page);
    open.push(page);
    page.origin = M.origin;                             // to shrink back into on close
    M.origin = null;
    M.morph(page.origin, page, function () { settle(page); });
    M.sfx.open();
  };
  M.closePage = function (page, silent) {
    if (!M.isOpen(page) && page.hidden) return;
    leave(page);
    pages[page.id].closed();
    if (!silent) M.sfx.back();
    if (page.hidden) return;                            // still opening: it stays closed
    // Back into the tile it came from (if that tile is still there).
    if (page.origin && page.origin.isConnected &&
        M.morph(page, page.origin, function () { settle(page); })) return;
    page.classList.remove('morphing');                  // or its exit animation would be off
    page.classList.add('closing');
    page.closeTimer = setTimeout(function () { settle(page); }, 140);
  };
  M.closePages = function () { while (open.length) M.closePage(open[open.length - 1], true); };

  // ----------------------------------------------------------- What is on top ----
  // Above the pages, the parts that take the whole screen, the top one first.
  // Each says what it is when it loads:
  //   M.addLayer('sleep', { isOpen: ..., back: ..., ring: ... })
  // ring: the element the controller moves in; none, only back and home
  // answer. Retour, Home and the controller all ask M.top(): nothing else
  // knows what is over what.

  var ORDER = [
    'game',                            // a game on the TV, and its pause menu
    'keys',                            // the keyboard
    'code',                            // the admin's code, over the lock
    'sleep',                           // black, or the lock
    'remote',                          // the portable console as a controller
    'app',
  ];
  var layers = {};
  M.addLayer = function (name, layer) { layers[name] = layer; };
  // The layer or page on top; null: the home.
  M.top = function () {
    for (var i = 0; i < ORDER.length; i++) {
      var layer = layers[ORDER[i]];
      if (layer && layer.isOpen()) return layer;
    }
    var page = open[open.length - 1];
    return page ? { back: pages[page.id].back, ring: function () { return page; } } : null;
  };
})();
