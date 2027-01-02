// internet-main.js: the Kubb's browser does what the controller asks (internet.py).
'use strict';
const SEARCH = 'https://www.google.com/search?q=';
const dock = browser.runtime.connectNative('maos');
let field = null;                        // the page that waits for a text
let moved = 0;                           // when a page last changed, by tab

const now = async () => (await browser.tabs.query({ active: true, currentWindow: true }))[0];
for (const on of ['onCommitted', 'onHistoryStateUpdated', 'onReferenceFragmentUpdated']) {
  browser.webNavigation[on].addListener(() => { moved += 1; });
}

browser.runtime.onMessage.addListener((m, from) => {
  if (!m.field || !from.tab.active) return;
  field = { tab: from.tab.id, frame: from.frameId };
  dock.postMessage(m);
});

const address = (text) => {
  const t = text.trim();
  if (/^(https?|about):/i.test(t)) return t;
  return /^[^\s/]+\.[a-z]{2,}(:\d+)?(\/\S*)?$/i.test(t) ? 'https://' + t : SEARCH + encodeURIComponent(t);
};

const DO = {
  async open(text) { if (text.trim()) await browser.tabs.update((await now()).id, { url: address(text) }); },
  async address() { dock.postMessage({ field: { address: true, label: 'Adresse ou recherche' } }); },
  async close() { for (const w of await browser.windows.getAll()) await browser.windows.remove(w.id); },
  async write({ text, more, enter }) {
    const done = field && await browser.tabs.sendMessage(field.tab, { write: text, more }, { frameId: field.frame });
    if (done && enter) dock.postMessage({ enter: true });
  },
  async edit() { await browser.tabs.sendMessage((await now()).id, { edit: true }); },
  // Out of a full screen, else the page before, else this page closed when another is open.
  async back() {
    const tab = await now();
    if (await browser.tabs.sendMessage(tab.id, { leave: true }, { frameId: 0 }).catch(() => false)) return;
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
};
dock.onMessage.addListener((m) => {
  for (const [what, value] of Object.entries(m)) if (DO[what]) DO[what](value).catch(() => {});
});

// Nothing is kept on the Kubb: no file to open from the sofa.
browser.downloads.onCreated.addListener((d) => {
  browser.downloads.cancel(d.id).catch(() => {}).then(() => browser.downloads.erase({ id: d.id }));
});
