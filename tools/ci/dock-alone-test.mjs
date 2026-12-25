// dock-alone-test.mjs: the Dock as a console of its own, in Chromium as its
// kiosk would show it (docs/PLAN-DEUX-CONSOLES.md, step 4), with the real server:
//   node tools/ci/dock-alone-test.mjs [folder for pictures]
// A new Dock starts, is linked from the TV, gets the family's players, installs
// a game from the server and starts it. (The rest: dock-local-test.py.)
import { spawn } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createRequire } from 'node:module';

const { chromium } = createRequire(import.meta.url)('playwright');
const work = mkdtempSync(join(tmpdir(), 'maos-alone-'));
const pictures = process.argv[2];
const harness = spawn('python3', ['tools/ci/dock-alone-harness.py', work, '18490', '18495'],
  { stdio: ['pipe', 'pipe', 'inherit'], env: { ...process.env, SDL_VIDEODRIVER: 'dummy', SDL_AUDIODRIVER: 'dummy', MAOS_PLAY_ARGS: '--window' } });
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
const browser = await chromium.launch();
try {
  await until(() => /^ready/m.test(out));
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const shot = (name) => pictures && page.screenshot({ path: join(pictures, name + '.png') });
  await page.goto('http://127.0.0.1:18490/');
  check(await until(() => page.evaluate(() => window.maos.alone && window.maos.profiles().map((p) => p.name).join() === 'Joueur 1,Admin')), 'a new Dock starts by itself, as a new console');
  check(await page.evaluate(() => !window.maos.appById('cast') && document.getElementById('battery').hidden), 'no Diffusion, no battery');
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
  await page.evaluate(() => { window.states = []; const f = window.maosDockGame; window.maosDockGame = (j) => { window.states.push(JSON.parse(j)); f(j); }; });
  await page.evaluate(() => window.MaOS.playGame(window.maosKey, 'fceumm', 'essai.nes', window.maos.currentProfile().id, 'Essai'));
  check(await until(() => page.evaluate(() => window.states.some((s) => s.state === 'playing')), 30000), 'and played, its emulator downloaded and checked');
  // The shell starts again under an open page (an update): the page follows.
  const old = await page.evaluate(() => { window.before = true; return window.maosKey; });
  harness.stdin.write('restart\n');
  check(await until(() => page.evaluate((k) => !window.before && window.maosKey !== k && JSON.parse(window.MaOS.listControllers()).players.length === 0, old), 25000),
    'the shell started again: the page loads again, its calls answered');
  check(errors.length === 0, 'no error in the page' + errors.map((e) => '\n     ' + e).join(''));
} finally {
  await browser.close();
  harness.stdin.end();
}
await new Promise((r) => harness.on('exit', r));
process.exit(failed ? 1 : 0);
