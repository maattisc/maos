// cable.js: maOS Admin by cable. The same page as
// the server's, opened where there is no maOS server (GitHub Pages, a file):
// a console plugged into this computer over USB (WebUSB, adb.js; Chrome or
// Edge), no server needed. What it does:
//   - the console's state (model, Android, maOS, kiosk, what is on it);
//   - send games and apps (.mgame, .mapp, or a game file);
//   - link the console to a maOS server (its address and the console's key);
//   - install maOS on a phone, repair it, or remove it (install.js).

import { AdbDevice } from './adb.js';
import { readPackage } from './package.js';
import { HOWTO, readForInstall, installProblem, installSteps, removeSteps } from './install.js';

const PKG = 'com.maos.launcher';
const FILES = '/sdcard/Android/data/com.maos.launcher/files';
const GAME_EXT = ['nes', 'gb', 'gbc', 'gba', 'sfc', 'smc', 'md', 'bin', 'gen', 'sms', 'gg', 'nds', 'z64', 'n64', 'v64', 'rvz', 'iso'];

const plural = (n, one, many) => n + ' ' + (n > 1 ? many : one);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

let app, adb = null, phone = null, busy = false;

// For the tests (tools/ci): a stand-in for the phone, set before start().
const connect = () => (window.maosFakeAdb ? Promise.resolve(window.maosFakeAdb) : AdbDevice.request(() => {}, () => {
  status('Sur le téléphone : toucher « Autoriser ».');
}));

function status(text, bad) {
  const el = document.getElementById('cable-status');
  if (el) { el.textContent = text || ''; el.style.color = bad ? 'var(--danger-text)' : ''; }
}

function toast(text, bad) {
  let t = document.querySelector('.toast');
  if (!t) { t = document.createElement('div'); document.body.appendChild(t); }
  t.className = 'toast' + (bad ? ' bad' : ''); t.textContent = text;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => t.remove(), 4000);
}

const sh = (cmd) => adb.shell(cmd).then((s) => String(s || '').trim());

async function readPhone() {
  const p = {};
  p.model = (await sh('getprop ro.product.marketname')) || (await sh('getprop ro.product.model'));
  p.android = await sh('getprop ro.build.version.release');
  p.maos = (await sh(`dumpsys package ${PKG} | grep -m1 versionName`)).replace(/.*versionName=/, '') || null;
  p.owner = (await sh('dumpsys device_policy | grep -A2 "Device Owner"')).includes(PKG);
  if (p.maos) {
    const list = async (dir) => (await sh(`ls ${FILES}/${dir} 2>/dev/null`)).split(/\s+/).filter(Boolean);
    p.roms = (await list('roms')).filter((f) => !f.startsWith('.'));
    p.apps = (await list('apps')).filter((f) => !f.startsWith('.'));
  }
  return Object.assign(p, await readForInstall(sh));
}

// ------------------------------------------------------------------ Page ----

function render() {
  const head = '<header><svg viewBox="0 0 40 40"><circle cx="20" cy="8" r="6" fill="#36b9e8"/><circle cx="8" cy="20" r="6" fill="#1d2028"/><circle cx="32" cy="20" r="6" fill="#1d2028"/><circle cx="20" cy="32" r="6" fill="#1d2028"/></svg>' +
    '<h1>maOS Admin</h1><span class="host">par câble</span></header>';
  if (!navigator.usb && !window.maosFakeAdb) {
    app.innerHTML = head + '<div class="card block"><p>Cette page s\'ouvre dans <b>Chrome</b> ou <b>Edge</b>, sur un ordinateur.</p>' +
      '<p>Un serveur maOS a sa propre page : <code>https://&lt;serveur&gt;/admin/</code>.</p></div>';
    return;
  }
  if (!adb) {
    app.innerHTML = head + '<div class="card block"><p>Brancher le téléphone à cet ordinateur avec un câble USB.</p>' +
      '<button class="primary wide" id="plug">Connecter</button><p id="cable-status" style="margin-top:12px;min-height:1.45em"></p></div>' +
      '<h2>Activer le débogage USB</h2><div class="card block"><ol style="margin:0">' + HOWTO.map((x) => '<li>' + x + '</li>').join('') + '</ol></div>';
    document.getElementById('plug').onclick = plug;
    return;
  }
  const p = phone;
  let html = head + '<h2>La console</h2><div class="card">' +
    row(p.model || 'Téléphone', 'Android ' + (p.android || '?')) +
    row(p.maos ? 'maOS ' + p.maos : 'maOS n\'est pas installé', p.maos ? 'Mode console ' + (p.owner ? 'activé' : 'désactivé') : '') +
    (p.maos ? row('Contenu', [plural(p.roms.length, 'jeu', 'jeux'), plural(p.apps.length, 'appli', 'applis')].join(' · ')) : '') + '</div>';
  if (!p.maos) {
    const problem = installProblem(p, true);
    html += '<h2>Installer maOS</h2><div class="card block">' +
      (problem ? '<p style="color:var(--danger-text)" id="problem">' + esc(problem) + '</p><button class="wide" id="again2">C\'est fait, vérifier</button>'
        : '<p>Le téléphone devient une console de jeux.</p>' +
          '<label class="check" style="padding:8px 0"><input type="checkbox" id="opt-retro" checked><span><b>Les jeux d\'avant</b> (NES, Game Boy, Super Nintendo, Mega Drive, DS…)</span></label>' +
          '<label class="check" style="padding:8px 0"><input type="checkbox" id="opt-kiosk" checked><span><b>Mode console</b> : le téléphone ne montre que maOS (conseillé)</span></label>' +
          '<button class="primary wide" id="install" style="margin-top:12px">Installer maOS</button>') + '</div>' +
      (problem ? '' : '<p class="muted">Le serveur de la famille se relie après, avec un QR code.</p>');
  } else {
    html += '<h2>Envoyer sur la console</h2><div class="card block">' +
      '<p>Des jeux ou des applis.</p>' +
      '<button class="primary wide" id="send">Choisir des fichiers</button><input type="file" id="send-files" multiple hidden ' +
      'accept=".mgame,.mapp,' + GAME_EXT.map((e) => '.' + e).join(',') + '"><p id="send-log" class="s" style="margin-top:12px"></p></div>' +
      '<h2>Serveur de la famille</h2><div class="card block">' +
      '<p>Dans maOS Admin du serveur : Consoles › Ajouter une console. Puis, sur la console : Paramètres › Serveur › Scanner.</p>' +
      '<details><summary>Avec une clé</summary>' +
      '<input class="field" id="srv-url" placeholder="https://saves.example.org" autocomplete="off" spellcheck="false" style="margin-top:8px">' +
      '<input class="field" id="srv-key" placeholder="Clé de la console" autocomplete="off" spellcheck="false" style="margin-top:8px">' +
      '<button class="wide" id="link" style="margin-top:12px">Relier la console</button></details></div>' +
      '<h2>Maintenance</h2><div class="card block"><p><b>Réparer</b> réinstalle maOS sans rien perdre. <b>Retirer</b> rend un téléphone normal.</p>' +
      '<div class="btns"><button id="repair">Réparer</button><button class="danger" id="remove">Retirer maOS</button></div></div>';
  }
  html += '<div class="btns" style="margin-top:16px"><button class="wide" id="again">Actualiser</button></div><p id="cable-status" class="muted"></p>';
  app.innerHTML = html;
  const on = (id, f) => { const el = document.getElementById(id); if (el) el.onclick = f; };
  on('again', refresh);
  on('send', () => document.getElementById('send-files').click());
  const files = document.getElementById('send-files');
  if (files) files.onchange = () => sendFiles([...files.files]);
  on('link', linkServer);
  on('again2', refresh);
  on('install', () => {
    const v = (id) => document.getElementById(id);
    const kiosk = v('opt-kiosk').checked;
    const problem = installProblem(phone, kiosk);
    if (problem) return toast(problem, true);
    runSteps('Installation de maOS', installSteps(env({ kiosk,
      modules: { retro: v('opt-retro').checked } })),
    'C\'est prêt : la console démarre.');
  });
  on('repair', () => runSteps('Réparation de maOS', installSteps(env({ kiosk: phone.owner,
    modules: (phone.config && phone.config.modules) || { retro: true } })), 'maOS est comme neuf.'));
  on('remove', showRemove);
}

// The install's context (install.js): this phone, the APK and root keeper published beside this page.
const env = (more) => Object.assign({ sh, push: (blob, path) => adb.push(blob, path), phone, apk: 'files/maos.apk',
  keeper: '../tools/magisk-grant/maos-root.sh', ask: (t) => {
    // In the place of "Garder le téléphone branché.": nothing moves.
    const el = document.getElementById('ask');
    if (el) { el.textContent = t || KEEP; el.style.color = t ? 'var(--accent-text)' : ''; el.style.fontWeight = t ? '600' : ''; }
  } }, more);
const KEEP = 'Garder le téléphone branché.';

// Steps one after the other, each ticked; a failure says why, and "Reprendre" goes on from there.
async function runSteps(title, steps, doneText, from = 0) {
  if (!from) {
    app.innerHTML = '<h2>' + esc(title) + '</h2><div class="card block"><p id="ask">' + KEEP + '</p>' +
      '<ol id="steps"></ol><p id="result"></p>' +
      '<div class="btns"><button id="resume" hidden>Reprendre</button><button id="back-console" hidden>Revenir à la console</button></div></div>';
  }
  const list = document.getElementById('steps');
  for (let i = from; i < steps.length; i++) {
    const li = document.createElement('li');
    li.textContent = steps[i][0] + '…';
    list.appendChild(li);
    try {
      await steps[i][1]();
      li.textContent = steps[i][0] + ' ✓';
    } catch (e) {
      li.textContent = steps[i][0] + ' : ' + (e.message || e);
      li.style.color = 'var(--danger-text)';
      const resume = document.getElementById('resume');
      resume.hidden = false;
      resume.onclick = async () => {
        resume.hidden = true;
        li.remove();
        try { if (window.maosFakeAdb == null) adb = await AdbDevice.reconnect(() => {}, () => {}); } catch (err) { /* the step says */ }
        runSteps(title, steps, doneText, i);
      };
      document.getElementById('back-console').hidden = false;
      document.getElementById('back-console').onclick = refresh;
      return;
    }
  }
  document.getElementById('result').innerHTML = '<b>' + esc(doneText) + '</b>' + (phone.online === false
    ? '<br>Dernière étape, sur la console : Paramètres › Wi-Fi.' : '');
  document.getElementById('back-console').hidden = false;
  document.getElementById('back-console').onclick = refresh;
}

function showRemove() {
  app.innerHTML = '<button class="back" id="back">‹ La console</button><h2>Retirer maOS</h2><div class="card block">' +
    '<p>Le téléphone redevient un téléphone normal.</p>' +
    '<label class="check" style="padding:8px 0"><input type="checkbox" id="keep" checked><span>Garder les jeux et les sauvegardes sur le téléphone, pour plus tard</span></label>' +
    '<button class="danger wide" id="go-remove" style="margin-top:12px">Retirer maOS</button></div>';
  document.getElementById('back').onclick = render;
  document.getElementById('go-remove').onclick = () => {
    if (!confirm('Retirer maOS de ce téléphone ?')) return;
    runSteps('Retrait de maOS', removeSteps(env({}), document.getElementById('keep').checked),
      'C\'est fait : le téléphone peut être débranché.');
  };
}

const row = (t, s) => '<div class="row"><div class="main"><div class="t">' + esc(t) + '</div>' + (s ? '<div class="s">' + esc(s) + '</div>' : '') + '</div></div>';

async function plug() {
  if (busy) return;
  busy = true;
  status('Connexion…');
  try {
    adb = await connect();
    phone = await readPhone();
    render();
  } catch (e) {
    adb = null;
    status(/No device selected/.test(String(e)) ? '' : 'Le téléphone ne répond pas : vérifier le câble et le débogage USB.', true);
  } finally {
    busy = false;
  }
}

async function refresh() {
  const again = document.getElementById('again');
  if (again) { again.disabled = true; again.textContent = 'Actualisation…'; }
  try { phone = await readPhone(); render(); } catch (e) { adb = null; render(); status('Le téléphone ne répond plus : le rebrancher.', true); }
}

// Files go where maOS opens them: games to roms/, apps to apps/.
async function sendFiles(list) {
  const log = document.getElementById('send-log');
  const lines = [];
  const say = (t) => { lines.push(t); log.innerHTML = lines.map(esc).join('<br>'); };
  for (const f of list) {
    const ext = (f.name.split('.').pop() || '').toLowerCase();
    let dir = null, name = f.name;
    if (ext === 'mgame' || GAME_EXT.includes(ext)) dir = 'roms';
    else if (ext === 'mapp') dir = 'apps';
    if (!dir) { say(f.name + ' : maOS ne sait pas ouvrir ce fichier'); continue; }
    if (ext === 'mgame' || ext === 'mapp') {
      try { await readPackage(f.name.toLowerCase(), new Uint8Array(await f.arrayBuffer())); name = f.name.toLowerCase(); }
      catch (e) { say(e.message); continue; }
    }
    try {
      say('Envoi de ' + f.name + '…');
      await sh(`mkdir -p ${FILES}/${dir}`);
      await adb.push(f, `${FILES}/${dir}/${name}`);
      lines.pop(); say(f.name + ' : envoyé');
    } catch (e) { lines.pop(); say(f.name + ' : l\'envoi a échoué'); }
  }
  await sh(`am start -n ${PKG}/.MainActivity --ez maos_reload true`);   // maOS reads its games again
  say('C\'est sur la console.');
  phone = await readPhone();
}

async function linkServer() {
  const url = document.getElementById('srv-url').value.trim().replace(/\/+$/, '');
  const key = document.getElementById('srv-key').value.trim();
  if (!/^https:\/\/[A-Za-z0-9.-]+(:\d+)?$/.test(url)) return toast('L\'adresse commence par https://', true);
  if (!/^[\w-]{20,}$/.test(key)) return toast('La clé de la console n\'est pas complète.', true);
  const out = await sh(`am start -n ${PKG}/.MainActivity --es maos_server_url '${url}' --es maos_server_key '${key}'`);
  if (/Error/.test(out)) return toast('La console n\'a pas reçu le serveur.', true);
  toast('Console reliée au serveur.');
  document.getElementById('srv-key').value = '';
}

export function start(root) {
  app = root;
  document.title = 'maOS Admin';
  const nav = document.getElementById('nav');
  if (nav) nav.hidden = true;
  render();
}
