/**
 * Endless-map chunks: one prebuilt tile placed at a chunk of the infinite grid.
 *
 * A tile is a built `GameMap` (`public/maps/endless/<id>.json`) covering the square
 * `[−TILE_M/2, TILE_M/2]²` around its junction, with one arm ending at each edge midpoint and the
 * same edge cross-section on every edge (checked when the tiles are built). Chunk `(cx, cz)` is
 * the square centred on `(cx·TILE_M, cz·TILE_M)`. `chunkAt` picks the chunk's tile and its
 * quarter-turn rotation from a hash of `(seed, cx, cz)`, then rotates, translates and re-ids a copy
 * of every tile element. The same inputs always give a deep-equal chunk, so a chunk unloaded and
 * reloaded later is the chunk it was.
 */

import { MAP_COLLECTIONS, OPTIONAL_MAP_COLLECTIONS } from '../../contracts/map.js';
import { normalizeAngle } from '../../geometry/index.js';
import { hash32 } from '../random.js';

/** @typedef {import('../../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../../contracts/map.js').Polygon} Polygon */
/** @typedef {import('../../contracts/telemetry.js').Vec2} Vec2 */
/** @typedef {import('../../contracts/telemetry.js').Pos2} Pos2 */

/** Side of a tile and a chunk, in metres. */
export const TILE_M = 200;

/** Every map element collection a chunk carries, `laneJoins` included. */
export const CHUNK_COLLECTIONS = Object.freeze([...MAP_COLLECTIONS, ...OPTIONAL_MAP_COLLECTIONS, 'laneJoins']);

/**
 * The element collections of a chunk, each always present (possibly empty).
 * @typedef {object} ChunkElements
 * @property {GameMap['roads']} roads Roads.
 * @property {GameMap['junctions']} junctions Junctions.
 * @property {GameMap['zones']} zones Zones.
 * @property {GameMap['stopLines']} stopLines Stop lines.
 * @property {GameMap['signals']} signals Signals.
 * @property {GameMap['crosswalks']} crosswalks Crosswalks.
 * @property {GameMap['restrictions']} restrictions Restrictions.
 * @property {GameMap['entries']} entries Entries.
 * @property {GameMap['pavements']} pavements Pavements.
 * @property {GameMap['signs']} signs Signs.
 * @property {GameMap['obstacles']} obstacles Obstacles.
 * @property {GameMap['actors']} actors Scripted actors (always empty on tiles).
 * @property {import('../../contracts/map.js').Connector[]} connectors Connectors.
 * @property {import('../../contracts/map.js').Conflict[]} conflicts Conflicts.
 * @property {import('../../contracts/map.js').Prop[]} props Props.
 * @property {import('../../contracts/map.js').LaneArrow[]} laneArrows Lane arrows.
 * @property {import('../../contracts/map.js').LaneJoin[]} laneJoins Plain joins.
 */

/**
 * A lane centreline end on the chunk border: where a lane of this chunk meets a lane of the
 * neighbouring chunk. An `out` end of one chunk sits exactly on an `in` end of its neighbour, which
 * is where a seam `laneJoins` entry goes once traffic runs on the window.
 * @typedef {object} SeamLaneEnd
 * @property {string} laneId Lane id (already prefixed).
 * @property {'e' | 'w' | 'n' | 's'} side Chunk edge: `e` +x, `w` −x, `n` −z, `s` +z.
 * @property {'in' | 'out'} role `in`: the lane starts on the border and drives into the chunk;
 *   `out`: the lane ends on the border.
 * @property {Vec2} point The centreline end.
 */

/**
 * One chunk of the endless map.
 * @typedef {object} EndlessChunk
 * @property {string} key `"cx,cz"`.
 * @property {number} cx Chunk column (x).
 * @property {number} cz Chunk row (z).
 * @property {string} prefix Prefix of every element id of the chunk, `c<cx>_<cz>:`.
 * @property {string} tileId Id of the tile it was cut from.
 * @property {0 | 1 | 2 | 3} rotation Quarter turns of the tile, counter-clockwise seen from above
 *   (the heading direction); headings grow by `rotation·π/2`.
 * @property {Vec2} centre Chunk centre.
 * @property {{minX: number, maxX: number, minZ: number, maxZ: number}} bounds Chunk square.
 * @property {ChunkElements} elements Transformed map elements.
 * @property {SeamLaneEnd[]} laneEnds Lane ends on the chunk border, sorted by side then lane id.
 * @property {{start: GameMap['route']['start'], finish: GameMap['route']['finish']}} route The
 *   tile's route start and finish, transformed (the window map's stub route uses chunk (0, 0)'s).
 */

/**
 * Key of a chunk.
 * @param {number} cx Column.
 * @param {number} cz Row.
 * @returns {string} `"cx,cz"`.
 */
export function chunkKey(cx, cz) {
  return `${cx},${cz}`;
}

/**
 * Column and row of a chunk key.
 * @param {string} key `"cx,cz"`.
 * @returns {[number, number]} `[cx, cz]`.
 */
export function parseChunkKey(key) {
  const [cx, cz] = key.split(',').map(Number);
  if (!Number.isInteger(cx) || !Number.isInteger(cz)) throw new RangeError(`bad chunk key "${key}"`);
  return [cx, cz];
}

/**
 * Id prefix of a chunk. Nothing in the game parses element ids; the prefix only keeps them unique
 * across the window map.
 * @param {number} cx Column.
 * @param {number} cz Row.
 * @returns {string} `c<cx>_<cz>:`.
 */
export function chunkPrefix(cx, cz) {
  return `c${cx}_${cz}:`;
}

/**
 * Chunk containing a position (borders go to the chunk on the positive side only at exact ties,
 * which do not matter).
 * @param {Pos2 | Vec2} pos Position.
 * @param {number} [tileM] Tile side.
 * @returns {[number, number]} `[cx, cz]`.
 */
export function chunkOf(pos, tileM = TILE_M) {
  const [x, z] = Array.isArray(pos) ? pos : [pos.x, pos.z];
  return [Math.round(x / tileM) + 0, Math.round(z / tileM) + 0];
}

/**
 * Whether a coordinate lies on a chunk border line (`(k + ½)·tileM`).
 * @param {number} v Coordinate.
 * @param {number} tileM Tile side.
 * @param {number} eps Tolerance in metres.
 * @returns {boolean} On a border line.
 */
function onBorder(v, tileM, eps) {
  const r = v / tileM + 0.5;
  return Math.abs(r - Math.round(r)) * tileM <= eps;
}

/**
 * Whether the segment `a`–`b` lies along a chunk border. Polygon edges on a border are seams, not
 * real edges: a pavement's end cap there continues into the neighbouring chunk's pavement, so
 * consumers skip such edges for kerbs and marking cuts.
 * @param {Vec2} a Segment start.
 * @param {Vec2} b Segment end.
 * @param {number} [tileM] Tile side.
 * @param {number} [eps] Tolerance in metres.
 * @returns {boolean} The segment lies on a border line.
 */
export function isSeamEdge(a, b, tileM = TILE_M, eps = 1e-6) {
  if (Math.abs(a[0] - b[0]) <= eps && onBorder(a[0], tileM, eps) && onBorder(b[0], tileM, eps)) return true;
  return Math.abs(a[1] - b[1]) <= eps && onBorder(a[1], tileM, eps) && onBorder(b[1], tileM, eps);
}

/**
 * Tile index and rotation of a chunk.
 * @param {number} seed Map seed, a 32-bit integer.
 * @param {number} cx Column.
 * @param {number} cz Row.
 * @param {number} tileCount Number of tiles.
 * @returns {{tile: number, rotation: 0 | 1 | 2 | 3}} Choice.
 */
export function chunkChoice(seed, cx, cz, tileCount) {
  if (!Number.isInteger(tileCount) || tileCount < 1) throw new RangeError('chunkChoice needs at least one tile');
  return {
    tile: hash32(seed, cx, cz) % tileCount,
    rotation: /** @type {0 | 1 | 2 | 3} */ (hash32(seed, cx, cz, 1) % 4),
  };
}

/**
 * Plain deep copy of JSON data.
 * @template T
 * @param {T} v Value.
 * @returns {T} Copy.
 */
function clone(v) {
  if (Array.isArray(v)) return /** @type {T} */ (v.map(clone));
  if (v && typeof v === 'object') {
    /** @type {Record<string, unknown>} */
    const out = {};
    for (const [k, x] of Object.entries(v)) out[k] = clone(x);
    return /** @type {T} */ (out);
  }
  return v;
}

/**
 * Point, heading and id transform of one chunk.
 * @typedef {object} Placement
 * @property {(p: Vec2) => Vec2} pt Point.
 * @property {(p: Pos2) => Pos2} pos `{x, z}` point.
 * @property {(ps: Vec2[]) => Vec2[]} ring Points.
 * @property {(h: number) => number} heading Heading.
 * @property {(id: string) => string} id Id.
 * @property {(ids: string[]) => string[]} ids Ids.
 */

/**
 * @param {number} rotation Quarter turns.
 * @param {number} ox Centre x.
 * @param {number} oz Centre z.
 * @param {string} prefix Id prefix.
 * @returns {Placement} Transform.
 */
function placement(rotation, ox, oz, prefix) {
  // A quarter turn counter-clockwise in the heading frame (x east, −z north) maps (x, z) to
  // (z, −x). `0 - v` keeps −0 out of the output.
  /** @type {(x: number, z: number) => Vec2} */
  const rot = [
    (x, z) => [x, z],
    (x, z) => [z, 0 - x],
    (x, z) => [0 - x, 0 - z],
    (x, z) => [0 - z, x],
  ][rotation];
  /** @type {(p: Vec2) => Vec2} */
  const pt = (p) => {
    const [x, z] = rot(p[0], p[1]);
    return [x + ox, z + oz];
  };
  return {
    pt,
    pos: (p) => {
      const [x, z] = pt([p.x, p.z]);
      return { x, z };
    },
    ring: (ps) => ps.map(pt),
    heading: (h) => normalizeAngle(h + (rotation * Math.PI) / 2),
    id: (id) => `${prefix}${id}`,
    ids: (ids) => ids.map((id) => `${prefix}${id}`),
  };
}

/**
 * Copies and places every element of a tile.
 * @param {GameMap} tile Tile.
 * @param {Placement} t Transform.
 * @returns {ChunkElements} Elements.
 */
function placeElements(tile, t) {
  /** @type {(id: string | null) => string | null} */
  const nid = (id) => (id === null ? null : t.id(id));
  /**
   * @template {object} T
   * @param {T[] | undefined} list Elements.
   * @param {(e: T) => void} fix Rewrites the copy in place.
   * @returns {T[]} Copies.
   */
  const each = (list, fix) =>
    (list ?? []).map((e) => {
      const c = clone(e);
      fix(c);
      return c;
    });
  return {
    roads: each(tile.roads, (r) => {
      r.id = t.id(r.id);
      for (const l of r.lanes) {
        l.id = t.id(l.id);
        l.polygon = t.ring(l.polygon);
        l.centerline = t.ring(l.centerline);
      }
      for (const l of r.laneLines) {
        l.id = t.id(l.id);
        l.left = nid(l.left);
        l.right = nid(l.right);
        l.polyline = t.ring(l.polyline);
      }
    }),
    junctions: each(tile.junctions, (j) => {
      j.id = t.id(j.id);
      j.polygon = t.ring(j.polygon);
      j.roadIds = t.ids(j.roadIds);
      j.priorityRoadIds = t.ids(j.priorityRoadIds);
    }),
    zones: each(tile.zones, (z) => {
      z.id = t.id(z.id);
      z.polygon = t.ring(z.polygon);
      z.laneIds = t.ids(z.laneIds);
      z.signIds = t.ids(z.signIds);
    }),
    stopLines: each(tile.stopLines, (s) => {
      s.id = t.id(s.id);
      s.segment = /** @type {[Vec2, Vec2]} */ (t.ring(s.segment));
      s.laneIds = t.ids(s.laneIds);
      if (s.signalId !== undefined) s.signalId = t.id(s.signalId);
    }),
    signals: each(tile.signals, (s) => {
      s.id = t.id(s.id);
      s.pos = t.pos(s.pos);
      s.heading = t.heading(s.heading);
      s.stopLineIds = t.ids(s.stopLineIds);
      for (const h of s.repeaters ?? []) {
        h.pos = t.pos(h.pos);
        if (h.mastPos !== undefined) h.mastPos = t.pos(h.mastPos);
      }
    }),
    crosswalks: each(tile.crosswalks, (c) => {
      c.id = t.id(c.id);
      c.polygon = t.ring(c.polygon);
      if (c.signalId !== undefined) c.signalId = t.id(c.signalId);
      if (c.walkSignalId !== undefined) c.walkSignalId = t.id(c.walkSignalId);
    }),
    restrictions: each(tile.restrictions, (r) => {
      r.id = t.id(r.id);
      r.junctionId = t.id(r.junctionId);
      r.fromLaneIds = t.ids(r.fromLaneIds);
      r.signId = t.id(r.signId);
    }),
    entries: each(tile.entries, (e) => {
      e.id = t.id(e.id);
      e.segment = /** @type {[Vec2, Vec2]} */ (t.ring(e.segment));
      e.heading = t.heading(e.heading);
      e.signId = t.id(e.signId);
    }),
    pavements: each(tile.pavements, (p) => {
      p.id = t.id(p.id);
      p.polygon = t.ring(p.polygon);
    }),
    signs: each(tile.signs, (s) => {
      s.id = t.id(s.id);
      s.pos = t.pos(s.pos);
      s.heading = t.heading(s.heading);
    }),
    obstacles: each(tile.obstacles, (o) => {
      o.id = t.id(o.id);
      o.footprint = t.ring(o.footprint);
    }),
    actors: [],
    connectors: each(tile.connectors, (k) => {
      k.id = t.id(k.id);
      k.fromLaneId = t.id(k.fromLaneId);
      k.toLaneId = t.id(k.toLaneId);
      k.junctionId = t.id(k.junctionId);
      k.centerline = t.ring(k.centerline);
      k.stopLineId = nid(k.stopLineId);
    }),
    conflicts: each(tile.conflicts, (k) => {
      k.id = t.id(k.id);
      k.a = t.id(k.a);
      k.b = t.id(k.b);
    }),
    props: each(tile.props, (p) => {
      p.id = t.id(p.id);
      p.pos = t.pos(p.pos);
      p.heading = t.heading(p.heading);
    }),
    laneArrows: each(tile.laneArrows, (a) => {
      a.id = t.id(a.id);
      a.laneId = t.id(a.laneId);
      a.pos = t.pos(a.pos);
      a.heading = t.heading(a.heading);
    }),
    laneJoins: each(tile.laneJoins, (j) => {
      j.fromLaneId = t.id(j.fromLaneId);
      j.toLaneId = t.id(j.toLaneId);
    }),
  };
}

/**
 * Side of the chunk border a point lies on, or null.
 * @param {Vec2} p Point.
 * @param {{minX: number, maxX: number, minZ: number, maxZ: number}} b Chunk square.
 * @returns {'e' | 'w' | 'n' | 's' | null} Side.
 */
function borderSide(p, b) {
  const eps = 1e-6;
  if (Math.abs(p[0] - b.maxX) <= eps) return 'e';
  if (Math.abs(p[0] - b.minX) <= eps) return 'w';
  if (Math.abs(p[1] - b.minZ) <= eps) return 'n';
  if (Math.abs(p[1] - b.maxZ) <= eps) return 's';
  return null;
}

/**
 * Lane centreline ends on the chunk border.
 * @param {ChunkElements} el Elements.
 * @param {{minX: number, maxX: number, minZ: number, maxZ: number}} bounds Chunk square.
 * @returns {SeamLaneEnd[]} Ends, sorted by side then lane id.
 */
function seamLaneEnds(el, bounds) {
  /** @type {SeamLaneEnd[]} */
  const out = [];
  for (const road of el.roads) {
    for (const lane of road.lanes) {
      const first = lane.centerline[0];
      const last = lane.centerline[lane.centerline.length - 1];
      const sIn = borderSide(first, bounds);
      if (sIn) out.push({ laneId: lane.id, side: sIn, role: 'in', point: [first[0], first[1]] });
      const sOut = borderSide(last, bounds);
      if (sOut) out.push({ laneId: lane.id, side: sOut, role: 'out', point: [last[0], last[1]] });
    }
  }
  return out.sort((a, b) => (a.side === b.side ? (a.laneId < b.laneId ? -1 : a.laneId > b.laneId ? 1 : 0) : a.side < b.side ? -1 : 1));
}

/**
 * Places a tile at chunk `(cx, cz)` with a given rotation: every element rotated about the tile
 * centre, moved to the chunk centre and given the chunk's id prefix. `chunkAt` is this with the
 * tile and rotation drawn from the seed.
 * @param {GameMap} tile Tile.
 * @param {number} cx Column.
 * @param {number} cz Row.
 * @param {0 | 1 | 2 | 3} rotation Quarter turns, counter-clockwise seen from above.
 * @param {number} [tileM] Tile side.
 * @returns {EndlessChunk} Chunk.
 */
export function placeTile(tile, cx, cz, rotation, tileM = TILE_M) {
  if (!Number.isInteger(cx) || !Number.isInteger(cz)) throw new RangeError(`chunk (${cx}, ${cz}) needs integer coordinates`);
  if (![0, 1, 2, 3].includes(rotation)) throw new RangeError(`rotation must be 0 to 3, got ${rotation}`);
  if (tile.actors.length > 0 || tile.traffic !== undefined) throw new Error(`tile ${tile.id} must carry no actors and no traffic`);
  const ox = cx * tileM + 0;
  const oz = cz * tileM + 0;
  const prefix = chunkPrefix(cx, cz);
  const t = placement(rotation, ox, oz, prefix);
  const half = tileM / 2;
  const bounds = { minX: ox - half, maxX: ox + half, minZ: oz - half, maxZ: oz + half };
  const elements = placeElements(tile, t);
  return {
    key: chunkKey(cx, cz),
    cx,
    cz,
    prefix,
    tileId: tile.id,
    rotation,
    centre: [ox, oz],
    bounds,
    elements,
    laneEnds: seamLaneEnds(elements, bounds),
    route: {
      start: { pos: t.pos(tile.route.start.pos), heading: t.heading(tile.route.start.heading) },
      finish: { polygon: t.ring(tile.route.finish.polygon) },
    },
  };
}

/**
 * Builds chunk `(cx, cz)`: its tile and rotation from `hash32(seed, cx, cz)` (`chunkChoice`),
 * placed by `placeTile`.
 * @param {number} seed Map seed, a 32-bit integer.
 * @param {number} cx Column.
 * @param {number} cz Row.
 * @param {readonly GameMap[]} tiles Tiles, in the tile index order (sorted by id).
 * @param {number} [tileM] Tile side.
 * @returns {EndlessChunk} Chunk.
 */
export function chunkAt(seed, cx, cz, tiles, tileM = TILE_M) {
  const choice = chunkChoice(seed, cx, cz, tiles.length);
  return placeTile(tiles[choice.tile], cx, cz, choice.rotation, tileM);
}
