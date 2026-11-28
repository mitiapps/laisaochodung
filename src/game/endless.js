/**
 * The endless map in a run: loading its tiles into the first window map, and the streamer that keeps
 * the window around the ego while the run goes on.
 *
 * Loading: `loadEndlessMap` fetches `maps/endless/tiles.json` and every tile in that list's order
 * (the order the chunk picker indexes, so the same seed gives the same world), then
 * `openEndlessMap` builds the 5 × 5 window around chunk (0, 0) with `createWindowMap`. Given the
 * compiled traffic parameters it builds the endless map with traffic (`endless-traffic`): seam joins
 * and a traffic block that follow the window. The tile JSON is cached for the page, the window map
 * never is: every run gets a fresh one.
 *
 * Streaming: the session calls `streamer.step(egoPos)` before the first sim step of each animation
 * frame with the last frame's ego position, so catch-up steps never stack window changes. `windowChunks` says which chunks the window gains and loses (the centre moves only
 * past the hysteresis). The streamer queues both and applies at most one gained chunk per step,
 * paired with one lost chunk, so the window always holds exactly its 25 chunks and one step never
 * builds more than one. A queued gain the window loses again before it loads is dropped, and so is a
 * queued loss it gains back. Each change goes, in this order, into the window map
 * (`applyToWindowMap`), the map-query index (`setMapIndexParts`, which reindexes only the gained
 * chunk), the sim's colliders and the
 * renderer's chunk queue. The scorer reads the same map object, so it sees the window as it is.
 * On the map with traffic the sim moves its traffic onto each new window (`rebaseTraffic`).
 */

import { setMapIndexParts } from '../map-query/index.js';
import { applyToWindowMap, chunkAt, chunkKey, createWindowMap, loadedChunks, parseChunkKey, windowChunks } from '../world/endless/index.js';

/** @typedef {import('../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../contracts/vehicle.js').LocalText} LocalText */
/** @typedef {import('../contracts/telemetry.js').Pos2} Pos2 */
/** @typedef {import('../world/endless/chunk.js').EndlessChunk} EndlessChunk */
/** @typedef {import('../world/endless/window.js').WindowState} WindowState */
/** @typedef {import('../contracts/traffic.js').TrafficParams} TrafficParams */

/**
 * The chunk call of the sim and the renderer on an endless map (`Sim.applyChunks`,
 * `Renderer.applyChunks`).
 * @typedef {object} ChunkSink
 * @property {(added: EndlessChunk[], removed: string[]) => void} [applyChunks] Mirrors a window
 *   change: drop the removed chunk keys, add the added chunks.
 */

/**
 * The endless tile list, `public/maps/endless/tiles.json`, as the map build writes it.
 * @typedef {object} EndlessTileList
 * @property {LocalText} name Display name of the endless map without traffic.
 * @property {LocalText} trafficName Display name of the endless map with traffic.
 * @property {number} tileM Tile side in metres.
 * @property {string[]} tiles Tile ids; tile `<id>` is `public/maps/endless/<id>.json`.
 */

/**
 * What a window map was built from, kept beside it for its streamer.
 * @typedef {object} EndlessSource
 * @property {readonly GameMap[]} tiles Tiles, in tile-list order.
 * @property {number} seed Map seed.
 * @property {WindowState} state The window state the map was built with.
 */

/** @type {WeakMap<GameMap, EndlessSource>} */
const SOURCES = new WeakMap();

/**
 * Builds a fresh window map from the tiles, around chunk (0, 0), and remembers its source for
 * `createEndlessStreamer`.
 * @param {readonly GameMap[]} tiles Tiles, in tile-list order.
 * @param {{seed: number, name: LocalText, traffic?: TrafficParams}} options Map seed (32-bit
 *   unsigned), display name and, for the map with traffic, the compiled traffic parameters.
 * @returns {GameMap} Window map (`kind: 'endless'`).
 */
export function openEndlessMap(tiles, { seed, name, traffic }) {
  const { map, state } = createWindowMap(tiles, traffic ? { seed, name, traffic } : { seed, name });
  SOURCES.set(map, { tiles, seed, state });
  return map;
}

/**
 * Checks the parsed tile list.
 * @param {unknown} json Parsed `tiles.json`.
 * @returns {EndlessTileList} List.
 * @throws {Error} When the shape is wrong.
 */
export function parseTileList(json) {
  const list = /** @type {Partial<EndlessTileList> | null} */ (typeof json === 'object' ? json : null);
  if (
    !list ||
    typeof list.name?.vi !== 'string' ||
    typeof list.trafficName?.vi !== 'string' ||
    typeof list.tileM !== 'number' ||
    !Array.isArray(list.tiles) ||
    list.tiles.length === 0 ||
    !list.tiles.every((id) => typeof id === 'string' && /^[a-z0-9][a-z0-9-]{0,63}$/u.test(id))
  ) {
    throw new Error('Endless map: tiles.json is malformed');
  }
  return /** @type {EndlessTileList} */ (list);
}

/** @type {Map<string, Promise<{list: EndlessTileList, tiles: GameMap[]}>>} Tile loads per base URL. */
const TILE_LOADS = new Map();

/**
 * Fetches the tile list and the tiles, once per base URL; a failed load is forgotten so a retry
 * fetches again.
 * @param {typeof fetch} fetchFn Fetch.
 * @param {string} baseUrl Site base URL, ending in `/`.
 * @returns {Promise<{list: EndlessTileList, tiles: GameMap[]}>} List and tiles in list order.
 */
function loadTiles(fetchFn, baseUrl) {
  let load = TILE_LOADS.get(baseUrl);
  if (!load) {
    /**
     * @param {string} rel Path under `maps/endless/`.
     * @returns {Promise<unknown>} Parsed JSON.
     */
    const get = async (rel) => {
      const url = `${baseUrl}maps/endless/${rel}`;
      const res = await fetchFn(url);
      if (!res.ok) throw new Error(`Endless map: HTTP ${res.status} for ${url}`);
      return /** @type {unknown} */ (await res.json());
    };
    load = (async () => {
      const list = parseTileList(await get('tiles.json'));
      const tiles = await Promise.all(
        list.tiles.map(async (id) => {
          const tile = /** @type {GameMap} */ (await get(`${id}.json`));
          if (tile?.id !== id) throw new Error(`Endless map: maps/endless/${id}.json does not hold tile ${id}`);
          return tile;
        }),
      );
      return { list, tiles };
    })();
    TILE_LOADS.set(baseUrl, load);
    load.catch(() => TILE_LOADS.delete(baseUrl));
  }
  return load;
}

/**
 * Loads the tiles (cached) and builds a fresh first window for a run: the endless map without
 * traffic, or with `traffic` the endless map with traffic.
 * @param {number} seed Map seed (the run seed).
 * @param {{fetchFn?: typeof fetch, baseUrl?: string, traffic?: TrafficParams}} [options] Fetch, base
 *   URL and the compiled traffic parameters.
 * @returns {Promise<GameMap>} Window map.
 */
export async function loadEndlessMap(seed, { fetchFn = fetch, baseUrl = '/', traffic } = {}) {
  const { list, tiles } = await loadTiles(fetchFn, baseUrl);
  return traffic ? openEndlessMap(tiles, { seed, name: list.trafficName, traffic }) : openEndlessMap(tiles, { seed, name: list.name });
}

/**
 * The streamer of one run.
 * @typedef {object} EndlessStreamer
 * @property {(egoPos: Pos2) => {added: EndlessChunk[], removed: string[]} | null} step Follows the
 *   ego: updates the window and applies at most one queued change; returns it, or null when
 *   nothing changed.
 * @property {() => {chunks: number, pending: number}} stats Chunks loaded and chunk loads queued.
 */

/**
 * Creates the streamer of a window map built by `openEndlessMap` or `loadEndlessMap`.
 * @param {GameMap} map Window map; the sim, the scorer and the renderer of the run hold this object.
 * @param {{sim: ChunkSink, renderer?: ChunkSink | null}} sinks The run's sim (required) and renderer.
 * @returns {EndlessStreamer} Streamer.
 */
export function createEndlessStreamer(map, { sim, renderer = null }) {
  const source = SOURCES.get(map);
  if (!source) throw new Error('createEndlessStreamer needs a map built by openEndlessMap');
  if (typeof sim.applyChunks !== 'function') throw new Error('The sim cannot stream chunks: it has no applyChunks');
  let state = source.state;
  /** @type {[number, number][]} Chunks the window gained that are not loaded yet. */
  const toAdd = [];
  /** @type {string[]} Keys of loaded chunks the window lost. */
  const toRemove = [];

  /**
   * Squared distance of a chunk from the window centre.
   * @param {number} cx Chunk x.
   * @param {number} cz Chunk z.
   * @returns {number} Distance², in chunks.
   */
  const fromCentre = (cx, cz) => (cx - state.centre[0]) ** 2 + (cz - state.centre[1]) ** 2;

  return {
    step(egoPos) {
      const change = windowChunks(egoPos, state);
      state = change.state;
      if (change.add.length > 0 || change.remove.length > 0) {
        for (const [cx, cz] of change.add) {
          const back = toRemove.indexOf(chunkKey(cx, cz));
          if (back >= 0) toRemove.splice(back, 1);
          else toAdd.push([cx, cz]);
        }
        for (const key of change.remove) {
          const [cx, cz] = parseChunkKey(key);
          const queued = toAdd.findIndex(([x, z]) => x === cx && z === cz);
          if (queued >= 0) toAdd.splice(queued, 1);
          else toRemove.push(key);
        }
        // Every window has the same size, so gains and losses stay paired.
        if (toAdd.length !== toRemove.length) throw new Error(`Endless streamer out of balance: ${toAdd.length} loads, ${toRemove.length} unloads queued`);
        // Nearest the new centre first; the farthest loss goes first.
        toAdd.sort((a, b) => fromCentre(a[0], a[1]) - fromCentre(b[0], b[1]) || a[1] - b[1] || a[0] - b[0]);
        toRemove.sort((a, b) => {
          const [ax, az] = parseChunkKey(a);
          const [bx, bz] = parseChunkKey(b);
          return fromCentre(bx, bz) - fromCentre(ax, az) || az - bz || ax - bx;
        });
      }
      const next = toAdd.shift();
      if (!next) return null;
      const added = [chunkAt(source.seed, next[0], next[1], source.tiles)];
      const removed = [/** @type {string} */ (toRemove.shift())];
      applyToWindowMap(map, added, removed);
      setMapIndexParts(map, loadedChunks(map).map((c) => c.elements));
      sim.applyChunks(added, removed);
      renderer?.applyChunks?.(added, removed);
      return { added, removed };
    },
    stats() {
      return { chunks: loadedChunks(map).length, pending: toAdd.length };
    },
  };
}
