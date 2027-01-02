// internet-page.js: in every page of the Kubb's browser, and in each of their
// frames (internet.py). Says when a place to write is chosen, and writes there
// what the keyboard says (internet-keys.js).
(() => {
  'use strict';
  const KINDS = ['text', 'search', 'url', 'email', 'password', 'tel', 'number'];
  let place = null;                      // where to write

  const writable = (e) => !!e && !e.disabled && !e.readOnly &&
    (e.isContentEditable || e.localName === 'textarea' || (e.localName === 'input' && KINDS.includes(e.type)));
  const active = () => {
    let e = document.activeElement;
    while (e && e.shadowRoot && e.shadowRoot.activeElement) e = e.shadowRoot.activeElement;
    return e;
  };
  // What is written is sent at once when nothing else is left to fill in.
  const last = (e) => {
    const role = (e.getAttribute('role') || '') + ' ' + e.type + ' ' + (e.enterKeyHint || '');
    if (/search|combobox/.test(role) || e.closest('[role="search"]')) return true;
    if (e.localName !== 'input') return false;
    return !e.form || ![...e.form.elements].some((o) => o !== e && writable(o) && !o.value && o.offsetParent);
  };
  // What the keyboard shows of it: its last line; of a password, only its last letter.
  const shown = () => {
    const text = place.isContentEditable ? place.innerText : place.value;
    return place.type === 'password' ? '•'.repeat(Math.max(0, text.length - 1)) + text.slice(-1) : text.trimEnd().split('\n').pop() + text.match(/ *$/)[0];
  };
  const choose = (e) => {
    place = e;
    const label = (e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || e.placeholder || '';
    try { e.setSelectionRange(e.value.length, e.value.length); } catch { /* it has none */ }
    if (e.getBoundingClientRect().bottom > innerHeight * 0.38) e.scrollIntoView({ block: 'start' });
    browser.runtime.sendMessage({
      field: { label: label.trim().split('\n')[0].slice(0, 40), shown: shown(), signs: /password|email|url/.test(e.type), enter: last(e) },
    });
  };

  addEventListener('click', (click) => {
    // No file to send from the Kubb, and these windows are not made for a controller.
    if (click.target.localName === 'input' && /^(file|color)$/.test(click.target.type)) { click.preventDefault(); return; }
    if (!click.isTrusted) return;
    const on = click.composedPath();
    const before = place;
    setTimeout(() => {
      const e = active();
      if (writable(e) && (on.includes(e) || e !== before)) choose(e); else if (!writable(e)) place = null;
    }, 120);
  }, true);

  const write = (text) => {              // null: the last letter goes
    const e = place;
    if (!e || !e.isConnected) return null;
    if (active() !== e) e.focus();
    if (!document.execCommand(text === null ? 'delete' : 'insertText', false, text) && !e.isContentEditable) {
      const all = text === null ? e.value.slice(0, -1) : e.value + text;
      Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set.call(e, all);
      e.dispatchEvent(new Event('input', { bubbles: true }));
    }
    return shown();
  };

  browser.runtime.onMessage.addListener((m) => {
    if ('write' in m) return Promise.resolve(write(m.write));
    if (m.edit && document.hasFocus() && writable(active())) choose(active());
    if (m.leave) {                       // a video over the whole screen
      const full = !!document.fullscreenElement;
      if (full) document.exitFullscreen();
      return Promise.resolve(full);
    }
  });
})();
