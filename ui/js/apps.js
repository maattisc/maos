// apps.js: maOS's own apps (YouTube, Internet, Bibliothèque, Manettes, Manette), the same on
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
//   icon         inline SVG drawn in white on the tile; its viewBox is
//                46 wide, the drawing centred, 43 to 46 wide or 39 tall: the same size to the eye; a service (YouTube) has its own logo, on white
//   open         'library' -> opens the Bibliothèque page
//                'controllers' -> opens the Manettes page (on the Kubb only)
//                'program' -> a program of the Kubb's shell, by its id (on the Kubb only)
//   needs        what that shell must know for it
//                'remote' -> this console becomes a controller (on the portable one only)
//   library      true -> on the console already, in the Bibliothèque as any app; taken off the home there
//   system       true -> always installed, cannot be uninstalled, not listed
//                in the Bibliothèque, shown after the other apps
//
// Change one here, publish a new maOS version, and every console gets it.

window.MAOS_APPS = [
  {
    id: 'youtube',
    name: 'YouTube',
    category: 'Application',
    library: true,
    open: 'program',                   // a program of the Kubb, over this page (dock/youtube.py)
    colors: ['#ffffff', '#ffffff'],
    icon: `<svg viewBox="0 0 24 24">
      <path fill="#ff0033" d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
    </svg>`,
  },
  {
    id: 'internet',
    name: 'Internet',
    category: 'Application',
    library: true,
    open: 'program',                   // Firefox without ads (dock/internet.py)
    needs: 'writeText',                // shell 0.7.20+
    colors: ['#8f8bff', '#5b54e6'],
    icon: `<svg viewBox="1 1 46 46" fill="none">
      <circle cx="24" cy="24" r="19.5" fill="white"/>
      <path d="M5 17.2h38M5 30.8h38M24 4.5c-11 11.5 -11 27.5 0 39M24 4.5c11 11.5 11 27.5 0 39" stroke="#5b54e6" stroke-width="3"/>
    </svg>`,
  },
  {
    id: 'library',
    name: 'Bibliothèque',
    category: 'Système',
    system: true,
    open: 'library',                   // every game: install, saves, uninstall (library.js)
    colors: ['#5ccbf2', '#2f8fe0'],
    icon: `<svg viewBox="1 1 46 46" fill="none">
      <rect x="4.6" y="5" width="9.6" height="32" rx="3" fill="white"/>
      <rect x="16.8" y="5" width="9.6" height="32" rx="3" fill="white"/>
      <rect x="34.6" y="5" width="9.6" height="32" rx="3" fill="white" transform="rotate(-13 34.6 37)"/>
      <path d="M6.4 41.8h35.2" stroke="white" stroke-width="3.6" stroke-linecap="round"/>
    </svg>`,
  },
  {
    id: 'controllers',
    name: 'Manettes',
    category: 'Système',
    system: true,
    open: 'controllers',               // the players, batteries, pairing, on the Kubb (controllers.js)
    colors: ['#ffc145', '#ff8a1f'],
    icon: `<svg viewBox="1 1 46 46" fill="none">
      <path d="M14.3 9h19.4c7.6 0 11.7 6.4 13 16.4 1 8 -1.1 13.6 -5.7 13.6 -4.1 0 -6.2 -4 -9 -8.2 -.5 -.8 -1.3 -1.2 -2.2 -1.2H18.2c-.9 0 -1.6 .4 -2.2 1.2 -2.8 4.2 -4.9 8.2 -9 8.2C2.4 39 .3 33.5 1.3 25.4 2.6 15.4 6.7 9 14.3 9z" fill="white"/>
      <path d="M14 15v9M9.5 19.5h9" stroke="#ff8a1f" stroke-width="3.4" stroke-linecap="round"/>
      <circle cx="31" cy="22.4" r="2.5" fill="#ff8a1f"/><circle cx="37.2" cy="16.6" r="2.5" fill="#ff8a1f"/>
    </svg>`,
  },
  {
    id: 'remote',
    name: 'Manette',
    category: 'Système',
    system: true,
    open: 'remote',                    // this console as a controller of the Kubb (remote.js)
    colors: ['#ffc145', '#ff8a1f'],
    icon: `<svg viewBox="1 1 46 46" fill="none">
      <path d="M14.3 9h19.4c7.6 0 11.7 6.4 13 16.4 1 8 -1.1 13.6 -5.7 13.6 -4.1 0 -6.2 -4 -9 -8.2 -.5 -.8 -1.3 -1.2 -2.2 -1.2H18.2c-.9 0 -1.6 .4 -2.2 1.2 -2.8 4.2 -4.9 8.2 -9 8.2C2.4 39 .3 33.5 1.3 25.4 2.6 15.4 6.7 9 14.3 9z" fill="white"/>
      <path d="M14 15v9M9.5 19.5h9" stroke="#ff8a1f" stroke-width="3.4" stroke-linecap="round"/>
      <circle cx="31" cy="22.4" r="2.5" fill="#ff8a1f"/><circle cx="37.2" cy="16.6" r="2.5" fill="#ff8a1f"/>
    </svg>`,
  },
];

// Empty slots shown after the installed apps, so the shelf keeps its shape.
window.MAOS_EMPTY_SLOTS = 3;
