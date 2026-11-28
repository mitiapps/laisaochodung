/**
 * Endless-map tiles: build-time checks that any tile fits next to any other at any quarter turn.
 *
 * A tile is a tutorial map in `data/maps/endless-tiles/<id>/`, covering the square
 * `[−half, half]²` around its junction. Each of its four edges must carry the same cross-section,
 * read in an edge-local frame (`u` along the edge, counter-clockwise seen from outside the tile):
 * lane intervals with their centreline ends and whether the lane drives in or out, pavement
 * intervals, and the lane lines that reach the edge. The cross-section must also be its own mirror
 * (`u → −u`, in ↔ out), because an east edge faces a west edge. Arms end exactly on the edge,
 * centred on its midpoint and square to it, and nothing but the built-up and lit zones (which the
 * build clips to the square) reaches outside the square.
 */

/** @typedef {import('../../../src/contracts/map.js').GameMap} GameMap */
/** @typedef {import('../../../src/contracts/map.js').Polygon} Polygon */
/** @typedef {import('../../../src/contracts/telemetry.js').Vec2} Vec2 */

/** Tolerance (m) for points on an edge; built maps are rounded to millimetres. */
const EPS = 1e-6;

/**
 * Outward normal and edge-local tangent of each side. The tangent is the normal turned a quarter
 * counter-clockwise in the heading frame, so a quarter turn of the tile maps each side's frame onto
 * the next one's.
 * @type {Record<'e' | 'w' | 'n' | 's', {n: Vec2, t: Vec2}>}
 */
const SIDES = {
  e: { n: [1, 0], t: [0, -1] },
  n: { n: [0, -1], t: [-1, 0] },
  w: { n: [-1, 0], t: [0, 1] },
  s: { n: [0, 1], t: [1, 0] },
};

/** Zone types that cover the whole tile and are clipped to its square. */
const WHOLE_TILE_ZONES = new Set(['built-up', 'lit']);

/**
 * @param {Vec2} a Vector.
 * @param {Vec2} b Vector.
 * @returns {number} Dot product.
 */
function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1];
}

/**
 * Millimetre rounding without −0.
 * @param {number} v Value.
 * @returns {number} Rounded value.
 */
function mm(v) {
  const r = Math.round(v * 1000) / 1000;
  return Object.is(r, -0) ? 0 : r;
}

/**
 * Sets every built-up and lit zone of a tile to the tile square, so the zones of neighbouring
 * chunks tile the plane without overlapping.
 * @param {GameMap} map Tile (changed in place).
 * @param {number} half Half the tile side.
 * @returns {void}
 */
export function clipWholeTileZones(map, half) {
  for (const z of map.zones) {
    if (WHOLE_TILE_ZONES.has(z.type)) z.polygon = [[-half, -half], [half, -half], [half, half], [-half, half]];
  }
}

/**
 * Takes the R.420 (start of a built-up area) signs out of a tile and unbinds them from its
 * built-up zone. The endless city never leaves the built-up area, so a start sign repeated in every
 * chunk would teach the wrong thing (QCVN 41: R.420 marks where the area begins). The tile source
 * still places one because every built map must derive its built-up zone from an R.420.
 * @param {GameMap} map Tile (changed in place).
 * @returns {void}
 */
export function dropBuiltUpStartSigns(map) {
  const dropped = new Set(map.signs.filter((s) => s.code === 'R.420').map((s) => s.id));
  if (dropped.size === 0) return;
  map.signs = map.signs.filter((s) => !dropped.has(s.id));
  for (const z of map.zones) z.signIds = z.signIds.filter((id) => !dropped.has(id));
}

/**
 * Interval along the edge of a ring's points that lie on it, or null.
 * @param {Vec2[]} ring Points.
 * @param {{n: Vec2, t: Vec2}} side Side frame.
 * @param {number} half Half the tile side.
 * @returns {[number, number] | null} `[u0, u1]`.
 */
function edgeInterval(ring, side, half) {
  const us = ring.filter((p) => Math.abs(dot(p, side.n) - half) <= EPS).map((p) => dot(p, side.t));
  if (us.length < 2) return null;
  return [mm(Math.min(...us)), mm(Math.max(...us))];
}

/**
 * Cross-section of one tile edge.
 * @typedef {object} EdgeSection
 * @property {{u0: number, u1: number, c: number, role: 'in' | 'out'}[]} lanes Lane intervals, centreline
 *   end and direction, sorted by `c`.
 * @property {[number, number][]} pavements Pavement intervals, sorted.
 * @property {{u: number, type: string, crossable: string}[]} lines Lane lines ending on the edge,
 *   sorted by `u`.
 */

/**
 * Cross-section of one edge and the problems found reading it.
 * @param {GameMap} map Tile.
 * @param {'e' | 'w' | 'n' | 's'} name Side.
 * @param {number} half Half the tile side.
 * @returns {{section: EdgeSection, problems: string[]}} Section and problems.
 */
export function edgeSection(map, name, half) {
  const side = SIDES[name];
  /** @type {string[]} */
  const problems = [];
  /** @type {EdgeSection} */
  const section = { lanes: [], pavements: [], lines: [] };
  for (const road of map.roads) {
    for (const lane of road.lanes) {
      const cl = lane.centerline;
      const ends = /** @type {const} */ ([
        { p: cl[0], q: cl[1], role: 'in' },
        { p: cl[cl.length - 1], q: cl[cl.length - 2], role: 'out' },
      ]);
      for (const { p, q, role } of ends) {
        if (Math.abs(dot(p, side.n) - half) > EPS) continue;
        const d = [q[0] - p[0], q[1] - p[1]];
        const len = Math.hypot(d[0], d[1]);
        if (len < EPS || Math.abs(dot(d, side.t)) / len > 1e-6) problems.push(`lane ${lane.id} does not meet edge ${name} square on`);
        const iv = edgeInterval(lane.polygon, side, half);
        if (!iv) {
          problems.push(`lane ${lane.id} ends on edge ${name} but its polygon does not`);
          continue;
        }
        section.lanes.push({ u0: iv[0], u1: iv[1], c: mm(dot(p, side.t)), role });
      }
    }
    for (const line of road.laneLines) {
      const pl = line.polyline;
      for (const p of [pl[0], pl[pl.length - 1]]) {
        if (Math.abs(dot(p, side.n) - half) <= EPS) section.lines.push({ u: mm(dot(p, side.t)), type: line.type, crossable: line.crossable });
      }
    }
  }
  for (const pv of map.pavements) {
    const iv = edgeInterval(pv.polygon, side, half);
    if (iv) section.pavements.push(iv);
  }
  section.lanes.sort((a, b) => a.c - b.c);
  section.pavements.sort((a, b) => a[0] - b[0]);
  section.lines.sort((a, b) => a.u - b.u);
  if (section.lanes.length === 0) problems.push(`no arm ends on edge ${name}`);
  else {
    const lo = Math.min(...section.lanes.map((l) => l.u0));
    const hi = Math.max(...section.lanes.map((l) => l.u1));
    if (Math.abs(lo + hi) > EPS) problems.push(`the carriageway on edge ${name} is not centred on the edge midpoint (${lo} to ${hi})`);
  }
  return { section, problems };
}

/**
 * The mirror of a cross-section, as the facing edge of the neighbouring tile reads it.
 * @param {EdgeSection} s Section.
 * @returns {EdgeSection} Mirror.
 */
export function mirrorSection(s) {
  return {
    lanes: s.lanes
      .map((l) => ({ u0: mm(-l.u1), u1: mm(-l.u0), c: mm(-l.c), role: /** @type {'in' | 'out'} */ (l.role === 'in' ? 'out' : 'in') }))
      .sort((a, b) => a.c - b.c),
    pavements: s.pavements.map(([a, b]) => /** @type {[number, number]} */ ([mm(-b), mm(-a)])).sort((a, b) => a[0] - b[0]),
    lines: s.lines.map((l) => ({ ...l, u: mm(-l.u) })).sort((a, b) => a.u - b.u),
  };
}

/**
 * Every coordinate of a tile outside its square, except the whole-tile zones.
 * @param {GameMap} map Tile.
 * @param {number} half Half the tile side.
 * @returns {string[]} Problems.
 */
function outsideProblems(map, half) {
  /** @type {string[]} */
  const problems = [];
  /**
   * @param {unknown} v Value.
   * @param {string} where Path.
   */
  const walk = (v, where) => {
    if (Array.isArray(v)) {
      if (v.length === 2 && typeof v[0] === 'number' && typeof v[1] === 'number') {
        if (Math.abs(v[0]) > half + EPS || Math.abs(v[1]) > half + EPS) problems.push(`${where} [${v[0]}, ${v[1]}] lies outside the tile`);
        return;
      }
      v.forEach((x, i) => walk(x, `${where}[${i}]`));
      return;
    }
    if (v && typeof v === 'object') {
      const o = /** @type {Record<string, unknown>} */ (v);
      if (typeof o.x === 'number' && typeof o.z === 'number') walk([o.x, o.z], where);
      for (const [k, x] of Object.entries(o)) if (k !== 'x' && k !== 'z') walk(x, `${where}.${k}`);
    }
  };
  const m = /** @type {Record<string, unknown>} */ (/** @type {unknown} */ (map));
  for (const [k, v] of Object.entries(m)) {
    if (k === 'zones') {
      map.zones.forEach((z, i) => {
        if (!WHOLE_TILE_ZONES.has(z.type)) walk(z.polygon, `zones[${i}] ${z.id}`);
      });
    } else if (Array.isArray(v)) {
      v.forEach((e, i) => walk(e, `${k}[${i}] ${/** @type {{id?: string}} */ (e)?.id ?? ''}`.trim()));
    } else if (k === 'route') walk(v, 'route');
  }
  return problems;
}

/**
 * Problems of one tile: an edge without an arm or with an off-centre or skew one, edges with
 * different cross-sections, a cross-section that is not its own mirror, anything outside the
 * square, actors or traffic.
 * @param {GameMap} map Tile.
 * @param {number} half Half the tile side.
 * @returns {{section: EdgeSection | null, problems: string[]}} The tile's common edge section and
 *   its problems.
 */
export function tileProblems(map, half) {
  const problems = [];
  if (map.actors.length > 0) problems.push('a tile carries no scripted actors');
  if (map.traffic !== undefined) problems.push('a tile carries no traffic block');
  /** @type {Record<string, EdgeSection>} */
  const sections = {};
  for (const name of /** @type {const} */ (['e', 'n', 'w', 's'])) {
    const r = edgeSection(map, name, half);
    sections[name] = r.section;
    problems.push(...r.problems);
  }
  const ref = JSON.stringify(sections.e);
  for (const name of ['n', 'w', 's']) {
    if (JSON.stringify(sections[name]) !== ref) problems.push(`edge ${name} cross-section differs from edge e: ${JSON.stringify(sections[name])} vs ${ref}`);
  }
  if (JSON.stringify(mirrorSection(sections.e)) !== ref) problems.push(`edge cross-section is not its own mirror: ${ref}`);
  problems.push(...outsideProblems(map, half));
  return { section: sections.e, problems };
}

/**
 * Problems of a tile set: each tile's own, and any two tiles with different edge cross-sections.
 * @param {readonly GameMap[]} maps Tiles.
 * @param {number} half Half the tile side.
 * @returns {string[]} Problems, each starting with the tile id.
 */
export function tileSetProblems(maps, half) {
  /** @type {string[]} */
  const problems = [];
  /** @type {{id: string, json: string} | null} */
  let first = null;
  for (const map of maps) {
    const r = tileProblems(map, half);
    problems.push(...r.problems.map((p) => `${map.id}: ${p}`));
    const json = JSON.stringify(r.section);
    if (first === null) first = { id: map.id, json };
    else if (json !== first.json) problems.push(`${map.id}: edge cross-section differs from ${first.id}: ${json} vs ${first.json}`);
  }
  return problems;
}
