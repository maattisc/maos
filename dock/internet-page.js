// internet-page.js: in every page of the Kubb's browser (internet.py). Says when
// a place to write is chosen, and writes there what came from maOS's keyboard.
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
  const say = (e) => {
    place = e;
    const value = e.isContentEditable ? e.innerText.trim() : e.value;
    const label = (e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || e.placeholder || '';
    browser.runtime.sendMessage({
      field: {
        value: value.includes('\n') ? '' : value, more: value.includes('\n'), password: e.type === 'password',
        label: label.trim().slice(0, 60), enter: last(e),
      },
    });
  };

  addEventListener('click', (click) => {
    if (!click.isTrusted) return;
    const on = click.composedPath();
    const before = place;
    setTimeout(() => {
      const e = active();
      if (writable(e) && (on.includes(e) || e !== before)) say(e); else if (!writable(e)) place = null;
    }, 120);
  }, true);

  const write = (text, more) => {
    const e = place;
    if (!e || !e.isConnected) return false;
    e.focus();
    if (!more) {
      if (e.isContentEditable) getSelection().selectAllChildren(e); else e.select();
    }
    if (document.execCommand(text ? 'insertText' : 'delete', false, text) || e.isContentEditable) return true;
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set.call(e, more ? e.value + text : text);
    e.dispatchEvent(new Event('input', { bubbles: true }));
    return true;
  };

  browser.runtime.onMessage.addListener((m) => {
    if ('write' in m) return Promise.resolve(write(m.write, m.more));
    if (m.edit && document.hasFocus() && writable(active())) say(active());
    if (m.leave) {                       // a video over the whole screen
      const full = !!document.fullscreenElement;
      if (full) document.exitFullscreen();
      return Promise.resolve(full);
    }
  });
})();
