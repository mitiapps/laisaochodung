/**
 * Vehicle models (`public/models/vehicles/`) prepared for instancing: the body mesh with a
 * `paint` attribute from the paint cells of the vehicle palette, one wheel geometry, the wheel
 * pivots and, for motorbikes, the rider anchors. Also the generated box car drawn until (or
 * instead of) a GLB.
 */

import { Box3, BufferAttribute, BufferGeometry, Mesh, Vector3 } from 'three';
import { CAR_WHEELS } from './model-config.js';
import { boxPart, CELL, FIXED, merge, PAINT_BODY } from './procedural.js';

/** @typedef {import('three/addons/loaders/GLTFLoader.js').GLTF} GLTF */

/**
 * @typedef {object} WheelPivot
 * @property {number} x Left offset.
 * @property {number} y Height of the axle (the wheel radius: the tyre touches the ground).
 * @property {number} z Offset along the vehicle.
 * @property {boolean} right Right-hand wheel (drawn as the left wheel turned half round).
 */

/**
 * @typedef {object} ModelParts
 * @property {BufferGeometry} body Body geometry (`position`, `normal`, `uv`, `paint`).
 * @property {BufferGeometry | null} wheel Geometry of the first wheel around its pivot, or null
 *   when the model has none (debris).
 * @property {WheelPivot[]} pivots Wheel pivots in wheel node order.
 * @property {Box3} box Bounds of the whole model.
 * @property {Record<string, [number, number]>} anchors Empty nodes (a motorbike's `seat` and
 *   `pillion`) as `[z, y]` points.
 */

/**
 * Sets the `paint` attribute of a non-indexed geometry: 1 on triangles whose UV centre lies in
 * one of the paint cells (8 × 4 grid of the palette), else 0.
 * @param {BufferGeometry} geometry Non-indexed geometry with `uv`.
 * @param {readonly (readonly number[])[]} cells Paint cells `[column, row]`.
 * @returns {BufferGeometry} The same geometry.
 */
export function paintFromUv(geometry, cells) {
  const uv = geometry.getAttribute('uv');
  if (!uv) throw new Error('Geometry has no uv');
  if (geometry.index) throw new Error('Geometry must be non-indexed');
  const n = uv.count;
  const paint = new Float32Array(n);
  for (let t = 0; t + 2 < n; t += 3) {
    const u = (uv.getX(t) + uv.getX(t + 1) + uv.getX(t + 2)) / 3;
    const v = (uv.getY(t) + uv.getY(t + 1) + uv.getY(t + 2)) / 3;
    const col = Math.floor(u * 8);
    const row = Math.floor(v * 4);
    if (cells.some((c) => c[0] === col && c[1] === row)) paint.fill(PAINT_BODY, t, t + 3);
  }
  geometry.setAttribute('paint', new BufferAttribute(paint, 1));
  return geometry;
}

/** Component getters by index, for any buffer attribute kind. */
const GETTERS = /** @type {const} */ (['getX', 'getY', 'getZ', 'getW']);

/**
 * Plain float copy of an attribute, expanded through an index when given: denormalizes quantized
 * data (`KHR_mesh_quantization`) and flattens interleaved views, so transforms cannot clamp it.
 * @param {import('three').BufferAttribute | import('three').InterleavedBufferAttribute} attr Attribute.
 * @param {import('three').BufferAttribute | null} index Index, or null for a non-indexed mesh.
 * @returns {BufferAttribute} Float attribute.
 */
function floatAttribute(attr, index) {
  const n = attr.itemSize;
  const count = index ? index.count : attr.count;
  const out = new Float32Array(count * n);
  for (let i = 0; i < count; i += 1) {
    const src = index ? index.getX(i) : i;
    for (let c = 0; c < n; c += 1) out[i * n + c] = attr[GETTERS[c]](src);
  }
  return new BufferAttribute(out, n);
}

/**
 * Copy of a mesh geometry in the model root frame, non-indexed, with only position, normal
 * and uv, all as plain floats.
 * @param {Mesh} mesh Mesh.
 * @param {import('three').Matrix4} toRoot Mesh-to-root matrix.
 * @returns {BufferGeometry} Geometry.
 */
function rootGeometry(mesh, toRoot) {
  const src = mesh.geometry;
  const out = new BufferGeometry();
  for (const name of ['position', 'normal', 'uv']) {
    const attr = src.getAttribute(name);
    if (!attr) throw new Error(`Mesh ${mesh.name} lacks ${name}`);
    out.setAttribute(name, floatAttribute(attr, src.index));
  }
  out.applyMatrix4(toRoot);
  return out;
}

/**
 * Splits a loaded vehicle model into instancing parts. Meshes named after `wheelNodes` are the
 * wheels; every other mesh is body, and empty nodes are anchors. When not every wheel node has a
 * mesh, the wheels found stay part of the body. The loaded scene is not changed.
 * @param {GLTF} gltf Loaded model.
 * @param {readonly (readonly number[])[]} paintCells Paint cells of the body.
 * @param {readonly string[]} [wheelNodes] Wheel node names, in pivot order.
 * @returns {ModelParts} Parts.
 */
export function modelParts(gltf, paintCells, wheelNodes = CAR_WHEELS) {
  const root = gltf.scene;
  root.updateMatrixWorld(true);
  const toRoot = root.matrixWorld.clone().invert();
  /** @type {BufferGeometry[]} */
  const bodies = [];
  /** @type {Map<string, Mesh>} */
  const wheelMeshes = new Map();
  /** @type {Record<string, [number, number]>} */
  const anchors = {};
  root.traverse((o) => {
    if (o instanceof Mesh) {
      if (wheelNodes.includes(o.name)) wheelMeshes.set(o.name, o);
      else bodies.push(rootGeometry(o, toRoot.clone().multiply(o.matrixWorld)));
    } else if (o !== root && o.children.length === 0) {
      const p = o.getWorldPosition(new Vector3()).applyMatrix4(toRoot);
      anchors[o.name] = [p.z, p.y];
    }
  });
  if (bodies.length === 0) throw new Error('Model has no body mesh');
  const box = new Box3().setFromObject(root);
  /** @type {WheelPivot[]} */
  const pivots = [];
  /** @type {BufferGeometry | null} */
  let wheel = null;
  if (wheelNodes.length > 0 && wheelMeshes.size === wheelNodes.length) {
    for (const name of wheelNodes) {
      const mesh = /** @type {Mesh} */ (wheelMeshes.get(name));
      const p = mesh.getWorldPosition(new Vector3()).applyMatrix4(toRoot);
      pivots.push({ x: p.x, y: p.y, z: p.z, right: p.x < 0 });
    }
    const first = /** @type {Mesh} */ (wheelMeshes.get(wheelNodes[0]));
    // The wheel geometry around its own pivot: the node's rotation and scale, no translation.
    wheel = rootGeometry(first, toRoot.clone().multiply(first.matrixWorld).setPosition(0, 0, 0));
    paintFromUv(wheel, []);
  } else {
    for (const mesh of wheelMeshes.values()) bodies.push(rootGeometry(mesh, toRoot.clone().multiply(mesh.matrixWorld)));
  }
  const body = paintFromUv(bodies.length === 1 ? bodies[0] : merge(bodies), paintCells);
  return { body, wheel, pivots, box, anchors };
}

/** Native size of the box car, in the proportions of a small car; it is fitted to the footprint. */
const BOX_CAR = Object.freeze({ width: 1.5, height: 1.3, length: 2.55 });

/**
 * Generated box car with Mini Characters palette colours: painted lower body, dark cabin, four
 * unit-wheel pivots. Drawn until a GLB loads, or for good when it fails.
 * @returns {{body: BufferGeometry, pivots: WheelPivot[], box: Box3, wheelRadius: number, wheelWidth: number}} Box car.
 */
export function boxCarParts() {
  const { width: w, height: h, length: l } = BOX_CAR;
  const r = 0.28;
  const body = merge([
    boxPart([w, h * 0.42, l], [0, r * 0.6 + (h * 0.42) / 2, 0], CELL.white, PAINT_BODY),
    boxPart([w * 0.86, h * 0.4, l * 0.5], [0, r * 0.6 + h * 0.42 + h * 0.2, -l * 0.05], CELL.darkSlate, FIXED),
  ]);
  const x = w / 2 - 0.1;
  const z = l * 0.32;
  const pivots = [
    { x, y: r, z, right: false },
    { x: -x, y: r, z, right: true },
    { x, y: r, z: -z, right: false },
    { x: -x, y: r, z: -z, right: true },
  ];
  const box = new Box3(new Vector3(-w / 2, 0, -l / 2), new Vector3(w / 2, h, l / 2));
  return { body, pivots, box, wheelRadius: r, wheelWidth: 0.2 };
}
