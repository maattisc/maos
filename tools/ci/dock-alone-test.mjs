// dock-alone-test.mjs: the Kubb in Chromium, as its kiosk would show it, with
// the real server:
//   node tools/ci/dock-alone-test.mjs [folder for pictures]
// A new one starts, is linked from the TV, gets the family's players, installs
// a game from the server and plays it: its pause menu, its saves. An app from
// its package. Nobody else reaches the bridge. Then the portable console's
// page, as far as a browser can. (The rest: dock-local-test.py.)
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync } from 'node:fs';
import http from 'node:http';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { createRequire } from 'node:module';

const { chromium } = createRequire(import.meta.url)('playwright');
const work = mkdtempSync(join(tmpdir(), 'maos-alone-'));
const pictures = process.argv[2];
const run = join(work, 'run');
mkdirSync(run);
const harness = spawn('python3', ['tools/ci/dock-alone-harness.py', work, '18490', '18495'],
  { stdio: ['pipe', 'pipe', 'inherit'], env: { ...process.env, XDG_RUNTIME_DIR: run, SDL_VIDEODRIVER: 'dummy', SDL_AUDIODRIVER: 'dummy', MAOS_PLAY_ARGS: '--window' } });
let out = '';
harness.stdout.on('data', (d) => { out += d; process.stdout.write('[dock] ' + d); });
let failed = 0;
function check(ok, what) { if (!ok) failed++; console.log((ok ? 'ok   ' : 'FAIL ') + what); }
async function until(fn, ms = 15000) {
  const end = Date.now() + ms;
  for (;;) {
    let got = false;
    try { got = await fn(); } catch { /* the page is loading */ }
    if (got || Date.now() > end) return got;
    await new Promise((r) => setTimeout(r, 150));
  }
}
function status(path, host, body) {
  return new Promise((done) => {
    const req = http.request({ host: '127.0.0.1', port: 18490, path, method: body ? 'POST' : 'GET', headers: { Host: host } },
      (res) => { res.resume(); done(res.statusCode); });
    req.on('error', () => done(0));
    req.end(body);
  });
}
const browser = await chromium.launch();
try {
  await until(() => /^ready/m.test(out));
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const shot = (name) => pictures && page.screenshot({ path: join(pictures, name + '.png') });
  await page.goto('http://127.0.0.1:18490/');
  check(await until(() => page.evaluate(() => window.maos.place === 'dock' && window.maos.profiles().map((p) => p.name).join() === 'Joueur 1,Admin')), 'a new one starts, as a new console');
  check(await page.evaluate(() => document.getElementById('battery').hidden), 'no battery');
  await page.evaluate(() => { window.maos.switchProfile('admin'); window.maos.openSettings('server'); });
  await page.fill('#server-address', 'http://127.0.0.1:18495');
  await shot('address');
  await page.click('[data-action="server-link"]');
  check(await until(() => page.locator('.link-code').isVisible()), 'the server answers: the letters to compare on the TV');
  await shot('link');
  harness.stdin.write('yes tele\n');
  // (Listed the last used first, so in any order here.)
  check(await until(() => page.evaluate(() => window.maos.profiles().map((p) => p.name).sort().join() === 'Admin,Lola,Tom')), "linked: the family's players");
  await page.waitForTimeout(500);
  await shot('home');
  check(await page.evaluate(() => JSON.parse(window.MaOS.installFromServer(window.maosKey, 'essai', 'essai.mgame'))), 'a game of the server is asked for');
  check(await until(() => page.evaluate(() => JSON.parse(window.MaOS.listGames()).length === 1)), 'and installed');
  await page.reload();
  await until(() => page.evaluate(() => !!window.maos.appById('essai')));
  // What the server has is deleted; a disc it has not is turned off: only the computer can bring it back.
  await page.evaluate(() => window.MaOS.installFromServer(window.maosKey, 'disque', 'disque.mgame'));
  await until(() => page.evaluate(() => JSON.parse(window.MaOS.listGames()).length === 2));
  await page.evaluate(() => { window.maos.refreshCatalog(); window.maos.openLibrary(); });
  const buttons = async (id) => { await page.click(`[data-select="${id}"]`); return page.evaluate(() => [!!document.querySelector('[data-off]'), !!document.querySelector('[data-uninstall]')].join()); };
  check(await until(async () => await buttons('disque') === 'false,true') && await buttons('essai') === 'false,true', "the server's games are deleted, a disc too");
  harness.stdin.write('drop disque\n');
  await page.waitForTimeout(300);
  await page.evaluate(() => { window.maos.libraryBack(); window.maos.openLibrary(); });
  check(await until(async () => await buttons('disque') === 'true,false') && await buttons('essai') === 'false,true', 'a disc the server has not is turned on and off');
  await page.reload();
  await until(() => page.evaluate(() => !!window.maos.appById('disque')));
  // Turned off in the Bibliothèque: still on the console, not on the home, even after a restart.
  const onHome = () => page.evaluate(() => !!document.querySelector('#home [data-id="disque"]'));
  const press = async () => {
    await page.evaluate(() => window.maos.openLibrary());
    await page.click('[data-select="disque"]');
    await page.click('[data-off="disque"]');
  };
  const before = await onHome();
  await press();
  check(before && !(await onHome()) && (await page.textContent('[data-off="disque"]')) === 'Activer', 'a game turned off is not on the home');
  await page.waitForTimeout(500);
  await shot('off');
  await page.reload();
  await until(() => page.evaluate(() => !!window.maos.appById('essai')));
  check(!(await onHome()) && await page.evaluate(() => window.maos.isInstalled('disque')), 'nor at the next start; it is still installed');
  await press();
  check(await onHome(), 'turned on again: on the home');
  await page.evaluate(() => { window.maos.setOff('essai', true); window.MaOS.deleteGame(window.maosKey, 'disque.rvz'); });
  await page.reload();
  await until(() => page.evaluate(() => !!window.maos.appById('essai')));
  check(await page.evaluate(() => !!document.querySelector('#home [data-id="essai"]')), 'a small game turned off before that is on the home');
  await page.evaluate(() => { window.states = []; const f = window.maosDockGame; window.maosDockGame = (j) => { window.states.push(JSON.parse(j)); f(j); }; });
  await page.evaluate(() => window.maos.openSettings('storage'));
  check(await until(async () => /Cette console.*Jeux : .*libres sur.*Serveur.*Jeux : .*libres sur/.test(await page.textContent('#settings-content'))), 'the space taken and left, here and on the server');
  await shot('storage');
  await page.evaluate(() => window.maos.closeSettings());
  await page.evaluate(() => window.MaOS.playGame(window.maosKey, 'fceumm', 'essai.nes', window.maos.currentProfile().id, 'Essai'));
  check(await until(() => page.evaluate(() => window.states.some((s) => s.state === 'playing')), 30000), 'and played, its emulator downloaded and checked');
  // The controller plays, Home pauses, the TV's menu saves and quits.
  const button = (name, args) => harness.stdin.write(`button ${name} ${JSON.stringify(args)}\n`);
  button('maosAppPad', [0, 'east', true]);
  await page.waitForTimeout(600);
  // Held long enough: the game's own save changed, and stays; the console has it before the pill is drawn.
  const saves = join(work, 'home/data/maos-console/saves', await page.evaluate(() => window.maos.currentProfile().id));
  await page.waitForTimeout(2600);
  button('maosAppPad', [0, 'east', false]);
  check(await until(() => existsSync(join(saves, 'essai.srm')) && readFileSync(join(saves, 'essai.srm'))[1] === 0), 'the game saves: on the console within seconds');
  button('maosAppPad', [0, 'east', true]);
  await page.waitForTimeout(300);
  button('maosPad', ['home']);
  check(await until(() => page.isVisible('#dockgame-menu')) && (await page.textContent('#dockgame-menu')).includes('Quitter le jeu'), 'Home: the pause menu');
  check(await until(() => page.evaluate(() => document.getElementById('dockgame-frame').naturalWidth === 256)), 'the game stays behind it, frozen (its picture)');
  await shot('pause');
  await page.click('[data-game="save"]');
  check(await until(() => page.isVisible('#save-pill[data-what="saved"]')) && await shot('saved') !== null && existsSync(join(saves, 'essai.state')), "the pause menu's save is kept");
  check(await page.isVisible('#dockgame-reload'), '"Reprendre la sauvegarde" then shows');
  await page.click('[data-game="quit"]');
  check(await until(() => page.evaluate(() => window.states.some((s) => s.state === 'ended') && document.getElementById('dockgame').hidden)), 'the game ended: back on maOS');
  check(await until(() => page.isVisible('#save-pill[data-what="server"]')), 'the server has the saves: the blue cloud');
  await shot('server');
  const srm = existsSync(join(saves, 'essai.srm')) ? readFileSync(join(saves, 'essai.srm')) : Buffer.alloc(2);
  check(srm.length === 8192 && srm[0] === 0x5a && srm[1] === 1, "the game's own save is kept, the button had reached it");
  check(await until(() => readdirSync(run).every((n) => !n.startsWith('maos-game-'))), 'nothing left of the game elsewhere');
  check(await page.evaluate(() => window.MaOS.playGame(window.maosKey, 'fceumm', '../x.nes', 'x', 'x')) === 'no-rom', 'a name that leaves the folder is refused');
  // Nobody else has the bridge.
  const call = JSON.stringify({ key: await page.evaluate(() => window.maosKey), method: 'listGames', args: [] });
  check(await status('/bridge', '127.0.0.1:18490', call) === 200 && await status('/bridge', 'evil.example:18490', call) === 403
    && await status('/bridge', '127.0.0.1:18490', JSON.stringify({ key: 'x', method: 'listGames', args: [] })) === 403, "the bridge: this page only, by the kiosk's name and its key");
  // An app from its package, at its own origin.
  await page.evaluate(() => window.MaOS.installFromServer(window.maosKey, 'horloge', 'horloge.mapp'));
  await until(() => page.evaluate(() => JSON.parse(window.MaOS.listApps()).length === 1));
  await page.reload();
  await until(() => page.evaluate(() => !!window.maos.appById('horloge')));
  await page.evaluate(() => window.maos.openApp(window.maos.appById('horloge'), document.body));
  let app = null;
  await until(async () => { app = page.frames().find((f) => f.url().startsWith('http://horloge.apps.localhost:18490')); return app && await app.evaluate(() => window.got.length > 0); });
  check(app && (await app.textContent('body')).includes('12:00'), 'an app from its package opens');
  button('maosAppPad', [0, 'south', true]);
  check(await until(() => app.evaluate(() => window.got.some((g) => g.maos === 'pad' && g.button === 'south' && g.pressed))), 'the controller reaches it');
  const players = await app.evaluate(() => window.got.filter((g) => g.maos === 'players').pop());
  check(players && players.players.length > 0 && players.players.every((p) => p.name && Object.keys(p).sort().join() === 'color,name'), 'it is told the players, names and colours only');
  const apart = await app.evaluate(async () => {
    let key = 'reached', other = 'reached';
    try { key = String(window.parent.maosKey); } catch { key = 'apart'; }
    try { await fetch('http://127.0.0.1:18490/state'); } catch { other = 'blocked'; }
    return [key, other, await fetch('/bridge', { method: 'POST', body: '{}' }).then((r) => r.status)].join();
  });
  check(apart === 'apart,blocked,403', "it reaches neither maOS's key nor the bridge (" + apart + ')');
  const at = 'horloge.apps.localhost:18490';
  check(await status('/index.html', at) === 200 && await status('/../app.json', at) === 404 && await status('/%2e%2e/app.json', at) === 404
    && await status('/index.html', 'nope.apps.localhost:18490') === 404, 'a file outside its folder, or another app, is refused');
  await page.evaluate(() => window.maos.closeApp());
  // The shell starts again under an open page (an update): the page follows.
  const old = await page.evaluate(() => { window.before = true; return window.maosKey; });
  harness.stdin.write('restart\n');
  check(await until(() => page.evaluate((k) => !window.before && window.maosKey !== k && JSON.parse(window.MaOS.listControllers()).players.length === 0, old), 25000),
    'the shell started again: the page loads again, its calls answered');
  // The Kubb falls asleep in the admin's game: whoever wakes it and leaves the game meets the lock.
  const game = (state) => page.evaluate((s) => window.maosDockGame(JSON.stringify({ state: s, name: 'x' })), state);
  const lock = () => page.isVisible('#lock');
  await until(() => page.evaluate(() => !!window.maosDockGame && document.getElementById('boot').hidden));
  await game('paused');
  await page.evaluate(() => { window.maosScreenOff(); window.maosScreenOn(); });
  await game('ended');
  check(!(await lock()), "a player's game after a sleep: left without a lock");
  await page.evaluate(() => { window.maos.setAdminCode('1234'); window.maos.switchProfile('admin'); });
  await game('paused');
  await page.evaluate(() => { window.maosScreenOff(); window.maosScreenOn(); });
  check(!(await lock()), "the admin's game, awake again: it goes on");
  await game('ended');
  check(await lock(), 'once it is left: locked');
  // Its network, asked each time: it says nothing when it comes back.
  check(await page.evaluate(() => {
    const was = window.MaOS.getWifiStatus;
    let now = { connected: false, ssid: '', level: 0, wired: false };
    window.MaOS.getWifiStatus = () => JSON.stringify(now);
    const seen = [window.maos.wifiConnected()];
    now = { connected: true, ssid: 'Maison', level: 3 };
    seen.push(window.maos.wifiConnected());
    now = { connected: false, ssid: '', level: 0, wired: true };
    seen.push(window.maos.wifiConnected());
    window.MaOS.getWifiStatus = was;
    return seen.join();
  }) === 'false,true,true', 'the Wi-Fi back, or a cable: seen at once');
  check(errors.length === 0, 'no error in the page' + errors.map((e) => '\n     ' + e).join(''));

  // The portable console's page: only what it can run; a notification's button; Manette.
  const hand = await browser.newPage({ viewport: { width: 900, height: 420 } });
  const wrong = [];
  hand.on('pageerror', (e) => wrong.push(String(e)));
  await hand.addInitScript(() => {
    window.calls = [];
    const answers = { getPlace: 'hand', getBattery: '{"level":80,"charging":true}', listApps: '[]', getConfig: '', getUpdateStatus: '{}',
      listGames: '[{"file":"disque.rvz","size":9,"images":[]},{"file":"essai.nes","size":9,"images":[]}]',
      powerOptions: '{"screen":true,"reboot":true,"off":true}', startRemotePad: true };
    window.MaOS = new Proxy({}, { get: (t, name) => (...args) => {
      window.calls.push([name].concat(args));
      return name in answers ? answers[name] : (name.startsWith('is') ? false : '');
    } });
    window.maosKey = 'hand-key';
  });
  await hand.goto('file://' + resolve('ui/index.html'));
  await hand.waitForTimeout(2600);                     // the start screen goes first
  const home = await hand.evaluate(() => [...document.querySelectorAll('#home [data-id], #home [data-app]')].map((e) => e.dataset.id || e.dataset.app).join());
  check(home.includes('essai') && !home.includes('disque'), 'in hand: the home has what this console can run (' + home + ')');
  const toast = await hand.evaluate(async () => {
    const wait = () => new Promise((r) => setTimeout(r, 100));
    const show = () => { window.maos.showToast('<span>Test</span><button class="toast-btn" id="toast-test" onclick="window.pressed = (window.pressed || 0) + 1">Oui</button>'); return wait(); };
    window.maosPad('right');
    await show();
    const ringed = document.getElementById('toast-test').classList.contains('pad-focus');
    window.maosPad('ok');
    await wait();
    await show();
    window.maosPad('back');
    await wait();
    return [ringed, window.pressed === 1, document.getElementById('toast').hidden, !!document.querySelector('#home .pad-focus')].join();
  });
  check(toast === 'true,true,true,true', "a notification's button: ringed, pressed, closed, the ring back (" + toast + ')');
  // Home, from a page over another: all of them closed.
  await hand.evaluate(() => { window.maos.openLibrary(); window.maos.openPage(document.getElementById('saves')); });
  await hand.waitForTimeout(300);
  await hand.evaluate(() => window.maosPad('home'));
  await hand.waitForTimeout(600);
  check(!(await hand.isVisible('#saves')) && !(await hand.isVisible('#library')), 'Home from the Sauvegardes: the home');
  const locked = () => hand.evaluate(() => !document.getElementById('sleep').hidden);
  await hand.evaluate(() => { window.maos.openRemote(); window.maosRemotePad('connected'); window.maosScreenOff(); window.maosScreenOn(); });
  check(!(await locked()) && await hand.isVisible('#remote'), 'Manette: the screen back on, still a controller');
  await hand.evaluate(() => window.maos.closeRemote());
  check(await locked() && !(await hand.isVisible('#remote')), 'left: the lock screen that waited');
  // The admin's lock: a player goes on without the code, nobody comes in as the admin without it.
  await hand.evaluate(() => { window.maos.setAdminCode('1234'); window.maos.switchProfile('admin'); });
  await hand.reload();
  check(await locked() && await hand.isVisible('#lock'), 'started again on the admin profile: locked');
  await hand.waitForTimeout(2600);
  const word = async (...words) => { for (const w of words) { await hand.evaluate((x) => window.maosPad(x), w); await hand.waitForTimeout(120); } };
  const pad = () => until(() => hand.isVisible('.code-pad'), 3000);
  const who = () => hand.evaluate(() => window.maos.currentProfile().name);
  const type = async (code) => { for (const k of code) await hand.click(`[data-key="${k}"]`); await hand.waitForTimeout(900); };
  await word('ok', 'ok', 'ok', 'ok');
  check(await pad() && await until(() => hand.isVisible('.code-key.pad-focus[data-key="1"]'), 3000), 'three taps: the code, the ring on its first key');
  if (pictures) await hand.screenshot({ path: join(pictures, 'lock-code.png') });
  await type('9999');
  check(await locked() && await hand.isVisible('.code-pad'), 'a wrong code: still locked');
  check(await hand.evaluate(() => { const t = document.getElementById('toast'), r = t.getBoundingClientRect(); return !t.hidden && t.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); }), 'and it says so, over the lock');
  await type('1234');
  check(!(await locked()) && await who() === 'Admin', 'the right one: in');
  await hand.evaluate(() => { window.maos.openSettings('maintenance'); window.maosScreenOff(); window.maosScreenOn(); });
  await word('ok', 'ok', 'ok');
  await pad();
  await hand.click('[data-action="switch"]');
  if (pictures) await hand.screenshot({ path: join(pictures, 'lock-players.png') });
  check(await hand.evaluate(() => [...document.querySelectorAll('#profiles-content button')].map((b) => b.querySelector('.profile-item-name').textContent).join()) === 'Joueur 1', 'Changer de profil: the players only');
  await word('back');
  check(await hand.isVisible('.code-pad') && await locked(), 'Retour: the code again');
  await word('back');
  check(await locked() && await until(() => hand.evaluate(() => document.getElementById('profiles').hidden), 3000), 'and again: the lock screen');
  await word('ok', 'ok', 'ok');
  await pad();
  await word('left', 'ok');
  await word('ok');
  await hand.waitForTimeout(700);
  check(!(await locked()) && await who() === 'Joueur 1' && !(await hand.isVisible('#settings')) && !(await hand.isVisible('#profiles')),
    "a player comes in without the code, the admin's page closed");
  await hand.evaluate(() => window.maos.openProfiles());
  await hand.click('[data-pick="admin"]');
  check(await hand.isVisible('.code-pad') && !(await hand.isVisible('[data-action="switch"]')) && await who() === 'Joueur 1', 'back to the admin: the code');
  await hand.reload();
  check(!(await locked()) && await who() === 'Joueur 1', 'started again on a player: not locked');
  check(wrong.length === 0, 'no error in the page in hand' + wrong.map((e) => '\n     ' + e).join(''));
} finally {
  await browser.close();
  harness.stdin.end();
}
await new Promise((r) => harness.on('exit', r));
process.exit(failed ? 1 : 0);
