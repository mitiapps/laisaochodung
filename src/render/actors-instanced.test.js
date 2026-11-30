import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { InstancedMesh, Matrix4, Quaternion, ShaderLib, Texture, Vector3 } from 'three';
import map from '../../tests/fixtures/map-minimal.json' with { type: 'json' };
import frames from '../../tests/fixtures/frames-straight.json' with { type: 'json' };
import trafficParams from '../generated/traffic-params.json' with { type: 'json' };
import { ACTOR_LIGHTS, NO_VIOLATIONS } from '../contracts/index.js';
import { DETAIL_HYSTERESIS, DETAIL_SLOTS, FADE_S, carLampPositions, createActorViews } from './actors.js';
import { createGltfLoader } from './assets.js';
import { blinkOn } from './math.js';
import { bakeFallenRider, bakePose, bakeRider, CHARACTER_HEIGHT_M } from './rider-bake.js';
import { BUS_SIZE, buildBus } from './vehicles/bus.js';
import { CAR_BODIES, PASSENGER_SHARE, RIDERS, SWAP_BODIES, resolveLook } from './vehicles/index.js';
import { KEEP_PAINT, lookRgb, patchFragment, patchVertex, shadeTexel } from './vehicles/look-material.js';
import { BIKE_WHEELS, CAR_WHEELS } from './vehicles/model-config.js';
import { modelParts } from './vehicles/model-parts.js';
import { MOTORBIKE_TYPES, buildMotorbike } from './vehicles/motorbike.js';
import { PAINT_ACCENT, PAINT_BODY, triangles, unitWheel } from './vehicles/procedural.js';

/** @typedef {import('../contracts/map.js').GameMap} GameMap */
/** @typedef {import('../contracts/telemetry.js').Frame} Frame */
/** @typedef {import('../contracts/telemetry.js').ActorPose} ActorPose */
/** @typedef {import('three/addons/loaders/GLTFLoader.js').GLTF} GLTF */

const PUBLIC = fileURLToPath(new URL('../../public/', import.meta.url));
const base = /** @type {Frame} */ (/** @type {unknown} */ (frames[0]));

/** Fixture map sized for the stress test (120 agents plus the scripted actors). */
const fixture = /** @type {GameMap} */ (
  /** @type {unknown} */ ({ ...map, traffic: { maxAgents: 130 } })
);

/**
 * A shipped GLB as an ArrayBuffer without its external texture, which Node cannot decode; the
 * geometry, skins and clips are the shipped ones.
 * @param {string} path Path relative to `public/`.
 * @returns {ArrayBuffer} GLB.
 */
function glbWithoutTexture(path) {
  const buf = readFileSync(PUBLIC + path);
  const jsonLength = buf.readUInt32LE(12);
  const json = JSON.parse(buf.subarray(20, 20 + jsonLength).toString('utf8'));
  delete json.images;
  delete json.textures;
  delete json.samplers;
  for (const m of json.materials ?? []) delete m.pbrMetallicRoughness?.baseColorTexture;
  let text = JSON.stringify(json);
  while (text.length % 4) text += ' ';
  const head = Buffer.from(text, 'utf8');
  const rest = buf.subarray(20 + jsonLength);
  const out = Buffer.alloc(20 + head.length + rest.length);
  buf.copy(out, 0, 0, 12);
  out.writeUInt32LE(out.length, 8);
  out.writeUInt32LE(head.length, 12);
  out.writeUInt32LE(0x4e4f534a, 16);
  head.copy(out, 20);
  rest.copy(out, 20 + head.length);
  return out.buffer.slice(out.byteOffset, out.byteOffset + out.length);
}

/** @type {Map<string, Promise<GLTF>>} */
const cache = new Map();
/** @type {Promise<unknown>[]} */
let pending = [];

/**
 * Loads a shipped GLB from disk (once per path).
 * @param {string} path Path relative to `public/`.
 * @returns {Promise<GLTF>} Model.
 */
function loadFile(path) {
  let p = cache.get(path);
  if (!p) {
    p = createGltfLoader().parseAsync(glbWithoutTexture(path), '');
    cache.set(path, p);
  }
  pending.push(p);
  return p;
}

/** File loaders for the actor views; colour maps are blank textures under Node. */
const assets = { loadModel: loadFile, loadTexture: () => Promise.resolve(new Texture()) };

/**
 * Waits until every requested model is loaded and its handlers ran.
 * @returns {Promise<void>} Settled.
 */
async function settle() {
  while (pending.length > 0) {
    const batch = pending;
    pending = [];
    await Promise.allSettled(batch);
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
}

/**
 * Traffic pose.
 * @param {string} id Id.
 * @param {string} model Model key.
 * @param {number} x Position.
 * @param {Partial<ActorPose>} [over] Overrides.
 * @returns {ActorPose} Pose.
 */
function agent(id, model, x, over = {}) {
  const spec = /** @type {Record<string, {kind: 'car' | 'motorbike', lengthM: number, widthM: number}>} */ (trafficParams.models)[model];
  return {
    id,
    kind: spec.kind,
    pos: { x, z: 1.75 },
    heading: 0,
    speed: 5,
    active: true,
    model,
    variant: 0,
    lengthM: spec.lengthM,
    widthM: spec.widthM,
    lights: ACTOR_LIGHTS.off,
    state: 'moving',
    violations: NO_VIOLATIONS,
    ...over,
  };
}

/**
 * Frame with the given poses only.
 * @param {number} tick Tick.
 * @param {ActorPose[]} actors Poses.
 * @param {number} [t] Frame time.
 * @returns {Frame} Frame.
 */
const frameWith = (tick, actors, t = tick / 60) => ({ ...base, tick, t, events: [], actors });

/**
 * Visible instanced meshes of a view.
 * @param {import('three').Group} group Actor group.
 * @returns {InstancedMesh[]} Meshes.
 */
function drawn(group) {
  /** @type {InstancedMesh[]} */
  const out = [];
  group.traverse((o) => {
    if (o instanceof InstancedMesh && o.visible && o.count > 0) out.push(o);
  });
  return out;
}

/**
 * A named instanced mesh.
 * @param {import('three').Group} group Actor group.
 * @param {string} name Name.
 * @returns {InstancedMesh} Mesh.
 */
function setNamed(group, name) {
  const mesh = group.getObjectByName(name);
  if (!(mesh instanceof InstancedMesh)) throw new Error(`no instanced mesh ${name}`);
  return mesh;
}

/**
 * The 120-agent stress mix of `osm-pasteur`'s shares, with varied variants and some lamps on.
 * @returns {ActorPose[]} Poses.
 */
function stressPoses() {
  const shares = [
    ['motorbike', 90],
    ['car', 14],
    ['taxi', 7],
    ['bus', 3],
    ['truck', 6],
  ];
  /** @type {ActorPose[]} */
  const out = [];
  for (const [model, n] of shares) {
    for (let i = 0; i < Number(n); i += 1) {
      const k = out.length;
      out.push(agent(`npc-${k}`, String(model), k * 6, { variant: k % 3, lights: k % 4 === 0 ? ACTOR_LIGHTS.brake : ACTOR_LIGHTS.off }));
    }
  }
  return out;
}

beforeAll(async () => {
  // Load every model once, so each test sees loaded geometry.
  const bodies = [...Object.values(CAR_BODIES), ...Object.values(SWAP_BODIES)];
  await Promise.all([...bodies.flatMap((b) => [loadFile(b.glb), loadFile(/** @type {string} */ (b.far))]), ...RIDERS.map(loadFile)]);
  pending = [];
});

afterEach(() => vi.restoreAllMocks());

describe('instanced traffic view', () => {
  it('draws 120 mixed agents with one draw call per model and part, within the call and triangle budgets', async () => {
    const errors = vi.spyOn(console, 'error');
    const requested = vi.fn(loadFile);
    const view = createActorViews(fixture, { ...assets, loadModel: requested });
    const poses = stressPoses();
    view.update(null, frameWith(1, poses), 1, true);
    await settle();
    view.update(null, frameWith(2, poses), 1, true);
    const meshes = drawn(view.group);
    const names = meshes.map((m) => m.name);
    expect(new Set(names).size).toBe(names.length);
    expect(meshes.length).toBeLessThanOrEqual(40);
    // With no detail slots every vehicle draws its far model, and no near file is fetched.
    expect(names.filter((n) => n.endsWith(':near'))).toEqual([]);
    const vehicleFiles = requested.mock.calls.map(([path]) => path).filter((path) => path.startsWith('models/vehicles/') && !path.includes('debris'));
    expect(vehicleFiles.length).toBeGreaterThan(0);
    expect(vehicleFiles.every((path) => path.endsWith('.far.glb'))).toBe(true);
    // Every agent is drawn: one body (vehicle model, ridden procedural bike, car body or bus) per pose.
    const bodies = meshes.filter((m) => /^(bike-body|bike|car|bus)(:|$)/.test(m.name)).reduce((n, m) => n + m.count, 0);
    expect(bodies).toBe(poses.length);
    // Car bodies are the loaded vehicle models, not the box-car stand-in.
    expect(meshes.filter((m) => m.name.startsWith('car:')).every((m) => triangles(m.geometry) > 500)).toBe(true);
    const tris = meshes.reduce((n, m) => n + m.count * triangles(m.geometry), 0);
    expect(tris).toBeLessThanOrEqual(250_000);
    // Loaded vehicle models replace the procedural bikes, with their riders in sets of their own.
    expect(meshes.filter((m) => m.name.startsWith('bike:'))).toEqual([]);
    expect(meshes.filter((m) => m.name.startsWith('bike-body:')).map((m) => m.name).sort()).toEqual(MOTORBIKE_TYPES.map((t) => `bike-body:${t}`).sort());
    // Every model draws its own wheels: four per car, truck and bus, two per motorbike, in one
    // shared set per wheel kind, and no generated stand-in wheel.
    const wheelSets = meshes.filter((m) => m.name.startsWith('wheel:'));
    expect(wheelSets.map((m) => m.name)).not.toContain('wheel:unit');
    expect(wheelSets.length).toBe(5);
    const bikesN = poses.filter((p) => p.kind === 'motorbike').length;
    expect(wheelSets.reduce((n, m) => n + m.count, 0)).toBe(2 * bikesN + 4 * (poses.length - bikesN));
    // Taxis wear their fleet liveries; other cars take paint variants on their paint texels.
    const taxi = setNamed(view.group, 'car:taxi');
    const lookA = /** @type {import('three').InstancedBufferAttribute} */ (taxi.geometry.getAttribute('lookA'));
    const liveries = poses.filter((p) => p.model === 'taxi').map((p) => lookRgb(resolveLook(p).paintA));
    expect(taxi.count).toBe(liveries.length);
    for (let i = 0; i < taxi.count; i += 1) {
      expect(liveries.some((c) => c.every((x, j) => Math.abs(x - [lookA.getX(i), lookA.getY(i), lookA.getZ(i)][j]) < 1e-6))).toBe(true);
    }
    expect(new Set(liveries.map((c) => c.join())).size).toBeGreaterThan(1);
    for (const m of meshes.filter((x) => x.name.startsWith('car:') || x.name.startsWith('bike-body:'))) {
      expect([...m.geometry.getAttribute('paint').array], m.name).toContain(PAINT_BODY);
    }
    const riders = meshes.filter((m) => m.name.startsWith('rider:') && m.name !== 'rider:fallen');
    expect(riders.length).toBeGreaterThan(0);
    expect(riders.every((m) => triangles(m.geometry) > 300)).toBe(true);
    expect(triangles(setNamed(view.group, 'bus').geometry)).not.toBe(triangles(buildBus().body));
    expect(meshes.filter((m) => m.name.startsWith('pillion:')).map((m) => m.name).sort()).toEqual(MOTORBIKE_TYPES.map((t) => `pillion:${t}`).sort());
    expect(setNamed(view.group, 'lamp:brake').count).toBeGreaterThan(0);
    expect(errors).not.toHaveBeenCalled();
    view.dispose();
  });

  it('draws the nearest vehicles with their near models, within the near triangle budget', async () => {
    const errors = vi.spyOn(console, 'error');
    const view = createActorViews(fixture, assets, { detailSlots: DETAIL_SLOTS });
    const poses = stressPoses();
    // The player at the far end of the line, next to the buses, trucks and cars: the costliest
    // vehicles take the near slots.
    const ego = { ...base.ego, pos: { ...base.ego.pos, x: poses.length * 6 } };
    const at = (/** @type {number} */ tick) => ({ ...frameWith(tick, poses), ego });
    view.update(null, at(1), 1, true);
    await settle();
    view.update(null, at(2), 1, true);
    const meshes = drawn(view.group);
    const names = meshes.map((m) => m.name);
    expect(new Set(names).size).toBe(names.length);
    const near = meshes.filter((m) => m.name.endsWith(':near'));
    const nearBodies = near.filter((m) => !m.name.startsWith('wheel:'));
    expect(nearBodies.reduce((n, m) => n + m.count, 0)).toBe(DETAIL_SLOTS);
    expect(nearBodies.length).toBeLessThanOrEqual(12);
    expect(near.filter((m) => m.name.startsWith('wheel:')).length).toBeLessThanOrEqual(5);
    expect(meshes.filter((m) => m.name.startsWith('wheel:') && !m.name.endsWith(':near')).length).toBeLessThanOrEqual(5);
    // The far-only stress mix draws 26 sets; the near level adds at most 12 body and 5 wheel sets.
    expect(meshes.length).toBeLessThanOrEqual(43);
    // Every agent still draws exactly one body, near or far.
    const bodies = meshes.filter((m) => /^(bike-body|bike|car|bus)(:|$)/.test(m.name)).reduce((n, m) => n + m.count, 0);
    expect(bodies).toBe(poses.length);
    const tris = meshes.reduce((n, m) => n + m.count * triangles(m.geometry), 0);
    expect(tris).toBeLessThanOrEqual(400_000);
    // A near model has more triangles than its far model.
    const nearCar = near.find((m) => m.name.startsWith('car:'));
    expect(nearCar).toBeDefined();
    const farName = /** @type {InstancedMesh} */ (nearCar).name.replace(/:near$/, '');
    const farCar = /** @type {InstancedMesh} */ (view.group.getObjectByName(farName));
    expect(triangles(/** @type {InstancedMesh} */ (nearCar).geometry)).toBeGreaterThan(triangles(farCar.geometry));
    // The player moves back along the line: the vehicles that drop to ranks just past the slots
    // keep their near models, so more than the slots are near, but never more than the
    // hysteresis allows, and the budget still holds.
    const back = { ...base.ego, pos: { ...base.ego.pos, x: 96 * 6 } };
    view.update(null, { ...frameWith(3, poses), ego: back }, 1, true);
    await settle();
    view.update(null, { ...frameWith(4, poses), ego: back }, 1, true);
    const after = drawn(view.group);
    const nearAfter = after.filter((m) => m.name.endsWith(':near') && !m.name.startsWith('wheel:')).reduce((n, m) => n + m.count, 0);
    expect(nearAfter).toBeGreaterThan(DETAIL_SLOTS);
    expect(nearAfter).toBeLessThanOrEqual(DETAIL_SLOTS + DETAIL_HYSTERESIS);
    expect(after.reduce((n, m) => n + m.count * triangles(m.geometry), 0)).toBeLessThanOrEqual(400_000);
    expect(after.length).toBeLessThanOrEqual(43);
    expect(errors).not.toHaveBeenCalled();
    view.dispose();
  });

  it('spins the wheels of a vehicle model with the distance travelled', async () => {
    const view = createActorViews(fixture, assets);
    const car = agent('npc-1', 'car', 10);
    view.update(null, frameWith(1, [car]), 1, true);
    await settle();
    /** @returns {number[]} The first wheel instance matrix. */
    const firstWheel = () => {
      const set = drawn(view.group).find((m) => m.name.startsWith('wheel:') && m.name !== 'wheel:unit');
      if (!set) throw new Error('no wheel set drawn');
      return [...set.instanceMatrix.array.slice(0, 16)];
    };
    view.update(null, frameWith(2, [car]), 1, true);
    const before = firstWheel();
    view.update(null, frameWith(3, [car]), 1, true);
    expect(firstWheel()).not.toEqual(before);
    view.dispose();
  });

  it('reuses instance slots as ids come and go and leaves nothing drawn', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const view = createActorViews(fixture, assets);
    const a = agent('npc-1', 'bus', 10);
    const b = agent('npc-2', 'bus', 40);
    const bus = () => setNamed(view.group, 'bus');
    const xAt = (/** @type {number} */ i) => new Vector3().setFromMatrixPosition(bus().instanceMatrix.array.length ? new Matrix4().fromArray(bus().instanceMatrix.array, i * 16) : new Matrix4()).x;
    view.update(null, frameWith(1, [a, b]), 1, true);
    expect(bus().count).toBe(2);
    view.update(null, frameWith(2, [{ ...b, pos: { x: 41, z: 1.75 } }]), 1, true);
    expect(bus().count).toBe(1);
    expect(xAt(0)).toBeCloseTo(41, 6);
    const c = agent('npc-3', 'bus', 70);
    view.update(null, frameWith(3, [{ ...b, pos: { x: 42, z: 1.75 } }, c]), 1, true);
    expect(bus().count).toBe(2);
    expect(xAt(1)).toBeCloseTo(70, 6);
    view.update(null, frameWith(4, []), 1, true);
    expect(drawn(view.group)).toEqual([]);
    view.update(null, frameWith(5, [a]), 1, true);
    view.reset();
    expect(drawn(view.group)).toEqual([]);
    view.dispose();
  });

  it('lights brake lamps from pose.lights.brake and blinks hazards on the frame time', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const view = createActorViews(fixture, assets);
    const brakes = () => setNamed(view.group, 'lamp:brake');
    view.update(null, frameWith(1, [agent('npc-1', 'bus', 10, { lights: ACTOR_LIGHTS.brake })]), 1, true);
    expect(brakes().count).toBe(2);
    view.update(null, frameWith(2, [agent('npc-1', 'bus', 10, { lights: ACTOR_LIGHTS.off })]), 1, true);
    expect(brakes().visible).toBe(false);
    const hazard = agent('npc-1', 'bus', 10, { lights: ACTOR_LIGHTS.hazard });
    const on = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6].find((t) => blinkOn(t));
    const off = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6].find((t) => !blinkOn(t));
    view.update(null, frameWith(3, [hazard], on), 1, true);
    expect(setNamed(view.group, 'lamp:indicator').count).toBe(4);
    view.update(null, frameWith(4, [hazard], off), 1, true);
    expect(setNamed(view.group, 'lamp:indicator').visible).toBe(false);
    view.dispose();
  });

  it('fades a new agent in over the fade time, but not the agents of the first frame', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const view = createActorViews(fixture, assets);
    const scale = () => {
      const s = new Vector3();
      new Matrix4().fromArray(setNamed(view.group, 'bus').instanceMatrix.array, 16).decompose(new Vector3(), new Quaternion(), s);
      return s.y;
    };
    view.update(null, frameWith(60, [agent('npc-1', 'bus', 10)], 1), 1, true);
    view.update(null, frameWith(61, [agent('npc-1', 'bus', 10), agent('npc-2', 'bus', 40)], 2), 1, true);
    expect(scale()).toBeLessThan(0.01);
    view.update(null, frameWith(62, [agent('npc-1', 'bus', 10), agent('npc-2', 'bus', 40)], 2 + FADE_S / 2), 1, true);
    expect(scale()).toBeCloseTo(0.5, 6);
    view.update(null, frameWith(63, [agent('npc-1', 'bus', 10), agent('npc-2', 'bus', 40)], 2 + FADE_S), 1, true);
    expect(scale()).toBeCloseTo(1, 6);
    view.dispose();
  });

  it('darkens and tilts a crashed car, lays a fallen motorbike and its rider down, and drops debris', async () => {
    const view = createActorViews(fixture, assets);
    const car = agent('npc-1', 'car', 10, { state: 'crashed', speed: 0 });
    const bike = agent('npc-2', 'motorbike', 30, { state: 'fallen', speed: 0 });
    view.update(null, frameWith(1, [car, bike]), 1, true);
    await settle();
    view.update(null, frameWith(2, [car, bike]), 1, true);
    const body = drawn(view.group).find((m) => m.name.startsWith('car:'));
    expect(body).toBeDefined();
    const lookA = /** @type {import('three').InstancedBufferAttribute} */ (body?.geometry.getAttribute('lookA'));
    expect(lookA.getW(0)).toBeLessThan(0.5);
    const q = new Quaternion();
    new Matrix4().fromArray(/** @type {InstancedMesh} */ (body).instanceMatrix.array, 0).decompose(new Vector3(), q, new Vector3());
    // Upright cars keep their up axis vertical; a wreck's is tilted.
    expect(new Vector3(0, 1, 0).applyQuaternion(q).y).toBeLessThan(0.9999);
    const type = MOTORBIKE_TYPES[0];
    expect(setNamed(view.group, `fallen:${type}`).count).toBe(1);
    expect(setNamed(view.group, 'rider:fallen').visible).toBe(true);
    const debris = drawn(view.group).filter((m) => m.name.startsWith('debris:'));
    expect(debris.reduce((n, m) => n + m.count, 0)).toBe(6);
    // A fallen bike lies on its side.
    new Matrix4().fromArray(setNamed(view.group, `fallen:${type}`).instanceMatrix.array, 0).decompose(new Vector3(), q, new Vector3());
    expect(Math.abs(new Vector3(0, 1, 0).applyQuaternion(q).y)).toBeLessThan(1e-6);
    view.dispose();
  });

  it('clears the debris with the wreck: once the traffic removes it, nothing of it is drawn', async () => {
    const view = createActorViews(fixture, assets);
    const car = agent('npc-1', 'car', 10, { state: 'crashed', speed: 0 });
    const other = agent('npc-2', 'bus', 40);
    view.update(null, frameWith(1, [car, other]), 1, true);
    await settle();
    view.update(null, frameWith(2, [car, other]), 1, true);
    const debrisCount = () => drawn(view.group).filter((m) => m.name.startsWith('debris:')).reduce((n, m) => n + m.count, 0);
    expect(debrisCount()).toBe(3);
    view.update(null, frameWith(3, [other]), 1, true);
    expect(debrisCount()).toBe(0);
    expect(drawn(view.group).filter((m) => m.name.startsWith('car:')).reduce((n, m) => n + m.count, 0)).toBe(0);
    view.dispose();
  });
});

describe('pedestrians', () => {
  it('animates the first scripted pedestrians as skinned figures standing on the ground, the rest as primitives', async () => {
    const ped = /** @type {GameMap['actors'][number]} */ (fixture.actors.find((a) => a.kind === 'pedestrian'));
    const crowd = Array.from({ length: 9 }, (_, i) => ({ ...ped, id: `ped-${i}` }));
    const view = createActorViews({ ...fixture, actors: crowd }, assets);
    await settle();
    const poses = crowd.map((a, i) => /** @type {ActorPose} */ ({ ...agent(a.id, 'car', i * 3), kind: 'pedestrian', model: 'pedestrian', speed: 1.2, lengthM: a.lengthM, widthM: a.widthM }));
    for (let tick = 1; tick <= 20; tick += 1) view.update(null, frameWith(tick, poses), 1, true);
    view.group.updateMatrixWorld(true);
    const roots = view.group.children.filter((c) => c.name.startsWith('pedestrian-'));
    expect(roots).toHaveLength(9);
    const skinned = roots.map((r) => {
      let found = false;
      r.traverse((o) => {
        if (/** @type {import('three').SkinnedMesh} */ (o).isSkinnedMesh) found = true;
      });
      return found;
    });
    expect(skinned).toEqual([true, true, true, true, true, true, true, true, false]);
    // The lower foot of a walking figure touches the ground.
    const feet = ['leg-left', 'leg-right'].map((name) => {
      const leg = /** @type {import('three').Object3D} */ (roots[0].getObjectByName(name));
      return leg.localToWorld(new Vector3(0, -leg.position.y, 0)).y;
    });
    expect(Math.min(...feet)).toBeCloseTo(0, 6);
    view.dispose();
  });
});

describe('paint mask', () => {
  it('paints only the paint row of a vehicle model, so glass, tyres and lamps keep their colour', async () => {
    const gltf = await loadFile(CAR_BODIES.sedan.glb);
    const parts = modelParts(gltf, CAR_BODIES.sedan.paint, CAR_WHEELS);
    const uv = parts.body.getAttribute('uv');
    const paint = parts.body.getAttribute('paint');
    let painted = 0;
    let fixed = 0;
    for (let t = 0; t < uv.count; t += 3) {
      const row = Math.floor(((uv.getY(t) + uv.getY(t + 1) + uv.getY(t + 2)) / 3) * 4);
      const p = paint.getX(t);
      if (row === 0) {
        expect(p).toBe(PAINT_BODY);
        painted += 1;
      } else {
        // Trim, glass, lamps and materials are rows 1 to 3.
        expect(p).toBe(0);
        fixed += 1;
      }
    }
    expect(painted).toBeGreaterThan(50);
    expect(fixed).toBeGreaterThan(50);
    expect(parts.wheel && [...parts.wheel.getAttribute('paint').array].every((x) => x === 0)).toBe(true);
    expect(parts.pivots).toHaveLength(4);
    expect(parts.pivots.map((p) => p.right)).toEqual([false, true, false, true]);
  });

  it('keeps fixed texels under a non-white variant and repaints painted ones', () => {
    const glass = /** @type {[number, number, number]} */ ([0.05, 0.06, 0.08]);
    const red = /** @type {[number, number, number]} */ ([0.6, 0.08, 0.08]);
    const blue = /** @type {[number, number, number, number]} */ ([0.02, 0.1, 0.6, 1]);
    expect(shadeTexel(glass, 0, blue, [1, 1, 1])).toEqual(glass);
    const repainted = shadeTexel(red, PAINT_BODY, blue, [1, 1, 1]);
    expect(repainted[2]).toBeGreaterThan(repainted[0]);
    const keep = shadeTexel(red, PAINT_BODY, [KEEP_PAINT, KEEP_PAINT, KEEP_PAINT, 1], [1, 1, 1]);
    expect(keep).toEqual(red);
    const helmet = shadeTexel([1, 1, 1], PAINT_ACCENT, blue, [0.8, 0, 0]);
    expect(helmet[0]).toBeGreaterThan(helmet[2]);
    const wreck = shadeTexel(glass, 0, [blue[0], blue[1], blue[2], 0.5], [1, 1, 1]);
    expect(wreck[0]).toBeCloseTo(glass[0] / 2, 9);
  });

  it('patches the standard shader with the paint step after the colour map', () => {
    const vertex = patchVertex(ShaderLib.standard.vertexShader);
    const fragment = patchFragment(ShaderLib.standard.fragmentShader);
    expect(vertex).toContain('attribute float paint;');
    expect(vertex).toContain('attribute vec4 lookA;');
    expect(fragment.indexOf('#include <map_fragment>')).toBeLessThan(fragment.indexOf('vLookA.rgb * lookValue'));
    expect(() => patchFragment('void main() {}')).toThrow(/Shader chunk/);
  });
});

describe('procedural models and riders', () => {
  it('builds every motorbike type within 600 to 900 triangles with their two wheels', () => {
    const wheel = triangles(unitWheel());
    for (const type of MOTORBIKE_TYPES) {
      const bike = buildMotorbike(type);
      const total = triangles(bike.body) + wheel * bike.wheels.length;
      expect(total).toBeGreaterThanOrEqual(600);
      expect(total).toBeLessThanOrEqual(900);
      bike.body.computeBoundingBox();
      const box = /** @type {import('three').Box3} */ (bike.body.boundingBox);
      expect(box.max.z - box.min.z).toBeCloseTo(1.9, 1);
      expect(bike.wheels.map((w) => w.z)).toEqual([...bike.wheels.map((w) => w.z)].sort((p, q) => q - p));
    }
  });

  it('builds the bus at its nominal size', () => {
    const bus = buildBus();
    bus.body.computeBoundingBox();
    const box = /** @type {import('three').Box3} */ (bus.body.boundingBox);
    expect(box.max.z - box.min.z).toBeCloseTo(BUS_SIZE.lengthM, 0);
    expect(box.max.x - box.min.x).toBeLessThan(BUS_SIZE.widthM + 0.1);
  });

  it('bakes a seated rider with a helmet onto the seat, and a lying rider on the ground', async () => {
    const gltf = await loadFile(RIDERS[0]);
    const standing = bakePose(gltf, 'static', 0);
    standing.geometry.computeBoundingBox();
    const box = /** @type {import('three').Box3} */ (standing.geometry.boundingBox);
    expect(box.max.y - box.min.y).toBeCloseTo(CHARACTER_HEIGHT_M, 6);
    // Adult proportions: the head is well under a third of the height.
    expect(standing.head.max.y - standing.head.min.y).toBeLessThan(CHARACTER_HEIGHT_M / 3);
    const bike = buildMotorbike('scooter');
    const rider = bakeRider(gltf, 'drive', bike.seat, bike.legPitch);
    const paint = [...rider.getAttribute('paint').array];
    expect(paint).toContain(PAINT_ACCENT);
    rider.computeBoundingBox();
    const r = /** @type {import('three').Box3} */ (rider.boundingBox);
    expect(r.max.y).toBeGreaterThan(1.3);
    expect(r.max.y).toBeLessThan(1.8);
    const lying = bakeFallenRider(gltf);
    lying.computeBoundingBox();
    const l = /** @type {import('three').Box3} */ (lying.boundingBox);
    expect(l.min.y).toBeCloseTo(0, 6);
    expect(l.max.y).toBeLessThan(0.8);
  });

  it('resolves looks deterministically, with every bike type and about a fifth carrying a passenger', () => {
    const pose = { id: 'npc-7', kind: /** @type {const} */ ('motorbike'), model: 'motorbike', variant: 1 };
    expect(resolveLook(pose)).toEqual(resolveLook(pose));
    let passengers = 0;
    const types = new Set();
    for (let i = 0; i < 2000; i += 1) {
      const look = resolveLook({ ...pose, id: `npc-${i}`, variant: i % 3 });
      if (look.passenger) passengers += 1;
      types.add(look.body);
    }
    expect(passengers / 2000).toBeCloseTo(PASSENGER_SHARE, 1);
    expect([...types].sort()).toEqual([...MOTORBIKE_TYPES].sort());
    expect(resolveLook({ id: 'npc-1', kind: 'car', model: 'bus', variant: 0 }).family).toBe('bus');
    expect(resolveLook({ id: 'npc-1', kind: 'car', model: 'npc-sedan', variant: 0 })).toMatchObject({ body: 'taxi', paintA: null });
  });
});

describe('vehicle models', () => {
  it('stands every model on the ground, centred, with its wheels on their axles', async () => {
    for (const [key, spec] of [...Object.entries(CAR_BODIES), ...Object.entries(SWAP_BODIES)]) {
      const bike = /** @type {readonly string[]} */ (MOTORBIKE_TYPES).includes(key);
      const parts = modelParts(await loadFile(spec.glb), spec.paint, bike ? BIKE_WHEELS : CAR_WHEELS);
      expect(parts.box.min.y, key).toBeCloseTo(0, 4);
      expect((parts.box.min.x + parts.box.max.x) / 2, key).toBeCloseTo(0, 2);
      expect((parts.box.min.z + parts.box.max.z) / 2, key).toBeCloseTo(0, 2);
      expect(parts.body.index).toBeNull();
      expect(parts.wheel, key).not.toBeNull();
      expect(parts.pivots).toHaveLength(bike ? 2 : 4);
      expect(parts.pivots[0].z, key).toBeGreaterThan(0);
      expect(parts.pivots[parts.pivots.length - 1].z, key).toBeLessThan(0);
      const paint = [...parts.body.getAttribute('paint').array];
      expect(paint.includes(PAINT_BODY), key).toBe(spec.paint.length > 0);
      if (bike) {
        // The rider and the passenger sit on the model's anchors, the rider ahead.
        expect(parts.anchors.seat[0]).toBeGreaterThan(parts.anchors.pillion[0]);
        for (const a of [parts.anchors.seat, parts.anchors.pillion]) {
          expect(a[1]).toBeGreaterThan(0.5);
          expect(a[1]).toBeLessThan(1.1);
        }
      }
    }
    pending = [];
  });

  it('keeps the procedural bikes, the bus and the box car, with generated wheels, when the vehicle models fail to load', async () => {
    const errors = vi.spyOn(console, 'error').mockImplementation(() => {});
    const failing = {
      loadModel: (/** @type {string} */ path) => {
        if (path.startsWith('models/vehicles/')) {
          const p = Promise.reject(new Error(`no ${path}`));
          pending.push(p.catch(() => {}));
          return p;
        }
        return loadFile(path);
      },
      loadTexture: assets.loadTexture,
    };
    const view = createActorViews(fixture, failing);
    const poses = [agent('npc-1', 'motorbike', 10), agent('npc-2', 'motorbike', 20, { variant: 1 }), agent('npc-3', 'bus', 40), agent('npc-4', 'taxi', 60)];
    view.update(null, frameWith(1, poses), 1, true);
    await settle();
    view.update(null, frameWith(2, poses), 1, true);
    const names = drawn(view.group).map((m) => m.name);
    expect(names.filter((n) => n.startsWith('bike-body:'))).toEqual([]);
    expect(names).toContain('car:taxi');
    expect(names.filter((n) => n.startsWith('bike:')).length).toBe(2);
    // Two bikes with two wheels each, the bus's generated wheels on both sides and the box car's four.
    expect(setNamed(view.group, 'wheel:unit').count).toBe(4 + 2 * buildBus().wheels.length + 4);
    expect(triangles(setNamed(view.group, 'bus').geometry)).toBe(triangles(buildBus().body));
    expect(triangles(setNamed(view.group, 'car:taxi').geometry)).toBeLessThan(100);
    expect(errors.mock.calls.some((c) => String(c[0]).includes('models/vehicles/'))).toBe(true);
    view.dispose();
  });
});

describe('car lamp positions', () => {
  it('rewrites one reused table for each footprint', () => {
    const out = {
      brake: [
        [0, 0, 0],
        [0, 0, 0],
      ],
      left: [
        [0, 0, 0],
        [0, 0, 0],
      ],
      right: [
        [0, 0, 0],
        [0, 0, 0],
      ],
    };
    const inner = out.left[1];
    expect(carLampPositions(4.2, 1.8, 1.4, out)).toBe(out);
    expect(out.left[1]).toBe(inner);
    for (const p of [...out.brake, out.left[0], out.right[0]]) expect(p[2]).toBeCloseTo(-2.13, 9);
    expect(out.left[1][2]).toBeCloseTo(2.13, 9);
    expect(out.brake[0][0]).toBeCloseTo(-out.brake[1][0], 9);
    expect(out.left[0][0]).toBeCloseTo(-out.right[0][0], 9);
    carLampPositions(5, 2, 1.4, out);
    expect(out.left[1][2]).toBeCloseTo(2.53, 9);
    expect(out.left[0][0]).toBeGreaterThan(0);
  });
});
