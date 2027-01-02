// keyboard.js: maOS's keyboard for a controller, drawn and driven here. One for
// its own fields (keys.js) and for the pages of the Kubb's browser
// (dock/internet-keys.js): the same keys, the same buttons.
// Low, so that what is being filled in stays in sight: three rows of letters;
// what is not a letter has its button, said on the sides.

(function () {
  'use strict';

  var SHEETS = [
    ['azertyuiop', 'qsdfghjklm', "wxcvbn'-.,"],
    ['1234567890', '@#&%$€*+=/', '!?:;."()-_'],
    ['éèêëàâçîïô', 'ùûüöäñœæ`^', '[]{}<>|\\~\'']
  ];
  var ADDRESS = 'wxcvbn@/-.';          // instead of the third: an address, a password
  // Each with its button: a word, or the one of the four (bottom, right, left, top).
  var LEFT = [['upper', 'Maj', 'L1'], ['erase', 'Effacer', 'left']];
  var RIGHT = [['sheet', '123', 'R1'], ['space', 'Espace', 'top'], ['done', 'OK', 'Options']];
  var NEXT = ['123', 'éà', 'abc'];
  var OFFERS = ['L2', 'R3', 'R2'];

  // box: where to draw it. o: signs (an address, a password), upper (starts so),
  // capitals (always so), put(letter), erase(), done(ok), key() (one was pressed);
  // label: what is written is said here too (its field is out of sight, or hides it);
  // take(word): words are offered, given to show().
  window.maosKeyboard = function (box, o) {
    var upper = !!(o.upper || o.capitals), sheet = 0;
    var row = 0, col = 0, keys = [], words = {}, offered = [];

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
    function side(list) {
      var s = el('div', 'keys-side');
      list.forEach(function (w) {
        var four = /^(left|top)$/.test(w[2]), sign = el('i', four ? 'four ' + w[2] : '', four ? '' : w[2]);
        if (four) sign.append(el('s'), el('s'), el('s'), el('s'));
        words[w[0]] = button('keys-word', w[0]);
        words[w[0]].append(sign, el('span', '', w[1]));
        s.append(words[w[0]]);
      });
      return s;
    }
    var top = el('div', 'keys-top'), line = el('div', 'keys-text'), value = el('b'), rows = el('div', 'keys-rows');
    if (o.label !== undefined) {
      line.append(el('span', '', o.label), value);
      top.append(line);
    }
    if (o.take) OFFERS.forEach(function (sign, i) {
      offered.push(button('keys-offer', 'word' + (i + 1)));
      offered[i].append(el('i', '', sign), el('span'));
      top.append(offered[i]);
    });
    for (var y = 0; y < 3; y++) {
      var r = el('div', 'keys-row');
      keys.push([]);
      for (var x = 0; x < 10; x++) { keys[y].push(button('key', y + '-' + x)); r.append(keys[y][x]); }
      rows.append(r);
    }
    var main = el('div', 'keys-main');
    main.append(side(LEFT), rows, side(RIGHT));
    box.replaceChildren(main);
    if (top.firstChild) box.prepend(top);
    offer([]);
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
    function offer(list) {
      offered.forEach(function (b, i) {
        b.lastChild.textContent = list[i] || '';
        b.classList.toggle('none', !list[i]);
      });
    }
    function move(dx, dy) { col = (col + dx + 10) % 10; row = (row + dy + 3) % 3; ring(); }
    function press(k) {
      var n = /^word[123]$/.test(k) ? k[4] - 1 : -1, word = n < 0 ? '' : offered[n] && offered[n].lastChild.textContent;
      if (n >= 0 && !word) return;
      if (o.key) o.key();
      if (k === 'done') { o.done(true); return; }
      if (k === 'upper') upper = !upper;
      else if (k === 'sheet') sheet = (sheet + 1) % SHEETS.length;
      else if (k === 'erase') o.erase();
      else if (k === 'space') o.put(' ');
      else {
        if (word) { offer([]); o.take(word); } else o.put(k);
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
      word: function (w) {             // the menus' (pad.js), and a few more
        switch (w) {
          case 'up': move(0, -1); break;
          case 'down': move(0, 1); break;
          case 'left': move(-1, 0); break;
          case 'right': move(1, 0); break;
          case 'ok': press(keys[row][col].textContent); break;
          case 'prev': press('upper'); break;
          case 'next': press('sheet'); break;
          case 'menu': press('done'); break;
          case 'erase': case 'space': case 'word1': case 'word2': case 'word3': press(w); break;
          case 'back': o.done(false); break;
        }
      },
      show: function (text, list) {
        value.textContent = text;
        line.scrollLeft = 1e6;         // its end, when it is long
        offer(list || []);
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
