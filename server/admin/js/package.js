// package.js: what a package (.mgame, .mapp: docs/PACKAGES.md) says about
// itself, read in the browser before maOS Admin sends it to a console.

import { readZip } from './zip.js';

const PACKAGE = /^([a-z0-9][a-z0-9-]{0,63})\.(mgame|mapp)$/;

// {kind, id, name, ...}, or an Error.
export async function readPackage(name, bytes) {
  const m = PACKAGE.exec(name);
  if (!m) throw new Error(`${name} : un paquet s'appelle <id>.mgame ou <id>.mapp`);
  const kind = m[2] === 'mgame' ? 'game' : 'app';
  let info;
  try {
    const json = readZip(bytes).get(kind === 'game' ? 'game.json' : 'app.json');
    info = JSON.parse(new TextDecoder().decode(await json()));
  } catch (e) {
    throw new Error(`${name} : ce n'est pas un paquet maOS`);
  }
  if (info.id !== m[1] || !info.name) throw new Error(`${name} : son id doit être ${m[1]}, avec un nom`);
  return Object.assign({ kind }, info);
}
