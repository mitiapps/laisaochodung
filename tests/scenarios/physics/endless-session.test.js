/**
 * The endless map through the real session: the physics car drives kilometres east while the
 * session's streamer moves the window, and the scorer keeps scoring on the window map as it changes.
 * The window always holds its 25 chunks, the lane count stays bounded, no reset fires, the sim and
 * the renderer see every change in order, and a red light run at a signal of a chunk that streamed
 * in after the start is a breach.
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
import { TILE_M, chunkAt, chunkChoice, chunkKey, loadedChunks } from '../../../src/world/endless/index.js';
import { ROOT, realBundle } from '../../../scripts/rules/lib/test-support.js';
import { breachesOf } from '../kinematic/drive.js';
import { initRapier } from './driver.js';

/** @typedef {import('../../../src/contracts/index.js').GameMap} GameMap */
/** @typedef {import('../../../src/contracts/index.js').Frame} Frame */
/** @typedef {import('../../../src/contracts/index.js').ScoreReport} ScoreReport */
/** @typedef {import('../../../src/world/endless/chunk.js').EndlessChunk} EndlessChunk */

/**
 * @param {string} rel Path under `public/maps/endless/`.
 * @returns {unknown} Parsed JSON.
 */
const tileJson = (rel) => JSON.parse(readFileSync(path.join(ROOT, 'public', 'maps', 'endless', rel), 'utf8'));
const LIST = /** @type {import('../../../src/game/endless.js').EndlessTileList} */ (tileJson('tiles.json'));
/** @type {GameMap[]} */
const TILES = LIST.tiles.map((id) => /** @type {GameMap} */ (tileJson(`${id}.json`)));
const VEHICLES = JSON.parse(readFileSync(path.join(ROOT, 'data', 'vehicles', 'vehicles.json'), 'utf8'));
/** The first chunk east of the start window (rings 2: chunks −2…2). */
const FIRST_STREAMED_CX = 3;
/** Where the drive ends, m east of the start chunk's centre. */
const END_X = 3000;
const CRUISE_MPS = 11;

/**
 * The eastbound signal of a chunk, with the x of its stop line, or null when the chunk has none.
 * @param {EndlessChunk} chunk Chunk.
 * @returns {{id: string, stopX: number} | null} Signal.
 */
function eastboundSignal(chunk) {
  const signal = chunk.elements.signals.find((s) => Math.abs(angleDiff(s.heading, 0)) < 0.1);
  if (!signal) return null;
  const line = chunk.elements.stopLines.find((l) => l.id === signal.stopLineIds[0]);
  if (!line) return null;
  return { id: signal.id, stopX: (line.segment[0][0] + line.segment[1][0]) / 2 };
}

/**
 * The first seed whose start chunk is not turned (so the start pose faces east along row 0) and
 * whose row 0 has an eastbound signal in a chunk that streams in after the start.
 * @returns {{seed: number, cx: number, signal: {id: string, stopX: number}}} Seed and target.
 */
function pickSeed() {
  for (let seed = 1; seed < 5000; seed += 1) {
    if (chunkChoice(seed, 0, 0, TILES.length).rotation !== 0) continue;
    for (let cx = FIRST_STREAMED_CX; cx <= 6; cx += 1) {
      const signal = eastboundSignal(chunkAt(seed, cx, 0, TILES));
      if (signal) return { seed, cx, signal };
    }
  }
  throw new Error('no seed with a streamed eastbound signal');
}

const { seed: SEED, cx: TARGET_CX, signal: TARGET } = pickSeed();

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
 * Drives east along the lane at `laneZ`: cruises, but waits before the target signal's stop line
 * until its light has been red for a moment, then drives through it.
 * @param {number} laneZ Eastbound lane centre z.
 * @returns {(f: Frame | null) => import('../../../src/contracts/index.js').ControlInput} Policy.
 */
function eastDriver(laneZ) {
  let redSince = -1;
  let ranRed = false;
  return (f) => {
    if (!f) return { ...neutralInput(), gearCmd: 'up' };
    const { pos, heading, speed } = f.ego;
    let target = CRUISE_MPS;
    const toLine = TARGET.stopX - pos.x;
    if (!ranRed && toLine > -2) {
      const light = f.trafficLights[TARGET.id];
      if (light === 'red') redSince = redSince < 0 ? f.t : redSince;
      else redSince = -1;
      if (redSince >= 0 && f.t - redSince > 0.5) ranRed = true;
      // Stop about 4 m before the line until the light has turned red.
      else target = Math.min(CRUISE_MPS, Math.sqrt(Math.max(0, 2 * 2 * (toLine - 4))));
    }
    const ld = 6 + 0.4 * Math.abs(speed);
    const alpha = angleDiff(heading, headingOf(ld, laneZ - pos.z));
    const steerRad = Math.atan2(2 * 2.7 * Math.sin(alpha), ld);
    const lock = 0.6 / (1 + Math.abs(speed) / 15);
    const err = target - speed;
    return {
      ...neutralInput(),
      steer: Math.max(-1, Math.min(1, -steerRad / lock)),
      throttle: Math.max(0, Math.min(1, err * 0.5)),
      brakeFront: Math.max(0, Math.min(1, -err * 0.4)),
      brakeRear: Math.max(0, Math.min(1, -err * 0.3)),
    };
  };
}

beforeAll(async () => {
  await initRapier();
});

describe('the endless map in the session', () => {
  it('streams the window over kilometres and still scores a red light at a streamed signal', async () => {
    const bundle = await realBundle();
    const clock = fakeFrames();
    /** @type {GameMap | null} */
    let map = null;
    /** @type {Frame | null} */
    let last = null;
    /** @type {ScoreReport | null} */
    let report = null;
    const log = /** @type {string[]} */ ([]);
    /** Chunk keys the renderer stub holds. */
    const drawn = new Set();
    let drive = /** @type {ReturnType<typeof eastDriver> | null} */ (null);
    const resets = /** @type {string[]} */ ([]);
    let maxLanes = 0;
    let minChunks = Infinity;
    let maxChunks = 0;
    let simApplies = 0;

    const game = createSession({
      vehicles: VEHICLES,
      loadMap: async (_id, { seed }) => {
        map = openEndlessMap(TILES, { seed, name: LIST.name });
        return map;
      },
      loadRules: async () => bundle,
      loadRapier: async () => (await import('@dimforge/rapier3d-compat')).default,
      createSim: (R, m, v, options) => {
        const sim = /** @type {ReturnType<typeof createSim>} */ (createSim(R, m, v, options));
        return {
          ...sim,
          step(input) {
            last = sim.step(input);
            for (const e of last.events) if (e.type === 'reset' || e.type === 'fall') resets.push(e.type);
            const chunks = loadedChunks(m).length;
            minChunks = Math.min(minChunks, chunks);
            maxChunks = Math.max(maxChunks, chunks);
            maxLanes = Math.max(maxLanes, m.roads.reduce((n, r) => n + r.lanes.length, 0));
            return last;
          },
          applyChunks(added, removed) {
            // The window map already holds the change when the sim gets it.
            for (const c of added) expect(loadedChunks(m)).toContain(c);
            simApplies += 1;
            log.push('sim');
            sim.applyChunks(added, removed);
          },
        };
      },
      createScorer,
      createView: (m) => {
        for (const c of loadedChunks(m)) drawn.add(c.key);
        return {
          renderer: {
            render() {},
            resize() {},
            dispose() {},
            applyChunks(/** @type {EndlessChunk[]} */ added, /** @type {string[]} */ removed) {
              log.push('renderer');
              for (const key of removed) expect(drawn.delete(key)).toBe(true);
              for (const c of added) drawn.add(c.key);
            },
          },
          dispose() {},
        };
      },
      createInput: () => ({
        // The start pose faces east (the seed's start chunk is not turned); drive along its lane.
        sample: () => (drive ??= eastDriver(/** @type {GameMap} */ (/** @type {unknown} */ (map)).route.start.pos.z))(last),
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
    const modes = new Set();
    game.subscribe((state) => {
      modes.add(state.mode);
      if (state.runStatus === 'finished') report = state.report ?? null;
    });

    // Scored mode and traffic are asked for; the endless map ignores both.
    await game.start('endless', 'car-sedan', { seed: SEED, mode: 'scored', traffic: 'map' });
    const windowMap = /** @type {GameMap} */ (/** @type {unknown} */ (map));

    // The session forced free mode and no traffic, whatever the options said.
    const info = game.debugInfo();
    expect([...modes]).toEqual(['free']);
    expect(info.traffic).toBe('off');
    expect(info.runSeed).toBe(SEED);
    expect(info.endless).toEqual({ chunks: 25, pending: 0 });
    const lanesPerTile = Math.max(...TILES.map((t) => t.roads.reduce((n, r) => n + r.lanes.length, 0)));

    expect(Math.abs(angleDiff(windowMap.route.start.heading, 0))).toBeLessThan(1e-6);
    for (let i = 0; i < 60 * 600 && (last?.ego.pos.x ?? 0) < END_X; i += 1) clock.tick(1000 / 60);
    const endX = /** @type {Frame} */ (last).ego.pos.x;
    game.quit();

    expect(endX).toBeGreaterThanOrEqual(END_X);
    expect(report).not.toBeNull();
    const done = /** @type {ScoreReport} */ (/** @type {unknown} */ (report));
    expect(game.debugInfo().replayCheck).toBeNull();
    expect(game.debugInfo().keptFrames).toBe(0);

    // The window held its 25 chunks on every step, and the map never grew.
    expect(minChunks).toBe(25);
    expect(maxChunks).toBe(25);
    expect(maxLanes).toBeLessThanOrEqual(25 * lanesPerTile);
    expect(resets).toEqual([]);
    // Positive control: the window streamed every chunk column the drive passed.
    expect(simApplies).toBeGreaterThanOrEqual(5 * Math.floor((END_X - 120) / TILE_M));
    // The sim got each change before the renderer, and the renderer holds the loaded chunks.
    expect(log.length).toBe(2 * simApplies);
    expect(log.every((who, i) => who === (i % 2 === 0 ? 'sim' : 'renderer'))).toBe(true);
    expect([...drawn].sort()).toEqual(loadedChunks(windowMap).map((c) => c.key).sort());
    expect(loadedChunks(windowMap).some((c) => c.key === chunkKey(Math.round(endX / TILE_M), 0))).toBe(true);

    // The red light at the streamed signal was scored, where it happened.
    const reds = breachesOf(done, 'red-light').filter((b) => Math.round(b.pos.x / TILE_M) === TARGET_CX);
    expect(reds.length).toBeGreaterThan(0);
    expect(TARGET_CX).toBeGreaterThanOrEqual(FIRST_STREAMED_CX);
    // Crossing a seam charges nothing: no breach of any rule within 3 m of a chunk border, where a
    // rotated chunk's lines or zones meeting its neighbour's wrongly would show up.
    const seamGapM = (/** @type {number} */ x) => Math.abs(x / TILE_M + 0.5 - Math.round(x / TILE_M + 0.5)) * TILE_M;
    const nearSeam = done.breaches.filter((b) => seamGapM(b.pos.x) < 3);
    expect(nearSeam.map((b) => `${b.ruleId} at x ${b.pos.x.toFixed(1)}`)).toEqual([]);
    expect(Math.floor(endX / TILE_M + 0.5)).toBeGreaterThanOrEqual(14);
  }, 300000);

  it('applies at most one window change per animation frame, even in catch-up frames', async () => {
    const bundle = await realBundle();
    const clock = fakeFrames();
    /** @type {GameMap | null} */
    let map = null;
    /** @type {Frame | null} */
    let last = null;
    let drive = /** @type {ReturnType<typeof eastDriver> | null} */ (null);
    let simApplies = 0;
    let rendererApplies = 0;
    const game = createSession({
      vehicles: VEHICLES,
      loadMap: async (_id, { seed }) => {
        map = openEndlessMap(TILES, { seed, name: LIST.name });
        return map;
      },
      loadRules: async () => bundle,
      loadRapier: async () => (await import('@dimforge/rapier3d-compat')).default,
      createSim: (R, m, v, options) => {
        const sim = /** @type {ReturnType<typeof createSim>} */ (createSim(R, m, v, options));
        return {
          ...sim,
          step(input) {
            last = sim.step(input);
            return last;
          },
          applyChunks(added, removed) {
            simApplies += 1;
            sim.applyChunks(added, removed);
          },
        };
      },
      createScorer,
      createView: () => ({
        renderer: {
          render() {},
          resize() {},
          dispose() {},
          applyChunks() {
            rendererApplies += 1;
          },
        },
        dispose() {},
      }),
      createInput: () => ({
        sample: () => (drive ??= eastDriver(/** @type {GameMap} */ (/** @type {unknown} */ (map)).route.start.pos.z))(last),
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
    await game.start('endless', 'car-sedan', { seed: SEED, mode: 'free' });
    // Every frame is long enough for the loop's five catch-up steps.
    const frameMs = (5 * 1000) / 60;
    let maxPerFrame = 0;
    let multiStepFrames = 0;
    for (let i = 0; i < 12 * 300 && (last?.ego.pos.x ?? 0) < 1000; i += 1) {
      const before = simApplies;
      const tick0 = last?.tick ?? 0;
      clock.tick(frameMs);
      if ((last?.tick ?? 0) - tick0 > 1) multiStepFrames += 1;
      maxPerFrame = Math.max(maxPerFrame, simApplies - before);
    }
    const endX = /** @type {Frame} */ (last).ego.pos.x;
    const info = game.debugInfo();
    game.quit();

    expect(endX).toBeGreaterThanOrEqual(1000);
    expect(multiStepFrames).toBeGreaterThan(0);
    // Positive control: the window streamed while the car drove.
    expect(simApplies).toBeGreaterThanOrEqual(5 * Math.floor((1000 - 120) / TILE_M));
    expect(rendererApplies).toBe(simApplies);
    expect(maxPerFrame).toBe(1);
    expect(info.endless?.chunks).toBe(25);
  }, 300000);
});
