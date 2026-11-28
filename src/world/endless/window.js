/**
 * The endless window map: one mutable `GameMap` (`kind: 'endless'`) holding every chunk within
 * `rings` chunks of a centre chunk, which follows the ego with hysteresis.
 *
 * - `windowChunks` (pure) says which chunks to add and remove for an ego position.
 * - `applyToWindowMap` puts chunk elements into the map and takes them out, in place: the map
 *   object and its collection arrays stay the same objects, so every consumer holding the map (the
 *   scorer, the sim) sees the new window. Each collection is refilled from the loaded chunks in
 *   chunk order (row, then column), so the map is a pure function of the set of loaded chunks: a
 *   chunk removed and loaded again leaves a map deep-equal to one that never lost it.
 * - After a change the caller updates the map-query index (`setMapIndexParts` with the loaded chunks'
 *   elements, or `forgetMapIndex`), which `src/world`
 *   cannot import.
 */

import { MAP_SCHEMA_VERSION } from '../../contracts/map.js';
import { CHUNK_COLLECTIONS, TILE_M, chunkAt, chunkKey, chunkOf, parseChunkKey } from './chunk.js';
import { endlessTrafficConfig, endlessTrafficSetup, seamLinks } from './traffic.js';

/** @typedef {import('../../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../../contracts/telemetry.js').Vec2} Vec2 */
/** @typedef {import('../../contracts/telemetry.js').Pos2} Pos2 */
/** @typedef {import('./chunk.js').EndlessChunk} EndlessChunk */

/** Chunk rings kept around the centre chunk: 2 gives a 5 × 5 window. */
export const WINDOW_RINGS = 2;
/** How far (m) the ego must leave the centre chunk before the window recentres (design). */
export const WINDOW_HYSTERESIS_M = 20;
/** Run time limit of the stub route (s): free mode ignores it, the contract needs one. */
export const ENDLESS_TIME_LIMIT_S = 86400;
/** Id of the endless map without traffic. */
export const ENDLESS_MAP_ID = 'endless';
/** Id of the endless map with NPC traffic (a window map built with the `traffic` option). */
export const ENDLESS_TRAFFIC_MAP_ID = 'endless-traffic';

/**
 * Whether a map id names one of the endless maps, which the game assembles from the tiles and runs
 * in free mode only.
 * @param {string} id Map id.
 * @returns {boolean} An endless map id.
 */
export function isEndlessMapId(id) {
  return id === ENDLESS_MAP_ID || id === ENDLESS_TRAFFIC_MAP_ID;
}

/**
 * Where the window is: its centre chunk and the keys of the chunks it holds, sorted in chunk
 * order.
 * @typedef {object} WindowState
 * @property {[number, number]} centre Centre chunk `[cx, cz]`.
 * @property {string[]} keys Loaded chunk keys.
 */

/**
 * Change of the window for one ego position.
 * @typedef {object} WindowChange
 * @property {WindowState} state The window after the change (the same centre and keys when
 *   nothing changes).
 * @property {[number, number][]} add Chunks to load, nearest the new centre first (by distance
 *   between chunk centres, ties by row then column).
 * @property {string[]} remove Keys of the chunks to unload, in chunk order.
 */

/**
 * Chunk order: row, then column.
 * @param {string} a Key.
 * @param {string} b Key.
 * @returns {number} Comparison.
 */
function byChunk(a, b) {
  const [ax, az] = parseChunkKey(a);
  const [bx, bz] = parseChunkKey(b);
  return az - bz || ax - bx;
}

/**
 * The chunks a window centred on `centre` holds, in chunk order.
 * @param {[number, number]} centre Centre chunk.
 * @param {number} rings Rings.
 * @returns {string[]} Keys.
 */
function windowKeys(centre, rings) {
  /** @type {string[]} */
  const keys = [];
  for (let dz = -rings; dz <= rings; dz += 1) {
    for (let dx = -rings; dx <= rings; dx += 1) keys.push(chunkKey(centre[0] + dx, centre[1] + dz));
  }
  return keys;
}

/**
 * Which chunks to add and remove for an ego position. The centre moves to the ego's chunk only
 * once the ego is more than `hysteresisM` outside the current centre chunk, so driving along a
 * border does not flip the window back and forth. With 2 rings, 200 m chunks and 20 m hysteresis
 * the window reaches at least 380 m ahead of the ego, beyond the 300 m far plane.
 * @param {Pos2 | Vec2} egoPos Ego position.
 * @param {WindowState | null} current The window now, or null before the first load.
 * @param {{rings?: number, hysteresisM?: number, tileM?: number}} [options] Options.
 * @returns {WindowChange} Change.
 */
export function windowChunks(egoPos, current, options = {}) {
  const rings = options.rings ?? WINDOW_RINGS;
  const hysteresisM = options.hysteresisM ?? WINDOW_HYSTERESIS_M;
  const tileM = options.tileM ?? TILE_M;
  const [x, z] = Array.isArray(egoPos) ? egoPos : [egoPos.x, egoPos.z];
  const here = chunkOf([x, z], tileM);
  /** @type {[number, number]} */
  let centre = here;
  if (current) {
    const [cx, cz] = current.centre;
    const limit = tileM / 2 + hysteresisM;
    const stay = Math.abs(x - cx * tileM) <= limit && Math.abs(z - cz * tileM) <= limit;
    centre = stay ? [cx, cz] : here;
  }
  const keys = windowKeys(centre, rings);
  const had = new Set(current?.keys ?? []);
  const want = new Set(keys);
  const add = keys
    .filter((k) => !had.has(k))
    .map(parseChunkKey)
    .sort((a, b) => {
      const da = (a[0] - centre[0]) ** 2 + (a[1] - centre[1]) ** 2;
      const db = (b[0] - centre[0]) ** 2 + (b[1] - centre[1]) ** 2;
      return da - db || a[1] - b[1] || a[0] - b[0];
    });
  const remove = [...had].filter((k) => !want.has(k)).sort(byChunk);
  return { state: { centre, keys }, add, remove };
}

/** Loaded chunks of each window map. */
/** @type {WeakMap<GameMap, Map<string, EndlessChunk>>} */
const LOADED = new WeakMap();
/** Traffic setup of each window map created with traffic. */
/** @type {WeakMap<GameMap, import('./traffic.js').EndlessTrafficSetup>} */
const TRAFFIC = new WeakMap();

/**
 * The chunks a window map holds now, in chunk order.
 * @param {GameMap} map Window map.
 * @returns {EndlessChunk[]} Chunks.
 */
export function loadedChunks(map) {
  const loaded = LOADED.get(map);
  if (!loaded) return [];
  return [...loaded.keys()].sort(byChunk).map((k) => /** @type {EndlessChunk} */ (loaded.get(k)));
}

/**
 * Adds and removes chunks of a window map in place, then refills every element collection from
 * the loaded chunks in chunk order (`laneJoins` sorted by `fromLaneId`, as the contract says). The
 * map object and its arrays are kept. On a map created with traffic, `laneJoins` also gets the
 * seam joins between loaded chunks and the `traffic` block (the same object) is rebuilt for the new
 * window (`src/world/endless/traffic.js`); both stay a pure function of the loaded chunks. Update
 * the map-query index afterwards (`setMapIndexParts` or `forgetMapIndex`).
 * @param {GameMap} map Window map (changed in place).
 * @param {readonly EndlessChunk[]} add Chunks to load; none may be loaded already.
 * @param {readonly string[]} remove Keys of loaded chunks to unload.
 * @returns {void}
 */
export function applyToWindowMap(map, add, remove) {
  let loaded = LOADED.get(map);
  if (!loaded) {
    loaded = new Map();
    LOADED.set(map, loaded);
  }
  for (const key of remove) {
    if (!loaded.delete(key)) throw new Error(`chunk ${key} is not loaded`);
  }
  for (const chunk of add) {
    if (loaded.has(chunk.key)) throw new Error(`chunk ${chunk.key} is already loaded`);
    loaded.set(chunk.key, chunk);
  }
  const chunks = loadedChunks(map);
  const m = /** @type {Record<string, unknown[]>} */ (/** @type {unknown} */ (map));
  for (const name of CHUNK_COLLECTIONS) {
    const arr = m[name] ?? (m[name] = []);
    arr.length = 0;
    for (const chunk of chunks) {
      for (const e of /** @type {Record<string, unknown[]>} */ (/** @type {unknown} */ (chunk.elements))[name]) arr.push(e);
    }
  }
  const setup = TRAFFIC.get(map);
  if (setup) {
    const links = seamLinks(chunks);
    /** @type {import('../../contracts/map.js').LaneJoin[]} */
    const joins = m.laneJoins;
    for (const j of links.joins) joins.push(j);
    const traffic = endlessTrafficConfig(chunks, links, setup);
    if (map.traffic) Object.assign(map.traffic, traffic);
    else map.traffic = traffic;
  }
  map.laneJoins?.sort((a, b) => (a.fromLaneId < b.fromLaneId ? -1 : a.fromLaneId > b.fromLaneId ? 1 : 0));
}

/**
 * Creates the window map around chunk (0, 0) with every chunk of the first window loaded. Its
 * route is a stub: chunk (0, 0)'s tile start pose and finish area, no checkpoints, a one-day time
 * limit; free mode never scores it. The environment is the first tile's. With `traffic` (the
 * compiled traffic parameters, whose `endless` section it reads) the map runs NPC traffic: it gets
 * seam joins and a `traffic` block that follow the window (`applyToWindowMap`), and its id is
 * `ENDLESS_TRAFFIC_MAP_ID` instead of `ENDLESS_MAP_ID`.
 * @param {readonly GameMap[]} tiles Tiles, in the tile index order (sorted by id).
 * @param {{seed: number, name: import('../../contracts/vehicle.js').LocalText, rings?: number, hysteresisM?: number, tileM?: number, traffic?: import('../../contracts/traffic.js').TrafficParams}} options
 *   Map seed (a 32-bit integer), display name, window options and traffic parameters.
 * @returns {{map: GameMap, state: WindowState, chunks: EndlessChunk[]}} The map, the window state
 *   and the chunks loaded.
 */
export function createWindowMap(tiles, options) {
  if (tiles.length === 0) throw new RangeError('createWindowMap needs at least one tile');
  const tileM = options.tileM ?? TILE_M;
  const home = chunkAt(options.seed, 0, 0, tiles, tileM);
  /** @type {GameMap} */
  const map = {
    schemaVersion: MAP_SCHEMA_VERSION,
    id: options.traffic ? ENDLESS_TRAFFIC_MAP_ID : ENDLESS_MAP_ID,
    name: options.name,
    kind: 'endless',
    environment: { ...tiles[0].environment },
    route: { start: home.route.start, checkpoints: [], finish: home.route.finish, timeLimitS: ENDLESS_TIME_LIMIT_S },
    roads: [],
    junctions: [],
    zones: [],
    stopLines: [],
    signals: [],
    crosswalks: [],
    restrictions: [],
    entries: [],
    pavements: [],
    signs: [],
    obstacles: [],
    actors: [],
    connectors: [],
    conflicts: [],
    laneJoins: [],
    props: [],
    laneArrows: [],
  };
  if (options.traffic) {
    const params = options.traffic.endless;
    if (!params) throw new Error('createWindowMap traffic needs the endless section of the traffic parameters');
    TRAFFIC.set(
      map,
      endlessTrafficSetup(tiles, params, {
        seed: options.seed,
        rings: options.rings ?? WINDOW_RINGS,
        hysteresisM: options.hysteresisM ?? WINDOW_HYSTERESIS_M,
        tileM,
      }),
    );
  }
  const change = windowChunks(home.route.start.pos, null, options);
  const chunks = change.add.map(([cx, cz]) => (cx === 0 && cz === 0 ? home : chunkAt(options.seed, cx, cz, tiles, tileM)));
  applyToWindowMap(map, chunks, []);
  return { map, state: change.state, chunks };
}
