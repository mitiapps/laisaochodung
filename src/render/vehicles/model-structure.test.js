/**
 * Structure of the vehicle models built by `tools/blender/` (contract in `tools/blender/README.md`,
 * sizes and palette in `tools/blender/manifest.json`): read straight from each GLB, with no
 * renderer code, so the check stays valid whatever loads the files. Every model with a far cap
 * ships twice, as the near `<key>.glb` and the far `<key>.far.glb`; both obey the same contract.
 */

import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { inflateSync } from 'node:zlib';
import { describe, expect, it } from 'vitest';
import { PAINT_VALUE_REF } from './look-material.js';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const PUBLIC = join(ROOT, 'public');

/**
 * @typedef {object} ModelSpec
 * @property {'car' | 'bus' | 'bike' | 'debris'} family Model family.
 * @property {[number, number, number]} size Width (x), height (y), length (z) in metres.
 * @property {string} [wheel] Canonical wheel kind.
 * @property {number} triCap Body triangle cap of the near model.
 * @property {number} [farTriCap] Body triangle cap of the far model; debris has no far model.
 * @property {boolean} paintable Whether the body has paint-row triangles.
 */

/**
 * @typedef {object} Manifest
 * @property {string} dir Model folder relative to `public/`.
 * @property {{file: string, columns: number, rows: number, cellPx: number, paintRow: number, cells: Record<string, {cell: [number, number], hex: string}>}} palette Palette.
 * @property {Record<string, {radius: number, width: number, rim: number}>} wheels Canonical wheels.
 * @property {Record<string, {wheelNodes: string[], anchors: string[], lamps: boolean}>} families Families.
 * @property {Record<string, ModelSpec>} models Models by key.
 * @property {number} wheelTriCap Triangle cap of one near wheel.
 * @property {number} wheelFarTriCap Triangle cap of one far wheel.
 */

const MANIFEST = /** @type {Manifest} */ (JSON.parse(readFileSync(join(ROOT, 'tools/blender/manifest.json'), 'utf8')));
const PALETTE = MANIFEST.palette;
/** Cell name by `col,row`. */
const CELL_BY_POS = new Map(Object.entries(PALETTE.cells).map(([name, c]) => [`${c.cell[0]},${c.cell[1]}`, name]));

/**
 * @typedef {{name: string, mesh?: number, translation?: number[], rotation?: number[], scale?: number[], matrix?: number[], children?: number[]}} GltfNode
 * @typedef {{attributes: Record<string, number>, indices?: number, mode?: number, extensions?: object}} GltfPrimitive
 * @typedef {{bufferView: number, byteOffset?: number, componentType: number, count: number, type: string}} GltfAccessor
 * @typedef {object} GltfJson
 * @property {GltfNode[]} nodes Nodes.
 * @property {{primitives: GltfPrimitive[]}[]} meshes Meshes.
 * @property {GltfAccessor[]} accessors Accessors.
 * @property {{byteOffset?: number, byteStride?: number}[]} bufferViews Buffer views.
 * @property {object[]} [materials] Materials.
 * @property {object[]} [images] Images.
 * @property {object[]} [textures] Textures.
 * @property {object[]} [samplers] Samplers.
 * @property {string[]} [extensionsUsed] Extensions used.
 * @property {string[]} [extensionsRequired] Extensions required.
 */

/**
 * @typedef {object} Glb
 * @property {GltfJson} json glTF JSON chunk.
 * @property {Buffer} bin Binary chunk.
 */

/**
 * Reads a GLB file.
 * @param {string} path Absolute path.
 * @returns {Glb} Chunks.
 */
function readGlb(path) {
  const buf = readFileSync(path);
  if (buf.readUInt32LE(0) !== 0x46546c67) throw new Error(`${path} is not a GLB`);
  const jsonLength = buf.readUInt32LE(12);
  const json = JSON.parse(buf.subarray(20, 20 + jsonLength).toString('utf8'));
  const binStart = 20 + jsonLength;
  const bin = binStart < buf.length ? buf.subarray(binStart + 8, binStart + 8 + buf.readUInt32LE(binStart)) : Buffer.alloc(0);
  return { json, bin };
}

const COMPONENT = /** @type {Record<number, {size: number, read: (b: Buffer, o: number) => number}>} */ ({
  5121: { size: 1, read: (b, o) => b.readUInt8(o) },
  5123: { size: 2, read: (b, o) => b.readUInt16LE(o) },
  5125: { size: 4, read: (b, o) => b.readUInt32LE(o) },
  5126: { size: 4, read: (b, o) => b.readFloatLE(o) },
});
const ITEMS = /** @type {Record<string, number>} */ ({ SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 });

/**
 * Values of an accessor as rows of numbers.
 * @param {Glb} glb File.
 * @param {number} index Accessor index.
 * @returns {number[][]} Rows.
 */
function accessor(glb, index) {
  const acc = glb.json.accessors[index];
  const view = glb.json.bufferViews[acc.bufferView];
  const comp = COMPONENT[acc.componentType];
  const n = ITEMS[acc.type];
  const stride = view.byteStride ?? comp.size * n;
  const base = (view.byteOffset ?? 0) + (acc.byteOffset ?? 0);
  /** @type {number[][]} */
  const rows = [];
  for (let i = 0; i < acc.count; i += 1) {
    const row = [];
    for (let c = 0; c < n; c += 1) row.push(comp.read(glb.bin, base + i * stride + c * comp.size));
    rows.push(row);
  }
  return rows;
}

/**
 * @typedef {object} Triangle
 * @property {number[][]} p Corner positions in the model frame.
 * @property {number[][]} n Corner normals.
 * @property {string | null} cell Palette cell of the triangle, or null when its UVs leave one cell.
 */

/**
 * @typedef {object} MeshNode
 * @property {string} name Node name.
 * @property {number[]} at Node translation.
 * @property {number[][]} positions Vertex positions in the model frame.
 * @property {number[][]} local Vertex positions around the node origin.
 * @property {Triangle[]} triangles Triangles.
 */

/**
 * Palette cell of three UVs: the same cell for all three, each inset from the cell border.
 * @param {number[][]} uvs UVs in glTF orientation (v down).
 * @returns {string | null} Cell name.
 */
function cellOf(uvs) {
  /** @type {string | null} */
  let key = null;
  for (const [u, v] of uvs) {
    const cu = u * PALETTE.columns;
    const cv = v * PALETTE.rows;
    const col = Math.floor(cu);
    const row = Math.floor(cv);
    const inset = Math.min(cu - col, col + 1 - cu, cv - row, row + 1 - cv);
    if (inset < 0.2) return null;
    const k = `${col},${row}`;
    if (key !== null && key !== k) return null;
    key = k;
  }
  return key === null ? null : (CELL_BY_POS.get(key) ?? null);
}

/**
 * Mesh nodes of a file.
 * @param {Glb} glb File.
 * @returns {MeshNode[]} Mesh nodes.
 */
function meshNodes(glb) {
  return glb.json.nodes
    .filter((node) => node.mesh !== undefined)
    .map((node) => {
      const at = node.translation ?? [0, 0, 0];
      /** @type {number[][]} */
      const positions = [];
      /** @type {number[][]} */
      const local = [];
      /** @type {Triangle[]} */
      const triangles = [];
      for (const prim of glb.json.meshes[/** @type {number} */ (node.mesh)].primitives) {
        const pos = accessor(glb, prim.attributes.POSITION);
        const uv = accessor(glb, prim.attributes.TEXCOORD_0);
        const normal = accessor(glb, prim.attributes.NORMAL);
        const idx = prim.indices === undefined ? pos.map((_, i) => i) : accessor(glb, prim.indices).map((r) => r[0]);
        const world = pos.map((p) => [p[0] + at[0], p[1] + at[1], p[2] + at[2]]);
        local.push(...pos);
        positions.push(...world);
        for (let t = 0; t + 2 < idx.length; t += 3) {
          const tri = [idx[t], idx[t + 1], idx[t + 2]];
          triangles.push({ p: tri.map((i) => world[i]), n: tri.map((i) => normal[i]), cell: cellOf(tri.map((i) => uv[i])) });
        }
      }
      return { name: node.name, at, positions, local, triangles };
    });
}

/**
 * Bounds of points.
 * @param {number[][]} points Points.
 * @returns {{min: number[], max: number[], size: number[], centre: number[]}} Bounds.
 */
function bounds(points) {
  const min = [Infinity, Infinity, Infinity];
  const max = [-Infinity, -Infinity, -Infinity];
  for (const p of points) {
    for (let i = 0; i < 3; i += 1) {
      min[i] = Math.min(min[i], p[i]);
      max[i] = Math.max(max[i], p[i]);
    }
  }
  return { min, max, size: max.map((m, i) => m - min[i]), centre: max.map((m, i) => (m + min[i]) / 2) };
}

/**
 * Mean z of the triangle centres with a cell.
 * @param {Triangle[]} tris Triangles.
 * @param {string} cell Cell name.
 * @returns {number} Mean z, NaN when none.
 */
function meanZ(tris, cell) {
  const zs = tris.filter((t) => t.cell === cell).map((t) => (t.p[0][2] + t.p[1][2] + t.p[2][2]) / 3);
  return zs.reduce((a, b) => a + b, 0) / zs.length;
}

/**
 * Whether a cell is in the paint row.
 * @param {string | null} cell Cell name.
 * @returns {boolean} Paint cell.
 */
const isPaint = (cell) => cell !== null && PALETTE.cells[cell].cell[1] === PALETTE.paintRow;

/**
 * @typedef {object} Variant
 * @property {string} key Model key.
 * @property {'near' | 'far'} level Detail level.
 * @property {string} file File name in the model folder.
 * @property {number} cap Body triangle cap.
 * @property {number} wheelCap Triangle cap of one wheel.
 */

const keys = Object.keys(MANIFEST.models);
/** @type {Variant[]} */
const variants = keys.flatMap((key) => {
  const spec = MANIFEST.models[key];
  /** @type {Variant[]} */
  const list = [{ key, level: 'near', file: `${key}.glb`, cap: spec.triCap, wheelCap: MANIFEST.wheelTriCap }];
  if (spec.farTriCap !== undefined) {
    list.push({ key, level: 'far', file: `${key}.far.glb`, cap: spec.farTriCap, wheelCap: MANIFEST.wheelFarTriCap });
  }
  return list;
});
const isBuilt = (/** @type {Variant} */ v) => existsSync(join(PUBLIC, MANIFEST.dir, v.file));
const built = variants.filter(isBuilt);
const missing = variants.filter((v) => !isBuilt(v));
/** Keys whose near and far files are both built. */
const pairs = keys.filter((key) => built.filter((v) => v.key === key).length === 2);

describe('vehicle model folder', () => {
  it('holds only manifest models (near and far files) and the palette', () => {
    const dir = join(PUBLIC, MANIFEST.dir);
    const names = existsSync(dir) ? readdirSync(dir) : [];
    const allowed = new Set([...variants.map((v) => v.file), PALETTE.file.split('/').pop()]);
    expect(names.filter((n) => !allowed.has(n))).toEqual([]);
  });

  it('gives every non-debris model a far cap no higher than its near cap, and debris none', () => {
    for (const [key, spec] of Object.entries(MANIFEST.models)) {
      if (spec.family === 'debris') expect(spec.farTriCap, key).toBeUndefined();
      else expect(spec.farTriCap, key).toBeLessThanOrEqual(spec.triCap);
    }
    expect(MANIFEST.wheelFarTriCap).toBeLessThanOrEqual(MANIFEST.wheelTriCap);
  });

  for (const v of missing) it.todo(`${v.file} is not built yet`);
});

describe('vehicle palette', () => {
  const path = join(PUBLIC, PALETTE.file);

  it('is an 8 x 4 grid of the manifest colours, paint cells at the full paint value', () => {
    const png = readFileSync(path);
    const width = png.readUInt32BE(16);
    const height = png.readUInt32BE(20);
    expect([width, height, png[24], png[25]]).toEqual([PALETTE.columns * PALETTE.cellPx, PALETTE.rows * PALETTE.cellPx, 8, 2]);
    /** @type {Buffer[]} */
    const idat = [];
    for (let o = 8; o < png.length; ) {
      const len = png.readUInt32BE(o);
      if (png.toString('latin1', o + 4, o + 8) === 'IDAT') idat.push(png.subarray(o + 8, o + 8 + len));
      o += 12 + len;
    }
    const raw = inflateSync(Buffer.concat(idat));
    const rowBytes = 1 + width * 3;
    const linear = (/** @type {number} */ c) => (c / 255 <= 0.04045 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4);
    expect(Object.keys(PALETTE.cells)).toHaveLength(PALETTE.columns * PALETTE.rows);
    for (const [name, { cell, hex }] of Object.entries(PALETTE.cells)) {
      const y = cell[1] * PALETTE.cellPx + PALETTE.cellPx / 2;
      const x = cell[0] * PALETTE.cellPx + PALETTE.cellPx / 2;
      expect(raw[y * rowBytes], 'PNG rows use filter 0').toBe(0);
      const o = y * rowBytes + 1 + x * 3;
      const rgb = [raw[o], raw[o + 1], raw[o + 2]];
      expect(rgb.map((c) => c.toString(16).padStart(2, '0')).join(''), name).toBe(hex);
      if (cell[1] === PALETTE.paintRow) expect(Math.max(...rgb.map(linear)), name).toBeCloseTo(PAINT_VALUE_REF, 2);
    }
  });
});

describe.each(built.map((v) => [v.file, v]))('vehicle model %s', (_, variant) => {
  const { key, cap, wheelCap } = variant;
  const spec = MANIFEST.models[key];
  const family = MANIFEST.families[spec.family];
  const glb = readGlb(join(PUBLIC, MANIFEST.dir, variant.file));
  const meshes = meshNodes(glb);
  const byName = new Map(meshes.map((m) => [m.name, m]));
  const body = byName.get('body');
  const wheels = family.wheelNodes.map((n) => byName.get(n));

  it('uses no extension, image or texture, one material, and triangles with normals and UVs', () => {
    const j = glb.json;
    expect(j.extensionsUsed ?? []).toEqual([]);
    expect(j.extensionsRequired ?? []).toEqual([]);
    expect([j.images ?? [], j.textures ?? [], j.samplers ?? []]).toEqual([[], [], []]);
    expect((j.materials ?? []).length).toBeLessThanOrEqual(1);
    for (const mesh of j.meshes) {
      for (const prim of mesh.primitives) {
        expect(prim.mode ?? 4).toBe(4);
        expect(Object.keys(prim.attributes).sort()).toEqual(['NORMAL', 'POSITION', 'TEXCOORD_0']);
        expect(prim.extensions).toBeUndefined();
      }
    }
  });

  it('has exactly the body, wheel and anchor nodes of its family, translation only', () => {
    const names = glb.json.nodes.map((n) => n.name).sort();
    expect(names).toEqual(['body', ...family.wheelNodes, ...family.anchors].sort());
    for (const node of glb.json.nodes) {
      expect(node.rotation ?? [0, 0, 0, 1], node.name).toEqual([0, 0, 0, 1]);
      expect(node.scale ?? [1, 1, 1], node.name).toEqual([1, 1, 1]);
      expect([node.matrix, node.children], node.name).toEqual([undefined, undefined]);
    }
    for (const name of family.anchors) expect(byName.has(name), `${name} has no mesh`).toBe(false);
    expect(glb.json.meshes.every((m) => m.primitives.length === 1)).toBe(true);
  });

  it('stands on the ground, centred, at its declared size (front +Z, left +X)', () => {
    const box = bounds(meshes.flatMap((m) => m.positions));
    const [w, h, l] = spec.size;
    expect(Math.abs(box.min[1])).toBeLessThanOrEqual(0.005);
    expect(Math.abs(box.centre[0])).toBeLessThanOrEqual(0.01 * w);
    expect(Math.abs(box.centre[2])).toBeLessThanOrEqual(0.01 * l);
    expect(Math.abs(box.size[0] / w - 1), 'width on X').toBeLessThanOrEqual(0.05);
    expect(Math.abs(box.size[2] / l - 1), 'length on Z').toBeLessThanOrEqual(0.05);
    expect(Math.abs(box.size[1] / h - 1), 'height on Y').toBeLessThanOrEqual(0.08);
  });

  it('keeps the body within its triangle cap, every triangle in one palette cell', () => {
    expect(body).toBeDefined();
    expect(body?.triangles.length).toBeLessThanOrEqual(cap);
    for (const m of meshes) expect(m.triangles.filter((t) => t.cell === null).length, `${m.name} off-cell triangles`).toBe(0);
  });

  it('has unit normals that never face away from their triangle', () => {
    for (const m of meshes) {
      let away = 0;
      for (const t of m.triangles) {
        for (const n of t.n) expect(Math.abs(Math.hypot(n[0], n[1], n[2]) - 1), `${m.name} normal length`).toBeLessThanOrEqual(1e-3);
        const [a, b, c] = t.p;
        const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
        const w = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
        const face = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
        if (Math.hypot(face[0], face[1], face[2]) < 1e-8) continue;
        const mean = [0, 1, 2].map((i) => t.n[0][i] + t.n[1][i] + t.n[2][i]);
        if (face[0] * mean[0] + face[1] * mean[1] + face[2] * mean[2] < 0) away += 1;
      }
      expect(away, `${m.name} triangles whose normals face away`).toBe(0);
    }
  });

  it(spec.paintable ? 'has paint-row triangles on the body only' : 'has no paint-row triangles', () => {
    const paint = (body?.triangles ?? []).filter((t) => isPaint(t.cell)).length;
    if (spec.paintable) expect(paint).toBeGreaterThan(0);
    else expect(paint).toBe(0);
    for (const w of wheels) expect(w?.triangles.some((t) => isPaint(t.cell)), w?.name).toBe(false);
  });

  it.skipIf(!family.lamps)('has headlamps at the front and tail lamps at the rear', () => {
    const tris = meshes.flatMap((m) => m.triangles);
    const head = meanZ(tris, 'headlamp');
    const tail = meanZ(tris, 'tail-lamp');
    expect(head).toBeGreaterThan(0);
    expect(tail).toBeLessThan(0);
  });

  it.skipIf(family.wheelNodes.length === 0)('has canonical wheels on their axles, touching the ground', () => {
    const kind = MANIFEST.wheels[/** @type {string} */ (spec.wheel)];
    expect(kind).toBeDefined();
    for (const [i, name] of family.wheelNodes.entries()) {
      const w = wheels[i];
      expect(w, name).toBeDefined();
      if (!w) continue;
      const local = bounds(w.local);
      expect(w.triangles.length, name).toBeLessThanOrEqual(wheelCap);
      expect(w.positions.length, `${name} matches the first wheel`).toBe(wheels[0]?.positions.length);
      expect(local.size[1] / 2, `${name} radius`).toBeCloseTo(kind.radius, 2);
      expect(local.size[0], `${name} width`).toBeCloseTo(kind.width, 2);
      expect(Math.abs(local.centre[1]) + Math.abs(local.centre[2]), `${name} centred on its axle`).toBeLessThanOrEqual(0.005);
      expect(w.at[1], `${name} axle height`).toBeCloseTo(kind.radius, 3);
      if (name.includes('front')) expect(w.at[2], name).toBeGreaterThan(0);
      else expect(w.at[2], name).toBeLessThan(0);
      if (name.endsWith('-left')) expect(w.at[0], name).toBeGreaterThan(0);
      else if (name.endsWith('-right')) expect(w.at[0], name).toBeLessThan(0);
      else expect(Math.abs(w.at[0]), name).toBeLessThanOrEqual(0.02);
    }
  });

  it.skipIf(family.anchors.length === 0)('has rider seat and pillion anchors above the body centre line', () => {
    const node = (/** @type {string} */ n) => glb.json.nodes.find((x) => x.name === n);
    const seat = node('seat')?.translation ?? [NaN, NaN, NaN];
    const pillion = node('pillion')?.translation ?? [NaN, NaN, NaN];
    const half = spec.size[2] / 2;
    for (const p of [seat, pillion]) {
      expect(Math.abs(p[0])).toBeLessThanOrEqual(0.01);
      expect(p[1]).toBeGreaterThan(0.5);
      expect(p[1]).toBeLessThan(1.1);
      expect(Math.abs(p[2])).toBeLessThan(half);
    }
    expect(seat[2]).toBeGreaterThan(pillion[2]);
  });
});

describe.each(pairs)('vehicle model %s, near and far', (key) => {
  const spec = MANIFEST.models[key];
  const near = readGlb(join(PUBLIC, MANIFEST.dir, `${key}.glb`));
  const far = readGlb(join(PUBLIC, MANIFEST.dir, `${key}.far.glb`));
  /** @type {(glb: Glb) => Map<string, number[]>} */
  const nodes = (glb) => new Map(glb.json.nodes.map((n) => [n.name, n.translation ?? [0, 0, 0]]));

  it('have the same nodes, with wheel pivots and rider anchors within 1 mm', () => {
    const a = nodes(near);
    const b = nodes(far);
    expect([...b.keys()].sort()).toEqual([...a.keys()].sort());
    for (const [name, at] of a) {
      if (name === 'body') continue;
      const other = b.get(name) ?? [];
      for (let i = 0; i < 3; i += 1) expect(Math.abs(at[i] - other[i]), `${name} axis ${i}`).toBeLessThanOrEqual(0.001);
    }
  });

  it('have the same size within 2 %', () => {
    const a = bounds(meshNodes(near).flatMap((m) => m.positions));
    const b = bounds(meshNodes(far).flatMap((m) => m.positions));
    for (let i = 0; i < 3; i += 1) expect(Math.abs(a.size[i] - b.size[i]) / spec.size[i], `axis ${i}`).toBeLessThanOrEqual(0.02);
  });
});
