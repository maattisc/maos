// admin-steady.mjs: maOS Admin must not jump. Every screen, on a phone and
// a computer, by server and by cable, with answers slowed down: nothing
// already shown may move or change size while data comes (docs/DECISIONS.md,
// "maOS Admin does not jump"). Page errors fail too.
//   node tools/ci/admin-steady.mjs        (needs Playwright and its Chromium)
//
// Two measures: the browser's own (layout-shift entries not caused by a tap),
// and, frame by frame, every block keyed by its text: one that moves or
// resizes is a jump. A new screen replacing the old one (most blocks gone)
// is not.

import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { mkdtempSync, mkdirSync, copyFileSync, cpSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const { chromium, devices } = createRequire(import.meta.url)('playwright');
const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const DELAY = 700;                         // each answer, slowed down
const SERVER_PORT = 8797, CABLE_PORT = 8796;

// The server, with its test data; and maOS Admin's files, served as on GitHub Pages.
const work = mkdtempSync(join(tmpdir(), 'maos-steady-'));
mkdirSync(join(work, 'data'));
const server = spawn('python3', [join(root, 'tools/ci/admin-harness.py'), join(work, 'data'), String(SERVER_PORT)], { stdio: ['ignore', 'pipe', 'inherit'] });
const link = await new Promise((ok, no) => {
  let out = '';
  server.stdout.on('data', (d) => { out += d; const m = /http\S+#login=\S+/.exec(out); if (m) ok(m[0]); });
  server.on('exit', (c) => no(new Error('the test server stopped (' + c + ')')));
});
const site = join(work, 'site');
mkdirSync(join(site, 'admin', 'files'), { recursive: true });
copyFileSync(join(root, 'server/admin.html'), join(site, 'admin', 'index.html'));
cpSync(join(root, 'server/admin/js'), join(site, 'admin', 'js'), { recursive: true });
writeFileSync(join(site, 'admin', 'files', 'maos.apk'), 'not an apk');
const statics = spawn('python3', ['-m', 'http.server', String(CABLE_PORT), '-d', site], { stdio: 'ignore' });
await new Promise((ok) => setTimeout(ok, 800));

function observe() {
  window.__shifts = []; window.__jumps = [];
  new PerformanceObserver((l) => {
    for (const e of l.getEntries()) {
      if (e.hadRecentInput) continue;
      window.__shifts.push(e.value.toFixed(4) + ' ' + (e.sources || []).map((s) => {
        const n = s.node && (s.node.nodeType === 1 ? s.node : s.node.parentElement);
        return n ? n.tagName.toLowerCase() + ' "' + (n.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 40) + '"' : '?';
      }).join(', '));
    }
  }).observe({ type: 'layout-shift', buffered: true });
  let seen = new Map();
  const tick = () => {
    if (document.body) {
      const now = new Map();
      for (const el of document.querySelectorAll('h1,h2,.card,.row,button,.btn,p,summary,label,input,img')) {
        if (el.closest('nav') || el.closest('.toast')) continue;
        const r = el.getBoundingClientRect();
        if (!r.width) continue;
        const k = el.tagName.toLowerCase() + ' "' + (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 48) + '"';
        if (!now.has(k)) now.set(k, [r.top + scrollY, r.height, r.left, r.width].map(Math.round));
      }
      // A new screen (most of the blocks before gone) is not a jump.
      let kept = 0;
      for (const k of seen.keys()) if (now.has(k)) kept++;
      if (kept * 2 > seen.size) {
        for (const [k, v] of now) {
          const o = seen.get(k);
          if (o && o.some((x, i) => Math.abs(x - v[i]) > 1)) window.__jumps.push(k + ' ' + o.join(',') + ' → ' + v.join(','));
        }
      }
      seen = now;
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

let failed = 0, checked = 0;
async function step(p, name, act) {
  await p.evaluate(() => { window.__shifts = []; window.__jumps = []; });
  await act();
  await p.waitForTimeout(DELAY * 4 + 800);
  const { shifts, jumps } = await p.evaluate(() => ({ shifts: window.__shifts, jumps: [...new Set(window.__jumps)] }));
  checked++;
  if (shifts.length || jumps.length) {
    failed++;
    console.log('FAIL ' + name);
    for (const x of shifts) console.log('    shift ' + x);
    for (const x of jumps.slice(0, 10)) console.log('    jump  ' + x);
  } else console.log('ok   ' + name);
}

const fakeAdb = (delay) => {
  const wait = () => new Promise((ok) => setTimeout(ok, delay / 4));
  window.maosFakeAdb = {
    shell: async (c) => {
      await wait();
      if (c.includes('marketname')) return 'Redmi Note 7';
      if (c.includes('version.release')) return '13';
      if (c.includes('versionName')) return '    versionName=0.4.62';
      if (c.includes('Device Owner')) return 'Device Owner: com.maos.launcher';
      if (c.includes('ls ') && c.endsWith('roms 2>/dev/null')) return 'zelda.nes\nmario.gb';
      return '';
    },
    push: async () => { await wait(); },
  };
};

const browser = await chromium.launch();
const errors = [];
// Both at once: most of the time is waiting for slow answers. The link signs in
// once: the computer starts from what the phone keeps.
let signedIn, notSignedIn;
const kept = new Promise((ok, no) => { signedIn = ok; notSignedIn = no; });
kept.catch(() => {});
async function screens(label, device, first) {
  const state = first ? undefined : await kept;
  // By server: the first time (nothing kept on this device), then again.
  const ctx = await browser.newContext({ ...device, storageState: state });
  await ctx.route('**/admin/api/**', async (r) => { await new Promise((ok) => setTimeout(ok, DELAY)); r.continue(); });
  const p = await ctx.newPage();
  p.on('dialog', (d) => d.accept()); p.on('pageerror', (e) => errors.push(label + ': ' + e.message));
  await p.addInitScript(observe);
  const tab = (n) => () => p.click('nav button:nth-child(' + n + ')');
  await step(p, label + ', server: sign in, État', () => p.goto(state ? link.split('#')[0] : link));
  if (first) signedIn(await ctx.storageState());
  await step(p, label + ', server: Vérifier à nouveau', () => p.click('#again'));
  await step(p, label + ', server: Consoles', tab(2));
  await step(p, label + ', server: a console', () => p.click('.row:has-text("salon")'));
  await step(p, label + ', server: Famille', tab(3));
  await step(p, label + ', server: a member', () => p.click('.row:has-text("Léa")'));
  await step(p, label + ', server: a save', () => p.click('.row:has-text("Zelda")'));
  if (await p.locator('text=Garder').count() !== 2) { failed++; console.log('FAIL ' + label + ', the two versions to choose from'); }
  await step(p, label + ', server: Jeux', tab(4));
  await step(p, label + ', server: Réglages', tab(5));
  await step(p, label + ', server: État again', tab(1));
  await step(p, label + ', server: reload', () => p.reload());
  // What an older version kept, in another shape: every tab opens all the same.
  await p.evaluate(() => localStorage.setItem('maos-admin-screens', JSON.stringify(Object.fromEntries(
    Object.keys(JSON.parse(localStorage.getItem('maos-admin-screens'))).map((k) => [k, k === 'library' ? [{ items: [] }] : {}])))));
  await p.reload();
  for (const [n, sign] of [[4, '#add'], [2, '#add-console'], [3, '.row:has-text("Léa")'], [5, '#logout'], [1, '#again']]) {
    await tab(n)();
    checked++;
    if (await p.waitForSelector(sign, { timeout: 6000 }).catch(() => null)) console.log('ok   ' + label + ', kept by an older version: tab ' + n);
    else { failed++; console.log('FAIL ' + label + ', kept by an older version: tab ' + n); }
  }
  // An answer that does not come is said.
  await ctx.route('**/admin/api/library', (r) => r.fulfill({ status: 500, contentType: 'application/json', body: '{"error":"x"}' }));
  await tab(4)();
  checked++;
  if (await p.waitForSelector('.toast.bad', { timeout: 4000 }).catch(() => null)) console.log('ok   ' + label + ', a refusal is said');
  else { failed++; console.log('FAIL ' + label + ', a refusal is said'); }
  await ctx.close();

  // By cable, a phone that answers slowly.
  const c2 = await browser.newContext(device);
  const q = await c2.newPage();
  q.on('dialog', (d) => d.accept()); q.on('pageerror', (e) => errors.push(label + ', cable: ' + e.message));
  await q.addInitScript(observe);
  await q.addInitScript(fakeAdb, DELAY);
  await step(q, label + ', cable: open', () => q.goto('http://127.0.0.1:' + CABLE_PORT + '/admin/'));
  await step(q, label + ', cable: Connecter', () => q.click('#plug'));
  await step(q, label + ', cable: Actualiser', () => q.click('#again'));
  await c2.close();
}
// The owner's Google Drive, linked from a phone: the guide, the code, then the
// first copy, each shown by itself (tools/ci/admin-harness.py: Google is a stand-in).
async function drive(state) {
  const ctx = await browser.newContext({ ...devices['iPhone 13'], storageState: state });
  const p = await ctx.newPage();
  p.on('dialog', (d) => d.accept()); p.on('pageerror', (e) => errors.push('Drive: ' + e.message));
  const see = async (name, sign) => {
    checked++;
    if (await p.waitForSelector(sign, { timeout: 15000 }).catch(() => null)) console.log('ok   Drive, ' + name);
    else { failed++; console.log('FAIL Drive, ' + name); }
    if (process.env.SHOTS) await p.screenshot({ path: join(process.env.SHOTS, name.replace(/\W+/g, '-') + '.png'), fullPage: true });
  };
  await p.goto(link.split('#')[0]);
  await p.click('nav button:nth-child(5)');
  await see('off', '#drive-link');
  await p.click('#drive-link');
  await see('the guide', '#drive-start');
  await p.fill('#drive-client', 'x');
  await p.click('#drive-start');
  await see('a wrong id is said', '.toast.bad:has-text("googleusercontent")');
  await p.fill('#drive-client', '123456-abc.apps.googleusercontent.com');
  await p.fill('#drive-secret', 'GOCSPX-abcdefghijkl');
  await p.click('#drive-start');
  await see('the code to type', '#drive-code:has-text("ABCD-")');
  writeFileSync(join(work, 'data', 'google-yes'), '');
  await see('linked, first copy sent', 'text=/1 copie dans Drive/');
  await p.click('#drive-now');
  await see('one more asked', '#drive-now:not([disabled])');
  await p.click('#drive-off');
  await see('off again', '#drive-link');
  await ctx.close();
}
try {
  await Promise.all([
    screens('phone', devices['iPhone 13'], true).catch((e) => { notSignedIn(e); throw e; }),
    screens('computer', { viewport: { width: 1280, height: 900 } }, false),
  ]);
  await drive(await kept);
} finally {
  await browser.close();
  server.kill(); statics.kill();
}
for (const e of errors) { failed++; console.log('FAIL page error, ' + e); }
console.log(checked + ' screens, ' + failed + ' failure(s)');
process.exit(failed ? 1 : 0);
