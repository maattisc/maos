// internet-main.js: the Kubb's browser does what the controller asks (internet.py).
'use strict';
const SEARCH = 'https://www.google.com/search?q=';
const BLANK = browser.runtime.getURL('internet.html');      // where a page cannot be written over
const dock = browser.runtime.connectNative('maos');
let typing = null;                       // { tab, frame, enter }, or { tab, text } for an address; words, said, taken
let moved = 0;                           // the pages that changed

const now = async () => (await browser.tabs.query({ active: true, currentWindow: true }))[0];
const keys = (tab, m) => browser.tabs.sendMessage(tab, m, { frameId: 0 }).catch(() => null);

// The words to offer for the one being written; an accent left out is found.
const plain = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/œ/g, 'oe').replace(/æ/g, 'ae');
const LIST = WORDS.map((w) => [plain(w), w]);
const begun = (text) => (text.match(/\p{L}+$/u) || [''])[0];
function offers(text) {
  const start = begun(text), low = start.toLowerCase(), bare = plain(start), out = [];
  if (!start) return out;
  for (const [p, w] of LIST) {
    if (!(low === bare ? p.startsWith(bare) : w.startsWith(low)) || p.length <= bare.length) continue;
    out.push(start.length > 1 && start === start.toUpperCase() ? w.toUpperCase() : start[0] === low[0] ? w : w[0].toUpperCase() + w.slice(1));
    if (out.length === 3) break;
  }
  return out;
}

async function write(where, field) {
  await stop(false);
  const said = field.shown || '';
  if (await keys(where.tab, { open: { ...field, offers: field.words ? offers(said) : [] } })) {
    typing = { ...where, words: field.words, said };
    dock.postMessage({ typing: true });
    return true;
  }
  return false;
}
async function stop(ok) {
  const was = typing;
  if (!was) return;
  typing = null;
  dock.postMessage({ typing: false });
  await keys(was.tab, { shut: true });
  if (ok && was.text !== undefined) await open(was.text);
  else if (ok && was.enter) dock.postMessage({ enter: true });
}
let queue = Promise.resolve();           // the letters, one after the other
const put = (letter, whole) => {         // whole: a word offered, in place of its beginning
  queue = queue.then(async () => {
    const t = typing;
    if (!t) return;
    const drop = whole ? begun(t.said).length : 0;
    if (whole && !drop) return;
    // The space after a word offered: only once another follows.
    const text = t.taken && letter !== null && /[\p{L}\p{N}]/u.test(letter) ? ' ' + letter : letter;
    t.taken = !!whole;
    let show;
    if (t.text !== undefined) show = t.text = text === null ? t.text.slice(0, -1) : t.text.slice(0, t.text.length - drop) + text;
    else show = await browser.tabs.sendMessage(t.tab, { write: text, drop }, { frameId: t.frame });
    if (show === null) { await stop(false); return; }
    t.said = show;
    await keys(t.tab, { show, offers: t.words && !whole ? offers(show) : [] });
  }).catch(() => stop(false));
};

browser.runtime.onMessage.addListener((m, from) => {
  if (m.field && from.tab.active) write({ tab: from.tab.id, frame: from.frameId, enter: m.field.enter }, m.field);
  else if ('put' in m) put(m.put);
  else if ('take' in m) put(m.take, true);
  else if ('done' in m) queue = queue.then(() => stop(m.done));
});

// The page changed, or another is shown: its keyboard is gone with it.
for (const on of ['onCommitted', 'onHistoryStateUpdated', 'onReferenceFragmentUpdated']) {
  browser.webNavigation[on].addListener((e) => {
    moved += 1;
    if (on === 'onCommitted' && e.frameId === 0 && typing && typing.tab === e.tabId) stop(false);
  });
}
browser.tabs.onActivated.addListener((e) => { if (typing && typing.tab !== e.tabId) stop(false); });

const address = (text) => {
  const t = text.trim();
  if (/^(https?|about):/i.test(t)) return t;
  return /^[^\s/]+\.[a-z]{2,}(:\d+)?(\/\S*)?$/i.test(t) ? 'https://' + t : SEARCH + encodeURIComponent(t);
};
async function open(text) { if (text.trim()) await browser.tabs.update((await now()).id, { url: address(text) }); }

const DO = {
  word(w) { if (typing) keys(typing.tab, { word: w }); },
  async address() {
    const field = { label: 'Adresse ou recherche', signs: true, words: true };
    const { id } = await now();
    if (await write({ tab: id, text: '' }, field)) return;
    await browser.tabs.update(id, { url: BLANK });               // a page that could not open
    for (let i = 0; i < 20; i++) {
      await new Promise((r) => { setTimeout(r, 100); });
      if (await write({ tab: id, text: '' }, field)) return;
    }
  },
  async edit() { await browser.tabs.sendMessage((await now()).id, { edit: true }); },
  // Out of a full screen, else the page before, else this page closed when another is open.
  async back() {
    const tab = await now();
    if (await keys(tab.id, { leave: true })) return;
    const was = moved;
    await browser.tabs.goBack(tab.id).catch(() => {});
    setTimeout(async () => {
      if (moved === was && (await browser.tabs.query({ currentWindow: true })).length > 1) await browser.tabs.remove(tab.id);
    }, 600);
  },
  async turn(way) {
    const all = await browser.tabs.query({ currentWindow: true });
    const at = all.findIndex((t) => t.active);
    await browser.tabs.update(all[(at + way + all.length) % all.length].id, { active: true });
  },
  async zoom(way) {
    const tab = await now();
    const z = await browser.tabs.getZoom(tab.id) + way * 0.1;
    await browser.tabs.setZoom(tab.id, Math.min(2, Math.max(0.5, z)));
  },
  async close() { for (const w of await browser.windows.getAll()) await browser.windows.remove(w.id); },
};
dock.onMessage.addListener((m) => {
  for (const [what, value] of Object.entries(m)) if (DO[what]) Promise.resolve(DO[what](value)).catch(() => {});
});

// Nothing is kept on the Kubb: no file to open from the sofa.
browser.downloads.onCreated.addListener((d) => {
  browser.downloads.cancel(d.id).catch(() => {}).then(() => browser.downloads.erase({ id: d.id }));
});
