// dock-test.mjs: maOS on the Dock, on a PC (docs/DOCKED.md, step 3).
//   node tools/ci/dock-test.mjs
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
import { spawn } from 'node:child_process';
import http from 'node:http';
import { mkdtempSync, writeFileSync, readFileSync, existsSync } from 'node:fs';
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
let failed = 0, checked = 0;
function check(ok, what) { checked++; if (!ok) { failed++; console.log('FAIL ' + what); } else console.log('ok   ' + what); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const procs = [];
function start(args, name) {
  const p = spawn('python3', args, { cwd: root, stdio: ['pipe', 'pipe', 'pipe'] });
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

const dock = start(['dock/maos-dock.py', '--key-file', keyFile, '--link', `127.0.0.1:${LINK}`, '--page', String(PAGE)], 'dock');
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await until(async () => { try { return (await fetch(URL + 'state')).ok; } catch { return false; } }, 10000, 'the Dock starts');
  await page.goto(URL);
  check((await page.textContent('body')).includes('Allumez la console'), 'before the console: the waiting page');

  // The wrong key first: refused, and the page still waits.
  const wrongLog = join(work, 'wrong.jsonl');
  const wrong = start(['tools/ci/dock-fake-console.py', '--key-file', keyFile, '--link', `127.0.0.1:${LINK}`, '--log', wrongLog, '--wrong-key'], 'wrong');
  await new Promise((r) => wrong.on('exit', r));
  check(logged(wrongLog).some((m) => m.refused), 'a console with the wrong key is refused');

  const callsLog = join(work, 'calls.jsonl');
  const consoleP = start(['tools/ci/dock-fake-console.py', '--key-file', keyFile, '--link', `127.0.0.1:${LINK}`, '--log', callsLog], 'console');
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
  await page.screenshot({ path: join(work, 'dock-home.png') });

  const calls = logged(callsLog).filter((m) => m.t === 'call');
  const methods = new Set(calls.map((m) => m.method));
  for (const m of ['getStorage', 'listGames', 'getBattery']) check(methods.has(m), `the console is asked ${m}`);
  check(!methods.has('getPlace') && !methods.has('getShellVersion') && !methods.has('ready'), "the screen's methods are answered by the Dock");
  check(!methods.has('powerOptions') && !methods.has('getCastDisplay'), "the hand's methods never reach the console");
  check(!JSON.stringify(calls).includes(info.key), "the page's key never goes to the console");
  check(calls.filter((m) => m.method === 'getStorage').every((m) => m.args[0] === ''), "the key's place is left for the console's own");

  // A setting changed on the Dock goes back to the console.
  await page.evaluate(() => window.MaOS.setStorage(window.maosKey, 'maos.test', JSON.stringify(42)));
  await sleep(300);
  check(logged(callsLog).some((m) => m.method === 'setStorage' && m.args[1] === 'maos.test' && m.args[2] === '42'), 'a change of storage goes back to the console');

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

  check(errors.length === 0, 'no error in the page' + (errors.length ? ': ' + errors.join(' | ') : ''));

  // The console leaves: the waiting page comes back.
  consoleP.kill();
  await until(async () => { try { return (await page.textContent('body')).includes('Allumez la console'); } catch { return false; } }, 10000, 'the waiting page');
  check((await page.textContent('body')).includes('Allumez la console'), 'the console left: the waiting page again');
} finally {
  await browser.close();
  for (const p of procs) p.kill();
}
console.log(`dock: ${checked} checks, ${failed} failures (screenshot in ${work})`);
process.exit(failed ? 1 : 0);
