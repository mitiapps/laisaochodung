/**
 * The endless map with traffic (`endless-traffic`) through the real session and the real sim. The
 * session forces free mode, runs the traffic block on a fresh run seed per run, takes no
 * `agentScale`, and keeps no frames for a replay. While the car drives east the session's streamer
 * moves the window into the map, the sim (colliders and traffic) and the renderer; NPCs keep
 * driving, and the renderer's actor pool, sized once from `traffic.maxAgents` as `buildActors`
 * does, holds every agent of every frame. A staged contact on the window map shows the fault table
 * still turns a contact the player did not cause into a notice there.
 */

import { readFileSync } from 'node:fs';
import path from 'node:path';
import { beforeAll, describe, expect, it } from 'vitest';
import { assertFrame } from '../../../src/contracts/assert-frame.js';
import { assertMap } from '../../../src/contracts/assert-map.js';
import { neutralInput } from '../../../src/contracts/controls.js';
import { angleDiff, headingOf } from '../../../src/geometry/index.js';
import { openEndlessMap } from '../../../src/game/endless.js';
import { createLoop } from '../../../src/game/loop.js';
import { createSession } from '../../../src/game/session.js';
import { createScorer, scoreRun } from '../../../src/scoring/index.js';
import { createSim } from '../../../src/sim/index.js';
import { ENDLESS_TRAFFIC_MAP_ID, chunkChoice, createWindowMap, loadedChunks } from '../../../src/world/endless/index.js';
import { ROOT, realBundle } from '../../../scripts/rules/lib/test-support.js';
import { breachesOf, straightLine } from '../kinematic/drive.js';
import { drivePhysics, initRapier } from './driver.js';

/** @typedef {import('../../../src/contracts/index.js').GameMap} GameMap */
/** @typedef {import('../../../src/contracts/index.js').Frame} Frame */
/** @typedef {import('../../../src/contracts/index.js').TrafficParams} TrafficParams */

/**
 * @param {string} rel Repo-relative path.
 * @returns {unknown} Parsed JSON.
 */
const json = (rel) => JSON.parse(readFileSync(path.join(ROOT, rel), 'utf8'));
const LIST = /** @type {import('../../../src/game/endless.js').EndlessTileList} */ (json('public/maps/endless/tiles.json'));
/** @type {GameMap[]} */
const TILES = LIST.tiles.map((id) => /** @type {GameMap} */ (json(`public/maps/endless/${id}.json`)));
const VEHICLES = /** @type {import('../../../src/contracts/index.js').VehicleInfo[]} */ (json('data/vehicles/vehicles.json'));
const PARAMS = /** @type {TrafficParams} */ (json('src/generated/traffic-params.json'));
/** Where the drive ends, m east of the start chunk's centre: past two recentres of the window. */
const END_X = 600;
const CRUISE_MPS = 12;

/**
 * The first seed whose start chunk is not turned, so the start pose faces east along row 0.
 * @returns {number} Seed.
 */
function eastSeed() {
  for (let seed = 1; seed < 1000; seed += 1) if (chunkChoice(seed, 0, 0, TILES.length).rotation === 0) return seed;
  throw new Error('no unturned start chunk');
}

const SEED = eastSeed();

/**
 * Manual animation frames: `tick(ms)` advances the clock and runs the pending callback.
 * @returns {{requestFrame: (cb: (ts: number) => void) => number, cancelFrame: () => void, now: () => number, tick: (ms: number) => void}} Clock.
 */
function fakeFrames() {
  let t = 0;
  /** @type {((ts: number) => void) | null} */
  let pending = null;
  return {
    requestFrame(cb) {
      pending = cb;
      return 1;
    },
    cancelFrame() {
      pending = null;
    },
    now: () => t,
    tick(ms) {
      t += ms;
      const cb = pending;
      pending = null;
      cb?.(t);
    },
  };
}

/**
 * Drives east along the lane at `laneZ`: cruises, keeps a gap behind anything in the lane ahead
 * and stops before a stop line whose light is not green.
 * @param {() => GameMap} mapOf The run's window map.
 * @param {number} laneZ Eastbound lane centre z.
 * @returns {(f: Frame | null) => import('../../../src/contracts/index.js').ControlInput} Policy.
 */
function eastDriver(mapOf, laneZ) {
  return (f) => {
    if (!f) return { ...neutralInput(), gearCmd: 'up' };
    const { pos, heading, speed } = f.ego;
    let stopAt = Infinity;
    for (const a of f.actors) {
      const ahead = a.pos.x - pos.x;
      if (ahead > 0 && ahead < 60 && Math.abs(a.pos.z - laneZ) < 2.2) stopAt = Math.min(stopAt, ahead - (a.lengthM + 4.5) / 2 - 4);
    }
    for (const sl of mapOf().stopLines) {
      if (sl.control !== 'signal' || !sl.signalId || f.trafficLights[sl.signalId] === 'green') continue;
      const midX = (sl.segment[0][0] + sl.segment[1][0]) / 2;
      const midZ = (sl.segment[0][1] + sl.segment[1][1]) / 2;
      const ahead = midX - pos.x - 2.5;
      if (Math.abs(midZ - laneZ) < 2.5 && ahead > -1 && ahead < 80) stopAt = Math.min(stopAt, ahead);
    }
    const target = Math.min(CRUISE_MPS, Math.sqrt(2 * 2.5 * Math.max(0, stopAt)));
    const ld = 6 + 0.4 * Math.abs(speed);
    const alpha = angleDiff(heading, headingOf(ld, laneZ - pos.z));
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
  };
}

/**
 * What the drive saw.
 * @typedef {object} SessionLog
 * @property {Set<string>} modes HUD modes published.
 * @property {number} capacity Actor instances the renderer stub sized, as `buildActors` sizes them.
 * @property {number} peakDrawn Most actors one render was asked to draw.
 * @property {number} maxAgents The window map's traffic cap at the start.
 * @property {number} peakAgents Most traffic agents in one frame.
 * @property {number} simApplies Window changes the sim got.
 * @property {number} rendererApplies Window changes the renderer got.
 * @property {string[]} resets Reset and fall events.
 * @property {number} endX Ego x at the end.
 * @property {number} startX Ego x at the start.
 * @property {import('../../../src/game/session.js').DebugInfo} running Debug info while running.
 * @property {import('../../../src/game/session.js').DebugInfo} after Debug info after the quit.
 */

/**
 * Starts `endless-traffic` in the real session and drives east to `END_X`.
 * @returns {Promise<SessionLog>} Log.
 */
async function sessionDrive() {
  const bundle = await realBundle();
  const clock = fakeFrames();
  /** @type {GameMap | null} */
  let map = null;
  /** @type {Frame | null} */
  let last = null;
  /** @type {ReturnType<typeof eastDriver> | null} */
  let drive = null;
  /** @type {SessionLog} */
  const log = /** @type {SessionLog} */ ({ modes: new Set(), capacity: 0, peakDrawn: 0, maxAgents: 0, peakAgents: 0, simApplies: 0, rendererApplies: 0, resets: [], endX: 0, startX: 0 });
  const mapOf = () => /** @type {GameMap} */ (/** @type {unknown} */ (map));
  const game = createSession({
    vehicles: VEHICLES,
    loadMap: async (id, { seed }) => {
      expect(id).toBe(ENDLESS_TRAFFIC_MAP_ID);
      map = openEndlessMap(TILES, { seed, name: LIST.trafficName, traffic: PARAMS });
      return map;
    },
    loadRules: async () => bundle,
    loadRapier: async () => (await import('@dimforge/rapier3d-compat')).default,
    loadTrafficParams: async () => PARAMS,
    createSim: (R, m, v, options) => {
      expect(options?.traffic).toBe('map');
      expect(options?.route).toBe('off');
      const sim = /** @type {ReturnType<typeof createSim>} */ (createSim(R, m, v, options));
      return {
        ...sim,
        step(input) {
          last = sim.step(input);
          for (const e of last.events) if (e.type === 'reset' || e.type === 'fall') log.resets.push(e.type);
          log.peakAgents = Math.max(log.peakAgents, last.actors.length - m.actors.length);
          return last;
        },
        applyChunks(added, removed) {
          log.simApplies += 1;
          sim.applyChunks(added, removed);
        },
      };
    },
    createScorer,
    createView: (m) => {
      log.maxAgents = /** @type {NonNullable<GameMap['traffic']>} */ (m.traffic).maxAgents;
      // `buildActors` (src/render/actors.js) sizes its instanced sets once, the same way.
      log.capacity = Math.max(1, (m.traffic?.maxAgents ?? 0) + m.actors.length);
      return {
        renderer: {
          render(/** @type {Frame | null} */ _prev, /** @type {Frame} */ frame) {
            log.peakDrawn = Math.max(log.peakDrawn, frame.actors.length);
          },
          resize() {},
          dispose() {},
          applyChunks() {
            log.rendererApplies += 1;
          },
        },
        dispose() {},
      };
    },
    createInput: () => ({
      sample: () => (drive ??= eastDriver(mapOf, mapOf().route.start.pos.z))(last),
      setEnabled() {},
      setDriving() {},
      dispose() {},
    }),
    createLoop,
    requestFrame: clock.requestFrame,
    cancelFrame: clock.cancelFrame,
    now: clock.now,
    keyTarget: new EventTarget(),
    visibility: new EventTarget(),
    dev: true,
    assertFrame,
    assertMap,
    scoreRun,
    logError: (msg, err) => {
      throw new Error(msg, { cause: err });
    },
  });
  game.subscribe((state) => log.modes.add(state.mode));
  // Scored mode is asked for; the endless map runs free whatever the options say.
  await game.start(ENDLESS_TRAFFIC_MAP_ID, 'car-sedan', { seed: SEED, mode: 'scored' });
  log.startX = /** @type {Frame} */ (/** @type {unknown} */ (last)).ego.pos.x;
  expect(Math.abs(angleDiff(mapOf().route.start.heading, 0))).toBeLessThan(1e-6);
  for (let i = 0; i < 60 * 300 && (/** @type {Frame | null} */ (last)?.ego.pos.x ?? 0) < END_X; i += 1) {
    clock.tick(1000 / 60);
    if (i === 600) log.running = game.debugInfo();
  }
  log.endX = /** @type {Frame} */ (/** @type {unknown} */ (last)).ego.pos.x;
  game.quit();
  log.after = game.debugInfo();
  return log;
}

/** @type {SessionLog} */
let log;

beforeAll(async () => {
  await initRapier();
  log = await sessionDrive();
}, 300_000);

describe('the endless map with traffic in the session', () => {
  it('runs free with the map traffic on the given seed, and keeps no frames for a replay', () => {
    expect([...log.modes]).toEqual(['free']);
    expect(log.running.traffic).toBe('map');
    expect(log.running.runSeed).toBe(SEED);
    expect(log.running.endless).toEqual({ chunks: 25, pending: expect.any(Number) });
    expect(log.running.agents).toBeGreaterThan(0);
    expect(log.after.keptFrames).toBe(0);
    expect(log.after.replayCheck).toBeNull();
  });

  it('streams the window into the sim and the renderer while traffic keeps driving', () => {
    expect(log.endX).toBeGreaterThanOrEqual(END_X);
    expect(log.resets).toEqual([]);
    // Two recentres east: five chunks each.
    expect(log.simApplies).toBeGreaterThanOrEqual(10);
    expect(log.rendererApplies).toBe(log.simApplies);
    expect(log.peakAgents).toBeGreaterThan(0.5 * log.maxAgents);
  });

  it('sizes the renderer actor pool from the traffic cap, and every frame fits it', () => {
    expect(log.maxAgents).toBeGreaterThan(0);
    expect(log.peakAgents).toBeLessThanOrEqual(log.maxAgents);
    expect(log.peakDrawn).toBeLessThanOrEqual(log.capacity);
  });
});

describe('session options on the endless map with traffic', () => {
  /**
   * A session whose sim records its options and steps nothing real.
   * @returns {{game: ReturnType<typeof createSession>, seeds: number[]}} Harness.
   */
  function stubSession() {
    /** @type {number[]} */
    const seeds = [];
    const frame = /** @type {Frame[]} */ (json('tests/fixtures/frames-straight.json'))[0];
    const game = createSession({
      vehicles: VEHICLES,
      loadMap: async (_id, { seed }) => openEndlessMap(TILES, { seed, name: LIST.trafficName, traffic: PARAMS }),
      loadRules: async () => /** @type {import('../../../src/contracts/index.js').RulesBundle} */ (json('src/generated/rules.json')),
      loadRapier: async () => null,
      loadTrafficParams: async () => PARAMS,
      createSim: (_R, _m, _v, options) => {
        seeds.push(/** @type {number} */ (options?.runSeed));
        expect(options?.traffic).toBe('map');
        return { step: () => frame, reset() {}, dispose() {}, applyChunks() {} };
      },
      createScorer,
      createView: () => ({ renderer: { render() {}, resize() {}, dispose() {}, applyChunks() {} }, dispose() {} }),
      createInput: () => ({ sample: () => neutralInput(), setEnabled() {}, setDriving() {}, dispose() {} }),
      createLoop,
      requestFrame: () => 1,
      cancelFrame() {},
      now: () => 0,
      keyTarget: new EventTarget(),
    });
    return { game, seeds };
  }

  it('draws a fresh run seed for every run, restart included', async () => {
    const { game, seeds } = stubSession();
    await game.start(ENDLESS_TRAFFIC_MAP_ID, 'car-sedan');
    game.restart();
    await expect.poll(() => seeds.length).toBe(2);
    await game.start(ENDLESS_TRAFFIC_MAP_ID, 'car-sedan');
    game.quit();
    expect(seeds).toHaveLength(3);
    expect(new Set(seeds).size).toBe(3);
  });

  it('rejects agentScale, which cannot scale a window map', async () => {
    const { game } = stubSession();
    await expect(game.start(ENDLESS_TRAFFIC_MAP_ID, 'car-sedan', { agentScale: 0.5 })).rejects.toThrow(/agentScale/u);
    await game.start(ENDLESS_TRAFFIC_MAP_ID, 'car-sedan', { agentScale: 1 });
    game.quit();
  });
});

describe('the fault table on the endless map with traffic', () => {
  it('turns a head-on contact with a car driving the wrong way in the ego lane into a notice', async () => {
    const { map } = createWindowMap(TILES, { seed: SEED, name: LIST.trafficName, traffic: PARAMS, rings: 1 });
    const laneZ = map.route.start.pos.z;
    // No agent spawns: the one contact is the staged one, on chunk (0, 0) between the west seam and
    // the junction at its centre.
    const traffic = /** @type {NonNullable<GameMap['traffic']>} */ (map.traffic);
    map.traffic = {
      ...traffic,
      densityPerKm: Object.fromEntries(Object.keys(traffic.densityPerKm).map((k) => [k, 0])),
      sources: traffic.sources.map((s) => ({ ...s, ratePerH: 0 })),
    };
    map.actors = [
      {
        id: 'head-on',
        kind: 'car',
        model: 'npc-sedan',
        lengthM: 4.5,
        widthM: 1.8,
        loop: false,
        trigger: { atS: 4 },
        speed: 4,
        path: [
          [-20, laneZ],
          [-140, laneZ],
        ],
      },
    ];
    map.route = { ...map.route, start: { pos: { x: -95, z: laneZ }, heading: 0 }, timeLimitS: 30 };
    const run = await drivePhysics(map, 'car-sedan', {
      sim: { traffic: 'map', runSeed: 1, params: PARAMS, route: 'off' },
      aware: false,
      cruiseMps: 6,
      path: straightLine(-95, -25, laneZ),
      maxS: 70,
    });
    const hit = run.frames.flatMap((f) => f.events).find((e) => e.type === 'collision' && e.otherKind === 'car');
    expect(hit).toBeDefined();
    expect(/** @type {import('../../../src/contracts/index.js').CollisionEvent} */ (hit).otherViolations).toContain('wrong-way');
    expect(breachesOf(run.live, 'crash')).toEqual([]);
    expect(run.live.notices.length).toBeGreaterThan(0);
    expect(run.live.notices[0].violations).toContain('wrong-way');
    // The map is still the window: every chunk of the 3 × 3 window loaded.
    expect(loadedChunks(map)).toHaveLength(9);
  }, 120_000);
});
