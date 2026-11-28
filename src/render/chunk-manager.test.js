import { readFileSync } from 'node:fs';
import { InstancedMesh, Scene, Texture, Vector3 } from 'three';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { chunkAt, createWindowMap, loadedChunks } from '../world/endless/index.js';
import { WINDOW_CHUNK_COUNT, chunkMap, createChunkManager } from './chunk-manager.js';
import { buildWorld } from './renderer.js';
import { buildRoadMeshes } from './road-mesh.js';
import { buildSigns } from './signs.js';

/** @typedef {import('../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../contracts/vehicle.js').VehicleInfo} VehicleInfo */
/** @typedef {import('../world/endless/chunk.js').EndlessChunk} EndlessChunk */
/** @typedef {import('three').BufferGeometry} BufferGeometry */
/** @typedef {import('three').Mesh} Mesh */

// Node has no fetch for the GLBs; every model load fails and each prop keeps its primitive.
vi.mock('./assets.js', async (importOriginal) => {
  const actual = /** @type {Record<string, unknown>} */ (await importOriginal());
  return {
    ...actual,
    /**
     * @param {string} path Path.
     * @returns {Promise<never>} Rejection.
     */
    loadModel: (path) => Promise.reject(new Error(`no model ${path}`)),
    loadTexture: () => Promise.resolve(new Texture()),
  };
});

/**
 * @param {string} rel Repo-relative path.
 * @returns {unknown} Parsed JSON.
 */
const json = (rel) => JSON.parse(readFileSync(new URL(`../../${rel}`, import.meta.url), 'utf8'));

const TILES = /** @type {{tiles: string[]}} */ (json('public/maps/endless/tiles.json')).tiles.map((id) => /** @type {GameMap} */ (json(`public/maps/endless/${id}.json`)));
const VEHICLE = /** @type {VehicleInfo} */ (/** @type {VehicleInfo[]} */ (json('data/vehicles/vehicles.json')).find((v) => v.legalClass === 'car'));
const SEED = 6;
const TILE_M = 200;
const ENV = TILES[0].environment;

/**
 * Chunks of a row of the grid.
 * @param {number} cz Row.
 * @param {number[]} cxs Columns.
 * @returns {EndlessChunk[]} Chunks.
 */
const row = (cz, cxs) => cxs.map((cx) => chunkAt(SEED, cx, cz, TILES));

/**
 * Distinct geometries, materials and instanced meshes reachable from a scene.
 * @param {Scene} scene Scene.
 * @returns {{geometries: Set<BufferGeometry>, materials: Set<import('three').Material>, instanced: Set<InstancedMesh>}} Sets.
 */
function reachable(scene) {
  const geometries = new Set();
  const materials = new Set();
  const instanced = new Set();
  scene.traverse((o) => {
    const mesh = /** @type {Mesh} */ (o);
    if (mesh.geometry) geometries.add(mesh.geometry);
    if (mesh.material) for (const m of [mesh.material].flat()) materials.add(m);
    if (o instanceof InstancedMesh) instanced.add(o);
  });
  return { geometries, materials, instanced };
}

/**
 * Whether a coordinate lies on a chunk border line.
 * @param {number} v Coordinate.
 * @returns {boolean} On a border.
 */
const onBorder = (v) => {
  const r = v / TILE_M + 0.5;
  return Math.abs(r - Math.round(r)) * TILE_M < 1e-3;
};

/** Shortest run along a border that counts as a kerb lying on it (a kerb stone is 0.18 m wide). */
const ALONG_M = 0.5;

/**
 * Triangles of a geometry with two vertices apart along one chunk border line: kerb walls or
 * stones lying along a border.
 * @param {BufferGeometry} geometry Geometry.
 * @returns {number} Count.
 */
function borderTriangles(geometry) {
  const pos = geometry.getAttribute('position');
  const index = geometry.getIndex();
  const tri = index ? index.count / 3 : pos.count / 3;
  /**
   * @param {number} k Corner number.
   * @returns {number} Vertex index.
   */
  const vertex = (k) => (index ? index.getX(k) : k);
  let n = 0;
  for (let t = 0; t < tri; t += 1) {
    const vs = [0, 1, 2].map((c) => vertex(t * 3 + c)).map((i) => [pos.getX(i), pos.getZ(i)]);
    let hit = false;
    for (let a = 0; a < 3 && !hit; a += 1) {
      for (let b = a + 1; b < 3 && !hit; b += 1) {
        const [p, q] = [vs[a], vs[b]];
        // Longer than the end of a kerb stone strip that meets the border square on.
        if (onBorder(p[0]) && onBorder(q[0]) && Math.abs(p[0] - q[0]) < 1e-3 && Math.abs(p[1] - q[1]) > ALONG_M) hit = true;
        if (onBorder(p[1]) && onBorder(q[1]) && Math.abs(p[1] - q[1]) < 1e-3 && Math.abs(p[0] - q[0]) > ALONG_M) hit = true;
      }
    }
    if (hit) n += 1;
  }
  return n;
}

/**
 * Positions of every merged chunk mesh, by name, for comparing two builds of one chunk.
 * @param {import('three').Object3D} group Chunk group.
 * @returns {Record<string, number[]>} Positions.
 */
function snapshot(group) {
  /** @type {Record<string, number[]>} */
  const out = {};
  group.traverse((o) => {
    const mesh = /** @type {Mesh} */ (o);
    if (!mesh.isMesh) return;
    const key = `${mesh.parent?.name}/${mesh.name}`;
    out[key] = [...(out[key] ?? []), ...mesh.geometry.getAttribute('position').array];
  });
  return out;
}

afterEach(() => vi.restoreAllMocks());

describe('chunkMap', () => {
  it('holds one chunk alone, named after it', () => {
    const chunk = chunkAt(SEED, 2, -1, TILES);
    const map = chunkMap(chunk, ENV);
    expect(map.id).toBe('endless/2,-1');
    expect(map.kind).toBe('endless');
    expect(map.roads).toBe(chunk.elements.roads);
    expect(map.environment).toBe(ENV);
  });
});

describe('builds without a shared cache', () => {
  it('still make one sign face per code and value and one plate per size', () => {
    const map = /** @type {GameMap} */ (TILES.find((t) => t.id === 'tile-dung'));
    const signs = buildSigns(map);
    const faces = new Set();
    const planes = new Set();
    signs.group.traverse((o) => {
      if (!o.name.startsWith('sign-') || o.name === 'sign-posts' || o.name === 'sign-backs') return;
      faces.add(/** @type {Mesh} */ (o).material);
      planes.add(/** @type {Mesh} */ (o).geometry);
    });
    const codes = new Set(map.signs.map((sg) => `${sg.code}|${sg.value ?? ''}`));
    expect(map.signs.length).toBeGreaterThan(codes.size);
    expect(faces.size).toBe(codes.size);
    expect(planes.size).toBeLessThanOrEqual(codes.size);
    signs.dispose();
  });
});

describe('road meshes of a chunk', () => {
  it('cover exactly the chunk square with ground and put no kerb along a border', () => {
    const chunk = chunkAt(SEED, 1, 0, TILES);
    const map = chunkMap(chunk, ENV);
    const seamless = buildRoadMeshes(map, { ground: chunk.bounds, seamEdge: (a, b) => isBorderEdge(a, b) });
    const ground = /** @type {Mesh} */ (seamless.group.getObjectByName('static-ground'));
    ground.geometry.computeBoundingBox();
    const box = /** @type {import('three').Box3} */ (ground.geometry.boundingBox);
    expect([box.min.x, box.max.x, box.min.z, box.max.z]).toEqual([100, 300, -100, 100]);
    const kerb = /** @type {Mesh} */ (seamless.group.getObjectByName('static-kerb'));
    expect(borderTriangles(kerb.geometry)).toBe(0);
    // Positive control: without the filter the pavements ending on the border get kerbs there.
    const plain = buildRoadMeshes(map, { ground: chunk.bounds });
    const plainKerb = /** @type {Mesh} */ (plain.group.getObjectByName('static-kerb'));
    expect(borderTriangles(plainKerb.geometry)).toBeGreaterThan(0);
    seamless.dispose();
    plain.dispose();
  });
});

/**
 * @param {[number, number]} a Start.
 * @param {[number, number]} b End.
 * @returns {boolean} Whether the edge lies on one border line.
 */
function isBorderEdge(a, b) {
  return (onBorder(a[0]) && onBorder(b[0]) && Math.abs(a[0] - b[0]) < 1e-6) || (onBorder(a[1]) && onBorder(b[1]) && Math.abs(a[1] - b[1]) < 1e-6);
}

describe('the chunk manager', () => {
  it('queues loads, builds at most the asked number per step and drops a queued key on removal', () => {
    const scene = new Scene();
    const onChange = vi.fn();
    const manager = createChunkManager(scene, { environment: ENV, onChange });
    const chunks = row(0, [-1, 0, 1]);
    expect(manager.apply(chunks, [])).toBe(false);
    expect(manager.stats().queued).toEqual(['-1,0', '0,0', '1,0']);
    expect(manager.step()).toBe(1);
    expect(manager.stats().built).toEqual(['-1,0']);
    expect(onChange).toHaveBeenCalledTimes(1);
    // A duplicate add is skipped, a queued removal just leaves the queue.
    manager.apply([chunks[0], chunks[1]], ['1,0']);
    expect(manager.stats().queued).toEqual(['0,0']);
    expect(manager.flush()).toBe(1);
    // Removing a built chunk takes it out at once, and it can come back.
    expect(manager.apply([], ['-1,0'])).toBe(true);
    expect(manager.stats().built).toEqual(['0,0']);
    expect(manager.stats().pooledGroups).toBe(1);
    manager.apply([chunks[0]], ['9,9']);
    manager.flush();
    expect(manager.stats().built).toEqual(['0,0', '-1,0']);
    expect(manager.stats().pooledGroups).toBe(0);
    manager.dispose();
    expect(scene.children).toHaveLength(0);
  });

  it('draws a chunk the same after unloading and reloading it', () => {
    const scene = new Scene();
    const manager = createChunkManager(scene, { environment: ENV });
    const chunk = chunkAt(SEED, 3, 2, TILES);
    manager.apply([chunk], []);
    manager.flush();
    const first = snapshot(/** @type {import('three').Object3D} */ (scene.getObjectByName('endless-chunk-3,2')));
    manager.apply([], ['3,2']);
    manager.apply([chunkAt(SEED, 3, 2, TILES)], []);
    manager.flush();
    const second = snapshot(/** @type {import('three').Object3D} */ (scene.getObjectByName('endless-chunk-3,2')));
    expect(Object.keys(first).length).toBeGreaterThan(5);
    expect(second).toEqual(first);
    manager.dispose();
  });

  it('spreads one chunk over many budgeted steps, joining the scene only once complete, as a whole build would', () => {
    const whole = new Scene();
    const flushed = createChunkManager(whole, { environment: ENV });
    flushed.apply([chunkAt(SEED, 1, -2, TILES)], []);
    flushed.flush();
    const expected = snapshot(/** @type {import('three').Object3D} */ (whole.getObjectByName('endless-chunk-1,-2')));
    const expectedProps = flushed.stats().props;
    flushed.dispose();

    const scene = new Scene();
    const onChange = vi.fn();
    // A frozen clock: every call to advance runs exactly one step.
    const manager = createChunkManager(scene, { environment: ENV, onChange, now: () => 0 });
    manager.apply([chunkAt(SEED, 1, -2, TILES)], []);
    let steps = 0;
    while (manager.advance(0) === 0) {
      steps += 1;
      expect(scene.getObjectByName('endless-chunk-1,-2')).toBeUndefined();
      expect(manager.stats().queued).toEqual(['1,-2']);
      expect(onChange).not.toHaveBeenCalled();
    }
    // Road, one step per building and per merged mesh, then the last part.
    expect(steps).toBeGreaterThan(15);
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(manager.stats()).toMatchObject({ built: ['1,-2'], queued: [] });
    expect(snapshot(/** @type {import('three').Object3D} */ (scene.getObjectByName('endless-chunk-1,-2')))).toEqual(expected);
    expect(manager.stats().props).toEqual(expectedProps);
    // A generous budget still finishes a chunk in one call.
    manager.apply([chunkAt(SEED, 2, -2, TILES)], []);
    expect(manager.advance(Infinity)).toBe(1);
    manager.dispose();
  });

  it('frees what a half-built chunk made when it is unloaded, at any step', () => {
    const counter = new Scene();
    const probe = createChunkManager(counter, { environment: ENV, now: () => 0 });
    probe.apply([chunkAt(SEED, 4, 1, TILES)], []);
    let total = 0;
    while (probe.advance(0) === 0) total += 1;
    probe.dispose();
    for (const at of [1, Math.floor(total / 2), total]) {
      const scene = new Scene();
      const manager = createChunkManager(scene, { environment: ENV, now: () => 0 });
      manager.apply([chunkAt(SEED, 4, 1, TILES)], []);
      for (let i = 0; i < at; i += 1) expect(manager.advance(0)).toBe(0);
      // On the last step the scenery is done, so its prop slots are already taken.
      if (at === total) expect(Object.values(manager.stats().props).some((p) => p.live > 0)).toBe(true);
      const disposed = vi.spyOn(Object.getPrototypeOf(new InstancedMesh().geometry), 'dispose');
      expect(manager.apply([], ['4,1'])).toBe(false);
      expect(disposed.mock.calls.length, `unloaded after ${at} steps`).toBeGreaterThan(0);
      disposed.mockRestore();
      expect(manager.stats().queued).toEqual([]);
      expect(manager.stats().built).toEqual([]);
      expect(scene.getObjectByName('endless-chunk-4,1')).toBeUndefined();
      for (const pool of Object.values(manager.stats().props)) expect(pool.live).toBe(0);
      // Nothing is left to build, and the chunk can come back whole.
      expect(manager.advance(0)).toBe(0);
      manager.apply([chunkAt(SEED, 4, 1, TILES)], []);
      expect(manager.flush()).toBe(1);
      manager.dispose();
    }
  });

  it('keeps geometries, materials, instanced meshes and prop slots bounded over many load cycles', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const scene = new Scene();
    const manager = createChunkManager(scene, { environment: ENV });
    const window3 = [...row(-1, [-1, 0, 1]), ...row(0, [-1, 0, 1]), ...row(1, [-1, 0, 1])];
    manager.apply(window3, []);
    manager.flush();
    const base = reachable(scene);
    const baseStats = manager.stats();
    const baseChildren = scene.children.length;
    /** @type {Set<import('three').Object3D>} */
    const groupsSeen = new Set();
    const noteGroups = () => {
      for (const o of scene.children) if (o.name.startsWith('endless-chunk-')) groupsSeen.add(o);
    };
    noteGroups();
    expect(baseStats.built).toHaveLength(9);
    expect(Object.keys(baseStats.props).length).toBeGreaterThan(0);
    for (const s of Object.values(baseStats.props)) expect(s.free).toBe(0);

    for (let cycle = 0; cycle < 6; cycle += 1) {
      // The south row of the window goes, a new north row comes, then back.
      const north = row(2 + cycle, [-1, 0, 1]);
      const southKeys = ['-1,1', '0,1', '1,1'];
      const before = reachable(scene);
      // Every merged geometry of an outgoing chunk is its own; the shared sign plates and signal
      // lenses (PlaneGeometry, CircleGeometry) stay with the cache.
      /** @type {BufferGeometry[]} */
      const owned = [];
      for (const key of southKeys) {
        scene.getObjectByName(`endless-chunk-${key}`)?.traverse((o) => {
          const g = /** @type {Mesh} */ (o).geometry;
          if (g && g.type === 'BufferGeometry') owned.push(g);
        });
      }
      expect(owned.length).toBeGreaterThan(20);
      const disposed = new Set();
      for (const g of owned) g.addEventListener('dispose', () => disposed.add(g));
      manager.apply(north, southKeys);
      expect(disposed.size).toBe(owned.length);
      manager.flush();
      noteGroups();
      // Props stay in the same pooled meshes; nothing per chunk is instanced.
      expect(reachable(scene).instanced.size).toBe(before.instanced.size);
      // Back to the first window.
      manager.apply(row(1, [-1, 0, 1]), north.map((c) => c.key));
      manager.flush();
      const after = reachable(scene);
      expect(after.geometries.size).toBe(base.geometries.size);
      expect(after.materials.size).toBe(base.materials.size);
      expect(after.instanced.size).toBe(base.instanced.size);
      const stats = manager.stats();
      for (const [key, s] of Object.entries(stats.props)) {
        expect(s.live).toBe(baseStats.props[key]?.live ?? 0);
        expect(s.capacity).toBeLessThanOrEqual(Math.max(16, (baseStats.props[key]?.capacity ?? 0) * 2));
      }
      // Every group taken out went back in and was reused: none were made new.
      expect(stats.pooledGroups).toBe(0);
      expect(groupsSeen.size).toBe(9);
      expect(scene.children.length).toBe(baseChildren);
    }
    // The shared cache stops growing once every tile and rotation has been seen.
    const sharedAfter = manager.stats().shared;
    manager.apply(row(2, [-1, 0, 1]), ['-1,1', '0,1', '1,1']);
    manager.flush();
    expect(manager.stats().shared).toBeLessThanOrEqual(sharedAfter + 10);
    manager.dispose();
    expect(scene.children).toHaveLength(0);
  });

  it('starts each prop pool with room for a full window', () => {
    const scene = new Scene();
    const manager = createChunkManager(scene, { environment: ENV });
    manager.apply([chunkAt(SEED, 0, 0, TILES)], []);
    manager.flush();
    for (const s of Object.values(manager.stats().props)) expect(s.capacity).toBeGreaterThanOrEqual(s.live * WINDOW_CHUNK_COUNT);
    manager.dispose();
  });
});

describe('buildWorld on an endless map', () => {
  /**
   * A 3 × 3 window map starting at noon.
   * @returns {GameMap} Map.
   */
  const windowMap = () => {
    const tiles = TILES.map((t) => ({ ...t, environment: { ...t.environment, startClockMin: 720 } }));
    return createWindowMap(tiles, { seed: SEED, name: { vi: 'Phố vô tận' }, rings: 1 }).map;
  };

  it('builds every loaded chunk through the chunk manager and no static layers', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const map = windowMap();
    const world = buildWorld(map, VEHICLE);
    expect(world.road).toBeNull();
    expect(world.lights).toBeNull();
    const chunks = /** @type {NonNullable<typeof world.chunks>} */ (world.chunks);
    expect(chunks.stats().built.sort()).toEqual(loadedChunks(map).map((c) => c.key).sort());
    expect(chunks.stats().queued).toEqual([]);
    world.dispose();
  });

  it('lights the lamp glow of chunks swapped in, though the scene keeps its child count', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const map = windowMap();
    const world = buildWorld(map, VEHICLE);
    const chunks = /** @type {NonNullable<typeof world.chunks>} */ (world.chunks);
    const focus = new Vector3();
    const night = { clockMin: 0, weather: /** @type {const} */ ('clear') };
    world.environment.update(night, focus, 0);
    const count = world.scene.children.length;
    chunks.apply(row(2, [-1, 0, 1]), ['-1,-1', '0,-1', '1,-1']);
    chunks.flush();
    expect(world.scene.children.length).toBe(count);
    world.environment.update(night, focus, 0);
    /** @type {import('three').Object3D[]} */
    const glows = [];
    world.scene.traverse((o) => {
      if (typeof o.userData.nightOnly === 'number') glows.push(o);
    });
    const fresh = glows.filter((o) => /^endless-chunk-.*,2$/u.test(o.parent?.parent?.name ?? ''));
    expect(fresh.length).toBeGreaterThan(0);
    for (const o of glows) expect(o.visible).toBe(true);
    world.dispose();
  });
});
