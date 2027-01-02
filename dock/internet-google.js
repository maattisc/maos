// internet-google.js: Google without its AI Mode (internet.py): its button, tab
// and history, and the buttons under the search bar that open it.
(() => {
  'use strict';
  const NAMES = /^(Mode IA|Historique du Mode IA|Nouveau fil de discussion|Créer des images|Poser des questions sur les fichiers|Faire un brainstorming)$/;
  const hide = () => {
    for (const e of document.querySelectorAll('button, a, [role="button"], [role="link"]')) {
      const name = (e.getAttribute('aria-label') || e.textContent).trim();
      if (!NAMES.test(name) || e.dataset.maos) continue;
      e.dataset.maos = '';
      const tab = e.closest('[role="listitem"]');        // with the room it takes among the tabs
      (tab && tab.textContent.trim() === name ? tab : e).style.setProperty('display', 'none', 'important');
    }
  };
  let asked = 0;
  new MutationObserver(() => { asked = asked || requestAnimationFrame(() => { asked = 0; hide(); }); })
    .observe(document, { childList: true, subtree: true });
})();
