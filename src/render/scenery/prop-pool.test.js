import { BoxGeometry, Group, Matrix4, Mesh, MeshStandardMaterial, Vector3 } from 'three';
import { describe, expect, it, vi } from 'vitest';
import { createPropPool } from './props.js';

/** @typedef {import('./props.js').PropInstance} PropInstance */

/** @type {{resolve: (value: unknown) => void} | null} */
let pending = null;
// The model load waits until the test lets it through, so slots can change before and after.
vi.mock('../assets.js', async (importOriginal) => {
  const actual = /** @type {Record<string, unknown>} */ (await importOriginal());
  return {
    ...actual,
    loadModel: () =>
      new Promise((resolve) => {
        pending = { resolve };
      }),
  };
});

/**
 * An instance at a ground point.
 * @param {number} x X.
 * @param {number} z Z.
 * @returns {PropInstance} Instance.
 */
const at = (x, z) => ({ x, y: 0, z, yaw: 0, scale: [1, 1, 1], tint: 0x00ff00 });

/**
 * Translation of one slot of an instanced mesh.
 * @param {import('three').InstancedMesh} mesh Mesh.
 * @param {number} slot Slot.
 * @returns {[number, number, number]} Position.
 */
function slotPos(mesh, slot) {
  const m = new Matrix4();
  mesh.getMatrixAt(slot, m);
  const v = new Vector3().setFromMatrixPosition(m);
  return [v.x, v.y, v.z];
}

/**
 * Whether a slot holds the zero-scale matrix of a free slot.
 * @param {import('three').InstancedMesh} mesh Mesh.
 * @param {number} slot Slot.
 * @returns {boolean} Empty.
 */
function empty(mesh, slot) {
  const m = new Matrix4();
  mesh.getMatrixAt(slot, m);
  return m.elements.slice(0, 15).every((e) => e === 0);
}

describe('createPropPool', () => {
  it('hands out slots, reuses freed ones, empties them and grows without losing placements', () => {
    const group = new Group();
    const pool = createPropPool(group, 'bin', new MeshStandardMaterial(), undefined, { capacity: 2 });
    const [mesh] = pool.meshes();
    expect(mesh.frustumCulled).toBe(false);
    const a = pool.alloc([at(1, 0), at(2, 0)]);
    expect(a).toEqual([0, 1]);
    pool.free([a[0]]);
    expect(empty(mesh, 0)).toBe(true);
    expect(pool.stats()).toEqual({ capacity: 2, live: 1, free: 1 });
    // Two more: one reuses slot 0, one needs room, so the pool grows.
    const b = pool.alloc([at(3, 0), at(4, 0)]);
    expect(b).toEqual([0, 2]);
    const [grown] = pool.meshes();
    expect(grown).not.toBe(mesh);
    expect(group.children).toEqual([grown]);
    expect(pool.stats().capacity).toBeGreaterThanOrEqual(3);
    expect([0, 1, 2].map((s) => slotPos(grown, s)[0])).toEqual([3, 2, 4]);
    expect(grown.count).toBe(3);
    expect(() => pool.free([0, 0])).toThrow(RangeError);
    pool.dispose();
    expect(group.children).toHaveLength(0);
  });

  it('marks only the changed slots for upload, not the whole pool', () => {
    const group = new Group();
    const pool = createPropPool(group, 'bin', new MeshStandardMaterial(), undefined, { capacity: 64 });
    const [mesh] = pool.meshes();
    pool.alloc([at(1, 0), at(2, 0), at(3, 0)]);
    mesh.instanceMatrix.clearUpdateRanges();
    mesh.instanceColor?.clearUpdateRanges();
    const v = mesh.instanceMatrix.version;
    pool.alloc([at(4, 0), at(5, 0)]);
    expect(mesh.instanceMatrix.version).toBeGreaterThan(v);
    expect(mesh.instanceMatrix.updateRanges).toEqual([{ start: 3 * 16, count: 2 * 16 }]);
    expect(mesh.instanceColor?.updateRanges).toEqual([{ start: 3 * 3, count: 2 * 3 }]);
    mesh.instanceMatrix.clearUpdateRanges();
    pool.free([1]);
    expect(mesh.instanceMatrix.updateRanges).toEqual([{ start: 16, count: 16 }]);
    pool.dispose();
  });

  it('replays the live slots onto a model that loads late and keeps writing to it after', async () => {
    const group = new Group();
    const pool = createPropPool(group, 'bin', new MeshStandardMaterial(), { path: 'models/bin.glb', yawOffset: 0 }, { capacity: 4 });
    const before = pool.alloc([at(10, 0), at(20, 0)]);
    pool.free([before[0]]);
    const gltfScene = new Group();
    gltfScene.add(new Mesh(new BoxGeometry(1, 1, 1), new MeshStandardMaterial()));
    /** @type {{resolve: (value: unknown) => void}} */ (pending).resolve({ scene: gltfScene });
    await new Promise((r) => setTimeout(r, 0));
    const [model] = pool.meshes();
    expect(model.name).toBe('scenery-prop-bin-model');
    expect(group.children).toEqual([model]);
    expect(empty(model, 0)).toBe(true);
    expect(slotPos(model, 1)[0]).toBeCloseTo(20);
    const after = pool.alloc([at(30, 0)]);
    expect(after).toEqual([0]);
    expect(slotPos(model, 0)[0]).toBeCloseTo(30);
    pool.free(after);
    expect(empty(model, 0)).toBe(true);
    pool.dispose();
    expect(group.children).toHaveLength(0);
  });
});
