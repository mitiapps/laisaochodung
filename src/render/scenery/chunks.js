/**
 * Static scenery soups split into square chunks so frustum culling can drop whole blocks: one
 * soup per material per chunk, merged into one mesh each.
 */

import { Mesh } from 'three';
import { TriangleSoup } from '../triangle-soup.js';

/** @typedef {import('three').Material} Material */
/** @typedef {import('three').Group} Group */

/**
 * Chunk side in metres. Measured headless on `osm-pasteur` (frustum of the chase camera at the
 * route poses, 300 m far plane): 100 m chunks leave up to 74 scenery draw calls in view, 200 m
 * chunks up to 38, inside the 40-call scenery budget.
 */
export const CHUNK_M = 200;

/**
 * Key of the chunk holding a ground point.
 * @param {number} x X.
 * @param {number} z Z.
 * @returns {string} Key `"i,j"`.
 */
export function chunkKey(x, z) {
  return `${Math.floor(x / CHUNK_M)},${Math.floor(z / CHUNK_M)}`;
}

/**
 * Runs a stepwise build to the end in one go.
 * @template R
 * @param {Generator<void, R, void>} steps Steps.
 * @returns {R} What the build returns.
 */
export function drain(steps) {
  let r = steps.next();
  while (!r.done) r = steps.next();
  return r.value;
}

export class ChunkedSoups {
  /**
   * @param {string | null} [only] Put every soup in this one chunk instead of splitting by
   *   position: an endless-map chunk, already one culling unit, whose square straddles four
   *   `CHUNK_M` cells.
   */
  constructor(only = null) {
    /** @type {Map<string, Map<string, TriangleSoup>>} */
    this.chunks = new Map();
    this.only = only;
  }

  /**
   * The soup of one material in the chunk holding a point.
   * @param {number} x Anchor X.
   * @param {number} z Anchor Z.
   * @param {string} material Material key.
   * @returns {TriangleSoup} Soup.
   */
  at(x, z, material) {
    const key = this.only ?? chunkKey(x, z);
    let chunk = this.chunks.get(key);
    if (!chunk) {
      chunk = new Map();
      this.chunks.set(key, chunk);
    }
    let soup = chunk.get(material);
    if (!soup) {
      soup = new TriangleSoup();
      chunk.set(material, soup);
    }
    return soup;
  }

  /**
   * Adds one mesh per non-empty soup to `group`, named `scenery-<material>@<chunk>`. Scenery
   * receives shadows but never casts them.
   * @param {Group} group Parent.
   * @param {Record<string, Material>} materials Materials by key.
   * @returns {Mesh[]} Meshes added.
   */
  build(group, materials) {
    /** @type {Mesh[]} */
    const out = [];
    drain(this.buildSteps(group, materials, out));
    return out;
  }

  /**
   * `build` one mesh at a time: yields after each mesh it adds, so a caller can spread the merge
   * over several frames.
   * @param {Group} group Parent.
   * @param {Record<string, Material>} materials Materials by key.
   * @param {Mesh[]} out Receives each mesh as it is added.
   * @returns {Generator<void, void, void>} Steps.
   */
  *buildSteps(group, materials, out) {
    for (const [key, chunk] of this.chunks) {
      for (const [material, soup] of chunk) {
        const mat = materials[material];
        if (!mat) throw new RangeError(`No scenery material ${material}`);
        const geometry = soup.toGeometry();
        if (!geometry) continue;
        const mesh = new Mesh(geometry, mat);
        mesh.name = `scenery-${material}@${key}`;
        mesh.userData.chunk = key;
        mesh.castShadow = false;
        mesh.receiveShadow = true;
        mesh.matrixAutoUpdate = false;
        group.add(mesh);
        out.push(mesh);
        yield;
      }
    }
  }
}
