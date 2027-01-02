// keys.js: writing with a controller. Android's own keyboard only answers a
// finger, and the TV has none: "ok" on a text field (pad.js) opens this one,
// over the bottom of the screen. The ring goes from key to key as anywhere;
// back closes it, what is written stays.

(function () {
  'use strict';

  var M = window.maos;
  var $ = M.$;
  var box = $('keys');
  var field = null;                    // the text field being written in
  var after = null;                    // who waits for what is written
  var upper = false, signs = false;

  var LETTERS = ['1234567890', 'azertyuiop', 'qsdfghjklm', "wxcvbn'-._", 'éèêëàâçîïô'];
  var SIGNS = ['1234567890', '@#&%$€*+=/', '!?:;,"()[]', "{}<>|\\^~`'", 'ùûüöäñœæ-_'];
  var WORDS = [['upper', 'Maj'], ['signs', '#+='], ['space', 'Espace'], ['del', 'Effacer'], ['done', 'OK']];

  function rows() { return signs ? SIGNS : LETTERS; }
  function shown(c) { return upper ? c.toUpperCase() : c; }

  function draw() {
    box.innerHTML = '<div class="keys-text"><span id="keys-label"></span><b id="keys-value"></b></div>' +
      rows().map(function (r, y) {
        return '<div class="keys-row">' + r.split('').map(function (c, x) {
          return '<button class="key" data-key="' + y + '-' + x + '"></button>';
        }).join('') + '</div>';
      }).join('') +
      '<div class="keys-row">' + WORDS.map(function (w) {
        return '<button class="key word ' + w[0] + '" data-key="' + w[0] + '">' + w[1] + '</button>';
      }).join('') + '</div>';
    var label = document.querySelector('label[for="' + field.id + '"]');
    $('keys-label').textContent = label ? label.textContent : '';
    paint();
  }
  // The same buttons, other letters: the ring stays where it is.
  function paint() {
    var all = rows();
    Array.prototype.forEach.call(box.querySelectorAll('[data-key*="-"]'), function (b) {
      var at = b.dataset.key.split('-');
      b.textContent = shown(all[at[0]][at[1]]);
    });
    box.querySelector('.upper').classList.toggle('on', upper);
    box.querySelector('.signs').classList.toggle('on', signs);
    var v = field.value;                // a password: only its last letter
    $('keys-value').textContent = field.type === 'password' && v ? new Array(v.length).join('•') + v.slice(-1) : v;
    box.firstChild.scrollLeft = 1e6;    // its end, when it is long
  }

  function write(v) {
    if (field.maxLength > 0 && v.length > field.maxLength) { M.haptic(30); return; }
    field.value = v;
    field.dispatchEvent(new Event('input', { bubbles: true }));
  }
  function capitals() { return field.getAttribute('autocapitalize') === 'characters'; }

  M.isKeysOpen = function () { return !box.hidden; };
  // `done(text, ok)`: once closed, by OK or not.
  M.openKeys = function (input, done) {
    field = input;
    after = done || null;
    signs = false;
    upper = capitals() || (field.type !== 'password' && !field.value && field.autocapitalize !== 'none');   // a name starts with a capital
    draw();
    box.hidden = false;
    M.sfx.select();
    M.padSettle(box.querySelector('[data-key="1-0"]'));
  };
  M.closeKeys = function (ok) {
    if (box.hidden) return;
    box.hidden = true;
    var was = field, done = after;
    field = after = null;
    M.sfx.back();
    if (done) { done(was.value, ok === true); return; }
    M.padSettle(was.isConnected ? was : null);
  };

  M.addLayer('keys', { isOpen: M.isKeysOpen, back: function () { M.closeKeys(); }, ring: function () { return box; } });

  box.addEventListener('click', function (e) {
    var b = e.target.closest('[data-key]');
    if (!b || !field) return;
    if (!field.isConnected) { M.closeKeys(); return; }                    // its page was drawn again
    var k = b.dataset.key;
    if (k === 'done') { M.closeKeys(true); return; }
    M.sfx.select();
    M.haptic(10);
    if (k === 'upper') upper = !upper;
    else if (k === 'signs') signs = !signs;
    else if (k === 'del') write(field.value.slice(0, -1));
    else {
      write(field.value + (k === 'space' ? ' ' : b.textContent));
      if (k !== 'space' && !capitals()) upper = false;
    }
    paint();
  });
})();
