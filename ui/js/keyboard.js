// keyboard.js: maOS's keyboard for a controller, drawn and driven here. One for
// its own fields (keys.js) and for the pages of the Kubb's browser
// (dock/internet-keys.js): the same keys, the same buttons.

(function () {
  'use strict';

  var LETTERS = ['1234567890', 'azertyuiop', 'qsdfghjklm', "wxcvbn'-._", 'éèêëàâçîïô'];
  var ADDRESS = 'wxcvbn@/-.';          // instead of the fourth: an address, a password
  var SIGNS = ['1234567890', '@#&%$€*+=/', '!?:;,"()[]', "{}<>|\\^~`'", 'ùûüöäñœæ-_'];
  var WORDS = [['upper', 'Maj'], ['signs', '#+='], ['space', 'Espace'], ['erase', 'Effacer'], ['done', 'OK']];
  // The last row under the ten columns: the word below each, and where each one goes back up.
  var BELOW = [0, 0, 1, 2, 2, 2, 2, 3, 4, 4], ABOVE = [0, 2, 4, 7, 9];
  var LAST = LETTERS.length;

  // box: where to draw it. o: label, signs (an address, a password), upper (starts so),
  // capitals (always so), put(letter), erase(), done(ok), key() (one was pressed).
  window.maosKeyboard = function (box, o) {
    var upper = !!(o.upper || o.capitals), signs = false;
    var row = 1, col = 0;
    var letters = LETTERS.slice();
    if (o.signs) letters[3] = ADDRESS;

    function el(tag, cls, text) {
      var e = document.createElement(tag);
      if (cls) e.className = cls;
      if (text) e.textContent = text;
      return e;
    }
    var line = el('div', 'keys-text'), value = el('b');
    line.append(el('span', '', o.label), value);
    var keys = [];
    box.replaceChildren(line);
    for (var y = 0; y <= LAST; y++) {
      var r = el('div', 'keys-row');
      keys.push([]);
      for (var x = 0; x < (y === LAST ? WORDS.length : 10); x++) {
        var b = el('button', y === LAST ? 'key word ' + WORDS[x][0] : 'key', y === LAST ? WORDS[x][1] : '');
        b.type = 'button';
        b.tabIndex = -1;
        b.dataset.key = y === LAST ? WORDS[x][0] : y + '-' + x;
        keys[y].push(b);
        r.append(b);
      }
      box.append(r);
    }
    paint();
    box.hidden = false;

    // The same buttons, other letters: the ring stays where it is.
    function paint() {
      var all = signs ? SIGNS : letters;
      for (var y = 0; y < LAST; y++) for (var x = 0; x < 10; x++) keys[y][x].textContent = upper ? all[y][x].toUpperCase() : all[y][x];
      keys[LAST][0].classList.toggle('on', upper);
      keys[LAST][1].classList.toggle('on', signs);
      ring();
    }
    function at() { return keys[row][row === LAST ? BELOW[col] : col]; }
    function ring() {
      var was = box.querySelector('.at');
      if (was) was.classList.remove('at');
      at().classList.add('at');
    }
    function move(dx, dy) {
      if (dy) row = (row + dy + LAST + 1) % (LAST + 1);
      else if (row === LAST) col = ABOVE[(BELOW[col] + dx + WORDS.length) % WORDS.length];
      else col = (col + dx + 10) % 10;
      ring();
    }
    function press(k) {
      if (o.key) o.key();
      if (k === 'done') { o.done(true); return; }
      if (k === 'upper') upper = !upper;
      else if (k === 'signs') signs = !signs;
      else if (k === 'erase') o.erase();
      else if (k === 'space') o.put(' ');
      else {
        o.put(k);
        if (!o.capitals) upper = false;
      }
      paint();
    }
    function pressAt(b) { press(b.dataset.key.indexOf('-') < 0 ? b.dataset.key : b.textContent); }

    // A finger or a mouse: the field keeps the page's focus.
    box.onmousedown = function (e) { e.preventDefault(); };
    box.onclick = function (e) {
      var b = e.target.closest('[data-key]');
      if (!b) return;
      for (var y = 0; y <= LAST; y++) {
        var x = keys[y].indexOf(b);
        if (x >= 0) { row = y; col = y === LAST ? ABOVE[x] : x; }
      }
      pressAt(b);
    };

    function word(w) {                 // the menus' (pad.js), and two more
      switch (w) {
        case 'up': move(0, -1); break;
        case 'down': move(0, 1); break;
        case 'left': move(-1, 0); break;
        case 'right': move(1, 0); break;
        case 'ok': pressAt(at()); break;
        case 'prev': press('upper'); break;
        case 'next': press('signs'); break;
        case 'menu': press('done'); break;
        case 'erase': case 'space': press(w); break;
        case 'back': o.done(false); break;
      }
    }
    return {
      word: word,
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
