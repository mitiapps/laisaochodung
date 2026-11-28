/**
 * Static proof of the endless-map tiles and seams: a fixed 3 × 3 window map, built by
 * `src/world/endless/`, passes `assertMap`, carries no kerb on a chunk border, and the physics car
 * drives straight across two seams (and three junctions) in free mode with no contact, no reset and
 * no breach. Scored drives north and south down the middle column cross the two constant-z seams
 * with no breach within 3 m of a chunk border, on the window map without traffic and on the one
 * built with traffic (its seam joins in place). Unloading and reloading a chunk leaves the map
 * deep-equal.
 */

import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it } from 'vitest';
import { assertMap } from '../../../src/contracts/assert-map.js';
import { applyToWindowMap, chunkAt, createWindowMap, isSeamEdge, loadedChunks } from '../../../src/world/endless/index.js';
import { locate } from '../../../src/map-query/index.js';
import { buildWorldColliders } from '../../../src/sim/world-colliders.js';
import { headingOf } from '../../../src/geometry/index.js';
import { straightLine } from '../kinematic/drive.js';
import { drivePhysics, initRapier } from './driver.js';

/** @typedef {import('../../../src/contracts/index.js').GameMap} GameMap */

const ROOT = new URL('../../../', import.meta.url);
/** @type {import('../../../src/contracts/index.js').TrafficParams} */
const PARAMS = JSON.parse(readFileSync(new URL('src/generated/traffic-params.json', ROOT), 'utf8'));
const TILE_M = 200;

/**
 * The built tiles, in tile-list order.
 * @returns {GameMap[]} Tiles.
 */
function loadTiles() {
  const list = JSON.parse(readFileSync(new URL('public/maps/endless/tiles.json', ROOT), 'utf8'));
  return list.tiles.map((/** @type {string} */ id) => JSON.parse(readFileSync(new URL(`public/maps/endless/${id}.json`, ROOT), 'utf8')));
}

const tiles = loadTiles();

/**
 * The first seed whose middle row (chunks −1, 0 and 1 of row 0) holds three different tiles, at
 * least one of them turned, so the drive crosses seams between different tiles.
 * @returns {number} Seed.
 */
function variedSeed() {
  for (let seed = 1; seed < 10000; seed += 1) {
    const row = [-1, 0, 1].map((cx) => chunkAt(seed, cx, 0, tiles));
    if (new Set(row.map((c) => c.tileId)).size === 3 && row.some((c) => c.rotation !== 0)) return seed;
  }
  throw new Error('no varied seed');
}

/**
 * Whether a coordinate lies on a chunk border line.
 * @param {number} v Coordinate.
 * @returns {boolean} On a border.
 */
function onBorder(v) {
  const r = v / TILE_M + 0.5;
  return Math.abs(r - Math.round(r)) * TILE_M < 1e-3;
}

const SEED = variedSeed();

/**
 * The first seed whose middle column (chunks −1, 0 and 1 of column 0) holds three different tiles,
 * at least one of them turned, so north–south drives cross seams between different tiles.
 * @returns {number} Seed.
 */
function variedColumnSeed() {
  for (let seed = 1; seed < 10000; seed += 1) {
    const column = [-1, 0, 1].map((cz) => chunkAt(seed, 0, cz, tiles));
    if (new Set(column.map((c) => c.tileId)).size === 3 && column.some((c) => c.rotation !== 0)) return seed;
  }
  throw new Error('no varied column seed');
}

const COLUMN_SEED = variedColumnSeed();

/**
 * Distance of a coordinate from the nearest chunk border line.
 * @param {number} v Coordinate.
 * @returns {number} Distance, m.
 */
function borderGap(v) {
  const r = v / TILE_M + 0.5;
  return Math.abs(r - Math.round(r)) * TILE_M;
}

/**
 * X of the lane of chunk (0, 0) that runs along the middle column in direction `dir` (+1 north, −1
 * south): every tile has the same arm cross-section, so the lane runs on at that x through every
 * chunk of column 0.
 * @param {GameMap} map Window map.
 * @param {1 | -1} dir Travel direction along z.
 * @returns {number} Lane x.
 */
function columnLaneX(map, dir) {
  /** @type {number[]} */
  const xs = [];
  for (const road of map.roads) {
    for (const lane of road.lanes) {
      if (!lane.id.startsWith('c0_0:')) continue;
      const a = lane.centerline[0];
      const b = lane.centerline[lane.centerline.length - 1];
      // An arm lane that runs straight along z in the travel direction.
      if ((b[1] - a[1]) * dir > 0.99 * Math.hypot(b[0] - a[0], b[1] - a[1]) && Math.abs(a[0] - b[0]) < 1e-6) xs.push(a[0]);
    }
  }
  if (xs.length === 0) throw new Error(`no lane along z (${dir}) in chunk 0,0`);
  // The lane nearest the centre line, so the drive needs no lane change at a junction.
  return xs.reduce((best, x) => (Math.abs(x) < Math.abs(best) ? x : best));
}

/**
 * Drives straight down the middle column across both constant-z seams, scored.
 * @param {GameMap} map 3 × 3 window map of `COLUMN_SEED`.
 * @param {1 | -1} dir +1 north (+z), −1 south.
 * @returns {Promise<Awaited<ReturnType<typeof drivePhysics>>>} Run.
 */
function driveColumn(map, dir) {
  const x = columnLaneX(map, dir);
  const z0 = -285 * dir;
  // The drive loop runs the time limit plus 5 s; the driver waits at red lights on the way, so the
  // limit leaves room for three red phases.
  map.route = { ...map.route, start: { pos: { x, z: z0 }, heading: headingOf(0, dir) }, timeLimitS: 180 };
  /** @type {[number, number][]} */
  const path = [];
  for (let z = z0; z * dir <= 285; z += 0.5 * dir) path.push([x, z]);
  return drivePhysics(map, 'car-sedan', { path, sim: { route: 'off' } });
}

/**
 * A fresh 3 × 3 window map around chunk (0, 0).
 * @returns {GameMap} Map.
 */
function windowMap() {
  return createWindowMap(tiles, { seed: SEED, name: { vi: 'Phố vô tận' }, rings: 1 }).map;
}

beforeAll(async () => {
  await initRapier();
});

describe('endless seams on a static 3 × 3 window', () => {
  it('is a valid map of nine chunks', () => {
    const map = windowMap();
    expect(loadedChunks(map)).toHaveLength(9);
    assertMap(map);
  });

  it('builds no kerb on a chunk border, where the pavements run on into the next chunk', async () => {
    const R = await initRapier();
    const map = windowMap();
    // The filter has work to do: pavements end on the borders.
    const seamEdges = map.pavements.flatMap((pv) => pv.polygon.filter((a, i) => isSeamEdge(a, pv.polygon[(i + 1) % pv.polygon.length])));
    expect(seamEdges.length).toBeGreaterThan(0);
    const world = new R.World({ x: 0, y: -9.81, z: 0 });
    try {
      const tags = buildWorldColliders(R, world, map);
      const kerbs = [...tags].filter(([, tag]) => tag.kind === 'kerb').map(([handle]) => world.getCollider(handle).translation());
      expect(kerbs.length).toBeGreaterThan(0);
      for (const k of kerbs) expect(onBorder(k.x) || onBorder(k.z), `kerb at ${k.x}, ${k.z}`).toBe(false);
    } finally {
      world.free();
    }
  });

  it('drives straight across two seams and three junctions with no contact, reset or breach', async () => {
    const map = windowMap();
    // The middle row's east–west road runs through every chunk centre whatever the tile and its
    // turn; z = 1.75 is the eastbound kerb lane.
    // The drive loop runs the time limit plus 5 s: 67 s at the 30 km/h cruise ends near x = 260,
    // before the path ends (the driver does not stop there in free mode).
    map.route = { ...map.route, start: { pos: { x: -285, z: 1.75 }, heading: 0 }, timeLimitS: 62 };
    const path = straightLine(-285, 285, 1.75);
    const run = await drivePhysics(map, 'car-sedan', { path, sim: { route: 'off' } });
    const events = run.frames.flatMap((f) => f.events);
    expect(events.filter((e) => e.type === 'collision')).toEqual([]);
    expect(events.filter((e) => e.type === 'reset' || e.type === 'fall')).toEqual([]);
    expect(run.live.breaches).toEqual([]);
    expect(run.live.endedBy).not.toBe('crash');
    const xs = run.frames.map((f) => f.ego.pos.x);
    expect(Math.min(...xs)).toBeLessThan(-TILE_M / 2 - 150);
    expect(Math.max(...xs)).toBeGreaterThan(TILE_M / 2 + 150 - 5);
    for (const f of run.frames) expect(Math.abs(f.ego.pos.z - 1.75)).toBeLessThan(1);
    // Positive control: the drive was on the window map's lanes in all three chunks, through lanes
    // under the scorer's stop lines.
    const prefixes = new Set();
    for (const f of run.frames) {
      const laneId = locate(map, [f.ego.pos.x, f.ego.pos.z], f.ego.heading).laneId;
      if (laneId) prefixes.add(laneId.slice(0, laneId.indexOf(':') + 1));
    }
    expect([...prefixes].sort()).toEqual(['c-1_0:', 'c0_0:', 'c1_0:']);
    expect(map.stopLines.length).toBeGreaterThan(0);
    expect(JSON.stringify(run.live)).toBe(JSON.stringify(run.replay));
  }, 120000);

  for (const [label, dir] of /** @type {const} */ ([
    ['north', 1],
    ['south', -1],
  ])) {
    for (const withTraffic of [false, true]) {
      it(`drives ${label} across both constant-z seams${withTraffic ? ' on the traffic window' : ''} with no breach near a chunk border`, async () => {
        const { map } = createWindowMap(tiles, {
          seed: COLUMN_SEED,
          name: { vi: 'Phố vô tận' },
          rings: 1,
          ...(withTraffic ? { traffic: PARAMS } : {}),
        });
        const run = await driveColumn(map, dir);
        const events = run.frames.flatMap((f) => f.events);
        expect(events.filter((e) => e.type === 'reset' || e.type === 'fall')).toEqual([]);
        expect(events.filter((e) => e.type === 'collision')).toEqual([]);
        const nearSeam = run.live.breaches.filter((b) => borderGap(b.pos.z) < 3 || borderGap(b.pos.x) < 3);
        expect(nearSeam.map((b) => `${b.ruleId} at ${b.pos.x.toFixed(1)}, ${b.pos.z.toFixed(1)}`)).toEqual([]);
        // And none anywhere else: the legal driver stops at the reds on the way.
        expect(run.live.breaches).toEqual([]);
        // Positive control: the drive crossed both seams on the lanes of all three chunks.
        const zs = run.frames.map((f) => f.ego.pos.z * dir);
        expect(Math.min(...zs)).toBeLessThan(-TILE_M / 2 - 100);
        expect(Math.max(...zs)).toBeGreaterThan(TILE_M / 2 + 100);
        const prefixes = new Set();
        for (const f of run.frames) {
          const laneId = locate(map, [f.ego.pos.x, f.ego.pos.z], f.ego.heading).laneId;
          if (laneId) prefixes.add(laneId.slice(0, laneId.indexOf(':') + 1));
        }
        expect([...prefixes].sort()).toEqual(['c0_-1:', 'c0_0:', 'c0_1:']);
        expect(JSON.stringify(run.live)).toBe(JSON.stringify(run.replay));
      }, 120000);
    }
  }

  it('unloads and reloads a chunk to a deep-equal map', () => {
    const map = windowMap();
    const before = structuredClone(map);
    applyToWindowMap(map, [], ['1,0']);
    expect(map.roads.length).toBeLessThan(before.roads.length);
    applyToWindowMap(map, [chunkAt(SEED, 1, 0, tiles)], []);
    expect(map).toEqual(before);
  });
});
