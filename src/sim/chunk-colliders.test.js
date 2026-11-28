import { readFileSync } from 'node:fs';
import RAPIER from '@dimforge/rapier3d-compat';
import { beforeAll, describe, expect, it } from 'vitest';
import { chunkAt } from '../world/endless/index.js';
import { chunkColliderSpecs, createChunkColliders } from './chunk-colliders.js';

/** @typedef {import('../contracts/index.js').GameMap} GameMap */

const ROOT = new URL('../../', import.meta.url);
/** @type {GameMap[]} */
const TILES = JSON.parse(readFileSync(new URL('public/maps/endless/tiles.json', ROOT), 'utf8')).tiles.map(
  (/** @type {string} */ id) => JSON.parse(readFileSync(new URL(`public/maps/endless/${id}.json`, ROOT), 'utf8')),
);

beforeAll(async () => {
  await RAPIER.init();
});

describe('chunk colliders', () => {
  it('tags a chunk on add, parks and untags it on remove, and reuses the parked colliders', () => {
    const world = new RAPIER.World({ x: 0, y: -9.81, z: 0 });
    try {
      /** @type {Map<number, import('./world-colliders.js').BodyTag>} */
      const tags = new Map();
      const cc = createChunkColliders(RAPIER, world, tags);
      const a = chunkAt(3, 0, 0, TILES);
      const n = chunkColliderSpecs(a).length;
      cc.add(a);
      expect(cc.counts()).toEqual({ active: n, pooled: 0, chunks: 1 });
      expect(tags.size).toBe(n);
      expect([...tags.values()].filter((t) => t.kind === 'ground')).toHaveLength(1);
      expect(() => cc.add(a)).toThrow(/already/);

      cc.remove(a.key, new Map());
      expect(cc.counts()).toEqual({ active: 0, pooled: n, chunks: 0 });
      expect(tags.size).toBe(0);
      expect(() => cc.remove(a.key, new Map())).toThrow(/no colliders/);

      // Reloading the chunk takes every collider from the pool: none is created.
      cc.add(chunkAt(3, 0, 0, TILES));
      expect(world.colliders.len()).toBe(n);
      expect(cc.counts()).toEqual({ active: n, pooled: 0, chunks: 1 });
    } finally {
      world.free();
    }
  });

  it("forgets the contact episodes of a removed chunk's named bodies but keeps the shared kerb key", () => {
    const world = new RAPIER.World({ x: 0, y: -9.81, z: 0 });
    try {
      const cc = createChunkColliders(RAPIER, world, new Map());
      const chunk = chunkAt(3, 0, 0, TILES);
      const named = chunkColliderSpecs(chunk).find((s) => s.tag.kind === 'static');
      expect(named).toBeDefined();
      const key = `static:${named?.tag.id}`;
      cc.add(chunk);
      const memory = new Map([
        [key, 10],
        ['kerb:', 10],
        ['static:elsewhere', 10],
      ]);
      cc.remove(chunk.key, memory);
      expect([...memory.keys()].sort()).toEqual(['kerb:', 'static:elsewhere']);
    } finally {
      world.free();
    }
  });
});
