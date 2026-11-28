/**
 * Static map meshes: ground, lanes and junctions, pavements with kerbs, painted markings (lines cut
 * at stop lines and zebras, lane arrows, the STOP word and give-way triangles) and the
 * non-building obstacles (parked cars, barriers). Buildings belong to the scenery
 * (`src/render/scenery/`). Geometry is merged per material, so the whole road network costs about
 * ten draw calls whatever the map size.
 *
 * Look: weathered asphalt at an albedo of about 0.11 (aged asphalt is 0.10–0.20, LBNL Heat Island
 * Group, https://heatisland.lbl.gov/node/21), granite pavement slabs through a tiling texture, and kerbs at the collider height with a
 * lighter granite top.
 */

import { CanvasTexture, Color, Group, Mesh, MeshStandardMaterial, RepeatWrapping, SRGBColorSpace } from 'three';
import { KERB_HEIGHT_M } from '../contracts/units.js';
import { polygonCentroid } from '../geometry/index.js';
import { HAS_DOM } from './assets.js';
import { nearestLaneHeading } from './layout.js';
import {
  crosswalkStripes,
  giveWayTriangleQuads,
  laneArrowRings,
  laneLineQuads,
  laneStations,
  lineCuts,
  nearEdgeM,
  stopLineQuads,
  stopWordQuads,
} from './markings.js';
import { resourceGetter } from './shared-resources.js';
import { TriangleSoup, outwardNormal } from './triangle-soup.js';

/** @typedef {import('../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../contracts/map.js').Lane} Lane */
/** @typedef {[number, number]} Vec2 */

/** Heights of the layers in metres, stacked to avoid z-fighting; the pavement sits on the kerb top. */
export const LAYER_Y = Object.freeze({ ground: -0.03, road: 0, paint: 0.015, pavement: KERB_HEIGHT_M });

/** Width of the lighter granite strip along every pavement edge (kerb stone top, design). */
export const KERB_STONE_M = 0.18;
/** Pavement texture repeat in metres: one tile holds 4 × 2 slabs of 30 × 60 cm (design). */
export const PAVEMENT_TILE_M = 1.2;

/** Margin of ground drawn around the map, in metres. */
const GROUND_MARGIN_M = 150;
/**
 * Largest ground tile side, metres. With one quad over the whole map (about a kilometre on
 * `osm-pasteur`), headless Chrome drew the ground in front of the road 3 cm above it in the
 * scooter's cockpit view: the depth of such a large near-clipped triangle came out wrong by more
 * than the layer gap. With tiles of this size it draws correctly.
 */
export const GROUND_TILE_M = 32;

/**
 * Square-ish tiles covering a rectangle, none wider or deeper than `GROUND_TILE_M`.
 * @param {number} x0 Minimum x.
 * @param {number} z0 Minimum z.
 * @param {number} x1 Maximum x.
 * @param {number} z1 Maximum z.
 * @returns {[Vec2, Vec2, Vec2, Vec2][]} Quads in ring order.
 */
export function groundTiles(x0, z0, x1, z1) {
  const nx = Math.max(1, Math.ceil((x1 - x0) / GROUND_TILE_M));
  const nz = Math.max(1, Math.ceil((z1 - z0) / GROUND_TILE_M));
  /** @type {[Vec2, Vec2, Vec2, Vec2][]} */
  const quads = [];
  for (let i = 0; i < nx; i += 1) {
    const ax = x0 + ((x1 - x0) * i) / nx;
    const bx = i === nx - 1 ? x1 : x0 + ((x1 - x0) * (i + 1)) / nx;
    for (let j = 0; j < nz; j += 1) {
      const az = z0 + ((z1 - z0) * j) / nz;
      const bz = j === nz - 1 ? z1 : z0 + ((z1 - z0) * (j + 1)) / nz;
      quads.push([
        [ax, az],
        [bx, az],
        [bx, bz],
        [ax, bz],
      ]);
    }
  }
  return quads;
}

/** Colours of the static materials. */
const COLORS = Object.freeze({
  ground: 0x6f7f4f,
  // sRGB 0x5c5d5f is a linear albedo of about 0.105.
  asphalt: 0x5c5d5f,
  pavement: 0xb3b0aa,
  kerb: 0xd6d4ce,
  white: 0xf2f2f0,
  yellow: 0xf2c230,
  'parked-car': 0x5a6f8a,
  barrier: 0xd84a3a,
});

/**
 * @typedef {object} RoadMeshes
 * @property {Group} group Everything static.
 * @property {MeshStandardMaterial} asphalt Asphalt material (the scene darkens it in rain).
 * @property {Record<string, number>} triangles Triangles per material key, for tests and budgets.
 * @property {() => void} dispose Free geometries and materials.
 */

/**
 * Axis-aligned bounds of every polygon of the map.
 * @param {GameMap} map Map.
 * @returns {{minX: number, maxX: number, minZ: number, maxZ: number}} Bounds.
 */
export function mapBounds(map) {
  /** @type {Vec2[]} */
  const pts = [];
  for (const road of map.roads) for (const lane of road.lanes) pts.push(...lane.polygon);
  for (const j of map.junctions) pts.push(...j.polygon);
  for (const p of map.pavements) pts.push(...p.polygon);
  for (const o of map.obstacles) pts.push(...o.footprint);
  pts.push([map.route.start.pos.x, map.route.start.pos.z]);
  const xs = pts.map((p) => p[0]);
  const zs = pts.map((p) => p[1]);
  return { minX: Math.min(...xs), maxX: Math.max(...xs), minZ: Math.min(...zs), maxZ: Math.max(...zs) };
}

/**
 * @typedef {object} RoadMeshOptions
 * @property {import('./shared-resources.js').SharedResources} [shared] Shared materials; the
 *   build then leaves them alone on `dispose`.
 * @property {{minX: number, maxX: number, minZ: number, maxZ: number}} [ground] Ground exactly
 *   over this rectangle (an endless chunk's square, so neighbouring grounds never overlap) instead
 *   of the map bounds plus a margin.
 * @property {(a: Vec2, b: Vec2) => boolean} [seamEdge] Pavement edges that run on into the next
 *   chunk: they get no kerb wall and no kerb stone.
 */

/**
 * The material of one static key.
 * @param {string} key Material key.
 * @param {CanvasTexture | null} slabs Pavement texture, or null without a DOM.
 * @returns {MeshStandardMaterial} Material.
 */
export function roadMaterial(key, slabs) {
  const paint = key === 'white' || key === 'yellow';
  return new MeshStandardMaterial({
    color: new Color(slabs && key === 'pavement' ? 0xffffff : (COLORS[/** @type {keyof typeof COLORS} */ (key)] ?? 0x888888)),
    map: key === 'pavement' ? slabs : null,
    roughness: paint ? 0.6 : 0.9,
    metalness: 0,
    polygonOffset: paint,
    polygonOffsetFactor: paint ? -2 : 0,
    polygonOffsetUnits: paint ? -2 : 0,
  });
}

/**
 * Builds the static meshes of a map.
 * @param {GameMap} map Map.
 * @param {RoadMeshOptions} [options] Options.
 * @returns {RoadMeshes} Meshes.
 */
export function buildRoadMeshes(map, { shared, ground, seamEdge } = {}) {
  /** @type {Record<string, TriangleSoup>} */
  const soups = {};
  /**
   * @param {string} key Material key.
   * @returns {TriangleSoup} Soup.
   */
  const soup = (key) => (soups[key] ??= new TriangleSoup());

  if (ground) {
    soup('ground').addGroundQuads(groundTiles(ground.minX, ground.minZ, ground.maxX, ground.maxZ), LAYER_Y.ground);
  } else {
    const b = mapBounds(map);
    soup('ground').addGroundQuads(
      groundTiles(b.minX - GROUND_MARGIN_M, b.minZ - GROUND_MARGIN_M, b.maxX + GROUND_MARGIN_M, b.maxZ + GROUND_MARGIN_M),
      LAYER_Y.ground,
    );
  }

  const cuts = lineCuts(map);
  /** @type {Map<string, Lane>} */
  const allLanes = new Map();
  for (const road of map.roads) {
    /** @type {Map<string, Lane>} */
    const lanes = new Map(road.lanes.map((l) => [l.id, l]));
    for (const lane of road.lanes) {
      allLanes.set(lane.id, lane);
      soup('asphalt').addGroundPolygon(lane.polygon, LAYER_Y.road);
    }
    for (const line of road.laneLines) {
      const { color, quads } = laneLineQuads(line, lanes, cuts.get(road.id));
      soup(color).addGroundQuads(quads, LAYER_Y.paint);
    }
  }
  for (const j of map.junctions) soup('asphalt').addGroundPolygon(j.polygon, LAYER_Y.road);

  for (const sl of map.stopLines) {
    soup('white').addGroundQuads(stopLineQuads(sl), LAYER_Y.paint);
    if (sl.control === 'signal') continue;
    const edge = nearEdgeM(sl);
    const lanePaint = sl.control === 'stop-sign' ? stopWordQuads : giveWayTriangleQuads;
    for (const station of laneStations(sl, allLanes)) soup('white').addGroundQuads(lanePaint(station, edge), LAYER_Y.paint);
  }
  for (const arrow of map.laneArrows ?? []) {
    for (const ring of laneArrowRings(arrow)) soup('white').addGroundPolygon(ring, LAYER_Y.paint);
  }
  for (const cw of map.crosswalks) {
    const heading = nearestLaneHeading(map, polygonCentroid(cw.polygon));
    if (heading === null) continue;
    soup('white').addGroundQuads(crosswalkStripes(cw.polygon, heading), LAYER_Y.paint);
  }

  for (const p of map.pavements) {
    soup('pavement').addGroundPolygon(p.polygon, LAYER_Y.pavement, PAVEMENT_TILE_M);
    soup('kerb').addWalls(p.polygon, LAYER_Y.ground, LAYER_Y.pavement, seamEdge);
    addKerbStones(soup('kerb'), p.polygon, seamEdge);
  }
  for (const o of map.obstacles) if (o.kind !== 'building') soup(o.kind).addPrism(o.footprint, o.height);

  const group = new Group();
  group.name = 'map-static';
  /** @type {(() => void)[]} */
  const owned = [];
  const resource = resourceGetter(shared, owned);
  /** @type {Record<string, number>} */
  const triangles = {};
  /** @type {MeshStandardMaterial | null} */
  let asphalt = null;
  const slabs = resource('road:slabs', createPavementTexture);
  for (const [key, s] of Object.entries(soups)) {
    const geometry = s.toGeometry();
    if (!geometry) continue;
    const material = resource(`road:${key}`, () => roadMaterial(key, slabs));
    if (key === 'asphalt') asphalt = material;
    const mesh = new Mesh(geometry, material);
    mesh.name = `static-${key}`;
    mesh.matrixAutoUpdate = false;
    mesh.receiveShadow = true;
    group.add(mesh);
    triangles[key] = s.triangleCount;
  }

  return {
    group,
    asphalt: asphalt ?? resource('road:asphalt', () => roadMaterial('asphalt', slabs)),
    triangles,
    dispose() {
      group.traverse((o) => {
        if (o instanceof Mesh) o.geometry.dispose();
      });
      for (const free of owned) free();
    },
  };
}

/**
 * Lighter kerb-stone strip just inside every pavement edge, a hair above the pavement surface.
 * @param {TriangleSoup} soup Kerb soup.
 * @param {Vec2[]} polygon Pavement ring.
 * @param {((a: Vec2, b: Vec2) => boolean) | null} [skip] Edges to leave without a stone.
 */
export function addKerbStones(soup, polygon, skip = null) {
  const y = LAYER_Y.pavement + 0.002;
  for (let i = 0; i < polygon.length; i += 1) {
    const n = outwardNormal(polygon, i);
    if (!n) continue;
    const a = polygon[i];
    const b = polygon[(i + 1) % polygon.length];
    if (skip?.(a, b)) continue;
    const w = KERB_STONE_M;
    soup.addQuad(
      [a[0], y, a[1]],
      [b[0], y, b[1]],
      [b[0] - n[0] * w, y, b[1] - n[1] * w],
      [a[0] - n[0] * w, y, a[1] - n[1] * w],
      [0, 1, 0],
    );
  }
}

/**
 * Grey granite slabs, 4 × 2 per tile with darker joints and a little tone variation per slab.
 * @returns {CanvasTexture | null} Repeating texture, or null without a DOM.
 */
function createPavementTexture() {
  if (!HAS_DOM) return null;
  const px = 256;
  const canvas = document.createElement('canvas');
  canvas.width = px;
  canvas.height = px;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('2D canvas context unavailable');
  ctx.fillStyle = '#77736c';
  ctx.fillRect(0, 0, px, px);
  const tones = ['#b6b2ab', '#aeaaa2', '#bbb7b0', '#a9a59e', '#b2aea6', '#b8b4ad', '#aca8a0', '#b4b0a9'];
  const cw = px / 4;
  const ch = px / 2;
  for (let r = 0; r < 2; r += 1) {
    for (let c = 0; c < 4; c += 1) {
      ctx.fillStyle = tones[r * 4 + c];
      ctx.fillRect(c * cw + 2, r * ch + 2, cw - 4, ch - 4);
    }
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.wrapS = RepeatWrapping;
  texture.wrapT = RepeatWrapping;
  texture.anisotropy = 4;
  return texture;
}
