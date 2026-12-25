// dock-test.mjs: maOS on the Dock, on a PC (docs/DOCKED.md, step 3).
//   node tools/ci/dock-test.mjs                  # the console: tools/ci/dock-fake-console.py
//   node tools/ci/dock-test.mjs --console java   # the console's real link (android DockLink.java)
// Starts the Dock's shell (dock/maos-dock.py) and a made-up console
// (tools/ci/dock-fake-console.py), then opens the Dock's page in Chromium as
// its kiosk would, and checks:
// - before the console: the waiting page;
// - the console's interface shows, with the console's profiles (its
//   storage), the Dock's place and version, and no error;
// - calls reach the console with the console's key slot, never the page's key;
// - a change of storage goes back to the console;
// - the console's controller (maosPad) reaches the page; its screen's events do not;
// - another page (not the kiosk's name) cannot use the bridge;
// - a console with the wrong key is refused;
// - when the console leaves, the waiting page comes back.
import { spawn, execFileSync } from 'node:child_process';
import { createHmac, createHash } from 'node:crypto';
import net from 'node:net';
import http from 'node:http';
import { mkdtempSync, mkdirSync, copyFileSync, writeFileSync, readFileSync, readdirSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const work = mkdtempSync(join(tmpdir(), 'maos-dock-'));
const keyFile = join(work, 'link.key');
writeFileSync(keyFile, 'a3'.repeat(32) + '\n');
const LINK = 18472, PAGE = 18480, URL = `http://127.0.0.1:${PAGE}/`;
const JAVA = process.argv.includes('java');
// The console's real link, built with org.json (the Android one has the same API).
let javaCp = '';
if (JAVA) {
  // JSON_JAR: one already there (no network); else from Maven Central.
  const jar = process.env.JSON_JAR || join(work, 'json.jar');
  if (!process.env.JSON_JAR) {
    execFileSync('curl', ['-sSfL', '--retry', '4', '--retry-all-errors', '-o', jar, 'https://repo1.maven.org/maven2/org/json/json/20240303/json-20240303.jar']);
  }
  const out = join(work, 'classes');
  execFileSync('javac', ['-cp', jar, '-d', out, 'android/src/com/maos/launcher/DockLink.java',
    'tools/ci/java/com/maos/launcher/DockLinkProbe.java'], { cwd: root, stdio: 'inherit' });
  javaCp = `${out}:${jar}`;
}
// The console: the Python one, or the real link in Java.
function console_(log, wrongKey, name) {
  if (!JAVA) {
    return start(['tools/ci/dock-fake-console.py', '--key-file', keyFile, '--link', `127.0.0.1:${LINK}`, '--log', log].concat(wrongKey ? ['--wrong-key'] : []), name);
  }
  let kf = keyFile;
  if (wrongKey) { kf = join(work, 'wrong.key'); writeFileSync(kf, 'b4'.repeat(32) + '\n'); }
  const p = spawn('java', ['-cp', javaCp, 'com.maos.launcher.DockLinkProbe', kf, '127.0.0.1', String(LINK), log],
    { cwd: root, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, PROBE_GAMES: games } });
  p.out = '';
  p.stdout.on('data', (d) => { p.out += d; process.stdout.write(`[${name}] ${d}`); });
  p.stderr.on('data', (d) => { if (!String(d).startsWith('Picked up')) process.stdout.write(`[${name}!] ${d}`); });
  procs.push(p);
  return p;
}
let failed = 0, checked = 0;
function check(ok, what) { checked++; if (!ok) { failed++; console.log('FAIL ' + what); } else console.log('ok   ' + what); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const procs = [];
function start(args, name, env) {
  const p = spawn('python3', args, { cwd: root, stdio: ['pipe', 'pipe', 'pipe'], env: env ? { ...process.env, ...env } : process.env });
  p.stdout.on('data', (d) => process.stdout.write(`[${name}] ${d}`));
  p.stderr.on('data', (d) => process.stdout.write(`[${name}!] ${d}`));
  procs.push(p);
  return p;
}
async function until(fn, ms, what) {
  const end = Date.now() + ms;
  while (Date.now() < end) { if (await fn()) return true; await sleep(200); }
  console.log('timed out: ' + what);
  return false;
}
function logged(file) {
  if (!existsSync(file)) return [];
  return readFileSync(file, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l));
}

// The console updates an older Dock (its shell), which starts again and links.
if (JAVA) {
  const old = join(work, 'old-dock');
  mkdirSync(old);
  const SHELL = readdirSync(join(root, 'dock')).filter((f) => /^[a-z0-9][a-z0-9.-]*\.(py|js|json|service)$/.test(f));   // as the Dock accepts them
  for (const f of SHELL) copyFileSync(join(root, 'dock', f), join(old, f));
  writeFileSync(join(old, 'maos-dock.py'), readFileSync(join(old, 'maos-dock.py'), 'utf8').replace(/^VERSION = "[0-9.]+"/m, 'VERSION = "0.0.1"'));
  const args = [join(old, 'maos-dock.py'), '--key-file', keyFile, '--link', `127.0.0.1:${LINK + 10}`, '--page', String(PAGE + 10)];
  let oldDock = start(args, 'old dock');
  const exited = new Promise((r) => oldDock.on('exit', (code) => r(code)));
  await sleep(500);
  const upd = spawn('java', ['-cp', javaCp, 'com.maos.launcher.DockLinkProbe', keyFile, '127.0.0.1', String(LINK + 10), join(work, 'update.jsonl')], { cwd: root, stdio: ['pipe', 'pipe', 'pipe'] });
  upd.out = '';
  upd.stdout.on('data', (d) => { upd.out += d; process.stdout.write(`[updating] ${d}`); });
  procs.push(upd);
  const code = await Promise.race([exited, sleep(20000).then(() => 'timeout')]);
  check(code === 3, 'an older Dock takes the console\'s shell and starts again (exit ' + code + ')');
  check(SHELL.every((f) => readFileSync(join(old, f), 'utf8') === readFileSync(join(root, 'dock', f), 'utf8')), "the Dock's files are the console's now");
  oldDock = start(args, 'old dock');                // its service starts it again
  await until(async () => /^linked/m.test(upd.out), 20000, 'the link after the update');
  check(/^linked/m.test(upd.out) && (upd.out.match(/starts again/g) || []).length === 1, 'then the console links to it, without updating it twice');
  upd.kill();
  oldDock.kill();
}

// A game on the TV (with DockLink.java): the console's games folder, with a
// game made for the test and the pinned core for the Dock (CORES_DIR: a
// folder that holds its zip already; else from the pinned release).
const games = join(work, 'games');
const run = join(work, 'run');
const cache = join(work, 'cache');
let gameReady = false;
mkdirSync(run);
if (JAVA) {
  mkdirSync(join(games, 'roms'), { recursive: true });
  execFileSync('python3', ['tools/ci/make-test-nes.py', join(games, 'roms', 'test.nes')], { cwd: root });
  const pinned = JSON.parse(readFileSync(join(root, 'tools/cores/cores.json'), 'utf8'));
  const f = pinned.cores.fceumm.files['x86_64-linux'];
  const zip = join(games, f.file);
  if (process.env.CORES_DIR && existsSync(join(process.env.CORES_DIR, f.file))) copyFileSync(join(process.env.CORES_DIR, f.file), zip);
  else execFileSync('curl', ['-sSfL', '--retry', '4', '-o', zip, `https://github.com/${pinned.repo}/releases/download/${pinned.release}/${f.file}`]);
  gameReady = true;
  // An app carried in its package, on the console (AppPackages): a page, and a file bigger than a chunk.
  const web = join(games, 'apps/test-app/web');
  mkdirSync(web, { recursive: true });
  writeFileSync(join(games, 'apps/test-app/app.json'), JSON.stringify({ format: 1, id: 'test-app', name: 'Appli test', start: 'index.html', pad: 'game', profiles: true }));
  writeFileSync(join(web, 'index.html'), '<!doctype html><title>app</title><body>Bonjour de l\'appli<script>'
    + 'window.got = []; addEventListener("message", (e) => window.got.push(e.data));'
    + 'parent.postMessage({ maos: "ready" }, "*");</script>');
  writeFileSync(join(web, 'big.bin'), Buffer.alloc(3 * 1024 * 1024 + 17, 7));
}
mkdirSync(join(work, 'home/dock'), { recursive: true });
writeFileSync(join(work, 'home/dock/dock-only'), '');      // the screen that waits for the console (alone: dock-alone-test.mjs)
const dock = start(['dock/maos-dock.py', '--key-file', keyFile, '--link', `127.0.0.1:${LINK}`, '--page', String(PAGE)], 'dock',
  { HOME: join(work, 'home'), XDG_RUNTIME_DIR: run, XDG_CACHE_HOME: cache, SDL_VIDEODRIVER: 'dummy', SDL_AUDIODRIVER: 'dummy', MAOS_PLAY_ARGS: '--window' });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await until(async () => { try { return (await fetch(URL + 'state')).ok; } catch { return false; } }, 10000, 'the Dock starts');
  await page.goto(URL);
  check((await page.textContent('body')).includes('En attente de la console'), 'before the console: the waiting page');

  // The wrong key first: refused, and the page still waits.
  const wrongLog = join(work, 'wrong.jsonl');
  const wrong = console_(wrongLog, true, 'wrong');
  if (JAVA) {
    await until(async () => /refused/.test(wrong.out), 10000, 'the refusal');
    check(/refused/.test(wrong.out) && !/linked/.test(wrong.out), 'a console with the wrong key is refused');
    wrong.kill();
  } else {
    await new Promise((r) => wrong.on('exit', r));
    check(logged(wrongLog).some((m) => m.refused), 'a console with the wrong key is refused');
  }

  // A shell the Dock must refuse, even from a console with the key: a file
  // outside its folder, or a program that does not even read.
  const key = Buffer.from(readFileSync(keyFile, 'utf8').trim(), 'hex');
  const mac = (text) => createHmac('sha256', key).update(text).digest('hex');
  const zipOf = (files) => execFileSync('python3', ['-c',
    'import io,json,sys,zipfile,base64\nb=io.BytesIO()\nz=zipfile.ZipFile(b,"w")\n' +
    'for n,t in json.loads(sys.argv[1]).items(): z.writestr(n,t)\nz.close()\nprint(base64.b64encode(b.getvalue()).decode())',
    JSON.stringify(files)]).toString().trim();
  async function offer(zip) {
    const sock = net.connect(LINK, '127.0.0.1');
    const lines = [];
    let buf = '';
    sock.on('data', (d) => { buf += d; let i; while ((i = buf.indexOf('\n')) >= 0) { lines.push(JSON.parse(buf.slice(0, i))); buf = buf.slice(i + 1); } });
    await until(async () => lines.length >= 1, 5000, 'the hello');
    const n1 = lines[0].nonce, n2 = 'f00d'.repeat(8);
    sock.write(JSON.stringify({ t: 'hello', v: 1, nonce: n2, proof: mac(`console ${n1} ${n2}`), update: true }) + '\n');
    await until(async () => lines.length >= 2, 5000, 'the ok');
    const data = Buffer.from(zip, 'base64');
    sock.write(JSON.stringify({ t: 'shell', version: '9.9.9', zip, sha256: createHash('sha256').update(data).digest('hex') }) + '\n');
    await until(async () => lines.length >= 3, 5000, 'the answer');
    sock.destroy();
    return lines[2] || {};
  }
  const outside = await offer(zipOf({ 'maos-dock.py': 'print(1)\n', '../evil.py': 'x' }));
  const broken = await offer(zipOf({ 'maos-dock.py': 'def (:\n' }));
  check(outside.t === 'refused' && broken.t === 'refused' && dock.exitCode === null && !existsSync(join(root, 'evil.py')),
    'the Dock refuses a shell with a file outside its folder, or one that does not read, and goes on');
  check(readFileSync(join(root, 'dock/maos-dock.py'), 'utf8').includes('def update('), "the Dock's own files are untouched");

  const callsLog = join(work, 'calls.jsonl');
  const consoleP = console_(callsLog, false, 'console');
  await until(async () => (await page.$('#home')) !== null, 15000, 'the interface comes');
  await until(async () => page.evaluate(() => !!(window.maos && window.maos.place)), 10000, 'the interface starts');
  await sleep(2500);                                   // the boot animation ends, ready() is called
  const info = await page.evaluate(() => ({
    place: window.maos.place, files: window.maos.FILES,
    text: document.body.innerText, key: window.maosKey,
  }));
  check(info.place === 'dock', 'the interface knows it is on the Dock');
  check(info.files === `http://127.0.0.1:${PAGE}/files/`, "the console's files are asked through the Dock");
  check(info.text.includes('Lola'), "the console's profile is shown (its storage)");
  check(!logged(callsLog).some((m) => m.method === 'setStorage' && String(m.args[2]).includes('Joueur 1')), 'a console slow to answer keeps its profiles');
  await page.screenshot({ path: join(work, 'dock-home.png') });

  // The hand's rows are not on the TV: Diffusion, sleep, brightness, power, maintenance.
  const hidden = await page.evaluate(() => {
    const M = window.maos;
    const home = document.body.innerText;
    M.openSettings('screen');
    const screen = document.getElementById('settings').innerText;
    M.openSettings('system');
    const system = document.getElementById('settings').innerText;
    return { diffusion: home.includes('Diffusion'), sleep: !!document.getElementById('dock-sleep'),
      brightness: screen.includes('Luminosité'), autoSleep: /Veille/.test(screen),
      power: system.includes('Éteindre'), docked: !document.getElementById('docked').hidden };
  });
  check(!hidden.diffusion && !hidden.sleep, 'the TV has no Diffusion and no sleep button');
  check(!hidden.brightness && !hidden.autoSleep && !hidden.power, "the TV's settings have no brightness, sleep or power");
  check(!hidden.docked, 'the TV never shows "Diffusion"');
  await page.keyboard.press('Escape');
  await page.evaluate(() => window.maosBack && window.maosBack());

  const calls = logged(callsLog).filter((m) => m.t === 'call');
  const methods = new Set(calls.map((m) => m.method));
  for (const m of ['getStorage', 'listGames', 'getBattery']) check(methods.has(m), `the console is asked ${m}`);
  check(!methods.has('getPlace') && !methods.has('getShellVersion') && !methods.has('ready'), "the screen's methods are answered by the Dock");
  check(!methods.has('powerOptions') && !methods.has('getCastDisplay'), "the hand's methods never reach the console");
  check(!JSON.stringify(calls).includes(info.key), "the page's key never goes to the console");
  check(calls.filter((m) => m.method === 'getStorage').every((m) => m.args[0] === (JAVA ? 'console-own-key' : '')),
    JAVA ? 'the console puts its own key in the key\'s place' : "the key's place is left for the console's own");
  if (JAVA) check(/power from the link: null/.test(consoleP.out) && !methods.has('power'), "the console refuses the Dock what is not the console's (power)");

  // A setting changed on the Dock goes back to the console.
  await page.evaluate(() => window.MaOS.setStorage(window.maosKey, 'maos.test', JSON.stringify(42)));
  await sleep(300);
  check(logged(callsLog).some((m) => m.method === 'setStorage' && m.args[1] === 'maos.test' && m.args[2] === '42'), 'a change of storage goes back to the console');

  // The Dock's page takes the controller (a game): the console is told.
  await page.evaluate(() => window.MaOS.setAppPad(window.maosKey, 'game'));
  await sleep(300);
  check(logged(callsLog).some((m) => (m.t === 'pad' && m.mode === 'game') || (m.method === 'pad' && m.args[0] === 'game')), 'the console is told which buttons the Dock wants');
  await page.evaluate(() => window.MaOS.setAppPad(window.maosKey, ''));
  check(await page.evaluate(() => window.MaOS.power(window.maosKey, 'off')) === false, "the hand's methods get a still answer on the Dock");

  // The console's controllers are known before any of their buttons.
  await until(async () => page.evaluate(() => JSON.parse(window.MaOS.listControllers()).players.length > 0), 5000, "the console's controllers");
  const seats = await page.evaluate(() => JSON.parse(window.MaOS.listControllers()).players);
  check(seats.length === 1 && seats[0].where === 'console' && seats[0].player === 1 && seats[0].own, "the console's own controller is player 1, without a button pressed");
  // The console's controller reaches the page; its screen's events stay away.
  await page.evaluate(() => {
    window.__got = [];
    const pad = window.maosPad;
    window.maosPad = function (w) { window.__got.push('pad:' + w); if (pad) pad(w); };
    window.maosScreenOff = function () { window.__got.push('screen-off'); };
  });
  consoleP.stdin.write('maosScreenOff []\n');
  consoleP.stdin.write('maosPad ["right"]\n');
  await until(async () => (await page.evaluate(() => window.__got.length)) > 0, 5000, 'the pad event');
  await sleep(300);
  const got = await page.evaluate(() => window.__got);
  check(got.includes('pad:right'), "the console's controller reaches the page");
  check(!got.includes('screen-off'), "the console's screen events stay on the console");

  // Another name for 127.0.0.1 cannot use the bridge.
  const other = await new Promise((resolve) => {
    const body = JSON.stringify({ key: info.key, method: 'listGames', args: [] });
    const req = http.request({ host: '127.0.0.1', port: PAGE, path: '/bridge', method: 'POST',
      headers: { Host: 'evil.example:' + PAGE, 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) } },
    (res) => { res.resume(); resolve(res.statusCode); });
    req.on('error', () => resolve(0));
    req.end(body);
  });
  check(other === 403, 'the bridge answers the kiosk only (its name)');
  const noKey = await fetch(`${URL}bridge`, { method: 'POST', body: JSON.stringify({ key: 'x', method: 'listGames', args: [] }) }).then((r) => r.status);
  check(noKey === 403, 'the bridge needs the page key');
  const state = await fetch(URL + 'state').then((r) => r.json());
  check(state.calls && state.calls.calls > 0 && typeof state.calls.median_ms === 'number',
    "the Dock tells a call's time (" + JSON.stringify(state.calls) + ')');

  check(errors.length === 0, 'no error in the page' + (errors.length ? ': ' + errors.join(' | ') : ''));

  if (gameReady) {
    // A game on the TV: the console gives it, the controller plays it, Home
    // pauses it, the TV's menu saves and quits, the saves go back to the console.
    await page.evaluate(() => {
      window.gameStates = [];
      const f = window.maosDockGame;
      window.maosDockGame = (j) => { window.gameStates.push(JSON.parse(j).state); f(j); };
    });
    const started = await page.evaluate(() => window.MaOS.playGame(window.maosKey, 'fceumm', 'test.nes', 'p-lola', 'Le test'));
    check(started === 'ok', 'a game starts on the TV');
    await until(async () => page.evaluate(() => window.gameStates.includes('playing')), 30000, 'the game plays');
    const loading = await page.evaluate(() => window.gameStates[0]);
    check(loading === 'loading' && await page.evaluate(() => window.gameStates.includes('playing')), 'the TV prepares it, then it plays');
    check(logged(callsLog).some((m) => m.method === 'pad' && m.args[0] === 'game'), 'the game has every button of the console');
    consoleP.stdin.write('maosAppPad ["g8", "east", true]\n');
    await sleep(600);
    consoleP.stdin.write('maosPad ["home"]\n');
    await until(async () => page.isVisible('#dockgame-menu'), 10000, 'the pause menu');
    check(await page.isVisible('#dockgame-menu') && (await page.textContent('#dockgame-menu')).includes('Quitter le jeu'), "Home: the TV's pause menu, the console's choices");
    check(logged(callsLog).some((m) => m.method === 'pad' && m.args[0] === ''), 'paused: the menu has the controller');
    await until(async () => page.evaluate(() => document.getElementById('dockgame-frame').naturalWidth > 0), 5000, 'the frozen game');
    check(await page.evaluate(() => document.getElementById('dockgame-frame').naturalWidth === 256), 'the game stays behind the menu, frozen (its picture)');
    check(await page.evaluate(() => getComputedStyle(document.querySelector('.dockgame-card')).backgroundColor === 'rgb(244, 245, 248)'
      && getComputedStyle(document.querySelector('.dockgame-btn.main')).backgroundColor === 'rgb(54, 185, 232)'), "the menu is drawn as the console's (its card, its colours)");
    await page.screenshot({ path: join(work, 'dock-pause-menu.png') });
    await page.click('[data-game="save"]');
    await until(async () => page.isVisible('#dockgame-saved'), 10000, 'the save');
    await page.screenshot({ path: join(work, 'dock-pause.png') });
    check(existsSync(join(games, 'saves/p-lola/test.state')), "the pause menu's save is the console's (its saves folder)");
    check(await page.isVisible('#dockgame-reload'), '"Reprendre la sauvegarde" then shows');
    await page.click('[data-game="quit"]');
    await until(async () => page.evaluate(() => window.gameStates.includes('ended')), 15000, 'the end of the game');
    await sleep(500);
    const srm = existsSync(join(games, 'saves/p-lola/test.srm')) ? readFileSync(join(games, 'saves/p-lola/test.srm')) : Buffer.alloc(0);
    check(srm.length === 8192 && srm[0] === 0x5a, "the game's own save goes back to the console");
    check(srm[1] === 1, "the console's button reached the game");
    check(await page.evaluate(() => document.getElementById('dockgame').hidden), 'the game ended: the TV is back on maOS');
    check(readdirSync(run).filter((n) => n.startsWith('maos-game-')).length === 0, 'the Dock keeps nothing of the game');
    check(readdirSync(join(cache, 'maos-dock/cores')).some((n) => n.startsWith('fceumm-')), "the core is kept on the Dock (nobody's)");
    const bad = await page.evaluate(() => window.MaOS.playGame(window.maosKey, 'fceumm', '../x.nes', 'p-lola', 'x'));
    check(bad === 'no-rom', 'a name that leaves the folder is refused');
  }

  if (JAVA) {
    // An app carried in its package, opened on the TV: the Dock serves it from
    // the console, at its own origin; the console's controller reaches it.
    await page.evaluate(() => { const M = window.maos; M.openApp(M.CATALOG.find((a) => a.id === 'test-app'), document.body); });
    const appOrigin = `http://test-app.apps.localhost:${PAGE}`;
    let frame = null;
    await until(async () => { frame = page.frames().find((f) => f.url().startsWith(appOrigin)); return !!frame && (await frame.evaluate(() => document.readyState)) === 'complete'; }, 15000, 'the app');
    check(frame && (await frame.textContent('body')).includes("Bonjour de l'appli"), "an app carried in its package opens on the TV, from the console");
    consoleP.stdin.write('maosAppPad ["g8", "south", true]\n');
    await until(async () => frame.evaluate(() => window.got.some((m) => m.maos === 'pad')), 5000, 'the button in the app');
    check(await frame.evaluate(() => window.got.some((m) => m.maos === 'pad' && m.button === 'south' && m.pressed)), "the console's controller reaches the app");
    check(await frame.evaluate(() => window.got.some((m) => m.maos === 'pads')), 'the app is told how many controllers there are');
    const told = await frame.evaluate(() => window.got.filter((m) => m.maos === 'players').pop());
    check(told && told.players.length > 0 && told.players.every((p) => p.name && /^#[0-9a-f]{6}$/.test(p.color) && Object.keys(p).length === 2), "an app that asks is told the console's players, names and colours only");
    const big = await frame.evaluate(() => fetch('big.bin').then((r) => r.arrayBuffer()).then((b) => b.byteLength));
    check(big === 3 * 1024 * 1024 + 17, "an app's file bigger than a chunk comes whole");
    const apart = await frame.evaluate(async (port) => {
      let key = 'none';
      try { key = String(window.parent.maosKey); } catch { key = 'apart'; }
      const bridge = await fetch('/bridge', { method: 'POST', body: '{}' }).then((r) => r.status);
      let other = 'blocked';
      try { await fetch(`http://127.0.0.1:${port}/state`); other = 'reached'; } catch { other = 'blocked'; }
      return [key, bridge, other];
    }, PAGE);
    check(apart[0] === 'apart' && apart[1] === 403 && apart[2] === 'blocked', "the app reaches neither the interface's key nor the bridge (" + apart.join(', ') + ')');
    const ask = (path, host) => new Promise((resolve) => {
      http.get({ host: '127.0.0.1', port: PAGE, path, headers: { Host: host } }, (res) => { res.resume(); resolve(res.statusCode); }).on('error', () => resolve(0));
    });
    const host = `test-app.apps.localhost:${PAGE}`;
    check(await ask('/../app.json', host) === 404 && await ask('/%2e%2e/app.json', host) === 404 && await ask('/index.html', `nope.apps.localhost:${PAGE}`) === 404,
      'a file outside its folder, or another app, is refused');
    await page.evaluate(() => window.maos.closeApp());
  }

  // The console leaves: the waiting page comes back.
  consoleP.kill();
  await until(async () => { try { return (await page.textContent('body')).includes('En attente de la console'); } catch { return false; } }, 10000, 'the waiting page');
  check((await page.textContent('body')).includes('En attente de la console'), 'the console left: the waiting page again');

  // In hand: the console's own page while it is on the Dock ("Diffusion").
  const hand = await browser.newPage({ viewport: { width: 900, height: 420 } });
  const handErrors = [];
  hand.on('pageerror', (e) => handErrors.push(String(e)));
  await hand.addInitScript(() => {
    window.calls = [];
    const answers = { getPlace: 'hand', isDocked: false, getBattery: '{"level":80,"charging":true}',
      getStorage: '{}', listGames: '[]', listApps: '[]', getConfig: '', getUpdateStatus: '{}',
      powerOptions: '{"screen":true,"reboot":true,"off":true}' };
    window.MaOS = new Proxy({}, { get: (t, name) => (...args) => {
      window.calls.push([name].concat(args));
      if (name === 'getDockState') return window.dockState || '';
      return name in answers ? answers[name] : (name.startsWith('is') ? false : '');
    } });
    window.maosKey = 'hand-key';
  });
  await hand.goto('file://' + join(root, 'ui/index.html'));
  await sleep(800);
  check(await hand.evaluate(() => document.getElementById('docked').hidden), 'in hand, not docked: no "Diffusion"');

  // A notification's button, with the controller: the ring goes to it, OK presses it.
  await sleep(1800);   // the start screen goes first
  const toast = await hand.evaluate(async () => {
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    window.maosPad('right');                       // the controller in use
    window.maos.showToast('<span>Test</span><button class="toast-btn" id="toast-test" onclick="window.pressed = (window.pressed || 0) + 1">Oui</button>');
    await wait(100);
    const ringed = document.getElementById('toast-test').classList.contains('pad-focus');
    window.maosPad('ok');
    await wait(100);
    window.maos.showToast('<span>Test</span><button class="toast-btn" id="toast-test">Oui</button>');
    await wait(100);
    window.maosPad('back');
    await wait(100);
    return { ringed, pressed: window.pressed === 1, closed: document.getElementById('toast').hidden,
      back: !!document.querySelector('#home .pad-focus') };
  });
  check(toast.ringed && toast.pressed, "the controller reaches a notification's button and presses it");
  check(toast.closed && toast.back, 'back closes the notification, the ring goes back to the page');
  // An app open in hand: closed on the way, or it would play on under the black page.
  await hand.evaluate(() => window.maos.openApp({ id: 'x', name: 'X', open: 'url', url: 'about:blank#app', carried: true }, document.body));
  await sleep(700);
  const wasOpen = await hand.evaluate(() => window.maos.isAppOpen());
  await hand.evaluate(() => window.maosDocked(true));
  await sleep(700);
  check(wasOpen && await hand.evaluate(() => !window.maos.isAppOpen() && document.getElementById('app-frame').src === 'about:blank'
    && document.getElementById('app-view').hidden), 'docked: the app open in hand is closed');
  check(await hand.isVisible('#docked'), 'docked: the console shows "Diffusion"');
  await hand.screenshot({ path: join(work, 'hand-docked.png') });
  await sleep(5500);
  check(!(await hand.isVisible('#docked-leave')), 'docked: the console goes black after 5 s');
  check(await hand.evaluate(() => window.calls.some((c) => c[0] === 'setBrightness' && c[2] === 0.02)), 'docked: the console dims its screen');
  await hand.mouse.click(450, 210);
  check(!(await hand.evaluate(() => window.calls.some((c) => c[0] === 'leaveDock'))), 'black: a first touch stops nothing');
  await hand.click('#docked-leave');
  check(await hand.evaluate(() => window.calls.some((c) => c[0] === 'leaveDock' && c[1] === 'hand-key')), '"Arrêter" leaves the Dock');
  // Then the Diffusion page brings it back.
  await hand.evaluate(() => { document.getElementById('docked').hidden = true; window.dockState = 'held'; window.maos.openCast(); });
  await hand.click('#cast-content [data-action="dock"]');
  check(await hand.evaluate(() => window.calls.some((c) => c[0] === 'joinDock' && c[1] === 'hand-key')), 'Diffusion, "Diffuser" goes back to the Dock');
  check(handErrors.length === 0, 'no error in the console\'s page' + (handErrors.length ? ': ' + handErrors.join(' | ') : ''));
} finally {
  await browser.close();
  for (const p of procs) p.kill();
}
console.log(`dock (${JAVA ? 'DockLink.java' : 'made-up console'}): ${checked} checks, ${failed} failures (screenshot in ${work})`);
process.exit(failed ? 1 : 0);
