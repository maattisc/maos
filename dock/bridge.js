// maOS on the Dock: the bridge the interface expects (window.MaOS), given by
// the Dock's shell (dock/maos-dock.py, docs/DOCKED.md). Loaded before the
// interface's own scripts. Each method is a synchronous request to the shell,
// as Android's bridge is synchronous; the shell answers it, or asks the
// console. The shell's events come by one stream and call the page's
// window.maos... functions, as Android's shell does.
(function () {
  'use strict';
  var key = window.maosKey;

  function call(method, args) {
    var x = new XMLHttpRequest();
    try {
      x.open('POST', '/bridge', false);
      x.setRequestHeader('Content-Type', 'application/json');
      x.send(JSON.stringify({ key: key, method: method, args: args }));
      var r = JSON.parse(x.responseText);
      if (r.error) console.warn('maOS bridge: ' + method + ': ' + r.error);
      return r.value === undefined ? null : r.value;
    } catch (e) {
      return null;
    }
  }

  var list = { methods: {} };
  try {
    var x = new XMLHttpRequest();
    x.open('GET', '/dock/bridge.json', false);
    x.send();
    list = JSON.parse(x.responseText);
  } catch (e) { /* no bridge: the interface runs as in a browser */ }

  var bridge = {};
  Object.keys(list.methods).forEach(function (m) {
    bridge[m] = function () { return call(m, Array.prototype.slice.call(arguments)); };
  });
  window.MaOS = bridge;
  // An app carried in its package: its own origin, as on the console
  // (https://<id>.apps.maos.invalid/), here http://<id>.apps.localhost:<port>/
  // (Chromium keeps *.localhost on this machine); the shell serves it there.
  window.maosAppOrigin = function (id) { return 'http://' + id + '.apps.localhost:' + location.port; };

  var events = new EventSource('/events?run=' + window.maosRun);   // of an earlier start: told to load again
  events.onmessage = function (e) {
    var d;
    try { d = JSON.parse(e.data); } catch (err) { return; }
    if (d.name === '__reload') { location.reload(); return; }   // the console came, left, or changed
    var f = window[d.name];
    if (typeof f === 'function') f.apply(null, d.args || []);
  };
})();
