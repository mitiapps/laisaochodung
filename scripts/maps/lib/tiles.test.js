import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { beforeAll, describe, expect, it } from 'vitest';
import { TILES_DIR, buildAll, buildTiles, loadSignCodes } from '../build.js';
import { tileProblems, tileSetProblems } from './tiles.js';

/** @typedef {import('../../../src/contracts/map.js').GameMap} GameMap */

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
const MAPS = path.join(ROOT, 'data/maps');
const HALF = 100;

/** @type {Awaited<ReturnType<typeof buildTiles>>} */
let built;

beforeAll(async () => {
  built = await buildTiles(path.join(MAPS, TILES_DIR), await loadSignCodes(ROOT));
}, 60000);

/**
 * A deep copy of a built tile.
 * @param {number} i Tile index.
 * @returns {GameMap} Copy.
 */
function copyOf(i) {
  return structuredClone(built.maps[i]);
}

describe('endless tiles', () => {
  it('builds two to four tiles that fit together, with variety', () => {
    expect(built.list.tileM).toBe(2 * HALF);
    expect(built.list.tiles.length).toBeGreaterThanOrEqual(2);
    expect(built.list.tiles.length).toBeLessThanOrEqual(4);
    expect(tileSetProblems(built.maps, HALF)).toEqual([]);
    const junctions = built.maps.map((m) => m.junctions[0]);
    expect(junctions.some((j) => j.signalized)).toBe(true);
    expect(junctions.some((j) => !j.signalized && j.priorityRoadIds.length > 0)).toBe(true);
    expect(built.maps.some((m) => !m.junctions[0].signalized && m.crosswalks.length > 0)).toBe(true);
    for (const m of built.maps) {
      expect(m.obstacles.length, m.id).toBeGreaterThan(0);
      expect(m.props?.length ?? 0, m.id).toBeGreaterThan(0);
      const builtUp = m.zones.filter((z) => z.type === 'built-up');
      expect(builtUp, m.id).toHaveLength(1);
      expect(builtUp[0].polygon).toEqual([[-HALF, -HALF], [HALF, -HALF], [HALF, HALF], [-HALF, HALF]]);
      // Built-up everywhere, so no R.420 start sign repeats in every chunk.
      expect(builtUp[0].signIds, m.id).toEqual([]);
      expect(m.signs.filter((s) => s.code === 'R.420'), m.id).toEqual([]);
    }
  });

  it('keeps tiles out of the playable map index', async () => {
    const { entries } = await buildAll(MAPS, await loadSignCodes(ROOT));
    const ids = new Set(entries.map((e) => e.id));
    for (const id of built.list.tiles) expect(ids.has(id), id).toBe(false);
  }, 60000);

  it('fails a tile whose arm is off the edge midpoint', () => {
    const m = copyOf(0);
    for (const road of m.roads.filter((r) => r.id === 'tay')) {
      for (const lane of road.lanes) {
        lane.polygon = lane.polygon.map(([x, z]) => [x, z + 0.5]);
        lane.centerline = lane.centerline.map(([x, z]) => [x, z + 0.5]);
      }
    }
    const problems = tileProblems(m, HALF).problems.join('\n');
    expect(problems).toMatch(/not centred on the edge midpoint/u);
    expect(problems).toMatch(/edge w cross-section differs/u);
  });

  it('fails a tile whose arm stops short of the edge', () => {
    const m = copyOf(0);
    const road = m.roads.find((r) => r.id === 'dong');
    if (!road) throw new Error('no dong road');
    for (const lane of road.lanes) {
      lane.polygon = lane.polygon.map(([x, z]) => [x === HALF ? HALF - 1 : x, z]);
      lane.centerline = lane.centerline.map(([x, z]) => [x === HALF ? HALF - 1 : x, z]);
    }
    expect(tileProblems(m, HALF).problems.join('\n')).toMatch(/no arm ends on edge e/u);
  });

  it('fails a tile with a different pavement width, and a set whose tiles differ', () => {
    const m = copyOf(1);
    // Widen every pavement from 3 m to 3.5 m: its outer edge moves from ±6.5 m to ±7 m.
    const widen = (/** @type {number} */ v) => (v === 6.5 ? 7 : v === -6.5 ? -7 : v);
    for (const pv of m.pavements) pv.polygon = pv.polygon.map(([x, z]) => [widen(x), widen(z)]);
    expect(tileSetProblems([built.maps[0], m], HALF).join('\n')).toMatch(/differs from/u);
  });

  it('fails anything outside the square', () => {
    const m = copyOf(0);
    m.obstacles[0].footprint = m.obstacles[0].footprint.map(([x, z]) => [x + 2 * HALF, z]);
    expect(tileProblems(m, HALF).problems.join('\n')).toMatch(/lies outside the tile/u);
  });
});
