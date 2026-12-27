// js-test.mjs: maOS Admin's browser bricks (server/admin/js) checked with
// Node, which has the same compression streams as browsers.
//   node tools/ci/js-test.mjs
// Packages made by Python's zipfile (as the server and tools/pack-app.ps1
// make them) read here; removing maOS from a phone keeps its saves.

import { readFileSync, writeFileSync, mkdirSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { readZip } from '../../server/admin/js/zip.js';
import { readPackage } from '../../server/admin/js/package.js';
import { removeSteps } from '../../server/admin/js/install.js';

let failed = 0, checked = 0;
function check(ok, what) { checked++; if (!ok) { failed++; console.log('FAIL ' + what); } }

// Packages, deflated or stored, as Python writes them.
const dir = mkdtempSync(join(tmpdir(), 'maos-js-'));
execFileSync('python3', ['-I', '-c', `
import json, sys, zipfile
game = {"format": 1, "id": "tetris", "name": "Tetris", "platform": "gb", "rom": "tetris.gb"}
app = {"format": 1, "id": "meteo", "name": "Météo", "url": "https://example.org"}
for name, info, how in (("tetris.mgame", game, zipfile.ZIP_DEFLATED), ("meteo.mapp", app, zipfile.ZIP_STORED)):
    with zipfile.ZipFile(sys.argv[1] + "/" + name, "w", how) as z:
        z.writestr("game.json" if name.endswith(".mgame") else "app.json", json.dumps(info))
        z.writestr("é.txt", "bonjour " * 500)
`, dir]);
const read = (f) => new Uint8Array(readFileSync(join(dir, f)));
const game = read('tetris.mgame'), app = read('meteo.mapp');
for (const [what, zip] of [['deflated', game], ['stored', app]]) {
  check(new TextDecoder().decode(await readZip(zip).get('é.txt')()) === 'bonjour '.repeat(500), 'zip ' + what);
}
const g = await readPackage('tetris.mgame', game), a = await readPackage('meteo.mapp', app);
check(g.kind === 'game' && g.name === 'Tetris' && a.kind === 'app' && a.name === 'Météo', 'readPackage');
let refused = 0;
for (const bad of [['Tetris.mgame', game], ['zelda.mgame', game], ['tetris.mapp', game], ['tetris.mgame', new Uint8Array(10)]]) {
  try { await readPackage(bad[0], bad[1]); } catch (e) { refused++; }
}
check(refused === 4, 'readPackage refuses bad packages');

// "Retirer maOS", its games and saves kept: not removed unless they are copied (its own commands, run by sh).
for (const room of [true, false]) {
  const phone = mkdtempSync(join(tmpdir(), 'maos-phone-')), ran = [];
  mkdirSync(join(phone, 'files/saves'), { recursive: true });
  writeFileSync(join(phone, 'files/saves/x.srm'), 'save');
  if (!room) writeFileSync(join(phone, 'aside'), 'not a folder: nothing can be copied there');
  const sh = async (c) => {
    ran.push(c);
    if (c.includes('pm uninstall com.maos')) return 'Success';
    if (!c.includes('mkdir')) return '';
    return execFileSync('sh', ['-c', c.replaceAll('/sdcard/Android/data/com.maos.launcher/files', phone + '/files').replaceAll('/sdcard/maOS', phone + '/aside') + ' 2>/dev/null'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
  };
  let refused = false;
  try { await removeSteps({ sh }, true).at(-1)[1](); } catch { refused = true; }
  const gone = ran.some((c) => c.includes('pm uninstall com.maos'));
  check(room ? gone && !refused && readFileSync(join(phone, 'aside/saves/x.srm'), 'utf8') === 'save' : refused && !gone, 'removed with its saves kept, room: ' + room);
}

console.log(`${checked} checks, ${failed} failure(s)`);
process.exit(failed ? 1 : 0);
