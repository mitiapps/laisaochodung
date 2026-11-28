/**
 * The drawn chunks of an endless map. Each loaded chunk gets its own group, added at the top of the
 * scene (where the night scan finds it), holding its road, ground, markings, signs, signal heads,
 * pedestrian heads and scenery buildings, built by the same builders as a static map from a small
 * map of that chunk's elements alone. Everything that can be shared is:
 *
 * - materials, textures and plate or lens geometries come from one `SharedResources`, freed only
 *   with the manager;
 * - props and awnings take slots in one pooled `InstancedMesh` per kind (`createPropPool`), sized
 *   for the whole window and grown when needed;
 * - chunk groups are pooled and reused.
 *
 * What a chunk owns (its merged geometries, its countdown buffer, its prop slots) goes on unload.
 * `apply` unloads at once and queues the loads. A chunk is built in steps (road, each scenery
 * building, each merged scenery mesh, then props, signs and signal heads together), and `advance`
 * runs steps until a time budget is spent, so the renderer spreads one chunk over several frames
 * instead of building it in one. Its group joins the scene only once it is complete; a chunk
 * unloaded half-built frees what it made. `step` and `flush` build whole chunks (the first window,
 * tests). Ground covers exactly the chunk square, so
 * neighbouring grounds never overlap, and pavement edges on a chunk border get no kerb.
 *
 * A chunk's look depends only on the chunk: the scenery streams are seeded from its key and its
 * own element indices, so unloading and reloading it draws the same thing.
 */

import { Group } from 'three';
import { WINDOW_RINGS, isSeamEdge } from '../world/endless/index.js';
import { buildPedestrianLights } from './pedestrian-lights.js';
import { buildRoadMeshes, roadMaterial } from './road-mesh.js';
import { SharedResources } from './shared-resources.js';
import { sceneryJob } from './scenery/index.js';
import { createPropPool } from './scenery/props.js';
import { buildSigns } from './signs.js';
import { buildTrafficLights } from './traffic-lights.js';

/** @typedef {import('../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../contracts/telemetry.js').Frame} Frame */
/** @typedef {import('../world/endless/chunk.js').EndlessChunk} EndlessChunk */
/** @typedef {import('./scenery/index.js').SceneryKit} SceneryKit */
/** @typedef {import('./scenery/props.js').PropPool} PropPool */
/** @typedef {import('./scenery/props.js').PropModelKey} PropModelKey */

/** Chunks in a full window: `(2·WINDOW_RINGS + 1)²`. Prop pools start with room for this many. */
export const WINDOW_CHUNK_COUNT = (2 * WINDOW_RINGS + 1) ** 2;

/**
 * A map of one chunk's elements alone, for the static builders. Its id names the chunk, so the
 * scenery streams (seeded by map id and element index) depend on the chunk only.
 * @param {EndlessChunk} chunk Chunk.
 * @param {GameMap['environment']} environment Environment of the window map.
 * @returns {GameMap} Chunk map.
 */
export function chunkMap(chunk, environment) {
  return /** @type {GameMap} */ ({
    id: `endless/${chunk.key}`,
    kind: 'endless',
    name: { vi: '' },
    environment,
    route: { start: chunk.route.start, finish: chunk.route.finish, checkpoints: [], timeLimitS: 0 },
    ...chunk.elements,
  });
}

/**
 * One drawn chunk.
 * @typedef {object} ChunkView
 * @property {string} key Chunk key.
 * @property {Group} group Its group.
 * @property {ReturnType<typeof buildTrafficLights>} lights Its signal heads.
 * @property {ReturnType<typeof buildPedestrianLights>} pedestrianLights Its pedestrian heads.
 * @property {() => void} dispose Frees what it owns and returns its group to the pool.
 */

/**
 * @typedef {object} ChunkManagerStats
 * @property {string[]} built Keys of the drawn chunks, in build order.
 * @property {string[]} queued Keys waiting to be built, in order (a half-built one first).
 * @property {number} pooledGroups Spare chunk groups.
 * @property {number} shared Shared resources held.
 * @property {Record<string, {capacity: number, live: number, free: number}>} props Slots per prop kind.
 */

/**
 * @typedef {object} ChunkManager
 * @property {import('three').MeshStandardMaterial} asphalt The shared asphalt material (the scene
 *   makes it glossy in rain).
 * @property {(added: EndlessChunk[], removed: string[]) => boolean} apply Unload `removed` at once
 *   (a queued key is just dropped; an unknown one is ignored) and queue `added` in order (a key
 *   already drawn or queued is skipped). Returns whether the scene changed.
 * @property {(max?: number) => number} step Build up to `max` queued chunks whole (1 by default),
 *   a half-built one first; returns how many were finished.
 * @property {(budgetMs: number) => number} advance Run build steps until `budgetMs` has passed
 *   (always at least one step while anything is queued); returns how many chunks were finished.
 * @property {() => number} flush Build every queued chunk; returns how many.
 * @property {(frame: Frame) => void} update Light every drawn chunk's signals for a frame.
 * @property {() => ChunkManagerStats} stats Counts, for tests and diagnostics.
 * @property {() => void} dispose Frees everything, the shared resources included.
 */

/**
 * Creates the chunk manager of an endless map.
 * @param {import('three').Scene} scene Scene the chunk groups go into.
 * @param {object} options Options.
 * @param {GameMap['environment']} options.environment Environment of the window map.
 * @param {SceneryKit} [options.kit] Optional prop models.
 * @param {boolean} [options.lambert] Low-cost scenery materials.
 * @param {() => void} [options.onChange] Called whenever a chunk group comes or goes.
 * @param {() => number} [options.now] Clock in ms for `advance` (`performance.now` by default).
 * @returns {ChunkManager} Manager.
 */
export function createChunkManager(scene, { environment, kit = {}, lambert = false, onChange = () => {}, now = () => performance.now() }) {
  const shared = new SharedResources();
  const asphalt = shared.get('road:asphalt', () => roadMaterial('asphalt', null));
  const propGroup = new Group();
  propGroup.name = 'endless-props';
  scene.add(propGroup);
  /** @type {Map<string, PropPool>} */
  const pools = new Map();
  /** @type {import('./scenery/index.js').PropSink} */
  const sink = {
    add(key, instances, material, model) {
      let pool = pools.get(key);
      if (!pool) {
        pool = createPropPool(propGroup, key, material, model, { lambert, capacity: Math.max(16, instances.length * WINDOW_CHUNK_COUNT) });
        pools.set(key, pool);
      }
      const p = pool;
      const slots = p.alloc(instances);
      return () => p.free(slots);
    },
  };
  /** @type {Group[]} */
  const groups = [];
  /** @type {Map<string, ChunkView>} */
  const views = new Map();
  /** @type {EndlessChunk[]} */
  let queue = [];
  /** @type {{chunk: EndlessChunk, job: Generator<void, ChunkView, void>} | null} The chunk being built. */
  let active = null;
  let disposed = false;
  const seamEdge = (/** @type {[number, number]} */ a, /** @type {[number, number]} */ b) => isSeamEdge(a, b);

  /**
   * Builds one chunk into a pooled group, in steps. Stopped early (`return()`), it frees what it
   * made and keeps the group out of the scene.
   * @param {EndlessChunk} chunk Chunk.
   * @yields {void} After the road, each scenery step, and before the last part.
   * @returns {Generator<void, ChunkView, void>} Steps, returning the view.
   */
  function* buildJob(chunk) {
    const map = chunkMap(chunk, environment);
    /** @type {{group: Group, dispose: () => void}[]} */
    const parts = [];
    let finished = false;
    try {
      const road = buildRoadMeshes(map, { shared, ground: chunk.bounds, seamEdge });
      parts.push(road);
      yield;
      const scenery = yield* sceneryJob(map, kit, { lambert, shared, props: sink, soupChunk: chunk.key });
      parts.push(scenery);
      yield;
      const signs = buildSigns(map, { shared });
      parts.push(signs);
      const lights = buildTrafficLights(map, { shared });
      parts.push(lights);
      const pedestrianLights = buildPedestrianLights(map, { shared });
      parts.push(pedestrianLights);
      const group = groups.pop() ?? new Group();
      group.name = `endless-chunk-${chunk.key}`;
      for (const part of parts) group.add(part.group);
      scene.add(group);
      finished = true;
      return {
        key: chunk.key,
        group,
        lights,
        pedestrianLights,
        dispose() {
          scene.remove(group);
          group.clear();
          for (const part of parts) part.dispose();
          groups.push(group);
        },
      };
    } finally {
      if (!finished) for (const part of parts) part.dispose();
    }
  }

  /**
   * Runs one build step, starting the next queued chunk when none is half-built.
   * @returns {boolean} Whether a chunk was finished.
   */
  const runStep = () => {
    if (!active) {
      const chunk = /** @type {EndlessChunk} */ (queue.shift());
      active = { chunk, job: buildJob(chunk) };
    }
    const r = active.job.next();
    if (!r.done) return false;
    views.set(active.chunk.key, r.value);
    active = null;
    return true;
  };

  /**
   * Builds up to `max` chunks whole.
   * @param {number} max Most to build.
   * @returns {number} Built.
   */
  const step = (max = 1) => {
    if (disposed) return 0;
    let n = 0;
    while (n < max && (active || queue.length > 0)) if (runStep()) n += 1;
    if (n > 0) onChange();
    return n;
  };

  return {
    asphalt,
    apply(added, removed) {
      if (disposed) throw new Error('Chunk manager used after dispose');
      let changed = false;
      for (const key of removed) {
        const view = views.get(key);
        if (view) {
          view.dispose();
          views.delete(key);
          changed = true;
        } else if (active?.chunk.key === key) {
          active.job.return(/** @type {ChunkView} */ (/** @type {unknown} */ (undefined)));
          active = null;
        } else {
          queue = queue.filter((c) => c.key !== key);
        }
      }
      for (const chunk of added) {
        if (views.has(chunk.key) || active?.chunk.key === chunk.key || queue.some((c) => c.key === chunk.key)) continue;
        queue.push(chunk);
      }
      if (changed) onChange();
      return changed;
    },
    step,
    advance(budgetMs) {
      if (disposed) return 0;
      const start = now();
      let n = 0;
      while (active || queue.length > 0) {
        if (runStep()) n += 1;
        if (now() - start >= budgetMs) break;
      }
      if (n > 0) onChange();
      return n;
    },
    flush: () => step(Infinity),
    update(frame) {
      for (const view of views.values()) {
        view.lights.update(frame.trafficLights, frame.t);
        view.pedestrianLights.update(frame.t);
      }
    },
    stats() {
      /** @type {ChunkManagerStats['props']} */
      const props = {};
      for (const [key, pool] of pools) props[key] = pool.stats();
      return { built: [...views.keys()], queued: [...(active ? [active.chunk.key] : []), ...queue.map((c) => c.key)], pooledGroups: groups.length, shared: shared.size, props };
    },
    dispose() {
      if (disposed) return;
      disposed = true;
      for (const view of views.values()) view.dispose();
      views.clear();
      active?.job.return(/** @type {ChunkView} */ (/** @type {unknown} */ (undefined)));
      active = null;
      queue = [];
      for (const pool of pools.values()) pool.dispose();
      pools.clear();
      scene.remove(propGroup);
      groups.length = 0;
      shared.dispose();
    },
  };
}
