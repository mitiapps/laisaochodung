/**
 * Sliding-window traffic in the real sim: a car drives 5 km east along one lane of the endless
 * window map with NPC traffic (`createWindowMap` with the traffic parameters, `createSim` with
 * `traffic: 'map'`) while the window streams one chunk per step, as the game streams it, and
 * `sim.applyChunks` moves both the colliders and the traffic (`rebaseTraffic`) onto each new
 * window. The driver keeps a gap to whatever stands in its lane ahead and stops at red lights.
 * Every frame is valid, every agent stays inside the loaded window, the population stays around
 * the ego (and within 100 m of it) and under the cap, no agent stands for ever, the mirror holds
 * bodies only for agents in the frame, and a repeat run matches the first exactly over its first
 * 2 km.
 */

import { readFileSync } from 'node:fs';
import RAPIER from '@dimforge/rapier3d-compat';
import { beforeAll, describe, expect, it } from 'vitest';
import { assertFrame } from '../../../src/contracts/assert-frame.js';
import { DT } from '../../../src/contracts/units.js';
import { neutralInput } from '../../../src/contracts/controls.js';
import { angleDiff, headingOf, projectOntoPolyline } from '../../../src/geometry/index.js';
import { forgetMapIndex } from '../../../src/map-query/index.js';
import { createSim } from '../../../src/sim/index.js';
import { applyToWindowMap, chunkAt, chunkKey, chunkOf, createWindowMap, loadedChunks, parseChunkKey, windowChunks } from '../../../src/world/endless/index.js';
import { vehicleOf } from '../kinematic/drive.js';

/** @typedef {import('../../../src/contracts/index.js').GameMap} GameMap */
/** @typedef {import('../../../src/contracts/index.js').TrafficParams} TrafficParams */
/** @typedef {import('../../../src/contracts/index.js').Frame} Frame */
/** @typedef {import('../../../src/contracts/index.js').Vec2} Vec2 */

const ROOT = new URL('../../../', import.meta.url);
/** @type {TrafficParams} */
const PARAMS = JSON.parse(readFileSync(new URL('src/generated/traffic-params.json', ROOT), 'utf8'));
/** @type {GameMap[]} */
const TILES = JSON.parse(readFileSync(new URL('public/maps/endless/tiles.json', ROOT), 'utf8')).tiles.map(
  (/** @type {string} */ id) => JSON.parse(readFileSync(new URL(`public/maps/endless/${id}.json`, ROOT), 'utf8')),
);
const SEED = 7;
const RUN_SEED = 4242;
const DRIVE_M = 5000;
/** The repeat run drives this far, and its digest is compared with the first run's at that point. */
const REPEAT_M = 2000;
const CRUISE_MPS = 14;
/** Longest an agent may stand still, seconds: more than a red phase and the queue behind it. */
const MAX_STAND_S = 120;
/** Every this many steps the mirror bodies are checked against the frame. */
const MIRROR_CHECK_STEPS = 30;
/** Radius of the area the player sees closest around the car, metres. */
const CLOSE_M = 100;

/**
 * Z of the eastbound lane through chunk (0, 0); every tile has the same arm cross-section, so the
 * lane runs on at that z through every chunk of row 0.
 * @param {GameMap} map Window map.
 * @returns {number} Lane z.
 */
function eastLaneZ(map) {
  for (const road of map.roads) {
    for (const lane of road.lanes) {
      if (!lane.id.startsWith('c0_0:')) continue;
      const a = lane.centerline[0];
      const b = lane.centerline[lane.centerline.length - 1];
      if (b[0] - a[0] > 0.99 * Math.hypot(b[0] - a[0], b[1] - a[1]) && Math.abs(a[1] - b[1]) < 1e-6 && a[0] < 0) return a[1];
    }
  }
  throw new Error('no eastbound lane on the west arm of chunk 0,0');
}

/**
 * Rapier with a `World` that records itself, so the test can read the mirror bodies.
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
  return { R: /** @type {typeof RAPIER} */ ({ ...RAPIER, World }), world: () => /** @type {import('@dimforge/rapier3d-compat').World} */ (captured) };
}

/**
 * Speed the driver aims for: the cruise speed, less to keep a gap behind anything in its lane ahead
 * (an agent's centre within 2.2 m of the path) and to stop before a red or yellow stop line.
 * @param {Frame} f Last frame.
 * @param {GameMap} map Window map.
 * @param {Vec2[]} line Path.
 * @param {number} egoS Ego distance along the path.
 * @returns {number} Target speed, m/s.
 */
function targetSpeed(f, map, line, egoS) {
  let stopAt = Infinity;
  for (const a of f.actors) {
    const q = projectOntoPolyline([a.pos.x, a.pos.z], line);
    const ahead = q.s - egoS;
    if (ahead > 0 && ahead < 60 && q.distance < 2.2) stopAt = Math.min(stopAt, ahead - (a.lengthM + 4.5) / 2 - 4);
  }
  for (const sl of map.stopLines) {
    if (sl.control !== 'signal' || !sl.signalId) continue;
    const light = f.trafficLights[sl.signalId];
    if (light === 'green') continue;
    const mid = /** @type {Vec2} */ ([(sl.segment[0][0] + sl.segment[1][0]) / 2, (sl.segment[0][1] + sl.segment[1][1]) / 2]);
    const q = projectOntoPolyline(mid, line);
    const ahead = q.s - egoS - 2.5;
    // A yellow the car cannot stop for comfortably is crossed.
    if (q.distance < 2.5 && ahead > (light === 'yellow' ? (f.ego.speed * f.ego.speed) / (2 * 3) : -1) && ahead < 80) stopAt = Math.min(stopAt, ahead);
  }
  return Math.min(CRUISE_MPS, Math.sqrt(2 * 2.5 * Math.max(0, stopAt)));
}

/**
 * Pure pursuit along the path with the speed from `targetSpeed`.
 * @param {Frame} f Last frame.
 * @param {GameMap} map Window map.
 * @param {Vec2[]} line Path.
 * @returns {Partial<import('../../../src/contracts/index.js').ControlInput>} Input.
 */
function drive(f, map, line) {
  const { pos, heading, speed } = f.ego;
  const q = projectOntoPolyline([pos.x, pos.z], line);
  const target = targetSpeed(f, map, line, q.s);
  const ld = 4 + 0.4 * Math.abs(speed);
  const aim = [pos.x + ld, line[0][1]];
  const alpha = angleDiff(heading, headingOf(aim[0] - pos.x, aim[1] - pos.z));
  const steerRad = Math.atan2(2 * 2.7 * Math.sin(alpha), ld);
  const lock = 0.6 / (1 + Math.abs(speed) / 15);
  const err = target - speed;
  return {
    ...neutralInput(),
    steer: Math.max(-1, Math.min(1, -steerRad / lock)),
    throttle: target < 0.3 ? 0 : Math.max(0, Math.min(1, err * 0.5)),
    brakeFront: target < 0.3 ? 1 : Math.max(0, Math.min(1, -err * 0.4)),
    brakeRear: target < 0.3 ? 1 : Math.max(0, Math.min(1, -err * 0.3)),
  };
}

/**
 * What a drive saw.
 * @typedef {object} DriveLog
 * @property {number} finalX Ego x at the end.
 * @property {number} steps Steps run.
 * @property {number} chunkChanges Window changes applied.
 * @property {string[]} badFrames Frames `assertFrame` rejected.
 * @property {string[]} outside Agents seen outside the loaded chunks.
 * @property {number} peak Most agents at once.
 * @property {number} cap The map's `maxAgents`.
 * @property {number} minNear Fewest agents within the outer ring after the first kilometre.
 * @property {number} meanNear Mean agents within the outer ring after the first kilometre.
 * @property {number} minClose Fewest agents within `CLOSE_M` of the ego after the first kilometre.
 * @property {number} meanClose Mean agents within `CLOSE_M` of the ego after the first kilometre.
 * @property {number} longestStandS Longest time one agent stood still.
 * @property {string[]} strayBodies Enabled mirror bodies with no frame agent at their place.
 * @property {number} mirroredSeen Most enabled mirror bodies at a check.
 * @property {number} collisions Collision events.
 * @property {number} resets Reset events.
 * @property {string} digest Digest of the ego and every actor pose of every frame.
 * @property {string} repeatDigest The digest up to the frame the ego first reached `REPEAT_M`.
 * @property {number} repeatSteps Steps up to that frame.
 */

/**
 * Drives east while the window streams.
 * @param {number} metres Distance to drive.
 * @returns {DriveLog} Log.
 */
function streamDrive(metres) {
  const { map, state: firstState } = createWindowMap(TILES, { seed: SEED, name: { vi: 'Phố vô tận' }, traffic: PARAMS });
  const z = eastLaneZ(map);
  /** @type {Vec2[]} */
  const line = [
    [-60, z],
    [metres + 100, z],
  ];
  map.route = { ...map.route, start: { pos: { x: -60, z }, heading: 0 } };
  const { R, world } = capturingRapier();
  const sim = createSim(R, map, vehicleOf('car-sedan'), {
    traffic: 'map',
    runSeed: RUN_SEED,
    params: PARAMS,
    route: 'off',
    assists: { autoGearbox: true, signalAutoCancel: null },
  });
  const outer = /** @type {import('../../../src/contracts/index.js').TrafficConfig} */ (map.traffic).spawnRingM[1];
  /** @type {DriveLog} */
  const log = {
    finalX: -60,
    steps: 0,
    chunkChanges: 0,
    badFrames: [],
    outside: [],
    peak: 0,
    cap: /** @type {import('../../../src/contracts/index.js').TrafficConfig} */ (map.traffic).maxAgents,
    minNear: Infinity,
    meanNear: 0,
    minClose: Infinity,
    meanClose: 0,
    longestStandS: 0,
    strayBodies: [],
    mirroredSeen: 0,
    collisions: 0,
    resets: 0,
    digest: '',
    repeatDigest: '',
    repeatSteps: 0,
  };
  let win = firstState;
  /** @type {[number, number][]} */
  const pending = [];
  /** @type {Set<string>} */
  let loaded = new Set(loadedChunks(map).map((c) => c.key));
  /** @type {Map<string, number>} */
  const standing = new Map();
  let nearSum = 0;
  let closeSum = 0;
  let nearN = 0;
  let hash = 0x811c9dc5;
  /** @param {number} v Value. */
  const mix = (v) => {
    hash = Math.imul(hash ^ Math.round(v * 1000), 0x01000193) >>> 0;
  };
  /** @type {Frame | null} */
  let prev = null;
  const maxSteps = Math.ceil((metres / 4 + 120) / DT);
  try {
    for (let k = 0; k < maxSteps; k += 1) {
      if (prev) {
        const change = windowChunks(prev.ego.pos, win);
        win = change.state;
        const removeNow = change.remove.filter((key) => {
          const [cx, cz] = parseChunkKey(key);
          const i = pending.findIndex(([px, pz]) => px === cx && pz === cz);
          if (i < 0) return true;
          pending.splice(i, 1);
          return false;
        });
        pending.push(...change.add);
        const next = pending.shift();
        const add = next ? [chunkAt(SEED, next[0], next[1], TILES)] : [];
        if (add.length > 0 || removeNow.length > 0) {
          applyToWindowMap(map, add, removeNow);
          forgetMapIndex(map);
          sim.applyChunks(add, removeNow);
          loaded = new Set(loadedChunks(map).map((c) => c.key));
          log.chunkChanges += 1;
        }
      }
      const f = /** @type {Frame} */ (sim.step(prev ? drive(prev, map, line) : { ...neutralInput(), gearCmd: 'up' }));
      log.steps += 1;
      try {
        assertFrame(f);
      } catch (err) {
        if (log.badFrames.length < 5) log.badFrames.push(`tick ${f.tick}: ${String(err)}`);
      }
      for (const e of f.events) {
        if (e.type === 'collision') log.collisions += 1;
        if (e.type === 'reset') log.resets += 1;
      }
      mix(f.ego.pos.x);
      mix(f.ego.pos.z);
      log.peak = Math.max(log.peak, f.actors.length);
      let near = 0;
      let close = 0;
      for (const a of f.actors) {
        mix(a.pos.x);
        mix(a.pos.z);
        mix(a.speed);
        if (!loaded.has(chunkKey(...chunkOf(a.pos))) && log.outside.length < 5) log.outside.push(`${a.id} at ${a.pos.x.toFixed(1)},${a.pos.z.toFixed(1)} tick ${f.tick}`);
        const d = Math.hypot(a.pos.x - f.ego.pos.x, a.pos.z - f.ego.pos.z);
        if (d <= outer) near += 1;
        if (d <= CLOSE_M) close += 1;
        const s = a.speed < 0.1 ? (standing.get(a.id) ?? 0) + DT : 0;
        standing.set(a.id, s);
        log.longestStandS = Math.max(log.longestStandS, s);
      }
      if (f.ego.pos.x >= 1000) {
        log.minNear = Math.min(log.minNear, near);
        log.minClose = Math.min(log.minClose, close);
        nearSum += near;
        closeSum += close;
        nearN += 1;
      }
      if (k % MIRROR_CHECK_STEPS === 0) {
        // Every enabled mirror body stands on an agent of this frame (it trails its agent by no more
        // than a contact's lost travel); parked bodies are disabled.
        let enabled = 0;
        world().bodies.forEach((b) => {
          if (!b.isKinematic() || !b.isEnabled()) return;
          enabled += 1;
          const p = b.translation();
          if (!f.actors.some((a) => Math.hypot(a.pos.x - p.x, a.pos.z - p.z) < 3) && log.strayBodies.length < 5) {
            log.strayBodies.push(`body at ${p.x.toFixed(1)},${p.z.toFixed(1)} tick ${f.tick}`);
          }
        });
        log.mirroredSeen = Math.max(log.mirroredSeen, enabled);
      }
      log.finalX = f.ego.pos.x;
      if (log.repeatSteps === 0 && f.ego.pos.x >= REPEAT_M) {
        log.repeatDigest = hash.toString(16);
        log.repeatSteps = log.steps;
      }
      prev = f;
      if (f.ego.pos.x >= metres) break;
    }
  } finally {
    sim.dispose();
  }
  log.meanNear = nearSum / Math.max(1, nearN);
  log.meanClose = closeSum / Math.max(1, nearN);
  log.digest = hash.toString(16);
  return log;
}

/** @type {DriveLog} */
let first;

beforeAll(async () => {
  await RAPIER.init();
  first = streamDrive(DRIVE_M);
}, 300_000);

describe('sim traffic on a streaming endless window', () => {
  it('drives 5 km with traffic while the window streams, every frame valid', () => {
    expect(first.finalX).toBeGreaterThanOrEqual(DRIVE_M);
    expect(first.chunkChanges).toBeGreaterThan(100);
    expect(first.badFrames).toEqual([]);
    expect(first.resets).toBe(0);
  });

  it('keeps every agent in the loaded window, under the cap, around the ego and close to it', () => {
    expect(first.outside).toEqual([]);
    expect(first.peak).toBeLessThanOrEqual(first.cap);
    expect(first.minNear).toBeGreaterThan(20);
    // Close to the car, where the player looks: measured 5 at the fewest and 19 on average.
    expect(first.minClose).toBeGreaterThanOrEqual(2);
    expect(first.meanClose).toBeGreaterThan(12);
  });

  it('leaves no agent standing for ever', () => {
    expect(first.longestStandS).toBeLessThan(MAX_STAND_S);
  });

  it('mirrors bodies only for agents in the frame', () => {
    expect(first.mirroredSeen).toBeGreaterThan(0);
    expect(first.strayBodies).toEqual([]);
  });

  it('runs the same for the same seed and inputs', () => {
    const again = streamDrive(REPEAT_M);
    expect(first.repeatSteps).toBeGreaterThan(0);
    expect(again.steps).toBe(first.repeatSteps);
    expect(again.digest).toBe(first.repeatDigest);
  }, 300_000);
});
