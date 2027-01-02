// apps.js: maOS's own apps (YouTube, Bibliothèque, Manettes, Manette), the same on
// every console.
//
// The games and the other apps belong to each console and are not written
// here (see catalog.js): they come from their packages, on the
// console, and the names in its config.json.
//
// Each app:
//   id           unique identifier
//   name         shown above the shelf and in the Bibliothèque
//   category     short label in the Bibliothèque ("Application", "NES"...)
//   size         size shown in the Bibliothèque
//   colors       two colors for the tile gradient
//   icon         inline SVG drawn in white on the tile; its viewBox is the
//                smallest square around the drawing, so every icon looks the same size
//   open         'library' -> opens the Bibliothèque page
//                'controllers' -> opens the Manettes page (on the Kubb only)
//                'program' -> a program of the Kubb's shell, by its id (on the Kubb only)
//                'remote' -> this console becomes a controller (on the portable one only)
//   system       true -> always installed, cannot be uninstalled, not listed
//                in the Bibliothèque, shown after the other apps
//
// Change one here, publish a new maOS version, and every console gets it.

window.MAOS_APPS = [
  {
    id: 'youtube',
    name: 'YouTube',
    category: 'Application',
    system: true,
    open: 'program',                   // a program of the Kubb, over this page (dock/youtube.py)
    colors: ['#ff6b6b', '#e0262f'],
    icon: `<svg viewBox="0 0 40 40" fill="none">
      <rect x="1" y="6" width="38" height="28" rx="9" fill="white"/>
      <path d="M16 13.8v12.4c0 .9 1 1.5 1.8 1L28 21c.8-.5.8-1.6 0-2l-10.2-6.2c-.8-.5-1.8.1-1.8 1z" fill="#e0262f"/>
    </svg>`,
  },
  {
    id: 'library',
    name: 'Bibliothèque',
    category: 'Système',
    system: true,
    open: 'library',                   // every game: install, saves, uninstall (library.js)
    colors: ['#5ccbf2', '#2f8fe0'],
    icon: `<svg viewBox="0 0 40 40" fill="none">
      <rect x="2" y="4" width="9" height="32" rx="3" fill="white"/>
      <rect x="14" y="8" width="9" height="28" rx="3" fill="white" opacity=".8"/>
      <rect x="26.5" y="7" width="9" height="30" rx="3" fill="white" opacity=".95" transform="rotate(-14 31 22)"/>
      <path d="M2 38h36" stroke="white" stroke-width="3" stroke-linecap="round"/>
    </svg>`,
  },
  {
    id: 'controllers',
    name: 'Manettes',
    category: 'Système',
    system: true,
    open: 'controllers',               // the players, batteries, pairing, on the Kubb (controllers.js)
    colors: ['#ffc145', '#ff8a1f'],
    icon: `<svg viewBox="0 0 40 40" fill="none">
      <path d="M12 9h16c6 0 9.5 5 10.5 13 .7 5.5-1 9-4.5 9-3.5 0-5-3.5-7.5-6.5h-13C11 27.5 9.5 31 6 31c-3.5 0-5.2-3.5-4.5-9C2.5 14 6 9 12 9z" fill="white"/>
      <path d="M13 13.5v7M9.5 17h7" stroke="#ff8a1f" stroke-width="2.8" stroke-linecap="round"/>
      <circle cx="25" cy="19" r="1.9" fill="#ff8a1f"/><circle cx="29.5" cy="15" r="1.9" fill="#ff8a1f"/>
    </svg>`,
  },
  {
    id: 'remote',
    name: 'Manette',
    category: 'Système',
    system: true,
    open: 'remote',                    // this console as a controller of the Kubb (remote.js)
    colors: ['#ffc145', '#ff8a1f'],
    icon: `<svg viewBox="0 0 40 40" fill="none">
      <path d="M12 9h16c6 0 9.5 5 10.5 13 .7 5.5-1 9-4.5 9-3.5 0-5-3.5-7.5-6.5h-13C11 27.5 9.5 31 6 31c-3.5 0-5.2-3.5-4.5-9C2.5 14 6 9 12 9z" fill="white"/>
      <path d="M13 13.5v7M9.5 17h7" stroke="#ff8a1f" stroke-width="2.8" stroke-linecap="round"/>
      <circle cx="25" cy="19" r="1.9" fill="#ff8a1f"/><circle cx="29.5" cy="15" r="1.9" fill="#ff8a1f"/>
    </svg>`,
  },
];

// Empty slots shown after the installed apps, so the shelf keeps its shape.
window.MAOS_EMPTY_SLOTS = 3;
