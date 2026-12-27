// save-pill.mjs: the interface's save pill (ui/js/feedback.js showSave) as
// pictures, for the Kubb's player to draw over a game (dock/maos-play.py),
// for a screen of 1080 lines, the space above it included. After a change to
// the pill:
//   node tools/dock/save-pill.mjs      # writes dock/save-saved.png, save-failed.png
import { writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { crc32, deflateSync } from 'node:zlib';

const { chromium } = createRequire(import.meta.url)('playwright');
const root = resolve(import.meta.dirname, '../..');

// Rows without a filter: the player reads them at once.
function png(w, h, rgba) {
  const rows = Buffer.alloc((w * 4 + 1) * h);
  for (let y = 0; y < h; y++) rgba.copy(rows, y * (w * 4 + 1) + 1, y * w * 4, (y + 1) * w * 4);
  const head = Buffer.alloc(13);
  head.writeUInt32BE(w, 0); head.writeUInt32BE(h, 4); head[8] = 8; head[9] = 6;
  const chunk = (name, data) => {
    const body = Buffer.concat([Buffer.from(name), data]), size = Buffer.alloc(4), sum = Buffer.alloc(4);
    size.writeUInt32BE(data.length); sum.writeUInt32BE(crc32(body));
    return Buffer.concat([size, body, sum]);
  };
  return Buffer.concat([Buffer.from('\x89PNG\r\n\x1a\n', 'latin1'), chunk('IHDR', head), chunk('IDAT', deflateSync(rows, { level: 9 })), chunk('IEND', Buffer.alloc(0))]);
}

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
await page.goto('file://' + join(root, 'ui/index.html'));
await page.evaluate(() => document.fonts.ready);
for (const what of ['saved', 'failed']) {
  await page.evaluate((w) => {
    window.maos.showSave(w);
    const p = document.getElementById('save-pill');
    p.style.animation = 'none';
    document.body.replaceChildren(p);
    document.documentElement.style.background = document.body.style.background = 'transparent';
  }, what);
  const box = await page.locator('#save-pill').boundingBox();
  const side = 40, x = Math.floor(box.x) - side, width = Math.ceil(box.width) + 2 * side;
  const shot = await page.screenshot({ omitBackground: true, clip: { x, y: 0, width, height: Math.ceil(box.y + box.height) + side } });
  const got = await page.evaluate(async (b64) => {
    const bmp = await createImageBitmap(await (await fetch('data:image/png;base64,' + b64)).blob());
    const c = new OffscreenCanvas(bmp.width, bmp.height).getContext('2d');
    c.drawImage(bmp, 0, 0);
    return [bmp.width, bmp.height, Array.from(c.getImageData(0, 0, bmp.width, bmp.height).data)];
  }, shot.toString('base64'));
  writeFileSync(join(root, `dock/save-${what}.png`), png(got[0], got[1], Buffer.from(got[2])));
  console.log(`dock/save-${what}.png: ${got[0]}x${got[1]}`);
}
await browser.close();
