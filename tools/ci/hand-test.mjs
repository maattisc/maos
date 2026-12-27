// hand-test.mjs: the portable console's page in Chromium, with a shell made up
// here, as far as a browser can:
//   node tools/ci/hand-test.mjs [folder for pictures]
// What it can run, notices, the pages one over another, Manette, the lock.
import { join, resolve } from 'node:path';
import { createRequire } from 'node:module';

const { chromium } = createRequire(import.meta.url)('playwright');
const pictures = process.argv[2];
let failed = 0;
function check(ok, what) { if (!ok) failed++; console.log((ok ? 'ok   ' : 'FAIL ') + what); }
async function until(fn, ms = 15000) {
  const end = Date.now() + ms;
  for (;;) {
    const got = await fn();
    if (got || Date.now() > end) return got;
    await new Promise((r) => setTimeout(r, 150));
  }
}
const browser = await chromium.launch();
try {
  // Only what it can run; a notification's button; Manette.
  const hand = await browser.newPage({ viewport: { width: 900, height: 420 } });
  const wrong = [];
  hand.on('pageerror', (e) => wrong.push(String(e)));
  await hand.addInitScript(() => {
    window.calls = [];
    const answers = { getPlace: 'hand', getWifiStatus: '{"connected":false,"ssid":"","level":0}', getBattery: '{"level":80,"charging":true}', listApps: '[]', getConfig: '', getUpdateStatus: '{}',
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
  // Without Wi-Fi, a notice in the Bibliothèque leads to Paramètres, over it: the one opened last is on top.
  await hand.evaluate(() => { window.maos.openLibrary(); window.maos.needsWifi(); document.getElementById('toast-wifi').click(); });
  await hand.waitForTimeout(500);
  await hand.evaluate(() => window.maosPad('down'));
  const ringIn = await hand.evaluate(() => { const r = document.querySelector('.pad-focus'); return r && r.closest('.page') ? r.closest('.page').id : ''; });
  await hand.evaluate(() => window.maosBack());
  await hand.waitForTimeout(500);
  check(ringIn === 'settings' && !(await hand.isVisible('#settings')) && await hand.isVisible('#library'), 'Paramètres over the Bibliothèque: the ring in it, Retour closes it (' + ringIn + ')');
  await hand.evaluate(() => window.maosBack());
  await hand.waitForTimeout(500);
  check(!(await hand.isVisible('#library')), 'then the Bibliothèque');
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
}
process.exit(failed ? 1 : 0);
