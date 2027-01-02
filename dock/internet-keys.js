// internet-keys.js: maOS's keyboard (ui/js/keyboard.js), over the page of the
// Kubb's browser, above all it shows. In a place of its own: the page's styles
// do not reach it.
(() => {
  'use strict';
  let host = null, board = null;
  const close = () => {
    if (board) board.close();
    if (host) host.remove();
    host = board = null;
  };
  const open = (o) => {
    close();
    host = document.createElement('div');
    for (const [k, v] of Object.entries({ all: 'initial', position: 'fixed', inset: '0 auto auto 0', width: '0', height: '0', margin: '0',
      padding: '0', border: '0', overflow: 'visible', background: 'none', display: 'block' })) host.style.setProperty(k, v, 'important');
    host.popover = 'manual';
    const root = host.attachShadow({ mode: 'closed' });
    const style = document.createElement('link');
    style.rel = 'stylesheet';
    style.href = browser.runtime.getURL('internet.css');
    const box = document.createElement('div');
    box.className = 'keys';
    box.style.visibility = 'hidden';     // until it is dressed
    style.onload = style.onerror = () => { box.style.visibility = ''; };
    root.append(style, box);
    (document.body || document.documentElement).append(host);
    host.showPopover();
    const say = (m) => browser.runtime.sendMessage(m);
    board = window.maosKeyboard(box, {
      label: o.label, signs: o.signs,
      put: (c) => say({ put: c }), erase: () => say({ put: null }), done: (ok) => say({ done: ok }),
      take: o.words && ((w) => say({ take: w })),
    });
    board.show(o.shown || '', o.offers);
  };
  browser.runtime.onMessage.addListener((m) => {
    if (m.open) { open(m.open); return Promise.resolve(true); }
    if (!board) return;
    if (m.word) board.word(m.word);
    if ('show' in m) board.show(m.show, m.offers);
    if (m.shut) close();
  });
})();
