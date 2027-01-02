// apps.js: maOS's own apps (YouTube, Navigateur, Steam, Bibliothèque, Manettes, Manette), the same on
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
//                'remote' -> this console becomes a controller (on the portable one only)
//   library      true -> on the console already, in the Bibliothèque as any app; taken off the home there
//   admin        true -> in the admin's profile only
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
    name: 'Navigateur',
    category: 'Application',
    library: true,
    open: 'program',                   // Firefox without ads (dock/internet.py)
    colors: ['#63e6b4', '#12b89a'],
    icon: `<svg viewBox="1 1 46 46" fill="none">
      <circle cx="24" cy="24" r="19.5" fill="white"/>
      <path d="M5 17.2h38M5 30.8h38M24 4.5c-11 11.5 -11 27.5 0 39M24 4.5c11 11.5 11 27.5 0 39" stroke="#12b89a" stroke-width="3"/>
    </svg>`,
  },
  {
    id: 'steam',
    name: 'Steam',
    category: 'Application',
    library: true,
    admin: true,                       // it buys and installs games
    open: 'program',                   // Steam's own interface (dock/steam.py)
    colors: ['#ffffff', '#ffffff'],
    icon: `<svg viewBox="0 0 24 24">
      <path fill="#171d25" d="M11.979 0C5.678 0 .511 4.86.022 11.037l6.432 2.658c.545-.371 1.203-.59 1.912-.59.063 0 .125.004.188.006l2.861-4.142V8.91c0-2.495 2.028-4.524 4.524-4.524 2.494 0 4.524 2.031 4.524 4.527s-2.03 4.525-4.524 4.525h-.105l-4.076 2.911c0 .052.004.105.004.159 0 1.875-1.515 3.396-3.39 3.396-1.635 0-3.016-1.173-3.331-2.727L.436 15.27C1.862 20.307 6.486 24 11.979 24c6.627 0 11.999-5.373 11.999-12S18.605 0 11.979 0zM7.54 18.21l-1.473-.61c.262.543.714.999 1.314 1.25 1.297.539 2.793-.076 3.332-1.375.263-.63.264-1.319.005-1.949s-.75-1.121-1.377-1.383c-.624-.26-1.29-.249-1.878-.03l1.523.63c.956.4 1.409 1.5 1.009 2.455-.397.957-1.497 1.41-2.454 1.012H7.54zm11.415-9.303c0-1.662-1.353-3.015-3.015-3.015-1.665 0-3.015 1.353-3.015 3.015 0 1.665 1.35 3.015 3.015 3.015 1.663 0 3.015-1.35 3.015-3.015zm-5.273-.005c0-1.252 1.013-2.266 2.265-2.266 1.249 0 2.266 1.014 2.266 2.266 0 1.251-1.017 2.265-2.266 2.265-1.253 0-2.265-1.014-2.265-2.265z"/>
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
