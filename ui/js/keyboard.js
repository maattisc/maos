// keyboard.js: maOS's keyboard for a controller, drawn and driven here. One for
// its own fields (keys.js) and for the pages of the Kubb's browser
// (dock/internet-keys.js): the same keys, the same buttons.
// Low, so that what is being filled in stays in sight: three rows of letters;
// what is not a letter has its button, said at the bottom.

(function () {
  'use strict';

  var SHEETS = [
    ['azertyuiop', 'qsdfghjklm', "wxcvbn'-.,"],
    ['1234567890', '@#&%$€*+=/', '!?:;."()-_'],
    ['éèêëàâçîïô', 'ùûüöäñœæ`^', '[]{}<>|\\~\'']
  ];
  var ADDRESS = 'wxcvbn@/-.';          // instead of the third: an address, a password
  // Each with its button: a word, or the one of the four (bottom, right, left, top).
  var WORDS = [['erase', 'Effacer', 'left'], ['space', 'Espace', 'top'], ['upper', 'Maj', 'L1'], ['sheet', '123', 'R1'], ['done', 'OK', '']];
  var NEXT = ['123', 'éà', 'abc'];

  // box: where to draw it. o: label, signs (an address, a password), upper (starts so),
  // capitals (always so), put(letter), erase(), done(ok), key() (one was pressed).
  window.maosKeyboard = function (box, o) {
    var upper = !!(o.upper || o.capitals), sheet = 0;
    var row = 0, col = 0;

    function el(tag, cls, text) {
      var e = document.createElement(tag);
      if (cls) e.className = cls;
      if (text) e.textContent = text;
      return e;
    }
    function button(cls, name) {
      var b = el('button', cls);
      b.type = 'button';
      b.tabIndex = -1;
      b.dataset.key = name;
      return b;
    }
    var line = el('div', 'keys-text'), value = el('b'), keys = [], words = {};
    line.append(el('span', '', o.label), value);
    box.replaceChildren(line);
    for (var y = 0; y < 3; y++) {
      var r = el('div', 'keys-row');
      keys.push([]);
      for (var x = 0; x < 10; x++) { keys[y].push(button('key', y + '-' + x)); r.append(keys[y][x]); }
      box.append(r);
    }
    var foot = el('div', 'keys-words');
    WORDS.forEach(function (w) {
      var b = words[w[0]] = button('keys-word ' + w[0], w[0]), sign = el('i', /^(left|top)$/.test(w[2]) ? 'four ' + w[2] : '');
      if (/^(left|top)$/.test(w[2])) sign.append(el('s'), el('s'), el('s'), el('s')); else sign.textContent = w[2] || 'Options';
      b.append(sign, el('span', '', w[1]));
      foot.append(b);
    });
    box.append(foot);
    paint();
    box.hidden = false;

    // The same keys, other letters: the ring stays where it is.
    function paint() {
      for (var y = 0; y < 3; y++) for (var x = 0; x < 10; x++) {
        var c = (o.signs && !sheet && y === 2 ? ADDRESS : SHEETS[sheet][y])[x];
        keys[y][x].textContent = upper ? c.toUpperCase() : c;
      }
      words.upper.classList.toggle('on', upper);
      words.sheet.lastChild.textContent = NEXT[sheet];
      ring();
    }
    function ring() {
      var was = box.querySelector('.at');
      if (was) was.classList.remove('at');
      keys[row][col].classList.add('at');
    }
    function move(dx, dy) { col = (col + dx + 10) % 10; row = (row + dy + 3) % 3; ring(); }
    function press(k) {
      if (o.key) o.key();
      if (k === 'done') { o.done(true); return; }
      if (k === 'upper') upper = !upper;
      else if (k === 'sheet') sheet = (sheet + 1) % SHEETS.length;
      else if (k === 'erase') o.erase();
      else if (k === 'space') o.put(' ');
      else {
        o.put(k);
        if (!o.capitals) upper = false;
      }
      paint();
    }

    // A finger or a mouse: the field keeps the page's focus.
    box.onmousedown = function (e) { e.preventDefault(); };
    box.onclick = function (e) {
      var b = e.target.closest('[data-key]');
      if (!b) return;
      for (var y = 0; y < 3; y++) if (keys[y].indexOf(b) >= 0) { row = y; col = keys[y].indexOf(b); press(b.textContent); return; }
      press(b.dataset.key);
    };

    return {
      word: function (w) {             // the menus' (pad.js), and two more
        switch (w) {
          case 'up': move(0, -1); break;
          case 'down': move(0, 1); break;
          case 'left': move(-1, 0); break;
          case 'right': move(1, 0); break;
          case 'ok': press(keys[row][col].textContent); break;
          case 'prev': press('upper'); break;
          case 'next': press('sheet'); break;
          case 'menu': press('done'); break;
          case 'erase': case 'space': press(w); break;
          case 'back': o.done(false); break;
        }
      },
      show: function (text) {
        value.textContent = text;
        line.scrollLeft = 1e6;         // its end, when it is long
      },
      close: function () {
        box.hidden = true;
        box.onclick = box.onmousedown = null;
        box.replaceChildren();
      }
    };
  };
  // A password: only its last letter.
  window.maosKeyboard.hide = function (v) { return v ? new Array(v.length).join('•') + v.slice(-1) : v; };
})();
