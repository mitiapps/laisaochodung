import { readFileSync } from 'node:fs';
import { describe, expect, it, vi } from 'vitest';
import { ENDLESS_TRAFFIC_MAP_ID, TILE_M, chunkAt, chunkKey, loadedChunks } from '../world/endless/index.js';
import * as mapQuery from '../map-query/index.js';
import { loadMap } from './browser.js';
import { createEndlessStreamer, loadEndlessMap, openEndlessMap, parseTileList } from './endless.js';

/** @typedef {import('../contracts/index.js').GameMap} GameMap */
/** @typedef {import('../world/endless/chunk.js').EndlessChunk} EndlessChunk */

/**
 * @param {string} rel Path under `public/maps/endless/`.
 * @returns {unknown} Parsed JSON.
 */
const tileJson = (rel) => JSON.parse(readFileSync(new URL(`../../public/maps/endless/${rel}`, import.meta.url), 'utf8'));
const LIST = /** @type {import('../../src/game/endless.js').EndlessTileList} */ (tileJson('tiles.json'));
/** @type {GameMap[]} */
const TILES = LIST.tiles.map((id) => /** @type {GameMap} */ (tileJson(`${id}.json`)));
const NAME = { vi: 'Phố vô tận' };
const PARAMS = /** @type {import('../contracts/traffic.js').TrafficParams} */ (
  JSON.parse(readFileSync(new URL('../generated/traffic-params.json', import.meta.url), 'utf8'))
);

/**
 * A fetch over the built tile files that counts its calls.
 * @returns {typeof fetch & {calls: string[]}} Fetch.
 */
function tileFetch() {
  /** @type {string[]} */
  const calls = [];
  const fn = /** @type {typeof fetch & {calls: string[]}} */ (
    /** @type {unknown} */ (
      async (/** @type {string} */ url) => {
        calls.push(url);
        const rel = url.replace(/^.*maps\/endless\//u, '');
        return { ok: true, status: 200, json: async () => tileJson(rel) };
      }
    )
  );
  fn.calls = calls;
  return fn;
}

/**
 * A streamer over a fresh window map, with recording sinks.
 * @param {number} [seed] Map seed.
 * @returns {{map: GameMap, streamer: import('./endless.js').EndlessStreamer, calls: string[], drawn: Set<string>}} Setup.
 */
function setup(seed = 3) {
  const map = openEndlessMap(TILES, { seed, name: NAME });
  /** @type {string[]} */
  const calls = [];
  const drawn = new Set(loadedChunks(map).map((c) => c.key));
  const streamer = createEndlessStreamer(map, {
    sim: {
      applyChunks(added, removed) {
        calls.push(`sim +${added.map((c) => c.key).join(' ')} -${removed.join(' ')}`);
      },
    },
    renderer: {
      applyChunks(added, removed) {
        calls.push('renderer');
        for (const key of removed) drawn.delete(key);
        for (const c of added) drawn.add(c.key);
      },
    },
  });
  return { map, streamer, calls, drawn };
}

describe('openEndlessMap', () => {
  it('builds a fresh 5 × 5 window around chunk (0, 0) each time', () => {
    const a = openEndlessMap(TILES, { seed: 3, name: NAME });
    const b = openEndlessMap(TILES, { seed: 3, name: NAME });
    expect(a).not.toBe(b);
    expect(a).toEqual(b);
    expect(a.kind).toBe('endless');
    expect(loadedChunks(a)).toHaveLength(25);
    expect(loadedChunks(a).map((c) => c.key)).toContain('0,0');
  });
});

describe('createEndlessStreamer', () => {
  it('refuses a map it did not build and a sim that cannot stream', () => {
    const { map } = setup();
    expect(() => createEndlessStreamer(structuredClone(map), { sim: { applyChunks() {} } })).toThrow(/openEndlessMap/u);
    expect(() => createEndlessStreamer(map, { sim: {} })).toThrow(/applyChunks/u);
  });

  it('does nothing while the ego stays inside the hysteresis', () => {
    const { streamer, calls } = setup();
    for (const x of [0, 50, 100, 119, -119]) expect(streamer.step({ x, z: 0 })).toBeNull();
    expect(calls).toEqual([]);
  });

  it('loads one chunk per step, paired with one unload, nearest first, sim before renderer', () => {
    const { map, streamer, calls, drawn } = setup();
    // Past the hysteresis east: the window gains column 3 and loses column −2.
    const first = streamer.step({ x: 121, z: 0 });
    expect(first?.added.map((c) => c.key)).toEqual([chunkKey(3, 0)]);
    expect(first?.removed).toHaveLength(1);
    expect(first?.removed[0].startsWith('-2,')).toBe(true);
    expect(calls).toEqual([`sim +3,0 -${first?.removed[0]}`, 'renderer']);
    expect(streamer.stats()).toEqual({ chunks: 25, pending: 4 });
    for (let i = 0; i < 4; i += 1) expect(streamer.step({ x: 121, z: 0 })).not.toBeNull();
    expect(streamer.step({ x: 121, z: 0 })).toBeNull();
    const keys = loadedChunks(map).map((c) => c.key);
    expect(keys).toHaveLength(25);
    for (let cz = -2; cz <= 2; cz += 1) {
      expect(keys).toContain(chunkKey(3, cz));
      expect(keys).not.toContain(chunkKey(-2, cz));
    }
    expect([...drawn].sort()).toEqual([...keys].sort());
    // The streamed chunk is the one the picker gives for that place.
    expect(loadedChunks(map).find((c) => c.key === '3,0')).toEqual(chunkAt(3, 3, 0, TILES));
  });

  it('drops queued loads the window loses again before they load', () => {
    const { map, streamer } = setup();
    const before = loadedChunks(map).map((c) => c.key).sort();
    streamer.step({ x: 121, z: 0 });
    // Back west past the hysteresis before the queue drains: the window returns to its start.
    streamer.step({ x: -121, z: 0 });
    for (let i = 0; i < 20; i += 1) streamer.step({ x: -121, z: 0 });
    // Centre (−1, 0): columns −3 … 1.
    const keys = loadedChunks(map).map((c) => c.key);
    expect(keys).toHaveLength(25);
    for (let cz = -2; cz <= 2; cz += 1) {
      expect(keys).toContain(chunkKey(-3, cz));
      expect(keys).not.toContain(chunkKey(3, cz));
      expect(keys).not.toContain(chunkKey(2, cz));
    }
    expect(streamer.stats().pending).toBe(0);
    expect(before).toContain('2,0');
  });

  it('keeps 25 chunks through a jump that replaces the whole window', () => {
    const { map, streamer } = setup();
    let steps = 0;
    while (streamer.step({ x: 10 * TILE_M, z: -10 * TILE_M }) !== null) {
      steps += 1;
      expect(loadedChunks(map)).toHaveLength(25);
    }
    expect(steps).toBe(25);
    expect(loadedChunks(map).map((c) => c.key)).toContain(chunkKey(10, -10));
  });

  it('answers map queries exactly as a full reindex would, after every chunk change', () => {
    const { map, streamer } = setup(5);
    // A staircase drive: chunks come and go on both axes, so parts are reindexed in many orders.
    const path = [];
    for (let i = 0; i <= 120; i += 1) path.push({ x: i * 5, z: 0 });
    for (let i = 1; i <= 120; i += 1) path.push({ x: 600, z: -i * 5 });
    for (let i = 1; i <= 120; i += 1) path.push({ x: 600 - i * 5, z: -600 });
    let changes = 0;
    for (const ego of path) {
      if (!streamer.step(ego)) continue;
      changes += 1;
      if (changes % 6 !== 1) continue;
      const fresh = /** @type {GameMap} */ (structuredClone(map));
      const { minX, maxX, minZ, maxZ } = boundsOf(loadedChunks(map));
      // Seam lines and chunk centres, plus a spread of points around the ego.
      const probes = [];
      for (let x = minX; x <= maxX; x += TILE_M / 2) for (let z = minZ; z <= maxZ; z += TILE_M / 4) probes.push({ x, z }, { x: z - minZ + minX, z: x - minX + minZ });
      for (let k = 0; k < 20; k += 1) probes.push({ x: ego.x + ((k * 37) % 81) - 40, z: ego.z + ((k * 53) % 81) - 40 });
      for (const p of probes) {
        for (const m of [map, fresh]) mapQuery.mapIndex(m);
        const both = (/** @type {(m: GameMap) => unknown} */ q) => expect(q(map)).toEqual(q(fresh));
        both((m) => mapQuery.locate(m, p, 0));
        both((m) => mapQuery.zonesAt(m, p, mapQuery.locate(m, p, 0).laneId).map((z) => z.id));
        both((m) => mapQuery.crossedLines(m, p, { x: p.x + 3, z: p.z - 2 }));
        both((m) => mapQuery.crosswalksNear(m, p, 6).map((c) => c.id));
        both((m) => mapQuery.pavementsAt(m, p).map((c) => c.id));
        both((m) => mapQuery.junctionsNear(m, [[p.x, p.z]], 15).map((j) => j.id));
        // The raw candidates, order included, over a box that spans chunks.
        for (const f of /** @type {const} */ (['lanes', 'junctions', 'zones', 'crosswalks', 'pavements', 'laneLines', 'stopLines', 'entries'])) {
          both((m) => mapQuery.mapIndex(m)[f].near([p.x, p.z], 60).map((c) => itemKey(c)));
        }
      }
      for (const road of fresh.roads) {
        expect(mapQuery.roadById(map, road.id)?.id).toBe(road.id);
        for (const lane of road.lanes) {
          expect(mapQuery.laneById(map, lane.id)?.lane.id).toBe(lane.id);
          expect(mapQuery.stopLinesForLane(map, lane.id).map((s) => s.id)).toEqual(mapQuery.stopLinesForLane(fresh, lane.id).map((s) => s.id));
        }
      }
      for (const sign of fresh.signs) expect(mapQuery.signById(map, sign.id)?.id).toBe(sign.id);
      for (const j of fresh.junctions) expect(mapQuery.junctionById(map, j.id)?.id).toBe(j.id);
    }
    expect(changes).toBeGreaterThan(20);
    // An unloaded chunk's ids are gone from the index.
    expect(mapQuery.laneById(map, `${chunkAt(5, 0, 0, TILES).prefix}tay-f0`)).toBeNull();
  });
});

/**
 * A short key of an index candidate: its id, or its lane's, or its lane line's road and points.
 * @param {object} c Candidate.
 * @returns {string} Key.
 */
function itemKey(c) {
  const k = /** @type {{id?: string, lane?: {id: string}, road?: {id: string}, line?: {polyline: unknown}}} */ (c);
  return k.id ?? k.lane?.id ?? `${k.road?.id}:${JSON.stringify(k.line?.polyline)}`;
}

/**
 * The square the chunks cover.
 * @param {EndlessChunk[]} chunks Chunks.
 * @returns {{minX: number, maxX: number, minZ: number, maxZ: number}} Bounds.
 */
function boundsOf(chunks) {
  return {
    minX: Math.min(...chunks.map((c) => c.bounds.minX)),
    maxX: Math.max(...chunks.map((c) => c.bounds.maxX)),
    minZ: Math.min(...chunks.map((c) => c.bounds.minZ)),
    maxZ: Math.max(...chunks.map((c) => c.bounds.maxZ)),
  };
}

describe('loading the endless map', () => {
  it('fetches the list and the tiles once, and builds a fresh window per load', async () => {
    const fetchFn = tileFetch();
    const a = await loadEndlessMap(5, { fetchFn, baseUrl: '/test-a/' });
    const b = await loadEndlessMap(5, { fetchFn, baseUrl: '/test-a/' });
    expect(fetchFn.calls).toEqual(['/test-a/maps/endless/tiles.json', ...LIST.tiles.map((/** @type {string} */ id) => `/test-a/maps/endless/${id}.json`)]);
    expect(a).not.toBe(b);
    expect(a).toEqual(openEndlessMap(TILES, { seed: 5, name: LIST.name }));
    expect(a.name).toEqual(LIST.name);
  });

  it('forgets a failed load so the next one fetches again', async () => {
    let fail = true;
    const ok = tileFetch();
    const fetchFn = /** @type {typeof fetch} */ (
      /** @type {unknown} */ (async (/** @type {string} */ url) => (fail ? { ok: false, status: 503, json: async () => null } : ok(url)))
    );
    await expect(loadEndlessMap(1, { fetchFn, baseUrl: '/test-b/' })).rejects.toThrow(/HTTP 503/u);
    fail = false;
    await expect(loadEndlessMap(1, { fetchFn, baseUrl: '/test-b/' })).resolves.toMatchObject({ kind: 'endless' });
  });

  it('loadMap routes the reserved id to the tiles with the given seed', async () => {
    const fetchFn = tileFetch();
    const map = await loadMap('endless', { fetchFn, baseUrl: '/test-c/', seed: 9 });
    expect(map).toEqual(openEndlessMap(TILES, { seed: 9, name: LIST.name }));
    expect(fetchFn.calls[0]).toBe('/test-c/maps/endless/tiles.json');
  });

  it('loads the endless map with traffic under its own id and name, from the same cached tiles', async () => {
    const fetchFn = tileFetch();
    const plain = await loadEndlessMap(4, { fetchFn, baseUrl: '/test-e/' });
    const busy = await loadEndlessMap(4, { fetchFn, baseUrl: '/test-e/', traffic: PARAMS });
    expect(fetchFn.calls).toHaveLength(1 + LIST.tiles.length);
    expect(plain.traffic).toBeUndefined();
    expect(busy.id).toBe(ENDLESS_TRAFFIC_MAP_ID);
    expect(busy.name).toEqual(LIST.trafficName);
    expect(busy.name).not.toEqual(plain.name);
    expect(busy.traffic?.maxAgents).toBeGreaterThan(0);
    expect(busy).toEqual(openEndlessMap(TILES, { seed: 4, name: LIST.trafficName, traffic: PARAMS }));
    // The same roads as the map without traffic: only the seam joins and the traffic block differ.
    expect(busy.roads).toEqual(plain.roads);
    expect(busy.laneJoins.length).toBeGreaterThan(plain.laneJoins.length);
  });

  it('loadMap routes the traffic id to the tiles and the compiled traffic parameters', async () => {
    const fetchFn = tileFetch();
    const map = await loadMap(ENDLESS_TRAFFIC_MAP_ID, { fetchFn, baseUrl: '/test-f/', seed: 9 });
    expect(map).toEqual(openEndlessMap(TILES, { seed: 9, name: LIST.trafficName, traffic: PARAMS }));
  });

  it('keeps the traffic block and its cap while the window streams, so the actor pool sized at the start holds', () => {
    // The renderer sizes its actor instances once, from `traffic.maxAgents` of the map it is built with.
    const map = openEndlessMap(TILES, { seed: 3, name: NAME, traffic: PARAMS });
    const traffic = map.traffic;
    const cap = traffic?.maxAgents;
    const streamer = createEndlessStreamer(map, { sim: { applyChunks() {} } });
    let changes = 0;
    for (let x = 0; x <= 1200; x += 10) if (streamer.step({ x, z: 0 })) changes += 1;
    expect(changes).toBeGreaterThan(10);
    expect(map.traffic).toBe(traffic);
    expect(map.traffic?.maxAgents).toBe(cap);
  });

  it('rejects a malformed tile list', () => {
    expect(parseTileList(LIST)).toBe(LIST);
    for (const bad of [null, [], { ...LIST, tiles: [] }, { ...LIST, name: 'x' }, { ...LIST, trafficName: undefined }, { ...LIST, tiles: ['../x'] }, { ...LIST, tileM: '200' }]) {
      expect(() => parseTileList(bad)).toThrow(/malformed/u);
    }
  });

  it('rejects a tile file that holds another tile', async () => {
    const ok = tileFetch();
    const fetchFn = vi.fn(async (/** @type {string} */ url) => {
      const res = await ok(url);
      if (url.endsWith(`${LIST.tiles[0]}.json`)) return { ...res, json: async () => ({ ...TILES[0], id: 'other' }) };
      return res;
    });
    await expect(loadEndlessMap(1, { fetchFn: /** @type {typeof fetch} */ (/** @type {unknown} */ (fetchFn)), baseUrl: '/test-d/' })).rejects.toThrow(/does not hold tile/u);
  });
});
