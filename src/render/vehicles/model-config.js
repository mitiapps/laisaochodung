/**
 * Per-model drawing config. Models are authored in the vehicle frame: front towards local +Z,
 * left towards local +X, wheels as separate nodes. The view turns that frame to +X forward, so
 * every model (GLB, box or procedural) shares one wheel and lamp code path.
 */

/**
 * @typedef {object} ModelConfig
 * @property {string} id Config id: a vehicle id or an actor `model` key.
 * @property {'car' | 'motorbike' | 'pedestrian'} kind What to draw when no GLB is ready.
 * @property {string | null} glb GLB path relative to `public/`, or null for primitives only.
 * @property {string[]} wheelNodes GLB wheel node names in `WheelState` order (car FL, FR, RL, RR;
 *   motorbike front, rear); missing nodes get generated wheels.
 * @property {number} wheelRadiusM Wheel radius of the generated wheels and of NPC wheel spin.
 * @property {number} heightM Body height of the box fallback.
 * @property {number} color Body colour of the box or primitive fallback, and the paint of a
 *   procedural model or a GLB body.
 * @property {import('./motorbike.js').MotorbikeType} [procedural] Draw this procedural motorbike
 *   (with a rider) instead of a GLB or the primitive scooter; its vehicle model replaces it once
 *   that loads.
 */

/** Wheel node names of a four-wheeled vehicle model, in car `WheelState` order. */
export const CAR_WHEELS = Object.freeze([
  'wheel-front-left',
  'wheel-front-right',
  'wheel-back-left',
  'wheel-back-right',
]);

/** Wheel node names of a motorbike model, in motorbike `WheelState` order. */
export const BIKE_WHEELS = Object.freeze(['wheel-front', 'wheel-back']);

/**
 * A vehicle model of `public/models/vehicles/` (own work, built by `tools/blender/`). `paint`
 * lists the cells of the vehicle palette (8 columns × 4 rows, as `[column, row]` from the top
 * left) that hold the body paint; only those texels take a variant colour.
 * @typedef {object} VehicleBody
 * @property {string} glb GLB path relative to `public/`: the detailed (near) model.
 * @property {string} [far] GLB path of the far model, the same model with fewer triangles that
 *   traffic draws by default; debris has none.
 * @property {readonly (readonly number[])[]} paint Paint cells (empty: the model keeps its colours).
 */

export {};
