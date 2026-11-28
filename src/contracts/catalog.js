/**
 * Catalog files: the built map index and the asset credits.
 */

/**
 * One entry of `public/maps/index.json` (`MapIndexEntry[]`).
 * @typedef {object} MapIndexEntry
 * @property {string} id Map id; the map is `public/maps/<id>.json`.
 * @property {import('./vehicle.js').LocalText} name Display name.
 * @property {'tutorial' | 'osm' | 'endless'} kind Map kind. An `endless` entry has no map file: the
 *   game assembles it from the tiles in `public/maps/endless/` and plays it in free mode only.
 * @property {number} lengthM Route length in metres; 0 for an `endless` entry.
 * @property {string} [attribution] Attribution shown with OSM maps.
 */

/**
 * One entry of `data/credits/credits.json` (`Credit[]`).
 * @typedef {object} Credit
 * @property {string} file Asset path relative to `public/`.
 * @property {string} title Work title.
 * @property {string} author Author.
 * @property {string} sourceUrl Where the asset was obtained.
 * @property {string} licence Licence name, e.g. `CC BY 3.0`.
 * @property {string} licenceUrl Licence URL.
 * @property {string} [creditLine] Exact credit line to show.
 * @property {boolean} ownWork Drawn for this project (Apache-2.0).
 */

export {};
