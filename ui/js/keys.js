// keys.js: writing with a controller. Android's own keyboard only answers a
// finger, and the TV has none: "ok" on a text field (pad.js) opens this one
// (keyboard.js), over the bottom of the screen. Back closes it, what is written stays.

(function () {
  'use strict';

  var M = window.maos;
  var box = M.$('keys');
  var field = null;                    // the text field being written in
  var board = null;

  function show() { board.show(field.type === 'password' ? window.maosKeyboard.hide(field.value) : field.value); }
  function write(v) {
    if (!field.isConnected) { M.closeKeys(); return; }                    // its page was drawn again
    if (field.maxLength > 0 && v.length > field.maxLength) { M.haptic(30); return; }
    field.value = v;
    field.dispatchEvent(new Event('input', { bubbles: true }));
    show();
  }

  M.isKeysOpen = function () { return !!board; };
  M.keysWord = function (word) { board.word(word); };
  M.openKeys = function (input) {
    M.closeKeys();
    field = input;
    var label = document.querySelector('label[for="' + field.id + '"]');
    var as = field.getAttribute('autocapitalize'), code = field.type === 'password' || as === 'none';
    // The field stays in sight above the keyboard; else what is written is said in it, and a password's last letter.
    if (field.getBoundingClientRect().bottom > innerHeight * 0.7) field.scrollIntoView({ block: 'center', behavior: 'instant' });
    var unseen = field.type === 'password' || field.getBoundingClientRect().bottom > innerHeight * 0.74;
    board = window.maosKeyboard(box, {
      label: unseen ? (label ? label.textContent : '') : undefined,
      signs: code,
      capitals: as === 'characters',
      upper: !code && !field.value,    // a name starts with a capital
      put: function (c) { write(field.value + c); },
      erase: function () { write(field.value.slice(0, -1)); },
      done: function () { M.closeKeys(); },
      key: function () { M.sfx.select(); M.haptic(10); }
    });
    show();
    M.sfx.select();
    M.padSettle(null);
  };
  M.closeKeys = function () {
    if (!board) return;
    board.close();
    var was = field;
    board = field = null;
    M.sfx.back();
    M.padSettle(was.isConnected ? was : null);
  };

  M.addLayer('keys', { isOpen: M.isKeysOpen, back: M.closeKeys, ring: function () { return null; } });   // it has its own ring
})();
