/**
 * Street furniture as one `InstancedMesh` per prop kind. Each kind has a primitive shape built in
 * code (local +X along the prop heading, the travel direction of the nearside lanes, so local −Z
 * faces the carriageway), sized to the collider the sim gives that kind, so the layer works with
 * no model files. When the kit names a GLB for a kind, it is loaded through `loadModel` and
 * replaces the primitive once it arrives; a failed load keeps the primitive and logs the error. A
 * kit entry carries the yaw that turns the model's own axes into that local frame.
 *
 * Scenery never casts shadows; it only receives them.
 */

import { Box3, Color, InstancedMesh, Matrix4, MeshLambertMaterial, Object3D, Vector3 } from 'three';
import { loadModel } from '../assets.js';
import { headingToYaw } from '../math.js';
import { TriangleSoup } from '../triangle-soup.js';

/** @typedef {import('../../contracts/map.js').Prop} Prop */
/** @typedef {import('three').Material} Material */
/** @typedef {import('three').Group} Group */
/** @typedef {import('three').BufferGeometry} BufferGeometry */
/** @typedef {[number, number]} Vec2 */
/** @typedef {Prop['kind'] | 'awning'} PropModelKey */

/**
 * A model for one prop kind.
 * @typedef {object} PropModel
 * @property {string} path GLB path relative to `public/`.
 * @property {number} yawOffset Yaw added to every instance, radians: turns the model's own front
 *   onto the prop's local frame (for a lamp, its arm onto local −Z).
 */

/**
 * One instance: ground position, yaw, scale and an instance tint.
 * @typedef {object} PropInstance
 * @property {number} x X.
 * @property {number} y Base height.
 * @property {number} z Z.
 * @property {number} yaw Yaw.
 * @property {[number, number, number]} scale Scale along local X, Y, Z.
 * @property {number} tint Instance colour (multiplies the vertex colours).
 */

/** Every prop kind of the map contract, in a fixed build order. */
export const PROP_KINDS = /** @type {const} */ ([
  'tree',
  'lamp',
  'power-pole',
  'cabinet',
  'bus-stop',
  'parked-motorbikes',
  'bin',
  'stall',
]);

/** Height a loaded model is scaled to, per key (design; primitives use the same sizes). */
export const PROP_HEIGHT_M = Object.freeze({
  tree: 7,
  lamp: 9,
  'power-pole': 8.5,
  cabinet: 1.4,
  'bus-stop': 2.6,
  'parked-motorbikes': 1.1,
  bin: 1,
  stall: 2.2,
  awning: 0.5,
});

/** Lamp head position on the primitive lamp, local `[x, y, z]` (the arm reaches along −Z, over the road). */
export const LAMP_HEAD = Object.freeze([0, 8.85, -1.6]);
/** Cable attachment points on a power pole, local `[x, y, z]` (crossarm across the heading). */
export const POLE_ATTACH = Object.freeze([
  [0, 7.6, -0.7],
  [0, 7.6, 0.7],
  [0, 6.1, -0.15],
  [0, 6, 0.15],
]);

/** Parked motorbike body colours (design). */
const BIKE_COLORS = Object.freeze([0xb3122e, 0x1d1d1d, 0xe6e6e6, 0x1f4fa0, 0x8a8f96]);
const ORIGIN = Object.freeze({ x: 0, z: 0 });

/**
 * Regular octagon ring around a local point.
 * @param {number} x Centre X.
 * @param {number} z Centre Z.
 * @param {number} r Radius.
 * @returns {Vec2[]} Ring.
 */
function octagon(x, z, r) {
  return Array.from({ length: 8 }, (_, i) => {
    const t = ((i + 0.5) / 8) * Math.PI * 2;
    return /** @type {Vec2} */ ([x + Math.cos(t) * r, z + Math.sin(t) * r]);
  });
}

/**
 * Primitive shape of a prop kind in its local frame, vertex-coloured.
 * @param {PropModelKey} kind Kind.
 * @returns {TriangleSoup} Shape.
 */
export function primitiveShape(kind) {
  const s = new TriangleSoup();
  /**
   * @param {number} color Colour.
   * @param {[number, number, number]} c Centre.
   * @param {[number, number, number]} size Size.
   */
  const box = (color, c, size) => {
    s.setColor(color).addBox(ORIGIN, 0, c, size);
  };
  switch (kind) {
    case 'tree':
      s.setColor(0x5b4330).addPrismBetween(octagon(0, 0, 0.18), 0, 3.4);
      s.setColor(0x3f7a2e).addPrismBetween(octagon(0, 0, 2.2), 3.2, 4.6);
      s.setColor(0x4a8a35).addPrismBetween(octagon(0.2, -0.1, 2.8), 4.6, 6);
      s.setColor(0x3c7330).addPrismBetween(octagon(-0.1, 0.1, 1.7), 6, 7);
      break;
    case 'lamp':
      s.setColor(0x7d8287).addPrismBetween(octagon(0, 0, 0.11), 0, 9);
      box(0x7d8287, [0, 8.95, LAMP_HEAD[2] / 2], [0.08, 0.08, -LAMP_HEAD[2]]);
      box(0xd9d4c3, [LAMP_HEAD[0], LAMP_HEAD[1], LAMP_HEAD[2]], [0.3, 0.15, 0.6]);
      break;
    case 'power-pole':
      box(0xb9b5ad, [0, 4.25, 0], [0.3, 8.5, 0.3]);
      box(0x6e6a63, [0, 7.6, 0], [0.12, 0.12, 1.8]);
      box(0x6e6a63, [0, 6.05, 0], [0.12, 0.1, 0.6]);
      box(0x2a2a2a, [0.25, 5.2, 0], [0.3, 0.5, 0.4]);
      break;
    case 'cabinet':
      box(0x9aa39b, [0, 0.05, 0], [0.9, 0.1, 0.6]);
      box(0x8a9a8c, [0, 0.75, 0], [0.8, 1.3, 0.5]);
      break;
    case 'bus-stop':
      // Inside the 4 × 1.2 m collider footprint except the roof's overhang.
      box(0x1f5fa8, [0, 2.5, 0], [4.2, 0.1, 1.5]);
      box(0x8a8d90, [-1.8, 1.25, -0.5], [0.08, 2.5, 0.08]);
      box(0x8a8d90, [1.8, 1.25, -0.5], [0.08, 2.5, 0.08]);
      box(0xc8d4dc, [0, 1.3, -0.56], [3.8, 1.6, 0.04]);
      box(0x5a5f64, [0, 0.45, -0.45], [3, 0.08, 0.4]);
      box(0x1f5fa8, [2.3, 1.8, 0.5], [0.04, 0.6, 0.5]);
      box(0x8a8d90, [2.3, 1, 0.5], [0.06, 2, 0.06]);
      break;
    case 'parked-motorbikes':
      for (let i = 0; i < 5; i += 1) {
        const x = -1.6 + i * 0.8;
        const color = BIKE_COLORS[i % BIKE_COLORS.length];
        box(color, [x, 0.6, -0.05], [0.3, 0.45, 1.25]);
        box(0x161616, [x, 0.88, -0.15], [0.28, 0.1, 0.6]);
        box(0x161616, [x, 0.3, -0.65], [0.1, 0.56, 0.56]);
        box(0x161616, [x, 0.3, 0.6], [0.1, 0.56, 0.56]);
        box(0x2b2b2b, [x, 1.05, 0.65], [0.62, 0.05, 0.05]);
      }
      break;
    case 'bin':
      box(0x2f7d3a, [0, 0.45, 0], [0.6, 0.9, 0.6]);
      box(0x24622d, [0, 0.95, 0], [0.64, 0.1, 0.64]);
      break;
    case 'stall':
      box(0xb8c2c8, [0, 0.5, 0], [1.8, 0.9, 1]);
      box(0x404040, [0, 1.5, 0], [0.05, 1.3, 0.05]);
      s.setColor(0xd8352a).addPrismBetween(octagon(0, 0, 1.2), 2.1, 2.2);
      break;
    case 'awning':
      // Unit width along X; projects 1.2 m along +Z and drops 0.5 m. Both faces drawn.
      for (const up of [1, -1]) {
        s.setColor(0xffffff).addQuad([-0.5, 0, 0], [0.5, 0, 0], [0.5, -0.5, 1.2], [-0.5, -0.5, 1.2], [0, up, up * 0.4]);
      }
      s.setColor(0xffffff).addQuad([-0.5, -0.5, 1.2], [0.5, -0.5, 1.2], [0.5, -0.75, 1.2], [-0.5, -0.75, 1.2], [0, 0, 1]);
      break;
    default:
      throw new RangeError(`Unknown prop kind ${String(kind)}`);
  }
  return s;
}

/**
 * Instance matrix of one placement.
 * @param {PropInstance} p Placement.
 * @param {Matrix4} out Target.
 * @returns {Matrix4} `out`.
 */
function placementMatrix(p, out) {
  const o = new Object3D();
  o.position.set(p.x, p.y, p.z);
  o.rotation.y = p.yaw;
  o.scale.set(...p.scale);
  o.updateMatrix();
  return out.copy(o.matrix);
}

/**
 * Instances of map props of one kind.
 * @param {Prop[]} props Props of that kind.
 * @param {(i: number) => number} scaleOf Uniform scale per prop index.
 * @param {(i: number) => number} tintOf Tint per prop index.
 * @returns {PropInstance[]} Instances.
 */
export function propInstances(props, scaleOf, tintOf) {
  return props.map((p, i) => {
    const k = scaleOf(i);
    return { x: p.pos.x, y: 0, z: p.pos.z, yaw: headingToYaw(p.heading), scale: [k, k, k], tint: tintOf(i) };
  });
}

/**
 * One instanced layer: a primitive mesh now, and the kit's model meshes once loaded.
 * @typedef {object} PropLayer
 * @property {import('three').Mesh[]} meshes Current meshes of the layer.
 * @property {() => void} dispose Free what the layer owns (not the shared loaded models).
 */

/**
 * A Lambert copy of a model material, keeping its colour, texture and transparency.
 * @param {Material} source Material of a loaded model.
 * @returns {MeshLambertMaterial} Copy.
 */
function lambertCopy(source) {
  const s = /** @type {import('three').MeshStandardMaterial} */ (source);
  const copy = new MeshLambertMaterial({
    ...(s.color ? { color: s.color } : {}),
    map: s.map ?? null,
    vertexColors: s.vertexColors,
    transparent: s.transparent,
    opacity: s.opacity,
    alphaTest: s.alphaTest,
    side: s.side,
  });
  copy.name = s.name;
  return copy;
}

/**
 * One mesh part of a loaded prop model, fitted to the prop's local frame.
 * @typedef {object} ModelPart
 * @property {BufferGeometry} geometry Part geometry (owned by the shared model).
 * @property {Material | Material[]} material Part material (owned by the shared model).
 * @property {Matrix4} local Part placement in the prop frame: the kit yaw, the fit to
 *   `PROP_HEIGHT_M`, the base on the ground and the part's own transform.
 */

/**
 * The mesh parts of a loaded model, scaled to the kind's height with their base centre at the
 * origin and turned by the kit yaw.
 * @param {{scene: import('three').Object3D}} gltf Loaded model.
 * @param {PropModelKey} key Kind key.
 * @param {PropModel} model Kit entry.
 * @returns {ModelPart[]} Parts, at least one.
 */
function modelParts(gltf, key, model) {
  const scene = gltf.scene;
  scene.updateMatrixWorld(true);
  const box = new Box3().setFromObject(scene);
  const size = box.getSize(new Vector3());
  if (!(size.y > 0)) throw new Error(`${model.path} has no height`);
  const k = PROP_HEIGHT_M[key] / size.y;
  const centre = box.getCenter(new Vector3());
  const fit = new Matrix4()
    .makeRotationY(model.yawOffset)
    .multiply(new Matrix4().makeScale(k, k, k))
    .multiply(new Matrix4().makeTranslation(-centre.x, -box.min.y, -centre.z));
  /** @type {ModelPart[]} */
  const parts = [];
  scene.traverse((o) => {
    const part = /** @type {import('three').Mesh} */ (o);
    if (!part.isMesh) return;
    parts.push({ geometry: part.geometry, material: part.material, local: new Matrix4().multiplyMatrices(fit, part.matrixWorld) });
  });
  if (parts.length === 0) throw new Error(`${model.path} has no mesh`);
  return parts;
}

/**
 * Lambert copies of model materials, one per source, owned by whoever holds the map.
 * @param {boolean} lambert Whether to copy at all.
 * @returns {{drawn: (source: Material) => Material, dispose: () => void}} Mapper and its free.
 */
function drawnMaterials(lambert) {
  /** @type {Map<Material, MeshLambertMaterial>} */
  const copies = new Map();
  return {
    drawn(source) {
      if (!lambert) return source;
      let copy = copies.get(source);
      if (!copy) {
        copy = lambertCopy(source);
        copies.set(source, copy);
      }
      return copy;
    },
    dispose() {
      for (const copy of copies.values()) copy.dispose();
      copies.clear();
    },
  };
}

/**
 * Builds one instanced layer into `group`.
 * @param {Group} group Parent.
 * @param {PropModelKey} key Kind key.
 * @param {PropInstance[]} instances Placements.
 * @param {Material} material Shared vertex-coloured material of the primitives.
 * @param {PropModel | undefined} model Model of the kind, or undefined for the primitive only.
 * @param {{lambert?: boolean}} [options] `lambert`: the model is drawn with Lambert copies of its
 *   materials (the low-cost path); false by default.
 * @returns {PropLayer} Layer.
 */
export function buildPropLayer(group, key, instances, material, model, { lambert = false } = {}) {
  const geometry = /** @type {BufferGeometry} */ (primitiveShape(key).toGeometry());
  const mesh = new InstancedMesh(geometry, material, instances.length);
  mesh.name = `scenery-prop-${key}`;
  mesh.castShadow = false;
  mesh.receiveShadow = true;
  const m = new Matrix4();
  const color = new Color();
  instances.forEach((p, i) => {
    mesh.setMatrixAt(i, placementMatrix(p, m));
    mesh.setColorAt(i, color.setHex(p.tint));
  });
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  mesh.computeBoundingSphere();
  group.add(mesh);

  /** @type {import('three').Mesh[]} */
  const meshes = [mesh];
  let disposed = false;
  /** @type {InstancedMesh[]} */
  const loaded = [];
  // Lambert copies the layer owns, by source.
  const copies = drawnMaterials(lambert);
  const drawn = copies.drawn;

  if (model) {
    loadModel(model.path)
      .then((gltf) => {
        if (disposed) return;
        for (const part of modelParts(gltf, key, model)) {
          const material = Array.isArray(part.material) ? part.material.map(drawn) : drawn(part.material);
          const inst = new InstancedMesh(part.geometry, material, instances.length);
          inst.name = `scenery-prop-${key}-model`;
          inst.castShadow = false;
          inst.receiveShadow = true;
          instances.forEach((p, i) => inst.setMatrixAt(i, placementMatrix(p, m).multiply(part.local)));
          inst.instanceMatrix.needsUpdate = true;
          inst.computeBoundingSphere();
          loaded.push(inst);
        }
        group.remove(mesh);
        geometry.dispose();
        meshes.length = 0;
        for (const inst of loaded) {
          group.add(inst);
          meshes.push(inst);
        }
      })
      .catch((err) => {
        console.error(`Prop model ${key}: ${err instanceof Error ? err.message : String(err)}`);
      });
  }

  return {
    meshes,
    dispose() {
      disposed = true;
      geometry.dispose();
      mesh.dispose();
      for (const inst of loaded) inst.dispose();
      copies.dispose();
    },
  };
}

/**
 * One pooled instanced layer of an endless map: a fixed number of slots shared by every loaded
 * chunk. A chunk takes slots for its props and gives them back on unload; a free slot holds a
 * zero-scale matrix, so it draws nothing. The layer grows (reallocating its meshes) when the slots
 * run out, so a chunk never loses props. Its meshes are never frustum-culled: their instances
 * spread over the whole window and change as chunks come and go.
 * @typedef {object} PropPool
 * @property {(instances: PropInstance[]) => number[]} alloc Takes one slot per instance and fills it.
 * @property {(slots: number[]) => void} free Gives slots back.
 * @property {() => import('three').InstancedMesh[]} meshes Current meshes (the primitive, or the
 *   model parts once loaded).
 * @property {() => {capacity: number, live: number, free: number}} stats Slot counts.
 * @property {() => void} dispose Free what the pool owns (not the shared loaded models).
 */

const ZERO_MATRIX = Object.freeze(new Matrix4().makeScale(0, 0, 0));

/**
 * Builds one pooled instanced layer into `group`.
 * @param {Group} group Parent.
 * @param {PropModelKey} key Kind key.
 * @param {Material} material Shared vertex-coloured material of the primitives.
 * @param {PropModel | undefined} model Model of the kind, or undefined for the primitive only.
 * @param {{lambert?: boolean, capacity?: number}} [options] `lambert` as in `buildPropLayer`;
 *   `capacity`: slots to start with (at least 1).
 * @returns {PropPool} Pool.
 */
export function createPropPool(group, key, material, model, { lambert = false, capacity = 64 } = {}) {
  let cap = Math.max(1, Math.ceil(capacity));
  /** Placement of every slot (zero for a free one), 16 floats each. */
  let placements = new Float32Array(cap * 16);
  /** Tint of every slot, 3 floats each. */
  let tints = new Float32Array(cap * 3);
  /** Slots in use or freed: the high-water mark, which is the drawn count. */
  let count = 0;
  /** @type {number[]} */
  const freeSlots = [];
  const primitive = /** @type {BufferGeometry} */ (primitiveShape(key).toGeometry());
  /** @type {{geometry: BufferGeometry, material: Material | Material[], local: Matrix4 | null, tinted: boolean, mesh: InstancedMesh}[]} */
  let layers = [];
  const copies = drawnMaterials(lambert);
  let disposed = false;
  const m = new Matrix4();
  const out = new Matrix4();
  const color = new Color();

  /**
   * A layer mesh of the current capacity, holding the current slots.
   * @param {BufferGeometry} geometry Geometry.
   * @param {Material | Material[]} mat Material.
   * @param {Matrix4 | null} local Part placement, or null for the primitive.
   * @param {boolean} tinted Whether the slots carry their tint (the primitive only, as in `buildPropLayer`).
   * @returns {InstancedMesh} Mesh.
   */
  const makeMesh = (geometry, mat, local, tinted) => {
    const mesh = new InstancedMesh(geometry, mat, cap);
    mesh.name = local ? `scenery-prop-${key}-model` : `scenery-prop-${key}`;
    mesh.castShadow = false;
    mesh.receiveShadow = true;
    mesh.frustumCulled = false;
    if (tinted) mesh.setColorAt(0, color.setHex(0xffffff));
    for (let slot = 0; slot < count; slot += 1) writeSlot(mesh, slot, local, tinted);
    mesh.count = count;
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    group.add(mesh);
    return mesh;
  };

  /**
   * Writes one slot into one mesh.
   * @param {InstancedMesh} mesh Mesh.
   * @param {number} slot Slot.
   * @param {Matrix4 | null} local Part placement, or null.
   * @param {boolean} tinted Whether to write the tint.
   */
  function writeSlot(mesh, slot, local, tinted) {
    m.fromArray(placements, slot * 16);
    mesh.setMatrixAt(slot, local ? out.multiplyMatrices(m, local) : m);
    if (tinted) mesh.setColorAt(slot, color.fromArray(tints, slot * 3));
  }

  /**
   * Sets the meshes' drawn count and marks only the changed slots for upload: the renderer then
   * sends that range instead of the whole pool (it clears the ranges after each upload).
   * @param {number[]} slots Slots changed.
   */
  const touch = (slots) => {
    if (slots.length === 0) return;
    const lo = Math.min(...slots);
    const n = Math.max(...slots) - lo + 1;
    for (const l of layers) {
      l.mesh.count = count;
      l.mesh.instanceMatrix.addUpdateRange(lo * 16, n * 16);
      l.mesh.instanceMatrix.needsUpdate = true;
      if (l.mesh.instanceColor) {
        l.mesh.instanceColor.addUpdateRange(lo * 3, n * 3);
        l.mesh.instanceColor.needsUpdate = true;
      }
    }
  };

  /**
   * Reallocates every mesh with at least `needed` slots.
   * @param {number} needed Slots needed.
   */
  const grow = (needed) => {
    const next = Math.max(needed, cap * 2);
    const p = new Float32Array(next * 16);
    p.set(placements);
    const t = new Float32Array(next * 3);
    t.set(tints);
    placements = p;
    tints = t;
    cap = next;
    layers = layers.map((l) => {
      group.remove(l.mesh);
      l.mesh.dispose();
      return { ...l, mesh: makeMesh(l.geometry, l.material, l.local, l.tinted) };
    });
  };

  layers.push({ geometry: primitive, material, local: null, tinted: true, mesh: makeMesh(primitive, material, null, true) });

  if (model) {
    loadModel(model.path)
      .then((gltf) => {
        if (disposed) return;
        const parts = modelParts(gltf, key, model).map((part) => {
          const mat = Array.isArray(part.material) ? part.material.map(copies.drawn) : copies.drawn(part.material);
          return { geometry: part.geometry, material: mat, local: part.local, tinted: false, mesh: makeMesh(part.geometry, mat, part.local, false) };
        });
        for (const l of layers) {
          group.remove(l.mesh);
          l.mesh.dispose();
        }
        primitive.dispose();
        layers = parts;
      })
      .catch((err) => {
        console.error(`Prop model ${key}: ${err instanceof Error ? err.message : String(err)}`);
      });
  }

  return {
    alloc(instances) {
      if (disposed) throw new Error('Prop pool used after dispose');
      /** @type {number[]} */
      const slots = [];
      const fresh = Math.max(0, instances.length - freeSlots.length);
      if (count + fresh > cap) grow(count + fresh);
      for (const inst of instances) {
        const slot = freeSlots.pop() ?? count++;
        placementMatrix(inst, m).toArray(placements, slot * 16);
        color.setHex(inst.tint).toArray(tints, slot * 3);
        for (const l of layers) writeSlot(l.mesh, slot, l.local, l.tinted);
        slots.push(slot);
      }
      touch(slots);
      return slots;
    },
    free(slots) {
      if (disposed) return;
      for (const slot of slots) {
        if (!(slot >= 0 && slot < count) || freeSlots.includes(slot)) throw new RangeError(`Prop slot ${slot} is not in use`);
        ZERO_MATRIX.toArray(placements, slot * 16);
        for (const l of layers) l.mesh.setMatrixAt(slot, ZERO_MATRIX);
        freeSlots.push(slot);
      }
      touch(slots);
    },
    meshes: () => layers.map((l) => l.mesh),
    stats: () => ({ capacity: cap, live: count - freeSlots.length, free: freeSlots.length }),
    dispose() {
      if (disposed) return;
      disposed = true;
      for (const l of layers) {
        group.remove(l.mesh);
        l.mesh.dispose();
      }
      layers = [];
      primitive.dispose();
      copies.dispose();
    },
  };
}
