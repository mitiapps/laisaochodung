import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { assertMap } from '../../contracts/assert-map.js';
import { headingOf, headingVector } from '../../geometry/index.js';
import {
  TILE_M,
  applyToWindowMap,
  chunkAt,
  chunkChoice,
  chunkOf,
  createWindowMap,
  isSeamEdge,
  loadedChunks,
  placeTile,
  windowChunks,
} from './index.js';

/** @typedef {import('../../contracts/map.js').GameMap} GameMap */
/** @typedef {import('./chunk.js').EndlessChunk} EndlessChunk */

const ROOT = new URL('../../../', import.meta.url);
const NAME = { vi: 'Phố vô tận' };

/**
 * The built tiles, in tile-list order (`npm run build:maps` writes them).
 * @returns {GameMap[]} Tiles.
 */
function loadTiles() {
  const list = JSON.parse(readFileSync(new URL('public/maps/endless/tiles.json', ROOT), 'utf8'));
  return list.tiles.map((/** @type {string} */ id) => JSON.parse(readFileSync(new URL(`public/maps/endless/${id}.json`, ROOT), 'utf8')));
}

/**
 * Sign codes of the sign table.
 * @returns {string[]} Codes.
 */
function signCodes() {
  const text = readFileSync(new URL('data/signs/signs.yaml', ROOT), 'utf8');
  return [...text.matchAll(/^- code: (\S+)/gmu)].map((m) => m[1]);
}

const tiles = loadTiles();

/**
 * Lane by id in a chunk.
 * @param {EndlessChunk} chunk Chunk.
 * @param {string} id Id without the prefix.
 * @returns {import('../../contracts/map.js').Lane} Lane.
 */
function laneOf(chunk, id) {
  const lane = chunk.elements.roads.flatMap((r) => r.lanes).find((l) => l.id === `${chunk.prefix}${id}`);
  if (!lane) throw new Error(`no lane ${id}`);
  return lane;
}

describe('endless chunks', () => {
  it('has two to four tiles', () => {
    expect(tiles.length).toBeGreaterThanOrEqual(2);
    expect(tiles.length).toBeLessThanOrEqual(4);
  });

  it('builds the same chunk for the same seed and coordinates, and a different one elsewhere', () => {
    const a = chunkAt(7, -3, 12, tiles);
    expect(chunkAt(7, -3, 12, tiles)).toEqual(a);
    expect(a.key).toBe('-3,12');
    expect(a.prefix).toBe('c-3_12:');
    expect(a.centre).toEqual([-600, 2400]);
    expect(a.bounds).toEqual({ minX: -700, maxX: -500, minZ: 2300, maxZ: 2500 });
    // Chunks never share element objects with the tile or with each other.
    const b = chunkAt(7, -3, 12, tiles);
    b.elements.roads[0].lanes[0].centerline[0][0] = 1e9;
    expect(chunkAt(7, -3, 12, tiles)).toEqual(a);
  });

  it('draws every tile and every rotation over a grid of chunks', () => {
    const seen = new Set();
    for (let cz = -6; cz <= 6; cz += 1) {
      for (let cx = -6; cx <= 6; cx += 1) {
        const c = chunkChoice(42, cx, cz, tiles.length);
        seen.add(`${c.tile}/${c.rotation}`);
      }
    }
    expect(seen.size).toBe(tiles.length * 4);
  });

  it('turns headings with the points: the start heading stays the heading of its lane', () => {
    for (const tile of tiles) {
      for (const rotation of /** @type {const} */ ([0, 1, 2, 3])) {
        const chunk = placeTile(tile, 2, -1, rotation);
        const lane = laneOf(chunk, 'tay-f0');
        const [p, q] = lane.centerline;
        expect(chunk.route.start.heading).toBeCloseTo(headingOf(q[0] - p[0], q[1] - p[1]), 9);
        const [hx, hz] = headingVector(chunk.route.start.heading);
        const [ux, uz] = headingVector((rotation * Math.PI) / 2);
        expect([hx, hz].map((v) => Math.round(v * 1e9) / 1e9 + 0)).toEqual([ux, uz].map((v) => Math.round(v * 1e9) / 1e9 + 0));
        // A sign keeps facing along the lane it stood by: a west-arm sign faces that arm's traffic.
        const westArm = ['s-r122-tay', 's-w208-tay', 's-p127'].map((id) => `${chunk.prefix}${id}`);
        const sign = chunk.elements.signs.find((s) => westArm.includes(s.id));
        if (sign) expect(sign.heading).toBeCloseTo(chunk.route.start.heading, 9);
        // The endless city never leaves the built-up area, so no chunk shows a start sign.
        expect(chunk.elements.signs.filter((s) => s.code === 'R.420')).toEqual([]);
        // Everything stays inside the chunk square, except nothing.
        for (const pv of chunk.elements.pavements) {
          for (const [x, z] of pv.polygon) {
            expect(x).toBeGreaterThanOrEqual(chunk.bounds.minX);
            expect(x).toBeLessThanOrEqual(chunk.bounds.maxX);
            expect(z).toBeGreaterThanOrEqual(chunk.bounds.minZ);
            expect(z).toBeLessThanOrEqual(chunk.bounds.maxZ);
          }
        }
      }
    }
  });

  it('meets every neighbour exactly: each lane leaving a chunk starts a lane of the next one on the same point', () => {
    /**
     * @param {EndlessChunk} a Chunk.
     * @param {EndlessChunk} b Its neighbour.
     * @param {'e' | 's'} side Side of `a` facing `b`.
     */
    const expectSeam = (a, b, side) => {
      const facing = side === 'e' ? 'w' : 'n';
      const aEnds = a.laneEnds.filter((e) => e.side === side);
      const bEnds = b.laneEnds.filter((e) => e.side === facing);
      expect(aEnds.length).toBeGreaterThan(0);
      expect(aEnds.length).toBe(bEnds.length);
      for (const e of aEnds) {
        const role = e.role === 'out' ? 'in' : 'out';
        const match = bEnds.filter((f) => f.role === role && f.point[0] === e.point[0] && f.point[1] === e.point[1]);
        expect(match, `${a.tileId}/${a.rotation} ${e.laneId} → ${b.tileId}/${b.rotation}`).toHaveLength(1);
      }
    };
    for (const ta of tiles) {
      for (const tb of tiles) {
        for (const ra of /** @type {const} */ ([0, 1, 2, 3])) {
          for (const rb of /** @type {const} */ ([0, 1, 2, 3])) {
            const a = placeTile(ta, 0, 0, ra);
            expectSeam(a, placeTile(tb, 1, 0, rb), 'e');
            expectSeam(a, placeTile(tb, 0, 1, rb), 's');
          }
        }
      }
    }
  });

  it('tells chunk-border edges from other edges', () => {
    expect(isSeamEdge([100, 3.5], [100, 6.5])).toBe(true);
    expect(isSeamEdge([-300, 3.5], [-300, 6.5])).toBe(true);
    expect(isSeamEdge([6.5, -100], [3.5, -100])).toBe(true);
    expect(isSeamEdge([100, 3.5], [96, 3.5])).toBe(false);
    expect(isSeamEdge([99, 3.5], [99, 6.5])).toBe(false);
    expect(isSeamEdge([200, 3.5], [200, 6.5])).toBe(false);
    expect(isSeamEdge([100, 3.5], [100.5, 6.5])).toBe(false);
  });

  it('finds the chunk of a position', () => {
    expect(chunkOf({ x: 0, z: 0 })).toEqual([0, 0]);
    expect(chunkOf([99, -99])).toEqual([0, 0]);
    expect(chunkOf([101, -101])).toEqual([1, -1]);
    expect(chunkOf([-301, 250])).toEqual([-2, 1]);
    expect(Object.is(chunkOf([-10, -10])[0], -0)).toBe(false);
  });
});

describe('endless window', () => {
  it('loads a 5 × 5 window around the start chunk, nearest first', () => {
    const w = windowChunks({ x: 10, z: 0 }, null);
    expect(w.state.centre).toEqual([0, 0]);
    expect(w.state.keys).toHaveLength(25);
    expect(w.add).toHaveLength(25);
    expect(w.add[0]).toEqual([0, 0]);
    const rings = w.add.map(([cx, cz]) => Math.max(Math.abs(cx), Math.abs(cz)));
    expect(rings).toEqual([...rings].sort((a, b) => a - b));
    expect(w.remove).toEqual([]);
  });

  it('recentres only past the hysteresis, adding the row ahead and removing the row behind', () => {
    const first = windowChunks({ x: 0, z: 0 }, null).state;
    const near = windowChunks({ x: TILE_M / 2 + 19, z: 0 }, first);
    expect(near.add).toEqual([]);
    expect(near.remove).toEqual([]);
    expect(near.state).toEqual(first);
    const past = windowChunks({ x: TILE_M / 2 + 21, z: 0 }, first);
    expect(past.state.centre).toEqual([1, 0]);
    expect(past.add).toEqual([[3, -2], [3, -1], [3, 0], [3, 1], [3, 2]].sort((a, b) => Math.abs(a[1]) - Math.abs(b[1]) || a[1] - b[1]));
    expect(past.remove).toEqual(['-2,-2', '-2,-1', '-2,0', '-2,1', '-2,2']);
    // Coming back one metre does not flip the window back.
    const back = windowChunks({ x: TILE_M / 2 - 1, z: 0 }, past.state);
    expect(back.add).toEqual([]);
    // A jump (a reset) replaces the whole window.
    const jump = windowChunks({ x: 5000, z: 5000 }, past.state);
    expect(jump.add).toHaveLength(25);
    expect(jump.remove).toHaveLength(25);
  });

  it('builds a valid window map with unique ids and per-chunk built-up zones', () => {
    const { map, state, chunks } = createWindowMap(tiles, { seed: 1, name: NAME });
    expect(map.kind).toBe('endless');
    expect(chunks).toHaveLength(25);
    expect(state.keys).toHaveLength(25);
    assertMap(map, { signCodes: signCodes() });
    expect(map.actors).toEqual([]);
    expect(map.traffic).toBeUndefined();
    const builtUp = map.zones.filter((z) => z.type === 'built-up');
    expect(builtUp).toHaveLength(25);
    for (const z of builtUp) {
      const xs = z.polygon.map((p) => p[0]);
      expect(Math.max(...xs) - Math.min(...xs)).toBe(TILE_M);
    }
    // The stub route starts on chunk (0, 0)'s west arm, in the eastbound kerb lane.
    expect(Math.abs(map.route.start.pos.x)).toBeLessThan(TILE_M / 2);
    expect(Math.abs(map.route.start.pos.z)).toBeLessThan(TILE_M / 2);
    expect(map.route.checkpoints).toEqual([]);
  });

  it('changes in place, and unload then reload leaves the map deep-equal', () => {
    const seed = 99;
    const { map, state } = createWindowMap(tiles, { seed, name: NAME });
    const fresh = structuredClone(map);
    const roads = map.roads;
    const step = windowChunks({ x: 250, z: 0 }, state);
    expect(step.add).toHaveLength(5);
    applyToWindowMap(map, step.add.map(([cx, cz]) => chunkAt(seed, cx, cz, tiles)), step.remove);
    expect(map.roads).toBe(roads);
    expect(loadedChunks(map).map((c) => c.key)).toEqual(step.state.keys);
    assertMap(map);
    expect(map).not.toEqual(fresh);
    const backStep = windowChunks({ x: 0, z: 0 }, step.state);
    applyToWindowMap(map, backStep.add.map(([cx, cz]) => chunkAt(seed, cx, cz, tiles)), backStep.remove);
    expect(backStep.state.keys).toEqual(state.keys);
    expect(map).toEqual(fresh);
    expect(() => applyToWindowMap(map, [chunkAt(seed, 0, 0, tiles)], [])).toThrow(/already loaded/u);
    expect(() => applyToWindowMap(map, [], ['50,50'])).toThrow(/not loaded/u);
  });
});
