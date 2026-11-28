/**
 * Traffic on the endless window map: the seam joins that connect the lane graph across chunks, the
 * window-edge sources and sinks, and the `GameMap.traffic` block derived from the endless traffic
 * parameters (`TrafficParams.endless`, from `data/traffic/params.yaml`).
 *
 * - **Seams.** Every tile arm ends exactly on an edge midpoint, so an `out` lane end of one chunk
 *   lies on an `in` lane end of the loaded neighbour across that edge (`EndlessChunk.laneEnds`).
 *   Each such pair becomes a plain join (`LaneJoin`): traffic drives straight on, with no hold
 *   point. Ends are matched by point, never by side or lane name, since a turned tile puts any of
 *   its arms on any edge.
 * - **Window edge.** An end whose neighbour chunk is not loaded is on the edge of the window: an
 *   `in` end there is a source, an `out` end a sink.
 * - **Config.** Density on every road, sources emitting `densityPerKm × sourceFreeSpeedKmh` agents
 *   per hour, the parameters' mix, a spawn ring whose outer radius is cut to what the window
 *   always holds around the ego, and a `maxAgents` that depends only on the tiles and the
 *   parameters, never on which chunks are loaded, so pools sized from it at run start stay valid.
 */

import { TILE_M, chunkKey, placeTile } from './chunk.js';

/** @typedef {import('../../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../../contracts/map.js').LaneJoin} LaneJoin */
/** @typedef {import('../../contracts/map.js').TrafficConfig} TrafficConfig */
/** @typedef {import('../../contracts/traffic.js').EndlessTrafficParams} EndlessTrafficParams */
/** @typedef {import('../../contracts/telemetry.js').Vec2} Vec2 */
/** @typedef {import('./chunk.js').EndlessChunk} EndlessChunk */
/** @typedef {import('./chunk.js').SeamLaneEnd} SeamLaneEnd */

/** Two lane ends meet when their points are this close, metres (the `LaneJoin` tolerance). */
export const SEAM_JOIN_EPS_M = 0.1;
/** Spacing of the ego positions over one tile at which `endlessMaxAgents` measures the ring, metres. */
export const RING_SAMPLE_STEP_M = 10;

/**
 * How the loaded chunks link across their borders.
 * @typedef {object} SeamLinks
 * @property {LaneJoin[]} joins Seam joins, sorted by `fromLaneId`.
 * @property {string[]} sources Lanes starting on the window edge, sorted.
 * @property {string[]} sinks Lanes ending on the window edge, sorted.
 */

/** @type {Record<SeamLaneEnd['side'], [number, number]>} */
const SIDE_STEP = { e: [1, 0], w: [-1, 0], n: [0, -1], s: [0, 1] };

/**
 * @param {string} a String.
 * @param {string} b String.
 * @returns {number} Code-unit order.
 */
const byString = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

/**
 * Seam joins between the loaded chunks, and the lane ends on the window edge. Throws when an end
 * faces a loaded neighbour but meets no end of it, or more than one: the tiles' edges then do not
 * match, which the tile build rules out.
 * @param {readonly EndlessChunk[]} chunks Loaded chunks.
 * @returns {SeamLinks} Links.
 */
export function seamLinks(chunks) {
  const loaded = new Set(chunks.map((c) => c.key));
  /** @type {SeamLaneEnd[]} */
  const ins = [];
  for (const c of chunks) for (const end of c.laneEnds) if (end.role === 'in') ins.push(end);
  /** @type {LaneJoin[]} */
  const joins = [];
  /** @type {string[]} */
  const sources = [];
  /** @type {string[]} */
  const sinks = [];
  /** @type {Set<string>} */
  const joinedIn = new Set();
  for (const c of chunks) {
    for (const end of c.laneEnds) {
      const [dx, dz] = SIDE_STEP[end.side];
      const across = chunkKey(c.cx + dx, c.cz + dz);
      if (!loaded.has(across)) {
        (end.role === 'in' ? sources : sinks).push(end.laneId);
        continue;
      }
      if (end.role === 'in') continue;
      const hits = ins.filter((e) => Math.hypot(e.point[0] - end.point[0], e.point[1] - end.point[1]) <= SEAM_JOIN_EPS_M);
      if (hits.length !== 1) throw new Error(`lane ${end.laneId} meets ${hits.length} lanes across its chunk border, expected 1`);
      joins.push({ fromLaneId: end.laneId, toLaneId: hits[0].laneId });
      joinedIn.add(hits[0].laneId);
    }
  }
  for (const c of chunks) {
    for (const end of c.laneEnds) {
      if (end.role !== 'in' || joinedIn.has(end.laneId)) continue;
      const [dx, dz] = SIDE_STEP[end.side];
      if (loaded.has(chunkKey(c.cx + dx, c.cz + dz))) throw new Error(`lane ${end.laneId} starts on a chunk border but no lane leads into it`);
    }
  }
  joins.sort((a, b) => byString(a.fromLaneId, b.fromLaneId));
  return { joins, sources: sources.sort(byString), sinks: sinks.sort(byString) };
}

/**
 * Spawn ring of the endless traffic: the parameters' ring with the outer radius cut to the distance
 * the window always reaches beyond the ego, `rings·tileM − hysteresisM` (the ego is at most
 * `tileM/2 + hysteresisM` from the centre chunk's centre, the window edge `(rings + ½)·tileM`).
 * @param {EndlessTrafficParams} params Endless traffic parameters.
 * @param {{rings: number, hysteresisM: number, tileM?: number}} window Window options.
 * @returns {[number, number]} Inner and outer radius.
 */
export function endlessSpawnRing(params, window) {
  const tileM = window.tileM ?? TILE_M;
  const reach = window.rings * tileM - window.hysteresisM;
  const [inner, outer] = params.spawnRingM;
  const cut = Math.min(outer, reach);
  if (cut <= inner) throw new RangeError(`the window reaches ${reach} m beyond the ego, not past the ${inner} m inner spawn ring`);
  return [inner, cut];
}

/**
 * Length of a polyline inside a disc.
 * @param {readonly Vec2[]} line Polyline.
 * @param {number} cx Disc centre x.
 * @param {number} cz Disc centre z.
 * @param {number} r Radius.
 * @returns {number} Length in metres.
 */
function lengthInDisc(line, cx, cz, r) {
  let total = 0;
  for (let i = 1; i < line.length; i += 1) {
    const [ax, az] = line[i - 1];
    const dx = line[i][0] - ax;
    const dz = line[i][1] - az;
    const len2 = dx * dx + dz * dz;
    if (len2 === 0) continue;
    // |a + t·d − c|² = r² for t in [0, 1].
    const fx = ax - cx;
    const fz = az - cz;
    const b = 2 * (fx * dx + fz * dz);
    const q = fx * fx + fz * fz - r * r;
    const disc = b * b - 4 * len2 * q;
    if (disc <= 0) continue;
    const sq = Math.sqrt(disc);
    const t0 = Math.max(0, (-b - sq) / (2 * len2));
    const t1 = Math.min(1, (-b + sq) / (2 * len2));
    if (t1 > t0) total += (t1 - t0) * Math.sqrt(len2);
  }
  return total;
}

/**
 * Agent cap of the endless traffic, as the map build sizes it (`densityPerKm × lane length within
 * the outer ring`, at the busiest ego position), measured on a grid made of one tile repeated: for
 * each tile, over ego positions every `RING_SAMPLE_STEP_M` across the centre chunk, the lane length
 * inside the outer ring; the largest over every tile and position, rounded up. Every tile has its
 * four arms on the edge midpoints, so a turned or mixed grid differs only inside the junctions.
 * @param {readonly GameMap[]} tiles Tiles.
 * @param {number} densityPerKm Agents per lane-kilometre.
 * @param {number} outerM Outer ring radius.
 * @param {number} [tileM] Tile side.
 * @returns {number} Agent cap.
 */
export function endlessMaxAgents(tiles, densityPerKm, outerM, tileM = TILE_M) {
  const k = Math.ceil((outerM + tileM) / tileM);
  const half = tileM / 2;
  let best = 0;
  for (const tile of tiles) {
    /** @type {Vec2[][]} */
    const lines = [];
    for (let cz = -k; cz <= k; cz += 1) {
      for (let cx = -k; cx <= k; cx += 1) {
        for (const road of placeTile(tile, cx, cz, 0, tileM).elements.roads) for (const lane of road.lanes) lines.push(lane.centerline);
      }
    }
    for (let z = -half; z <= half; z += RING_SAMPLE_STEP_M) {
      for (let x = -half; x <= half; x += RING_SAMPLE_STEP_M) {
        let sum = 0;
        for (const line of lines) sum += lengthInDisc(line, x, z, outerM);
        best = Math.max(best, sum);
      }
    }
  }
  return Math.ceil((densityPerKm * best) / 1000 - 1e-9);
}

/**
 * What the traffic block of a window map is built from, fixed for the map's life.
 * @typedef {object} EndlessTrafficSetup
 * @property {number} seed Map seed, a 32-bit unsigned integer.
 * @property {number} maxAgents Agent cap (`endlessMaxAgents`).
 * @property {[number, number]} spawnRingM Spawn ring (`endlessSpawnRing`).
 * @property {EndlessTrafficParams} params Endless traffic parameters.
 */

/**
 * Builds what a window map's traffic block comes from.
 * @param {readonly GameMap[]} tiles Tiles.
 * @param {EndlessTrafficParams} params Endless traffic parameters.
 * @param {{seed: number, rings: number, hysteresisM: number, tileM?: number}} options Map seed and
 *   window options.
 * @returns {EndlessTrafficSetup} Setup.
 */
export function endlessTrafficSetup(tiles, params, options) {
  const spawnRingM = endlessSpawnRing(params, options);
  return {
    seed: options.seed >>> 0,
    maxAgents: endlessMaxAgents(tiles, params.densityPerKm, spawnRingM[1], options.tileM),
    spawnRingM,
    params,
  };
}

/**
 * The traffic block of a window map holding `chunks`, given their seam links.
 * @param {readonly EndlessChunk[]} chunks Loaded chunks, in chunk order.
 * @param {SeamLinks} links `seamLinks(chunks)`.
 * @param {EndlessTrafficSetup} setup Setup.
 * @returns {TrafficConfig} Traffic block.
 */
export function endlessTrafficConfig(chunks, links, setup) {
  const { params } = setup;
  /** @type {Record<string, number>} */
  const densityPerKm = {};
  for (const c of chunks) for (const road of c.elements.roads) densityPerKm[road.id] = params.densityPerKm;
  const ratePerH = Math.round(params.densityPerKm * params.sourceFreeSpeedKmh);
  return {
    seed: setup.seed,
    maxAgents: setup.maxAgents,
    spawnRingM: [setup.spawnRingM[0], setup.spawnRingM[1]],
    densityPerKm,
    sources: links.sources.map((laneId) => ({ laneId, ratePerH })),
    sinks: [...links.sinks],
    mix: Object.entries(params.mix).map(([model, share]) => ({ model, share })),
  };
}
