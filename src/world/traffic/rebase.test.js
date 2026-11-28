/**
 * Traffic on a streaming endless window (`rebaseTraffic`): an observer ego moves 5 km east just off
 * the carriageway while the window loads and unloads chunks one per step, as the game streams it,
 * and the traffic is moved onto every new window. Checks the state directly: agents keep their
 * lane across a rebase, none is ever on a lane the window lacks, the population stays around the
 * ego and under the cap, no seam leaves a dead end, nothing gets stuck, the run repeats exactly for
 * the same seed, and a rebase stays cheap. A wreck the ego made stays a wreck across a rebase and
 * clears on time.
 */

import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it } from 'vitest';
import { DT } from '../../contracts/units.js';
import { trafficLightStates } from '../signals.js';
import { TILE_M, applyToWindowMap, chunkAt, createWindowMap, parseChunkKey, windowChunks } from '../endless/index.js';
import { buildLaneGraph } from './lane-graph.js';
import { createWorld, rebaseTraffic, stepWorld } from './index.js';
import { sweepOptions } from './state.js';

/** @typedef {import('../../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../../contracts/traffic.js').TrafficParams} TrafficParams */
/** @typedef {import('./state.js').TrafficState} TrafficState */

const ROOT = new URL('../../../', import.meta.url);
/** @type {TrafficParams} */
const PARAMS = JSON.parse(readFileSync(new URL('src/generated/traffic-params.json', ROOT), 'utf8'));
/** @type {GameMap[]} */
const TILES = JSON.parse(readFileSync(new URL('public/maps/endless/tiles.json', ROOT), 'utf8')).tiles.map(
  (/** @type {string} */ id) => JSON.parse(readFileSync(new URL(`public/maps/endless/${id}.json`, ROOT), 'utf8')),
);
const SEED = 7;
const RUN_SEED = 4242;
/** The observer drives east along this line, inside the blocks of every chunk row 0 (m). */
const OBSERVER_Z = 60;
const OBSERVER_MPS = 20;
const DRIVE_M = 5000;
/** Longest an agent may stand still, seconds: more than a red phase and the queue behind it. */
const MAX_STAND_S = 120;

/**
 * What a drive saw.
 * @typedef {object} DriveLog
 * @property {number} rebases Rebases.
 * @property {number[]} rebaseMs Wall time of each rebase.
 * @property {number[]} burstMs Wall time of each run of rebases on consecutive steps.
 * @property {string[]} laneChanged Agents whose lane or next edge changed wrongly across a rebase.
 * @property {number} joined Agents given a next edge by a rebase (their sink lane joined on).
 * @property {number} cut Agents whose next edge a rebase removed (their lane became a sink).
 * @property {string[]} offWindow Agents seen on an edge id the window map lacks.
 * @property {number} peak Most agents at once.
 * @property {number} capacity Agent cap.
 * @property {number} minNear Fewest agents within the outer ring after the warm-up.
 * @property {number} meanNear Mean agents within the outer ring after the warm-up.
 * @property {number} longestStandS Longest time one agent stood still.
 * @property {Record<string, number>} despawned Despawns by reason.
 * @property {number} spawned Agents spawned.
 * @property {string} digest Digest of every agent pose of every step.
 */

/**
 * Drives the observer east while the window streams, one chunk per step.
 * @param {number} metres Distance to drive.
 * @returns {DriveLog} Log.
 */
function drive(metres) {
  const { map, state: first } = createWindowMap(TILES, { seed: SEED, name: { vi: 'Phố vô tận' }, traffic: PARAMS });
  const startX = 60;
  map.route.start = { pos: { x: startX, z: OBSERVER_Z }, heading: 0 };
  let ws = createWorld(map, { traffic: 'map', params: PARAMS, runSeed: RUN_SEED });
  const st = /** @type {TrafficState} */ (ws.traffic);
  const outer = /** @type {import('../../contracts/map.js').TrafficConfig} */ (map.traffic).spawnRingM[1];
  /** @type {DriveLog} */
  const log = {
    rebases: 0,
    rebaseMs: [],
    burstMs: [],
    laneChanged: [],
    joined: 0,
    cut: 0,
    offWindow: [],
    peak: 0,
    capacity: st.capacity,
    minNear: Infinity,
    meanNear: 0,
    longestStandS: 0,
    despawned: {},
    spawned: 0,
    digest: '',
  };
  let win = first;
  /** @type {[number, number][]} */
  const pending = [];
  /** @type {Set<string>} */
  let ids = edgeIds(map);
  /** @type {Map<string, number>} */
  const standing = new Map();
  let burst = 0;
  let nearSum = 0;
  let nearN = 0;
  let hash = 0x811c9dc5;
  /** @param {number} v Value. */
  const mix = (v) => {
    hash = Math.imul(hash ^ Math.round(v * 1000), 0x01000193) >>> 0;
  };
  const steps = Math.ceil(metres / OBSERVER_MPS / DT);
  for (let k = 0; k < steps; k += 1) {
    const t = k * DT;
    const x = startX + OBSERVER_MPS * t;
    // The window follows the ego; at most one chunk is loaded per step, paired with one unload.
    const change = windowChunks({ x, z: OBSERVER_Z }, win);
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
      const before = routesOf(st);
      applyToWindowMap(map, add, removeNow);
      const t0 = performance.now();
      rebaseTraffic(st, map);
      const ms = performance.now() - t0;
      log.rebaseMs.push(ms);
      burst += ms;
      log.rebases += 1;
      ids = edgeIds(map);
      const routes = checkRoutes(before, st);
      log.laneChanged.push(...routes.bad);
      log.joined += routes.joined;
      log.cut += routes.cut;
    } else if (burst > 0) {
      log.burstMs.push(burst);
      burst = 0;
    }
    const step = stepWorld(ws, {
      ego: { pos: { x, z: OBSERVER_Z }, heading: 0, speed: OBSERVER_MPS, lengthM: 4.5, widthM: 1.8 },
      egoReset: false,
      lights: trafficLightStates(map, t),
      egoContacts: [],
      t,
    });
    ws = step.worldState;
    log.peak = Math.max(log.peak, step.trafficPoses.length);
    let near = 0;
    for (const p of step.trafficPoses) {
      mix(p.pos.x);
      mix(p.pos.z);
      mix(p.speed);
      if (Math.hypot(p.pos.x - x, p.pos.z - OBSERVER_Z) <= outer) near += 1;
      const s = p.speed < 0.1 ? (standing.get(p.id) ?? 0) + DT : 0;
      standing.set(p.id, s);
      log.longestStandS = Math.max(log.longestStandS, s);
    }
    for (let i = 0; i < st.activeCount; i += 1) {
      const id = st.graph.edges[st.edge[st.active[i]]].id;
      if (!ids.has(id)) log.offWindow.push(`${st.ids[st.active[i]]} on ${id} at t=${t.toFixed(2)}`);
    }
    // After the pre-roll window has settled, from the first kilometre on.
    if (x - startX >= 1000) {
      log.minNear = Math.min(log.minNear, near);
      nearSum += near;
      nearN += 1;
    }
  }
  log.meanNear = nearSum / Math.max(1, nearN);
  log.despawned = { ...st.stats.despawned };
  log.spawned = st.stats.spawned;
  log.digest = hash.toString(16);
  return log;
}

/**
 * Each agent's lane and next edge, by agent id.
 * @param {TrafficState} st State.
 * @returns {Map<string, {edge: string, next: string | null}>} Routes.
 */
function routesOf(st) {
  /** @type {Map<string, {edge: string, next: string | null}>} */
  const out = new Map();
  for (let i = 0; i < st.activeCount; i += 1) {
    const k = st.active[i];
    out.set(st.ids[k], { edge: st.graph.edges[st.edge[k]].id, next: st.nextEdge[k] < 0 ? null : st.graph.edges[st.nextEdge[k]].id });
  }
  return out;
}

/**
 * Checks every survivor of a rebase: same lane, and a next edge that is unchanged, newly chosen
 * from its lane's successors (it had none: a sink lane that gained a seam join), or gone with its
 * lane now a window-edge sink.
 * @param {Map<string, {edge: string, next: string | null}>} before Routes before the rebase.
 * @param {TrafficState} st State after it.
 * @returns {{bad: string[], joined: number, cut: number}} Faults, and agents re-routed each way.
 */
function checkRoutes(before, st) {
  const sinks = new Set(st.map.traffic?.sinks);
  const out = { bad: /** @type {string[]} */ ([]), joined: 0, cut: 0 };
  for (const [id, now] of routesOf(st)) {
    const was = before.get(id);
    if (!was) {
      out.bad.push(`${id} appeared`);
      continue;
    }
    const lane = st.graph.edges[/** @type {number} */ (st.graph.edgeIndex.get(now.edge))];
    if (was.edge !== now.edge) out.bad.push(`${id} lane ${was.edge} → ${now.edge}`);
    else if (was.next === now.next) continue;
    else if (was.next === null && now.next !== null && lane.next.some((e) => st.graph.edges[e].id === now.next)) out.joined += 1;
    else if (was.next !== null && !st.graph.edgeIndex.has(was.next) && now.next === null && sinks.has(now.edge)) out.cut += 1;
    else out.bad.push(`${id} next ${was.next} → ${now.next}`);
  }
  return out;
}

/**
 * Lane and connector ids of a map.
 * @param {GameMap} map Map.
 * @returns {Set<string>} Ids.
 */
function edgeIds(map) {
  /** @type {Set<string>} */
  const out = new Set();
  for (const road of map.roads) for (const lane of road.lanes) out.add(lane.id);
  for (const c of map.connectors ?? []) out.add(c.id);
  return out;
}

/** @type {DriveLog} */
let log;

beforeAll(() => {
  log = drive(DRIVE_M);
}, 120_000);

describe('traffic on a streaming endless window', () => {
  it('keeps every agent on its lane across a rebase and never on a lane the window lacks', () => {
    expect(log.rebases).toBeGreaterThan(40);
    expect(log.laneChanged).toEqual([]);
    expect(log.offWindow).toEqual([]);
  });

  it('keeps traffic around the ego, under the cap, with no dead end and nothing stuck', () => {
    expect(log.peak).toBeLessThanOrEqual(log.capacity);
    expect(log.minNear).toBeGreaterThan(20);
    // Agents fall behind the ego and despawn (`behind`) long before their chunk unloads two rings
    // back, so a moving window despawns none for `window` (the static recentre below does).
    expect(log.despawned.behind).toBeGreaterThan(0);
    expect(log.despawned['dead-end']).toBe(0);
    expect(log.despawned.stuck).toBe(0);
    expect(log.longestStandS).toBeLessThan(MAX_STAND_S);
    // Spawning kept up with the moving window: far more agents came than the cap holds.
    expect(log.spawned).toBeGreaterThan(3 * log.capacity);
  });

  it('rebases in a few milliseconds', () => {
    const sorted = [...log.rebaseMs].sort((a, b) => a - b);
    const median = sorted[Math.floor(sorted.length / 2)];
    // A loose wall-clock bound (shared CI machines); docs/architecture.md gives the measured figures.
    expect(median).toBeLessThan(25);
  });

  it('runs the same traffic for the same seed', () => {
    const again = drive(DRIVE_M);
    expect(again.digest).toBe(log.digest);
    expect(again.despawned).toEqual(log.despawned);
  }, 120_000);

  it('rebuilds the same graph as a fresh build of the window, with a monotonic edge remap', () => {
    const { map } = createWindowMap(TILES, { seed: SEED, name: { vi: 'Phố vô tận' }, traffic: PARAMS, rings: 1 });
    // Pre-roll around a point near the east window edge, so agents stand on its sink lanes.
    map.route.start = { pos: { x: 160, z: OBSERVER_Z }, heading: 0 };
    const ws = createWorld(map, { traffic: 'map', params: PARAMS, runSeed: RUN_SEED });
    const st = /** @type {TrafficState} */ (ws.traffic);
    const edgesBefore = st.graph.edges.map((e) => e.id);
    // Recentre east by one chunk.
    const change = windowChunks({ x: TILE_M * 1.2, z: 0 }, { centre: [0, 0], keys: [] }, { rings: 1 });
    const loaded = new Set(['-1,-1', '0,-1', '1,-1', '-1,0', '0,0', '1,0', '-1,1', '0,1', '1,1']);
    const add = change.state.keys.filter((k) => !loaded.has(k)).map((k) => chunkAt(SEED, ...parseChunkKey(k), TILES));
    const remove = [...loaded].filter((k) => !change.state.keys.includes(k));
    applyToWindowMap(map, add, remove);
    const routesBefore = routesOf(st);
    const res = rebaseTraffic(st, map);
    const routes = checkRoutes(
      new Map([...routesBefore].filter(([id]) => st.slotBySpawn.has(Number(id.slice(4))))),
      st,
    );
    expect(routes.bad).toEqual([]);
    // Agents heading east onto the old window edge drive on into the new column.
    expect(routes.joined).toBeGreaterThan(0);
    expect(res.removed).toBeGreaterThan(0);
    expect(res.despawned).toBe(st.stats.despawned.window);
    const fresh = buildLaneGraph(map, PARAMS.behaviour, sweepOptions(map, PARAMS), PARAMS.speedDefaults);
    expect(st.graph.edges.map((e) => e.id)).toEqual(fresh.edges.map((e) => e.id));
    const kept = edgesBefore.filter((id) => fresh.edgeIndex.has(id)).map((id) => /** @type {number} */ (fresh.edgeIndex.get(id)));
    expect(kept).toEqual([...kept].sort((a, b) => a - b));
    // Every agent list matches its new edge.
    for (let e = 0; e < st.graph.edges.length; e += 1) {
      for (let i = 0; i < st.edgeCount[e]; i += 1) expect(st.edge[st.edgeAgents[e][i]]).toBe(e);
    }
  });

  it('despawns the agents on a column that leaves the window', () => {
    // The default start lies west of the centre, so the pre-roll fills the west column.
    const { map } = createWindowMap(TILES, { seed: SEED, name: { vi: 'Phố vô tận' }, traffic: PARAMS, rings: 1 });
    const st = /** @type {TrafficState} */ (createWorld(map, { traffic: 'map', params: PARAMS, runSeed: RUN_SEED }).traffic);
    const west = new Set(['-1,-1', '-1,0', '-1,1']);
    let onWest = 0;
    for (let i = 0; i < st.activeCount; i += 1) if (st.graph.edges[st.edge[st.active[i]]].id.startsWith('c-1_')) onWest += 1;
    expect(onWest).toBeGreaterThan(0);
    const routesBefore = routesOf(st);
    applyToWindowMap(map, [chunkAt(SEED, 2, -1, TILES), chunkAt(SEED, 2, 0, TILES), chunkAt(SEED, 2, 1, TILES)], [...west]);
    const res = rebaseTraffic(st, map);
    const routes = checkRoutes(new Map([...routesBefore].filter(([id]) => st.slotBySpawn.has(Number(id.slice(4))))), st);
    expect(routes.bad).toEqual([]);
    // Agents heading west into the gone column now end on a window-edge sink.
    expect(routes.cut).toBeGreaterThan(0);
    expect(res.despawned).toBe(onWest);
    expect(st.stats.despawned.window).toBe(onWest);
    for (let i = 0; i < st.activeCount; i += 1) expect(st.graph.edges[st.edge[st.active[i]]].id.startsWith('c-1_')).toBe(false);
  });

  it('keeps a wreck across a rebase and clears it on time', () => {
    const { map } = createWindowMap(TILES, { seed: SEED, name: { vi: 'Phố vô tận' }, traffic: PARAMS, rings: 1 });
    let ws = createWorld(map, { traffic: 'map', params: PARAMS, runSeed: RUN_SEED });
    const st = /** @type {TrafficState} */ (ws.traffic);
    /**
     * One traffic step with the ego standing at `ego`.
     * @param {number} t Run time.
     * @param {{x: number, z: number}} ego Ego position.
     * @param {string[]} contacts Agent ids the ego touched.
     * @returns {import('../../contracts/telemetry.js').ActorPose[]} Agent poses.
     */
    const step = (t, ego, contacts) => {
      const out = stepWorld(ws, { ego: { pos: ego, heading: 0, speed: 0, lengthM: 4.5, widthM: 1.8 }, egoReset: false, lights: trafficLightStates(map, t), egoContacts: contacts, t });
      ws = out.worldState;
      return out.trafficPoses;
    };
    // A moving agent on a lane of the middle column, which the recentre below keeps.
    const first = step(0, { x: 0, z: 60 }, []);
    const victim = first.find((p) => Math.abs(p.pos.x) < 80 && p.speed > 1);
    expect(victim).toBeDefined();
    const id = /** @type {import('../../contracts/telemetry.js').ActorPose} */ (victim).id;
    const at = /** @type {import('../../contracts/telemetry.js').ActorPose} */ (victim).pos;
    const ego = { x: at.x - 6, z: at.z };
    let t = DT;
    // The contact reaches the traffic with the next step, which makes the agent a wreck.
    expect(['crashed', 'fallen']).toContain(step(t, ego, [id]).find((p) => p.id === id)?.state);
    const wrecksBefore = st.stats.despawned.wreck;
    // Recentre east by one column while the wreck stands.
    applyToWindowMap(map, [chunkAt(SEED, 2, -1, TILES), chunkAt(SEED, 2, 0, TILES), chunkAt(SEED, 2, 1, TILES)], ['-1,-1', '-1,0', '-1,1']);
    rebaseTraffic(st, map);
    const after = step((t += DT), ego, []).find((p) => p.id === id);
    expect(['crashed', 'fallen']).toContain(after?.state);
    // It leaves `wreckClearS` after the contact, as on any other map.
    let goneAt = -1;
    while (t < 2 * PARAMS.wreckClearS && goneAt < 0) {
      t += DT;
      if (!step(t, ego, []).some((p) => p.id === id)) goneAt = t;
    }
    expect(goneAt).toBeGreaterThan(0);
    expect(goneAt).toBeLessThanOrEqual(DT + PARAMS.wreckClearS + DT);
    expect(st.stats.despawned.wreck).toBe(wrecksBefore + 1);
  });

  it('throws when the map changes without a rebase', () => {
    const { map } = createWindowMap(TILES, { seed: SEED, name: { vi: 'Phố vô tận' }, traffic: PARAMS, rings: 1 });
    let ws = createWorld(map, { traffic: 'map', params: PARAMS, runSeed: RUN_SEED });
    applyToWindowMap(map, [chunkAt(SEED, 2, 0, TILES)], ['-1,0']);
    const input = { ego: { pos: { x: 0, z: 60 }, heading: 0, speed: 0, lengthM: 4.5, widthM: 1.8 }, egoReset: false, lights: trafficLightStates(map, 0), egoContacts: [], t: 0 };
    expect(() => stepWorld(ws, input)).toThrow(/rebaseTraffic/);
    rebaseTraffic(/** @type {TrafficState} */ (ws.traffic), map);
    ws = stepWorld(ws, input).worldState;
    expect(ws.traffic?.activeCount).toBeGreaterThan(0);
  });
});
