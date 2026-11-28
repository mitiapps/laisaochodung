import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { assertMap } from '../../contracts/assert-map.js';
import { buildLaneGraph } from '../traffic/lane-graph.js';
import {
  TILE_M,
  WINDOW_HYSTERESIS_M,
  WINDOW_RINGS,
  applyToWindowMap,
  chunkAt,
  createWindowMap,
  endlessMaxAgents,
  endlessSpawnRing,
  loadedChunks,
  seamLinks,
  windowChunks,
} from './index.js';

/** @typedef {import('../../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../../contracts/traffic.js').TrafficParams} TrafficParams */

const ROOT = new URL('../../../', import.meta.url);
const NAME = { vi: 'Phố vô tận' };
/** @type {TrafficParams} */
const PARAMS = JSON.parse(readFileSync(new URL('src/generated/traffic-params.json', ROOT), 'utf8'));
const ENDLESS = /** @type {import('../../contracts/traffic.js').EndlessTrafficParams} */ (PARAMS.endless);

/**
 * The built tiles, in tile-list order.
 * @returns {GameMap[]} Tiles.
 */
function loadTiles() {
  const list = JSON.parse(readFileSync(new URL('public/maps/endless/tiles.json', ROOT), 'utf8'));
  return list.tiles.map((/** @type {string} */ id) => JSON.parse(readFileSync(new URL(`public/maps/endless/${id}.json`, ROOT), 'utf8')));
}

const tiles = loadTiles();

describe('endless traffic links', () => {
  it('joins every lane end facing a loaded neighbour and leaves the window edge to sources and sinks', () => {
    const { map } = createWindowMap(tiles, { seed: 7, name: NAME, rings: 1, traffic: PARAMS });
    const chunks = loadedChunks(map);
    const links = seamLinks(chunks);
    // 3 × 3 chunks: 12 inner borders, one lane each way across each.
    expect(links.joins).toHaveLength(24);
    // 12 outer chunk edges, one lane in and one out on each.
    expect(links.sources).toHaveLength(12);
    expect(links.sinks).toHaveLength(12);
    const ends = new Map(chunks.flatMap((c) => c.laneEnds.map((e) => [`${e.laneId}/${e.role}`, e])));
    for (const j of links.joins) {
      const a = ends.get(`${j.fromLaneId}/out`);
      const b = ends.get(`${j.toLaneId}/in`);
      expect(a && b).toBeTruthy();
      expect(Math.hypot(a.point[0] - b.point[0], a.point[1] - b.point[1])).toBeLessThan(1e-6);
      expect(j.fromLaneId.split(':')[0]).not.toBe(j.toLaneId.split(':')[0]);
    }
    expect([...links.sources].sort()).toEqual(links.sources);
    expect(map.traffic?.sources.map((s) => s.laneId)).toEqual(links.sources);
    expect(map.traffic?.sinks).toEqual(links.sinks);
  });

  it('builds a valid traffic map whose lane graph has no dead end', () => {
    const { map } = createWindowMap(tiles, { seed: 7, name: NAME, rings: 1, traffic: PARAMS });
    assertMap(map);
    const graph = buildLaneGraph(map, PARAMS.behaviour, undefined, PARAMS.speedDefaults);
    expect(graph.edges.filter((e) => e.kind === 'lane' && e.deadEnd)).toEqual([]);
    for (const j of map.laneJoins ?? []) {
      expect(graph.edges[/** @type {number} */ (graph.edgeIndex.get(j.fromLaneId))].next).toEqual([graph.edgeIndex.get(j.toLaneId)]);
    }
    const t = /** @type {import('../../contracts/map.js').TrafficConfig} */ (map.traffic);
    expect(t.seed).toBe(7);
    expect(t.mix).toEqual(Object.entries(ENDLESS.mix).map(([model, share]) => ({ model, share })));
    expect(Object.keys(t.densityPerKm).sort()).toEqual(map.roads.map((r) => r.id).sort());
    expect(t.sources.every((s) => s.ratePerH === Math.round(ENDLESS.densityPerKm * ENDLESS.sourceFreeSpeedKmh))).toBe(true);
  });

  it('cuts the outer spawn ring to what the window always holds around the ego', () => {
    expect(endlessSpawnRing(ENDLESS, { rings: WINDOW_RINGS, hysteresisM: WINDOW_HYSTERESIS_M })).toEqual([60, 300]);
    expect(endlessSpawnRing(ENDLESS, { rings: 1, hysteresisM: WINDOW_HYSTERESIS_M })).toEqual([60, TILE_M - WINDOW_HYSTERESIS_M]);
    expect(() => endlessSpawnRing({ ...ENDLESS, spawnRingM: [200, 300] }, { rings: 1, hysteresisM: 20 })).toThrow(/inner spawn ring/);
  });

  it('sizes the agent cap from the tiles and the ring only, the same for any window', () => {
    const outer = 300;
    const cap = endlessMaxAgents(tiles, ENDLESS.densityPerKm, outer);
    // A tile holds 764 m of lanes; the 300 m disc covers about 7 tiles' area, a little more where
    // it is centred on a junction.
    expect(cap).toBeGreaterThan(Math.floor((ENDLESS.densityPerKm * 0.764 * Math.PI * outer ** 2) / TILE_M ** 2));
    expect(cap).toBeLessThan(2 * ENDLESS.densityPerKm * 0.764 * 9);
    const a = createWindowMap(tiles, { seed: 7, name: NAME, traffic: PARAMS }).map;
    const b = createWindowMap(tiles, { seed: 99, name: NAME, traffic: PARAMS }).map;
    expect(a.traffic?.maxAgents).toBe(cap);
    expect(b.traffic?.maxAgents).toBe(cap);
  });

  it('keeps the joins and the traffic block a pure function of the loaded chunks', () => {
    const fresh = () => createWindowMap(tiles, { seed: 7, name: NAME, rings: 1, traffic: PARAMS });
    const { map, state } = fresh();
    const traffic = map.traffic;
    const step = windowChunks({ x: TILE_M / 2 + WINDOW_HYSTERESIS_M + 1, z: 0 }, state, { rings: 1 });
    applyToWindowMap(map, step.add.map(([cx, cz]) => chunkAt(7, cx, cz, tiles)), step.remove);
    expect(map.traffic).toBe(traffic);
    assertMap(map);
    const back = windowChunks({ x: 0, z: 0 }, step.state, { rings: 1 });
    applyToWindowMap(map, back.add.map(([cx, cz]) => chunkAt(7, cx, cz, tiles)), back.remove);
    expect(map).toEqual(fresh().map);
  });

  it('leaves the map without traffic untouched: no traffic block, no seam joins', () => {
    const { map } = createWindowMap(tiles, { seed: 7, name: NAME, rings: 1 });
    expect(map.traffic).toBeUndefined();
    expect(map.laneJoins).toEqual(loadedChunks(map).flatMap((c) => c.elements.laneJoins));
  });
});
