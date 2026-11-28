/**
 * Static colliders of the endless map, chunk by chunk. Each loaded chunk owns a ground box under
 * its tile square plus the kerb, obstacle and solid prop colliders of its elements (seam kerbs
 * skipped, `staticColliderSpecs`). Unloading a chunk parks its colliders, disabled, in a pool per
 * shape, and a later chunk reuses them with every property set again; a collider's tag is set and
 * deleted in the same call as it is enabled and parked, so a stale handle never names a body.
 *
 * Call `add` and `remove` between sim steps only, never while contact events are drained.
 */

import { createSpecCollider, groundSpec, staticColliderSpecs } from './world-colliders.js';
import { headingQuat } from '../physics/vehicle.js';

/** @typedef {typeof import('@dimforge/rapier3d-compat').default} Rapier */
/** @typedef {import('@dimforge/rapier3d-compat').World} World */
/** @typedef {import('@dimforge/rapier3d-compat').Collider} Collider */
/** @typedef {import('./world-colliders.js').BodyTag} BodyTag */
/** @typedef {import('./world-colliders.js').ColliderSpec} ColliderSpec */
/** @typedef {import('./world-colliders.js').ContactMemory} ContactMemory */
/** @typedef {import('../world/endless/chunk.js').EndlessChunk} EndlessChunk */

/**
 * @typedef {object} ChunkColliders
 * @property {(chunk: EndlessChunk) => void} add Builds a chunk's colliders; throws when it is loaded.
 * @property {(key: string, memory: ContactMemory) => void} remove Parks a loaded chunk's colliders
 *   and forgets the contact episodes of its named bodies; throws when it is not loaded.
 * @property {() => {active: number, pooled: number, chunks: number}} counts Enabled colliders,
 *   parked colliders and loaded chunks.
 */

/**
 * The ground box and static colliders of one chunk.
 * @param {EndlessChunk} chunk Chunk.
 * @returns {ColliderSpec[]} Specs.
 */
export function chunkColliderSpecs(chunk) {
  return [groundSpec(chunk.bounds), ...staticColliderSpecs(chunk.elements, true)];
}

/**
 * Creates the chunk collider manager.
 * @param {Rapier} R Rapier.
 * @param {World} world World.
 * @param {Map<number, BodyTag>} tags Tags by collider handle, shared with the sim (changed in place).
 * @returns {ChunkColliders} Manager.
 */
export function createChunkColliders(R, world, tags) {
  /** @type {Record<ColliderSpec['shape'], Collider[]>} */
  const pool = { cuboid: [], cylinder: [] };
  /** @type {Map<string, {colliders: {c: Collider, shape: ColliderSpec['shape']}[], ids: Set<string>}>} */
  const loaded = new Map();
  let active = 0;

  /**
   * A collider for the spec: a parked one of its shape set up again, or a new one.
   * @param {ColliderSpec} spec Spec.
   * @returns {Collider} Enabled collider.
   */
  const acquire = (spec) => {
    const c = pool[spec.shape].pop();
    if (!c) return createSpecCollider(R, world, spec);
    if (spec.shape === 'cylinder') {
      c.setHalfHeight(spec.half.y);
      c.setRadius(spec.half.x);
    } else {
      c.setHalfExtents(spec.half);
    }
    c.setTranslation(spec.pos);
    c.setRotation(headingQuat(spec.heading));
    c.setFriction(spec.friction);
    c.setCollisionGroups(spec.groups);
    c.setEnabled(true);
    return c;
  };

  return {
    add(chunk) {
      if (loaded.has(chunk.key)) throw new Error(`chunk ${chunk.key} already has colliders`);
      /** @type {{c: Collider, shape: ColliderSpec['shape']}[]} */
      const colliders = [];
      /** @type {Set<string>} */
      const ids = new Set();
      for (const spec of chunkColliderSpecs(chunk)) {
        const c = acquire(spec);
        tags.set(c.handle, spec.tag);
        colliders.push({ c, shape: spec.shape });
        if (spec.tag.id !== null) ids.add(`${spec.tag.kind}:${spec.tag.id}`);
      }
      loaded.set(chunk.key, { colliders, ids });
      active += colliders.length;
    },

    remove(key, memory) {
      const entry = loaded.get(key);
      if (!entry) throw new Error(`chunk ${key} has no colliders`);
      for (const { c, shape } of entry.colliders) {
        c.setEnabled(false);
        tags.delete(c.handle);
        pool[shape].push(c);
      }
      // Kerbs share one key across every chunk, so only the chunk's own named bodies are forgotten.
      for (const id of entry.ids) memory.delete(id);
      loaded.delete(key);
      active -= entry.colliders.length;
    },

    counts() {
      return { active, pooled: pool.cuboid.length + pool.cylinder.length, chunks: loaded.size };
    },
  };
}
