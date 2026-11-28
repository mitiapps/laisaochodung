/**
 * Runtime view of a map's lane graph: every lane and junction connector becomes one indexed edge
 * with precomputed lengths, the stop line that holds it, its speed limit, its successors and its
 * conflict zones. Built once per traffic state, and nothing here changes while traffic runs,
 * except on the endless window map, where `rebaseTraffic` builds a new graph for each new window.
 *
 * Edge indices are lanes first, in map order (road by road, lane by lane), then connectors in map
 * order, so every loop over edges has a fixed order.
 *
 * Plain joins (`map.laneJoins`) make a lane the successor of another lane with no junction between
 * them. Static map obstacles other than buildings that touch a lane become blocked stretches of
 * that lane and obstacles that traffic perceives exactly.
 */

import { findSpeedDefault, isMultiLaneRoad } from '../../contracts/speed-limit.js';
import { angleDiff, footprint, headingOf, polygonsIntersect, projectOntoPolyline, segmentIntersection } from '../../geometry/index.js';

/** @typedef {import('../../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../../contracts/map.js').Connector} Connector */
/** @typedef {import('../../contracts/telemetry.js').Vec2} Vec2 */
/** @typedef {import('../../contracts/speed-limit.js').SpeedDefaultKey} SpeedDefaultKey */
/** @typedef {'car' | 'motorbike'} LimitClass Legal class of a traffic model (`ModelParams.kind`). */
/** @typedef {import('./perception.js').Obstacle} Obstacle */
/** @typedef {{edge: number, fromS: number, toS: number}} LaneSpan A stretch of one lane edge. */

/** Turn manoeuvres by rank: a lower rank has priority over a higher one at a conflict. */
export const TURN_RANK = Object.freeze({ straight: 0, right: 1, left: 2, uturn: 3 });

/** Sampling step of the swing-zone search, metres. */
const SWING_SAMPLE_M = 0.5;

/**
 * Lane-graph shaping values from `TrafficParams.behaviour` (turn speeds, long vehicles, swing
 * zones, hold-point move-back).
 * @typedef {Pick<import('../../contracts/traffic.js').BehaviourParams,
 *   'turnLateralMps2' | 'minTurnSpeedMps' | 'swingConflictM' | 'maxHoldBackM'>} GraphParams
 */

/**
 * Sizes that shape the junctions: the longest vehicle of the map's mix, if it is long, and the
 * half width a waiting agent takes around its lane centre.
 * @typedef {object} SweepOptions
 * @property {{lengthM: number, widthM: number} | null} longVehicle Longest model of the mix when
 *   longer than `behaviour.longVehicleM`, else null.
 * @property {number} waitHalfWidthM Half width, around the lane centre, of any waiting agent that
 *   is not long (its lateral offset included).
 * @property {number} waitLengthM Length of the longest agent that is not long.
 */

/**
 * One conflict zone seen from one of its two connectors.
 * @typedef {object} EdgeConflict
 * @property {number} other Edge index of the other connector.
 * @property {number} fromS Start of the zone along this connector.
 * @property {number} toS End of the zone along this connector.
 * @property {number} otherFromS Start of the zone along the other connector.
 * @property {number} otherToS End of the zone along the other connector.
 * @property {boolean} swing A swing zone: binding only when a long vehicle is involved.
 * @property {boolean} merge A merge: both connectors lead into the same exit lane from different
 *   lanes of the same road, so they join one behind the other instead of crossing.
 */

/**
 * @typedef {object} Edge
 * @property {number} index Edge index.
 * @property {string} id Lane or connector id.
 * @property {'lane' | 'connector'} kind Edge kind.
 * @property {Vec2[]} points Centreline from the map.
 * @property {Float64Array} xs Centreline x per vertex.
 * @property {Float64Array} zs Centreline z per vertex.
 * @property {Float64Array} cum Distance along the centreline at each vertex.
 * @property {number} length Centreline length.
 * @property {number} roadIndex Road index of a lane, or of a connector's approach lane.
 * @property {number} startHeading Heading at the start.
 * @property {number} endHeading Heading at the end.
 * @property {number[]} next Successors: a lane's connectors or the lane it joins, a connector's
 *   exit lane.
 * @property {number[]} prev Predecessors: connectors and joining lanes into a lane, a connector's
 *   approach lane.
 * @property {number[]} neighbours Lanes: the adjacent lanes of the same road and direction, inner
 *   one first; connectors: none.
 * @property {{fromS: number, toS: number}[]} blocks Lanes: stretches a static obstacle covers,
 *   ascending; connectors: none.
 * @property {boolean} sink A lane whose end leaves the map.
 * @property {boolean} deadEnd A lane end with no connector that is not a sink.
 * @property {number} holdS Lanes: where an agent waits before its connector (the stop line, else
 *   the lane end). Connectors: 0.
 * @property {'signal' | 'stop-sign' | 'give-way' | null} control Lanes: control of the stop line.
 * @property {number} signalIndex Lanes: index into `map.signals` of the signal, or −1.
 * @property {number | null} limitKmh Signed speed limit binding the lane (of the approach lane for
 *   a connector), or null when no sign binds it.
 * @property {Record<LimitClass, number | null>} defaultKmh Statutory default limit of the lane (of
 *   the approach lane for a connector) per legal class, or null when no default row matches;
 *   `limitKmh` overrides it.
 * @property {number} turnSpeedMps Connectors: speed cap through the turn; Infinity on lanes and
 *   straight connectors.
 * @property {'straight' | 'left' | 'right' | 'uturn' | null} turn Connectors: manoeuvre.
 * @property {number} fromEdge Connectors: approach lane edge; lanes: −1.
 * @property {number} toEdge Connectors: exit lane edge; lanes: −1.
 * @property {number} junctionIndex Connectors: index into `map.junctions`; lanes: −1.
 * @property {number[]} siblings Connectors: other connectors leaving the same approach lane.
 * @property {EdgeConflict[]} conflicts Connectors: conflict zones with other connectors.
 * @property {number} clearS Connectors: end of the last conflict zone along it (0 without any).
 */

/**
 * @typedef {object} LaneGraph
 * @property {Edge[]} edges Lanes, then connectors.
 * @property {number} laneCount Number of lane edges (they come first).
 * @property {Map<string, number>} edgeIndex Edge index by lane or connector id.
 * @property {Obstacle[]} staticObstacles Map obstacles that touch a lane, standing still.
 * @property {string[]} roadIds Road ids in map order.
 * @property {{minX: number, minZ: number, maxX: number, maxZ: number}} bounds Box around every
 *   edge vertex.
 */

/**
 * Speed limit binding a lane: the lowest `speed-limit` zone that lists it.
 * @param {GameMap} map Map.
 * @param {string} laneId Lane id.
 * @returns {number | null} Limit in km/h, or null.
 */
function laneLimit(map, laneId) {
  let limit = null;
  for (const z of map.zones) {
    if (z.type !== 'speed-limit' || typeof z.valueKmh !== 'number' || !z.laneIds.includes(laneId)) continue;
    if (limit === null || z.valueKmh < limit) limit = z.valueKmh;
  }
  return limit;
}

/**
 * Statutory default limits of a lane per legal class, as the scorer resolves them: built-up when a
 * `built-up` zone lists the lane, multi-lane by the road's TT 38 column.
 * @param {GameMap} map Map.
 * @param {import('../../contracts/map.js').Road} road Road of the lane.
 * @param {string} laneId Lane id.
 * @param {readonly SpeedDefaultKey[]} rows Default rows.
 * @returns {Record<LimitClass, number | null>} Limits in km/h.
 */
function laneDefaults(map, road, laneId, rows) {
  const builtUp = map.zones.some((z) => z.type === 'built-up' && z.laneIds.includes(laneId));
  const multiLane = isMultiLaneRoad(road);
  /** @type {(cls: LimitClass) => number | null} */
  const of = (cls) => findSpeedDefault(rows, cls, builtUp, multiLane)?.maxKmh ?? null;
  return { car: of('car'), motorbike: of('motorbike') };
}

/**
 * Speed limit in force on an edge for a legal class: the signed limit, else the statutory default.
 * @param {Edge} edge Edge.
 * @param {LimitClass} cls Legal class.
 * @returns {number | null} Limit in km/h, or null when none is known.
 */
export function edgeLimitKmh(edge, cls) {
  return edge.limitKmh ?? edge.defaultKmh[cls];
}

/**
 * Where a stop line crosses a lane centreline, as a distance along the lane.
 * @param {Vec2[]} centerline Lane centreline.
 * @param {[Vec2, Vec2]} segment Stop line.
 * @returns {number} Distance along the lane.
 */
function stopLineS(centerline, segment) {
  let acc = 0;
  for (let i = 0; i < centerline.length - 1; i += 1) {
    const a = centerline[i];
    const b = centerline[i + 1];
    const hit = segmentIntersection(a, b, segment[0], segment[1]);
    const seg = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (hit) return acc + seg * hit.t;
    acc += seg;
  }
  // The line misses the centreline (drawn short): use the projection of its midpoint.
  /** @type {Vec2} */
  const mid = [(segment[0][0] + segment[1][0]) / 2, (segment[0][1] + segment[1][1]) / 2];
  return projectOntoPolyline(mid, centerline).s;
}

/**
 * @param {Vec2[]} points Polyline.
 * @returns {{xs: Float64Array, zs: Float64Array, cum: Float64Array, length: number}} Arrays.
 */
function polylineArrays(points) {
  if (!Array.isArray(points) || points.length < 2) throw new RangeError('A lane graph edge needs at least 2 points');
  const n = points.length;
  const xs = new Float64Array(n);
  const zs = new Float64Array(n);
  const cum = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    xs[i] = points[i][0];
    zs[i] = points[i][1];
    if (i > 0) cum[i] = cum[i - 1] + Math.hypot(xs[i] - xs[i - 1], zs[i] - zs[i - 1]);
  }
  if (!(cum[n - 1] > 0)) throw new RangeError('A lane graph edge has zero length');
  return { xs, zs, cum, length: cum[n - 1] };
}

/**
 * @param {Float64Array} xs X.
 * @param {Float64Array} zs Z.
 * @param {boolean} atEnd Heading of the last segment instead of the first.
 * @returns {number} Heading.
 */
function endHeading(xs, zs, atEnd) {
  const n = xs.length;
  return atEnd ? headingOf(xs[n - 1] - xs[n - 2], zs[n - 1] - zs[n - 2]) : headingOf(xs[1] - xs[0], zs[1] - zs[0]);
}

/**
 * Samples an edge every `SWING_SAMPLE_M` (and at its end).
 * @param {Edge} e Edge.
 * @returns {{s: number[], x: number[], z: number[], box: number[]}} Samples and their bounding box
 *   `[minX, minZ, maxX, maxZ]`.
 */
function samples(e) {
  const out = { s: /** @type {number[]} */ ([]), x: /** @type {number[]} */ ([]), z: /** @type {number[]} */ ([]), box: [Infinity, Infinity, -Infinity, -Infinity] };
  const p = { x: 0, z: 0, heading: 0 };
  const n = Math.max(1, Math.ceil(e.length / SWING_SAMPLE_M));
  for (let i = 0; i <= n; i += 1) {
    const s = (e.length * i) / n;
    edgePoint(e, s, p);
    out.s.push(s);
    out.x.push(p.x);
    out.z.push(p.z);
    out.box[0] = Math.min(out.box[0], p.x);
    out.box[1] = Math.min(out.box[1], p.z);
    out.box[2] = Math.max(out.box[2], p.x);
    out.box[3] = Math.max(out.box[3], p.z);
  }
  return out;
}

/**
 * Whether two connectors leave different lanes of the same road and go straight on into
 * different exit lanes: parallel paths, which never swing over each other.
 * @param {Edge[]} edges Edges.
 * @param {Edge} a Connector.
 * @param {Edge} b Connector.
 * @returns {boolean} Parallel.
 */
function parallelStraights(edges, a, b) {
  return a.turn === 'straight' && b.turn === 'straight' && a.toEdge !== b.toEdge && edges[a.fromEdge].roadIndex === edges[b.fromEdge].roadIndex;
}

/**
 * Whether two connectors merge: the same exit lane, reached from different lanes of the same road.
 * @param {Edge[]} edges Edges.
 * @param {Edge} a Connector.
 * @param {Edge} b Connector.
 * @returns {boolean} Merge.
 */
function merging(edges, a, b) {
  return a.toEdge === b.toEdge && a.fromEdge !== b.fromEdge && edges[a.fromEdge].roadIndex === edges[b.fromEdge].roadIndex;
}

/**
 * Adds swing zones between connectors of the same junction that the map does not list as
 * conflicting and that leave different lanes, wherever their centrelines come within
 * `swingConflictM`. Each zone spans every sample of either connector that is that close. Two
 * straight connectors of the same road into different exit lanes run side by side and get none.
 * @param {Edge[]} edges Edges.
 * @param {number} laneCount First connector index.
 * @param {number} swingConflictM Swing distance.
 * @returns {void}
 */
function addSwingConflicts(edges, laneCount, swingConflictM) {
  const conns = edges.slice(laneCount);
  const sampled = conns.map(samples);
  const lim2 = swingConflictM * swingConflictM;
  // Pairs only form within a junction: group the connectors by junction, in edge order.
  /** @type {Map<number, number[]>} */
  const byJunction = new Map();
  conns.forEach((c, i) => {
    const list = byJunction.get(c.junctionIndex);
    if (list) list.push(i);
    else byJunction.set(c.junctionIndex, [i]);
  });
  for (const group of byJunction.values()) {
    for (let gi = 0; gi < group.length; gi += 1) {
      for (let gj = gi + 1; gj < group.length; gj += 1) {
        swingPair(edges, conns, sampled, group[gi], group[gj], lim2);
      }
    }
  }
}

/**
 * Adds the swing zone of one connector pair of the same junction, if any (see `addSwingConflicts`).
 * @param {Edge[]} edges Edges.
 * @param {Edge[]} conns Connectors, in edge order.
 * @param {ReturnType<typeof samples>[]} sampled Samples of each connector.
 * @param {number} i Index into `conns` of the first connector.
 * @param {number} j Index into `conns` of the second, after the first.
 * @param {number} lim2 Squared swing distance.
 * @returns {void}
 */
function swingPair(edges, conns, sampled, i, j, lim2) {
  const a = conns[i];
  const b = conns[j];
  if (a.fromEdge === b.fromEdge) return;
  if (a.conflicts.some((c) => c.other === b.index) || parallelStraights(edges, a, b)) return;
  const sa = sampled[i];
  const sb = sampled[j];
  // Sample boxes further apart than the swing distance hold no close pair.
  const gap = Math.sqrt(lim2);
  if (sa.box[0] - sb.box[2] >= gap || sb.box[0] - sa.box[2] >= gap || sa.box[1] - sb.box[3] >= gap || sb.box[1] - sa.box[3] >= gap) return;
  let aFrom = Infinity;
  let aTo = -Infinity;
  let bFrom = Infinity;
  let bTo = -Infinity;
  for (let p = 0; p < sa.s.length; p += 1) {
    for (let q = 0; q < sb.s.length; q += 1) {
      const dx = sa.x[p] - sb.x[q];
      const dz = sa.z[p] - sb.z[q];
      if (dx * dx + dz * dz >= lim2) continue;
      aFrom = Math.min(aFrom, sa.s[p]);
      aTo = Math.max(aTo, sa.s[p]);
      bFrom = Math.min(bFrom, sb.s[q]);
      bTo = Math.max(bTo, sb.s[q]);
    }
  }
  if (aFrom === Infinity) return;
  a.conflicts.push({ other: b.index, fromS: aFrom, toS: aTo, otherFromS: bFrom, otherToS: bTo, swing: true, merge: false });
  b.conflicts.push({ other: a.index, fromS: bFrom, toS: bTo, otherFromS: aFrom, otherToS: aTo, swing: true, merge: false });
  a.clearS = Math.max(a.clearS, aTo);
  b.clearS = Math.max(b.clearS, bTo);
}

/**
 * Bounding box of a polygon.
 * @param {readonly Vec2[]} poly Polygon.
 * @returns {number[]} `[minX, minZ, maxX, maxZ]`.
 */
function boxOf(poly) {
  let minX = Infinity;
  let minZ = Infinity;
  let maxX = -Infinity;
  let maxZ = -Infinity;
  for (const [x, z] of poly) {
    minX = Math.min(minX, x);
    maxX = Math.max(maxX, x);
    minZ = Math.min(minZ, z);
    maxZ = Math.max(maxZ, z);
  }
  return [minX, minZ, maxX, maxZ];
}

/**
 * Moves each lane's hold point back until an agent waiting there stays clear of the sweep of a
 * long vehicle turning through the same junction from another lane. A 10.5 m bus on a 5 m right
 * turn swings over the opposing lane's stop line; real stop lines sit back for this, so waiting
 * agents never block the turn and are never swept.
 * @param {Edge[]} edges Edges.
 * @param {number} laneCount First connector index.
 * @param {SweepOptions} sweep Sizes.
 * @param {number} maxHoldBackM Furthest move-back.
 * @returns {void}
 */
function holdBackFromSweeps(edges, laneCount, sweep, maxHoldBackM) {
  const long = sweep.longVehicle;
  if (!long) return;
  /** @type {Map<number, {poly: Vec2[], from: number, box: number[]}[]>} */
  const sweeps = new Map();
  const p = { x: 0, z: 0, heading: 0 };
  for (const c of edges.slice(laneCount)) {
    if (c.turn === 'straight') continue;
    const list = sweeps.get(c.junctionIndex) ?? [];
    for (let s = 0; s <= c.length + 1e-9; s += SWING_SAMPLE_M) {
      edgePoint(c, s, p);
      const poly = footprint({ x: p.x, z: p.z }, p.heading, long.lengthM, long.widthM);
      list.push({ poly, from: c.fromEdge, box: boxOf(poly) });
    }
    sweeps.set(c.junctionIndex, list);
  }
  for (const lane of edges.slice(0, laneCount)) {
    if (lane.next.length === 0) continue;
    const junction = edges[lane.next[0]].junctionIndex;
    const polys = (sweeps.get(junction) ?? []).filter((x) => x.from !== lane.index);
    if (polys.length === 0) continue;
    for (let back = 0; back <= maxHoldBackM; back += SWING_SAMPLE_M) {
      const front = lane.holdS - back;
      const mid = Math.max(0, front - sweep.waitLengthM / 2);
      edgePoint(lane, mid, p);
      const box = footprint({ x: p.x, z: p.z }, p.heading, sweep.waitLengthM, 2 * sweep.waitHalfWidthM);
      const bb = boxOf(box);
      // Boxes that do not overlap cannot intersect: the bounding-box test skips most polygons.
      if (!polys.some((x) => x.box[0] <= bb[2] && bb[0] <= x.box[2] && x.box[1] <= bb[3] && bb[1] <= x.box[3] && polygonsIntersect(box, x.poly))) {
        lane.holdS = Math.max(0, front);
        break;
      }
    }
  }
}

/**
 * Links each lane to the adjacent lanes of its road that run the same way.
 * @param {GameMap} map Map.
 * @param {Edge[]} edges Edges.
 * @param {Map<string, number>} edgeIndex Edge index by id.
 * @returns {void}
 */
function addNeighbours(map, edges, edgeIndex) {
  for (const road of map.roads) {
    for (const lane of road.lanes) {
      const e = edges[/** @type {number} */ (edgeIndex.get(lane.id))];
      for (const d of [1, -1]) {
        const other = road.lanes.find((l) => l.dir === lane.dir && l.index === lane.index + d);
        if (other) e.neighbours.push(/** @type {number} */ (edgeIndex.get(other.id)));
      }
    }
  }
}

/**
 * Stretches of lanes a footprint covers: every lane whose surface it touches, with the span of
 * its corners projected onto the lane centreline.
 * @param {GameMap} map Map.
 * @param {Map<string, number>} edgeIndex Edge index by id.
 * @param {Vec2[]} fp Footprint.
 * @returns {LaneSpan[]} Spans, in map lane order.
 */
export function lanesUnder(map, edgeIndex, fp) {
  /** @type {LaneSpan[]} */
  const out = [];
  for (const road of map.roads) {
    for (const lane of road.lanes) {
      if (!polygonsIntersect(fp, lane.polygon)) continue;
      let fromS = Infinity;
      let toS = -Infinity;
      for (const v of fp) {
        const s = projectOntoPolyline(v, lane.centerline).s;
        fromS = Math.min(fromS, s);
        toS = Math.max(toS, s);
      }
      out.push({ edge: /** @type {number} */ (edgeIndex.get(lane.id)), fromS, toS });
    }
  }
  return out;
}

/**
 * Turns every map obstacle that is not a building and touches a lane into a blocked stretch of
 * that lane and a perceived obstacle.
 * @param {GameMap} map Map.
 * @param {Edge[]} edges Edges.
 * @param {Map<string, number>} edgeIndex Edge index by id.
 * @returns {Obstacle[]} Obstacles on the road.
 */
function addBlocks(map, edges, edgeIndex) {
  /** @type {Obstacle[]} */
  const out = [];
  for (const o of map.obstacles) {
    if (o.kind === 'building') continue;
    const spans = lanesUnder(map, edgeIndex, o.footprint);
    if (spans.length === 0) continue;
    for (const sp of spans) {
      const e = edges[sp.edge];
      e.blocks.push({ fromS: sp.fromS, toS: sp.toS });
      e.blocks.sort((a, b) => a.fromS - b.fromS);
    }
    let x = 0;
    let z = 0;
    for (const v of o.footprint) {
      x += v[0] / o.footprint.length;
      z += v[1] / o.footprint.length;
    }
    const radius = o.footprint.reduce((r, v) => Math.max(r, Math.hypot(v[0] - x, v[1] - z)), 0);
    out.push({ footprint: o.footprint, x, z, radius, vx: 0, vz: 0 });
  }
  return out;
}

/**
 * Builds the lane graph of a map. Throws when a connector, conflict, source or sink names an
 * unknown lane or connector (`assertMap` checks references, so this only fires on unchecked maps).
 * @param {GameMap} map Map.
 * @param {GraphParams} params Shaping values.
 * @param {SweepOptions} [sweep] Vehicle sizes; without it no hold point moves back.
 * @param {readonly SpeedDefaultKey[]} [speedDefaults] Statutory default limits
 *   (`TrafficParams.speedDefaults`); without them only signed limits bind.
 * @returns {LaneGraph} Graph.
 */
export function buildLaneGraph(map, params, sweep, speedDefaults = []) {
  /** @type {Edge[]} */
  const edges = [];
  /** @type {Map<string, number>} */
  const edgeIndex = new Map();
  const roadIds = map.roads.map((r) => r.id);
  const sinks = new Set(map.traffic?.sinks ?? []);
  let minX = Infinity;
  let minZ = Infinity;
  let maxX = -Infinity;
  let maxZ = -Infinity;
  // Stop lines by lane (map order kept), and signal and junction indices by id: one pass each
  // instead of a scan per lane or connector.
  /** @type {Map<string, import('../../contracts/map.js').StopLine[]>} */
  const stopsByLane = new Map();
  for (const sl of map.stopLines) {
    for (const id of new Set(sl.laneIds)) {
      const list = stopsByLane.get(id);
      if (list) list.push(sl);
      else stopsByLane.set(id, [sl]);
    }
  }
  /** @type {Map<string, number>} */
  const signalIndexOf = new Map();
  map.signals.forEach((sg, i) => {
    if (!signalIndexOf.has(sg.id)) signalIndexOf.set(sg.id, i);
  });
  /** @type {Map<string, number>} */
  const junctionIndexOf = new Map();
  map.junctions.forEach((j, i) => {
    if (!junctionIndexOf.has(j.id)) junctionIndexOf.set(j.id, i);
  });

  map.roads.forEach((road, roadIndex) => {
    for (const lane of road.lanes) {
      const arr = polylineArrays(lane.centerline);
      // With several stop lines (a crosswalk line before the junction one), hold at the last.
      /** @type {import('../../contracts/map.js').StopLine | null} */
      let stop = null;
      let stopS = -Infinity;
      for (const sl of stopsByLane.get(lane.id) ?? []) {
        const s = stopLineS(lane.centerline, sl.segment);
        if (s > stopS) {
          stop = sl;
          stopS = s;
        }
      }
      const signalIndex = stop && stop.control === 'signal' ? (signalIndexOf.get(stop.signalId ?? '') ?? -1) : -1;
      edgeIndex.set(lane.id, edges.length);
      edges.push({
        index: edges.length,
        id: lane.id,
        kind: 'lane',
        points: lane.centerline,
        ...arr,
        roadIndex,
        startHeading: endHeading(arr.xs, arr.zs, false),
        endHeading: endHeading(arr.xs, arr.zs, true),
        next: [],
        prev: [],
        neighbours: [],
        blocks: [],
        sink: sinks.has(lane.id),
        deadEnd: false,
        holdS: stop ? Math.min(arr.length, Math.max(0, stopS)) : arr.length,
        control: stop ? stop.control : null,
        signalIndex,
        limitKmh: laneLimit(map, lane.id),
        defaultKmh: laneDefaults(map, road, lane.id, speedDefaults),
        turnSpeedMps: Infinity,
        turn: null,
        fromEdge: -1,
        toEdge: -1,
        junctionIndex: -1,
        siblings: [],
        conflicts: [],
        clearS: 0,
      });
    }
  });
  const laneCount = edges.length;

  for (const c of map.connectors ?? []) {
    const fromEdge = edgeIndex.get(c.fromLaneId);
    const toEdge = edgeIndex.get(c.toLaneId);
    if (fromEdge === undefined || toEdge === undefined) throw new Error(`Connector ${c.id} names an unknown lane`);
    const arr = polylineArrays(c.centerline);
    const start = endHeading(arr.xs, arr.zs, false);
    const end = endHeading(arr.xs, arr.zs, true);
    const swept = Math.abs(angleDiff(edges[fromEdge].endHeading, edges[toEdge].startHeading));
    // Radius of the arc that turns `swept` over the connector length.
    const turnSpeed =
      c.turn === 'straight' || swept < 1e-3
        ? Infinity
        : Math.max(params.minTurnSpeedMps, Math.sqrt(params.turnLateralMps2 * (arr.length / swept)));
    const index = edges.length;
    edgeIndex.set(c.id, index);
    edges.push({
      index,
      id: c.id,
      kind: 'connector',
      points: c.centerline,
      ...arr,
      roadIndex: edges[fromEdge].roadIndex,
      startHeading: start,
      endHeading: end,
      next: [toEdge],
      prev: [fromEdge],
      neighbours: [],
      blocks: [],
      sink: false,
      deadEnd: false,
      holdS: 0,
      control: null,
      signalIndex: -1,
      limitKmh: edges[fromEdge].limitKmh,
      defaultKmh: edges[fromEdge].defaultKmh,
      turnSpeedMps: turnSpeed,
      turn: c.turn,
      fromEdge,
      toEdge,
      junctionIndex: junctionIndexOf.get(c.junctionId) ?? -1,
      siblings: [],
      conflicts: [],
      clearS: 0,
    });
    edges[fromEdge].next.push(index);
    edges[toEdge].prev.push(index);
  }

  for (const j of map.laneJoins ?? []) {
    const from = edgeIndex.get(j.fromLaneId);
    const to = edgeIndex.get(j.toLaneId);
    if (from === undefined || to === undefined || from >= laneCount || to >= laneCount) {
      throw new Error(`Lane join ${j.fromLaneId} → ${j.toLaneId} names an unknown lane`);
    }
    edges[from].next.push(to);
    edges[to].prev.push(from);
  }
  addNeighbours(map, edges, edgeIndex);
  const staticObstacles = addBlocks(map, edges, edgeIndex);

  for (const e of edges) {
    if (e.kind === 'lane') e.deadEnd = !e.sink && e.next.length === 0;
    else e.siblings = edges[e.fromEdge].next.filter((i) => i !== e.index);
    for (let i = 0; i < e.xs.length; i += 1) {
      minX = Math.min(minX, e.xs[i]);
      maxX = Math.max(maxX, e.xs[i]);
      minZ = Math.min(minZ, e.zs[i]);
      maxZ = Math.max(maxZ, e.zs[i]);
    }
  }

  for (const cf of map.conflicts ?? []) {
    const a = edgeIndex.get(cf.a);
    const b = edgeIndex.get(cf.b);
    if (a === undefined || b === undefined || a < laneCount || b < laneCount) {
      throw new Error(`Conflict ${cf.id} names an unknown connector`);
    }
    edges[a].conflicts.push({ other: b, fromS: cf.aFromS, toS: cf.aToS, otherFromS: cf.bFromS, otherToS: cf.bToS, swing: false, merge: false });
    edges[b].conflicts.push({ other: a, fromS: cf.bFromS, toS: cf.bToS, otherFromS: cf.aFromS, otherToS: cf.aToS, swing: false, merge: false });
    edges[a].clearS = Math.max(edges[a].clearS, cf.aToS);
    edges[b].clearS = Math.max(edges[b].clearS, cf.bToS);
  }
  addSwingConflicts(edges, laneCount, params.swingConflictM);
  if (sweep) holdBackFromSweeps(edges, laneCount, sweep, params.maxHoldBackM);
  for (const e of edges) {
    for (const cf of e.conflicts) {
      if (!merging(edges, e, edges[cf.other])) continue;
      cf.merge = true;
      cf.swing = false;
    }
  }
  for (const e of edges) e.conflicts.sort((p, q) => p.fromS - q.fromS || p.other - q.other);

  if (edges.length === 0) {
    minX = 0;
    minZ = 0;
    maxX = 0;
    maxZ = 0;
  }
  return { edges, laneCount, edgeIndex, roadIds, staticObstacles, bounds: { minX, minZ, maxX, maxZ } };
}

/**
 * Scratch output of `edgePoint`.
 * @typedef {{x: number, z: number, heading: number}} EdgePoint
 */

/**
 * Signed lateral offset of a point from an edge's centreline (positive left of its direction), at
 * the nearest centreline point.
 * @param {Edge} edge Edge.
 * @param {number} x Point x.
 * @param {number} z Point z.
 * @returns {number} Offset in metres.
 */
export function edgeLateral(edge, x, z) {
  return projectOntoPolyline([x, z], edge.points).lateral;
}

/**
 * Point and heading at distance `s` along an edge, clamped to the edge, written into `out`.
 * @param {Edge} edge Edge.
 * @param {number} s Distance along it.
 * @param {EdgePoint} out Output, overwritten.
 * @returns {EdgePoint} `out`.
 */
export function edgePoint(edge, s, out) {
  const { xs, zs, cum } = edge;
  const n = xs.length;
  let i = 0;
  if (s <= 0) i = 0;
  else if (s >= edge.length) i = n - 2;
  else while (i < n - 2 && cum[i + 1] < s) i += 1;
  const seg = cum[i + 1] - cum[i];
  const f = seg > 0 ? Math.max(0, Math.min(1, (s - cum[i]) / seg)) : 0;
  const dx = xs[i + 1] - xs[i];
  const dz = zs[i + 1] - zs[i];
  out.x = xs[i] + dx * f;
  out.z = zs[i] + dz * f;
  out.heading = headingOf(dx, dz);
  return out;
}
