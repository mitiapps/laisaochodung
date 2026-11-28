/**
 * Static proof of traffic across endless-map seams: a fixed 3 × 3 window map built with traffic
 * (`createWindowMap` with the traffic parameters) has a connected lane graph across its chunks, and
 * the real sim (`createSim` with `traffic: 'map'`) runs its NPC traffic for three simulated minutes
 * with the ego parked off the road. Agents drive from chunk to chunk through the seam joins with no
 * jump and no sudden slowdown at a border, none stands at a border, no wreck happens at one, and the
 * run is the same for the same seed.
 */

import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it } from 'vitest';
import { DT } from '../../../src/contracts/units.js';
import { neutralInput } from '../../../src/contracts/controls.js';
import { footprint, polygonsIntersect } from '../../../src/geometry/index.js';
import { createSim } from '../../../src/sim/index.js';
import { TILE_M, chunkAt, chunkOf, createWindowMap, loadedChunks } from '../../../src/world/endless/index.js';
import { buildLaneGraph } from '../../../src/world/traffic/lane-graph.js';
import { vehicleOf } from '../kinematic/drive.js';
import { initRapier } from './driver.js';

/** @typedef {import('../../../src/contracts/index.js').GameMap} GameMap */
/** @typedef {import('../../../src/contracts/index.js').TrafficParams} TrafficParams */
/** @typedef {import('../../../src/contracts/index.js').Frame} Frame */

const ROOT = new URL('../../../', import.meta.url);
/** @type {TrafficParams} */
const PARAMS = JSON.parse(readFileSync(new URL('src/generated/traffic-params.json', ROOT), 'utf8'));
const RUN_SEED = 4242;
const RUN_S = 180;
/** Where the ego is parked, off the carriageway in a block of chunk (0, 0). */
const PARK = { x: 60, z: 60 };
/** An agent standing this close to a chunk border counts as standing at the seam, metres. */
const AT_SEAM_M = 3;
/** Longest an agent may stand at a seam, seconds (a queue may briefly reach back to a border). */
const MAX_SEAM_STAND_S = 10;
/** A wreck this close to a chunk border counts as one at the seam, metres. */
const WRECK_SEAM_M = 5;

/**
 * The built tiles, in tile-list order.
 * @returns {GameMap[]} Tiles.
 */
function loadTiles() {
  const list = JSON.parse(readFileSync(new URL('public/maps/endless/tiles.json', ROOT), 'utf8'));
  return list.tiles.map((/** @type {string} */ id) => JSON.parse(readFileSync(new URL(`public/maps/endless/${id}.json`, ROOT), 'utf8')));
}

const tiles = loadTiles();

/**
 * The first seed whose 3 × 3 window holds every tile, at least one of them turned.
 * @returns {number} Seed.
 */
function variedSeed() {
  for (let seed = 1; seed < 10000; seed += 1) {
    const chunks = [-1, 0, 1].flatMap((cz) => [-1, 0, 1].map((cx) => chunkAt(seed, cx, cz, tiles)));
    if (new Set(chunks.map((c) => c.tileId)).size === tiles.length && chunks.some((c) => c.rotation !== 0)) return seed;
  }
  throw new Error('no varied seed');
}

const SEED = variedSeed();

/**
 * A fresh 3 × 3 window map with traffic, its start moved to the parking spot.
 * @returns {GameMap} Map.
 */
function trafficMap() {
  const { map } = createWindowMap(tiles, { seed: SEED, name: { vi: 'Phố vô tận' }, rings: 1, traffic: PARAMS });
  map.route.start = { pos: { ...PARK }, heading: 0 };
  return map;
}

/**
 * Distance from a coordinate to the nearest chunk border line.
 * @param {number} v Coordinate.
 * @returns {number} Distance in metres.
 */
function borderDist(v) {
  const r = v / TILE_M + 0.5;
  return Math.abs(r - Math.round(r)) * TILE_M;
}

/**
 * @param {{x: number, z: number}} p Position.
 * @returns {number} Distance to the nearest chunk border line.
 */
const seamDist = (p) => Math.min(borderDist(p.x), borderDist(p.z));

/**
 * What a run saw.
 * @typedef {object} RunLog
 * @property {number} crossings Agent moves from one chunk to another.
 * @property {Set<string>} chunksCrossed Chunks agents crossed into or out of.
 * @property {number} mostChunksOneAgent Most chunks one agent was seen in.
 * @property {string[]} jumps Seam crossings with a jump or a sudden slowdown.
 * @property {number} longestSeamStandS Longest time one agent stood at a seam.
 * @property {string[]} seamWrecks Agents wrecked at a seam.
 * @property {number} peakAgents Most agents at once.
 * @property {string} digest Digest of every actor pose of every frame.
 */

/**
 * Runs the sim with idle input for `seconds`.
 * @param {typeof import('@dimforge/rapier3d-compat')} R Rapier.
 * @param {number} seconds Simulated time.
 * @returns {RunLog} Log.
 */
function run(R, seconds) {
  const map = trafficMap();
  const sim = createSim(R, map, vehicleOf('car-sedan'), { traffic: 'map', runSeed: RUN_SEED, params: PARAMS, route: 'off' });
  /** @type {Map<string, {chunk: string, x: number, z: number, speed: number, chunks: Set<string>, standS: number, wrecked: boolean}>} */
  const seen = new Map();
  /** @type {RunLog} */
  const log = { crossings: 0, chunksCrossed: new Set(), mostChunksOneAgent: 0, jumps: [], longestSeamStandS: 0, seamWrecks: [], peakAgents: 0, digest: '' };
  let hash = 0x811c9dc5;
  /** @param {number} v Value. */
  const mix = (v) => {
    hash = Math.imul(hash ^ Math.round(v * 1000), 0x01000193) >>> 0;
  };
  const idle = neutralInput();
  try {
    for (let i = 0; i < Math.round(seconds / DT); i += 1) {
      const frame = /** @type {Frame} */ (sim.step(idle));
      log.peakAgents = Math.max(log.peakAgents, frame.actors.length);
      for (const a of frame.actors) {
        mix(a.pos.x);
        mix(a.pos.z);
        mix(a.speed);
        const chunk = chunkOf(a.pos).join(',');
        const prev = seen.get(a.id);
        if (!prev) {
          seen.set(a.id, { chunk, x: a.pos.x, z: a.pos.z, speed: a.speed, chunks: new Set([chunk]), standS: 0, wrecked: false });
          continue;
        }
        if (prev.chunk !== chunk) {
          log.crossings += 1;
          log.chunksCrossed.add(prev.chunk).add(chunk);
          const d = Math.hypot(a.pos.x - prev.x, a.pos.z - prev.z);
          // Along the lane an agent moves at most its speed for one step; IDM brakes at most
          // `maxDecelMps2` (8 m/s², 0.13 m/s per step), so a seam must not cost more than that.
          if (d > Math.max(a.speed, prev.speed) * DT * 1.5 + 0.05 || prev.speed - a.speed > 0.5) {
            log.jumps.push(`${a.id} t=${(i * DT).toFixed(2)} ${prev.chunk}→${chunk} moved ${d.toFixed(3)} m, ${prev.speed.toFixed(2)}→${a.speed.toFixed(2)} m/s`);
          }
          prev.chunk = chunk;
          prev.chunks.add(chunk);
          log.mostChunksOneAgent = Math.max(log.mostChunksOneAgent, prev.chunks.size);
        }
        const atSeam = seamDist(a.pos) < AT_SEAM_M;
        prev.standS = atSeam && a.speed < 0.1 ? prev.standS + DT : 0;
        log.longestSeamStandS = Math.max(log.longestSeamStandS, prev.standS);
        const wrecked = a.state === 'crashed' || a.state === 'fallen';
        if (wrecked && !prev.wrecked && seamDist(a.pos) < WRECK_SEAM_M) log.seamWrecks.push(`${a.id} t=${(i * DT).toFixed(2)}`);
        prev.wrecked = wrecked;
        prev.x = a.pos.x;
        prev.z = a.pos.z;
        prev.speed = a.speed;
      }
    }
  } finally {
    sim.dispose();
  }
  log.digest = hash.toString(16);
  return log;
}

/** @type {typeof import('@dimforge/rapier3d-compat')} */
let R;
/** @type {RunLog} */
let first;

beforeAll(async () => {
  R = await initRapier();
  first = run(R, RUN_S);
}, 120_000);

describe('endless traffic across seams on a static 3 × 3 window', () => {
  it('parks the ego clear of every lane and obstacle', () => {
    const map = trafficMap();
    const ego = footprint(PARK, 0, 6, 3);
    for (const road of map.roads) for (const lane of road.lanes) expect(polygonsIntersect(ego, lane.polygon), lane.id).toBe(false);
    for (const o of map.obstacles) expect(polygonsIntersect(ego, o.footprint), o.id).toBe(false);
  });

  it('connects the lane graph across every inner chunk border', () => {
    const map = trafficMap();
    const graph = buildLaneGraph(map, PARAMS.behaviour, undefined, PARAMS.speedDefaults);
    expect(graph.edges.filter((e) => e.kind === 'lane' && e.deadEnd).map((e) => e.id)).toEqual([]);
    const joins = map.laneJoins ?? [];
    expect(joins).toHaveLength(24);
    for (const j of joins) {
      const from = graph.edges[/** @type {number} */ (graph.edgeIndex.get(j.fromLaneId))];
      expect(from.next).toEqual([graph.edgeIndex.get(j.toLaneId)]);
    }
    const sinks = new Set(map.traffic?.sinks);
    const outsideLanes = loadedChunks(map).flatMap((c) => c.laneEnds.filter((e) => e.role === 'out')).length - joins.length;
    expect(sinks.size).toBe(outsideLanes);
  });

  it('carries agents from chunk to chunk without a jump or a stop at the seam', () => {
    expect(first.peakAgents).toBeGreaterThan(10);
    expect(first.crossings).toBeGreaterThan(50);
    expect(first.chunksCrossed.size).toBeGreaterThanOrEqual(3);
    expect(first.mostChunksOneAgent).toBeGreaterThanOrEqual(3);
    expect(first.jumps).toEqual([]);
    expect(first.longestSeamStandS).toBeLessThanOrEqual(MAX_SEAM_STAND_S);
  });

  it('wrecks no agent at a seam', () => {
    expect(first.seamWrecks).toEqual([]);
  });

  it('runs the same traffic for the same seed', () => {
    const again = run(R, RUN_S);
    expect(again.digest).toBe(first.digest);
    expect(again.crossings).toBe(first.crossings);
  }, 120_000);
});
