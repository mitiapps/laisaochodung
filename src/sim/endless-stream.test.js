/**
 * The sim on the endless map while the window streams: a headless car drives kilometres across the
 * tiles, the pure window module (`src/world/endless/`) loads and unloads chunks at most one load
 * per step, as a game loop would, and `sim.applyChunks` mirrors each change into the physics. The
 * chunk colliders follow the loaded chunks exactly, the pool keeps their total flat, the wheels
 * never leave the ground and no reset fires.
 */

import { readFileSync } from 'node:fs';
import RAPIER from '@dimforge/rapier3d-compat';
import { beforeAll, describe, expect, it } from 'vitest';
import { DT } from '../contracts/units.js';
import { neutralInput } from '../contracts/controls.js';
import { angleDiff, headingOf, pointAtDistance, polylineLength, projectOntoPolyline } from '../geometry/index.js';
import { forgetMapIndex, locate } from '../map-query/index.js';
import { TILE_M, applyToWindowMap, chunkAt, createWindowMap, loadedChunks, parseChunkKey, windowChunks } from '../world/endless/index.js';
import { chunkColliderSpecs } from './chunk-colliders.js';
import { quatHeading } from '../physics/vehicle.js';
import { createSim } from './index.js';

/** @typedef {import('../contracts/index.js').GameMap} GameMap */
/** @typedef {import('../contracts/index.js').Vec2} Vec2 */
/** @typedef {import('../contracts/index.js').VehicleInfo} VehicleInfo */
/** @typedef {import('../contracts/index.js').Frame} Frame */
/** @typedef {import('../world/endless/window.js').WindowState} WindowState */
/** @typedef {'E' | 'W' | 'N' | 'S'} Dir */

const ROOT = new URL('../../', import.meta.url);
const SEED = 7;

/** @type {GameMap[]} */
const TILES = JSON.parse(readFileSync(new URL('public/maps/endless/tiles.json', ROOT), 'utf8')).tiles.map(
  (/** @type {string} */ id) => JSON.parse(readFileSync(new URL(`public/maps/endless/${id}.json`, ROOT), 'utf8')),
);
/** @type {VehicleInfo[]} */
const VEHICLES = JSON.parse(readFileSync(new URL('data/vehicles/vehicles.json', ROOT), 'utf8'));
const CAR = /** @type {VehicleInfo} */ (VEHICLES.find((v) => v.id === 'car-sedan'));

/** Distance along the path either side of a turn where the car is turning, m. */
const CORNER_ZONE_M = 25;

/**
 * Distance of a coordinate to the nearest chunk border line.
 * @param {number} v Coordinate.
 * @returns {number} Distance, m.
 */
function borderDistance(v) {
  return Math.abs(v - (Math.round(v / TILE_M - 0.5) + 0.5) * TILE_M);
}

/**
 * Whether a point lies within 3 m of a chunk border, where the car crosses a seam.
 * @param {{x: number, z: number}} p Point.
 * @returns {boolean} Near a seam.
 */
function nearSeam(p) {
  return borderDistance(p.x) < 3 || borderDistance(p.z) < 3;
}

/**
 * Whether a coordinate lies on a chunk border line.
 * @param {number} v Coordinate.
 * @returns {boolean} On a border.
 */
function onBorder(v) {
  return borderDistance(v) < 1e-3;
}

/** Unit travel vector of each grid direction (+z is south: heading −π/2 points along −z). */
/** @type {Record<Dir, Vec2>} */
const DIR_VEC = { E: [1, 0], W: [-1, 0], S: [0, 1], N: [0, -1] };

/**
 * The lane offset of each travel direction from its road's axis through the chunk centre, read from
 * chunk (0, 0)'s lanes: a z offset for E and W, an x offset for N and S. Every tile has the same
 * arm cross-section, so the offsets hold on every chunk whatever its tile and turn.
 * @param {GameMap} map Window map.
 * @returns {Record<Dir, number>} Offsets.
 */
function laneOffsets(map) {
  /** @type {Partial<Record<Dir, number>>} */
  const out = {};
  for (const road of map.roads) {
    for (const lane of road.lanes) {
      if (!lane.id.startsWith('c0_0:')) continue;
      const a = lane.centerline[0];
      const b = lane.centerline[lane.centerline.length - 1];
      const dx = b[0] - a[0];
      const dz = b[1] - a[1];
      const len = Math.hypot(dx, dz);
      if (Math.abs(dx) > 0.99 * len && Math.abs(a[1] - b[1]) < 1e-6) out[dx > 0 ? 'E' : 'W'] ??= a[1];
      if (Math.abs(dz) > 0.99 * len && Math.abs(a[0] - b[0]) < 1e-6) out[dz > 0 ? 'S' : 'N'] ??= a[0];
    }
  }
  for (const d of /** @type {Dir[]} */ (['E', 'W', 'N', 'S'])) if (out[d] === undefined) throw new Error(`no ${d} lane in chunk 0,0`);
  return /** @type {Record<Dir, number>} */ (out);
}

/**
 * Path along lane centrelines from chunk (0, 0)'s west arm, one leg per entry, turning at the
 * junction in each chunk centre where the leg's direction changes.
 * @param {Record<Dir, number>} off Lane offsets.
 * @param {[Dir, number][]} legs Direction and length in chunks of each leg.
 * @returns {{line: Vec2[], corners: number[]}} Path and the distance along it of each turn.
 */
function gridPath(off, legs) {
  /**
   * Lane line of a direction through the junction at (X, Z).
   * @param {Dir} d Direction.
   * @param {number} X Junction x.
   * @param {number} Z Junction z.
   * @returns {{x?: number, z?: number}} The fixed coordinate: z for E and W, x for N and S.
   */
  const at = (d, X, Z) => (d === 'E' || d === 'W' ? { z: Z + off[d] } : { x: X + off[d] });
  let X = 0;
  let Z = 0;
  /** @type {Vec2[]} */
  const line = [[-60, off.E]];
  if (legs[0][0] !== 'E') throw new Error('the path starts eastbound on the west arm');
  legs.forEach(([d, n], i) => {
    const next = legs[i + 1];
    X += DIR_VEC[d][0] * n * TILE_M;
    Z += DIR_VEC[d][1] * n * TILE_M;
    if (next && next[0] !== d) {
      const p = { ...at(d, X, Z), ...at(next[0], X, Z) };
      line.push([/** @type {number} */ (p.x), /** @type {number} */ (p.z)]);
    } else if (!next) {
      // End 60 m before the last junction, on its approach arm.
      const lane = at(d, X, Z);
      line.push([lane.x ?? X - DIR_VEC[d][0] * 60, lane.z ?? Z - DIR_VEC[d][1] * 60]);
    }
  });
  /** @type {number[]} */
  const corners = [];
  let s = 0;
  for (let i = 1; i < line.length - 1; i += 1) {
    s += Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]);
    corners.push(s);
  }
  return { line, corners };
}

/**
 * Rapier with a `World` that records itself, so the test can count colliders without widening the
 * sim.
 * @returns {{R: typeof RAPIER, world: () => import('@dimforge/rapier3d-compat').World}} Wrapped module.
 */
function capturingRapier() {
  /** @type {import('@dimforge/rapier3d-compat').World | null} */
  let captured = null;
  class World extends RAPIER.World {
    /** @param {{x: number, y: number, z: number}} g Gravity. */
    constructor(g) {
      super(g);
      captured = this;
    }
  }
  const R = /** @type {typeof RAPIER} */ ({ ...RAPIER, World });
  return { R, world: () => /** @type {import('@dimforge/rapier3d-compat').World} */ (captured) };
}

/**
 * Colliders in the world: all of them, and the enabled ones.
 * @param {import('@dimforge/rapier3d-compat').World} world World.
 * @returns {{total: number, enabled: number}} Counts.
 */
function worldColliders(world) {
  let total = 0;
  let enabled = 0;
  world.colliders.forEach((c) => {
    total += 1;
    if (c.isEnabled()) enabled += 1;
  });
  return { total, enabled };
}

/**
 * A collider or spec as numbers: shape flag, centre, heading as cos and sin, and size.
 * @param {'cuboid' | 'cylinder'} shape Shape.
 * @param {{x: number, y: number, z: number}} pos Centre.
 * @param {number} heading Heading.
 * @param {{x: number, y: number, z: number}} half Half extents (cylinder: radius in x, half height in y).
 * @returns {number[]} Tuple.
 */
function shapeTuple(shape, pos, heading, half) {
  return [shape === 'cylinder' ? 1 : 0, pos.x, pos.y, pos.z, Math.cos(heading), Math.sin(heading), half.x, half.y, shape === 'cylinder' ? half.x : half.z];
}

/**
 * The enabled static colliders of the world (no parent body), as tuples.
 * @param {import('@dimforge/rapier3d-compat').World} world World.
 * @returns {number[][]} Tuples.
 */
function staticTuples(world) {
  /** @type {number[][]} */
  const out = [];
  world.colliders.forEach((c) => {
    if (!c.isEnabled() || c.parent() !== null) return;
    const cyl = c.shape.type === RAPIER.ShapeType.Cylinder;
    const half = cyl ? { x: c.radius(), y: c.halfHeight(), z: c.radius() } : c.halfExtents();
    out.push(shapeTuple(cyl ? 'cylinder' : 'cuboid', c.translation(), quatHeading(c.rotation()), half));
  });
  return out;
}

/**
 * Whether two sets of tuples match one to one within a float32 tolerance.
 * @param {number[][]} got Colliders.
 * @param {number[][]} want Specs.
 * @returns {boolean} Same.
 */
function sameTuples(got, want) {
  if (got.length !== want.length) return false;
  /** @type {Map<string, number[][]>} */
  const buckets = new Map();
  const cell = (/** @type {number[]} */ t) => `${Math.floor(t[1])},${Math.floor(t[3])}`;
  for (const t of got) {
    const k = cell(t);
    buckets.set(k, [...(buckets.get(k) ?? []), t]);
  }
  return want.every((w) => {
    for (const dx of [-1, 0, 1]) {
      for (const dz of [-1, 0, 1]) {
        const list = buckets.get(`${Math.floor(w[1]) + dx},${Math.floor(w[3]) + dz}`);
        const i = list ? list.findIndex((g) => g.every((v, j) => Math.abs(v - w[j]) < 0.01)) : -1;
        if (list && i >= 0) {
          list.splice(i, 1);
          return true;
        }
      }
    }
    return false;
  });
}

/**
 * Drives the car along a grid path while the window streams, and records what the test checks.
 * @param {[Dir, number][]} legs Path legs.
 * @param {{cruiseMps: number}} opts Cruise speed on straights.
 * @returns {object} Run record.
 */
function streamDrive(legs, opts) {
  const { map, state: firstState } = createWindowMap(TILES, { seed: SEED, name: { vi: 'Phố vô tận' } });
  const { line, corners } = gridPath(laneOffsets(map), legs);
  const total = polylineLength(line);
  map.route = { ...map.route, start: { pos: { x: line[0][0], z: line[0][1] }, heading: 0 } };
  const { R, world } = capturingRapier();
  const sim = createSim(R, map, CAR, { route: 'off', assists: { autoGearbox: true, signalAutoCancel: null } });
  const rec = {
    total,
    finalS: 0,
    steps: 0,
    events: /** @type {import('../contracts/index.js').FrameEvent[]} */ ([]),
    wheelsOff: 0,
    offLane: 0,
    visited: new Set(),
    removed: 0,
    added: 0,
    mismatches: 0,
    /** Ego chassis and other non-chunk colliders: enabled colliders minus the chunk ones. */
    others: new Set(),
    /** Colliders in the world, parked ones included, after the first kilometre and at most. */
    warmTotal: 0,
    maxTotal: 0,
    pooledSeen: 0,
    maxLaneErr: 0,
    seamSteps: 0,
    poseMatch: false,
    kerbsOnBorder: -1,
    kerbs: 0,
  };
  /** @type {WindowState} */
  let win = firstState;
  /** @type {[number, number][]} */
  let pending = [];
  /** @type {Frame | null} */
  let prev = null;
  let changed = false;
  const maxSteps = Math.ceil((total / 4 + 60) / DT);
  try {
    for (let k = 0; k < maxSteps; k += 1) {
      if (prev) {
        const change = windowChunks(prev.ego.pos, win);
        win = change.state;
        const removeNow = change.remove.filter((key) => {
          const [cx, cz] = parseChunkKey(key);
          const i = pending.findIndex(([px, pz]) => px === cx && pz === cz);
          if (i < 0) return true;
          // Still waiting to load: drop it from the queue instead of unloading it.
          pending.splice(i, 1);
          return false;
        });
        pending.push(...change.add);
        // Nearest first, and at most one chunk built per step.
        const next = pending.shift();
        const add = next ? [chunkAt(SEED, next[0], next[1], TILES)] : [];
        if (add.length > 0 || removeNow.length > 0) {
          applyToWindowMap(map, add, removeNow);
          forgetMapIndex(map);
          sim.applyChunks(add, removeNow);
          changed = true;
          rec.added += add.length;
          rec.removed += removeNow.length;
        }
      }
      const input = prev ? drive(prev, line, corners, opts.cruiseMps) : { ...neutralInput(), gearCmd: /** @type {const} */ ('up') };
      const f = sim.step(input);
      rec.steps += 1;
      rec.events.push(...f.events);
      const q = projectOntoPolyline([f.ego.pos.x, f.ego.pos.z], line);
      const nearCorner = corners.some((c) => Math.abs(c - q.s) <= CORNER_ZONE_M);
      const onGround = f.ego.wheels.filter((w) => w.contact).length;
      if (onGround < 4) rec.wheelsOff += 1;
      else if (nearSeam(f.ego.pos)) rec.seamSteps += 1;
      const here = locate(map, [f.ego.pos.x, f.ego.pos.z], f.ego.heading);
      if (here.laneId === null && here.junctionId === null) rec.offLane += 1;
      rec.visited.add(`${Math.round(f.ego.pos.x / TILE_M)},${Math.round(f.ego.pos.z / TILE_M)}`);
      rec.finalS = q.s;
      if (!nearCorner) rec.maxLaneErr = Math.max(rec.maxLaneErr, q.distance);

      // The collider checks walk thousands of colliders: run them after window changes and now and then.
      if (!(changed || k % 300 === 0)) {
        prev = f;
        if (q.s >= total - 2) break;
        continue;
      }
      changed = false;
      const counts = /** @type {{active: number, pooled: number, chunks: number}} */ (sim.colliderCounts());
      const expected = loadedChunks(map).reduce((n, c) => n + chunkColliderSpecs(c).length, 0);
      if (counts.active !== expected || counts.chunks !== loadedChunks(map).length) rec.mismatches += 1;
      const wc = worldColliders(world());
      rec.others.add(wc.enabled - counts.active);
      rec.maxTotal = Math.max(rec.maxTotal, wc.total);
      if (rec.warmTotal === 0 && q.s >= 1000) rec.warmTotal = wc.total;
      rec.pooledSeen = Math.max(rec.pooledSeen, counts.pooled);
      prev = f;
      if (q.s >= total - 2) break;
    }
    // After a hundred or so chunk loads through the pool, every enabled static collider has
    // exactly the pose and size its spec gives, recycled colliders included.
    const specs = loadedChunks(map).flatMap((c) => chunkColliderSpecs(c));
    rec.poseMatch = sameTuples(staticTuples(world()), specs.map((sp) => shapeTuple(sp.shape, sp.pos, sp.heading, sp.half)));
    rec.kerbsOnBorder = specs.filter((sp) => sp.tag.kind === 'kerb' && (onBorder(sp.pos.x) || onBorder(sp.pos.z))).length;
    rec.kerbs = specs.filter((sp) => sp.tag.kind === 'kerb').length;
  } finally {
    sim.dispose();
  }
  return rec;
}

/**
 * Pure pursuit along the path with a speed controller that slows for the turns.
 * @param {Frame} f Last frame.
 * @param {Vec2[]} line Path.
 * @param {number[]} corners Distance along the path of each turn.
 * @param {number} cruise Straight speed, m/s.
 * @returns {Partial<import('../contracts/index.js').ControlInput>} Input.
 */
function drive(f, line, corners, cruise) {
  const { pos, heading, speed } = f.ego;
  const q = projectOntoPolyline([pos.x, pos.z], line);
  const toCorner = Math.min(Infinity, ...corners.map((c) => c - q.s).filter((d) => d > -8));
  // Slow enough that the car holds the lane through the turn on all four wheels.
  const cornerMps = 3;
  // Brake to the corner speed at about 2.5 m/s² ahead of the turn.
  const target = Math.min(cruise, Math.sqrt(cornerMps ** 2 + 2 * 2.5 * Math.max(0, toCorner - 10)));
  const ld = 4 + 0.4 * Math.abs(speed);
  const aim = pointAtDistance(line, Math.min(polylineLength(line), q.s + ld)).point;
  const alpha = angleDiff(heading, headingOf(aim[0] - pos.x, aim[1] - pos.z));
  const steerRad = Math.atan2(2 * 2.7 * Math.sin(alpha), ld);
  // Input steer is + to the right, and the steering lock shrinks with speed (as the game's).
  const lock = 0.6 / (1 + Math.abs(speed) / 15);
  const err = target - speed;
  return {
    ...neutralInput(),
    steer: Math.max(-1, Math.min(1, -steerRad / lock)),
    throttle: Math.max(0, Math.min(1, err * 0.5)),
    brakeFront: Math.max(0, Math.min(1, -err * 0.3)),
    brakeRear: Math.max(0, Math.min(1, -err * 0.2)),
  };
}

beforeAll(async () => {
  await RAPIER.init();
});

/**
 * Checks shared by both drives.
 * @param {ReturnType<typeof streamDrive>} rec Run record.
 * @param {number} minChunks Distinct chunks the car must cross.
 */
function expectCleanStream(rec, minChunks) {
  // The drive reached the end of its path.
  expect(rec.finalS).toBeGreaterThan(rec.total - 3);
  expect(rec.events.filter((e) => e.type === 'reset' || e.type === 'fall')).toEqual([]);
  expect(rec.events.filter((e) => e.type === 'collision')).toEqual([]);
  expect(rec.wheelsOff).toBe(0);
  // Positive control: the car crossed seams on all four wheels.
  expect(rec.seamSteps).toBeGreaterThan(0);
  // Positive controls: the window really streamed, and the map the sim sees stayed coherent with
  // the physics (the car was on a lane or junction of the window map at every step).
  expect(rec.visited.size).toBeGreaterThanOrEqual(minChunks);
  expect(rec.removed).toBeGreaterThan(0);
  expect(rec.pooledSeen).toBeGreaterThan(0);
  expect(rec.offLane).toBe(0);
  // The chunk colliders are exactly those of the loaded chunks, and nothing else in the world
  // changes count.
  expect(rec.mismatches).toBe(0);
  expect(rec.poseMatch).toBe(true);
  // No kerb across a pavement seam among the loaded chunks' colliders.
  expect(rec.kerbs).toBeGreaterThan(0);
  expect(rec.kerbsOnBorder).toBe(0);
  expect(rec.others.size).toBe(1);
  // Flat collider total: past the first kilometre's warm-up the pool absorbs every later chunk,
  // up to a small allowance for a window whose shape mix differs.
  expect(rec.warmTotal).toBeGreaterThan(0);
  expect(rec.maxTotal).toBeLessThanOrEqual(Math.ceil(rec.warmTotal * 1.1));
}

describe('sim on a streaming endless window', () => {
  it('drives 5 km in a straight line, streaming 25 chunks, with constant colliders and no reset', () => {
    const rec = streamDrive([['E', 25]], { cruiseMps: 20 });
    expect(rec.total).toBeGreaterThanOrEqual(4990);
    expectCleanStream(rec, 26);
    expect(rec.maxLaneErr).toBeLessThan(0.5);
  }, 300000);

  it('drives a 3 km staircase of left and right turns at the junctions, streaming both axes', () => {
    /** @type {[Dir, number][]} */
    const legs = [['E', 1]];
    for (let i = 0; i < 7; i += 1) legs.push(['N', 1], ['E', 1]);
    legs.push(['S', 2], ['E', 1]);
    const rec = streamDrive(legs, { cruiseMps: 14 });
    expect(rec.total).toBeGreaterThan(3000);
    expectCleanStream(rec, 16);
    expect(rec.maxLaneErr).toBeLessThan(0.5);
  }, 300000);

  it('rejects applyChunks on a map that is not endless', () => {
    const map = JSON.parse(readFileSync(new URL('tests/fixtures/map-minimal.json', ROOT), 'utf8'));
    const sim = createSim(RAPIER, map, CAR, {});
    try {
      expect(() => sim.applyChunks([], [])).toThrow(/endless/);
      expect(sim.colliderCounts()).toBeNull();
    } finally {
      sim.dispose();
    }
  });
});
