/**
 * Factory signatures of the main modules. Implementations live in their owning directories;
 * this file only fixes the shapes they agree on.
 */

/** @typedef {import('./rule.js').RulesBundle} RulesBundle */
/** @typedef {import('./map.js').GameMap} GameMap */
/** @typedef {import('./vehicle.js').VehicleInfo} VehicleInfo */
/** @typedef {import('./telemetry.js').Frame} Frame */
/** @typedef {import('./score.js').Breach} Breach */
/** @typedef {import('./score.js').ScoreContext} ScoreContext */
/** @typedef {import('./score.js').ScoreReport} ScoreReport */
/**
 * One chunk of an endless window map, placed from a tile (`src/world/endless/chunk.js`).
 * @typedef {import('../world/endless/chunk.js').EndlessChunk} EndlessChunk
 */

/**
 * Result of one scorer step.
 * @typedef {object} ScorerStep
 * @property {unknown} state Next scorer state (opaque, plain JSON).
 * @property {Breach[]} breaches Breaches opened or escalated this step.
 * @property {import('./score.js').Notice[]} notices Notices raised this step; the state keeps every
 *   notice of the run so far, so a fold from a saved state still reports them.
 * @property {ScoreContext} context Context for the HUD.
 * @property {null | 'crash'} runEnded `crash` after a pedestrian hit at or above the contact speed;
 *   always null when the scorer was created with `endOnPedestrianHit: false`.
 */

/**
 * Pure scorer folded per step by the game and over recorded frames by tests.
 * @typedef {object} Scorer
 * @property {unknown} initial Initial state.
 * @property {(state: unknown, frame: Frame) => ScorerStep} step Pure reducer.
 * @property {(state: unknown, options: {quit: boolean}) => ScoreReport} report Final report.
 */

/**
 * @typedef {object} ScorerOptions
 * @property {boolean} [endOnPedestrianHit] A pedestrian hit at or above the contact speed ends the
 *   run (`runEnded: 'crash'`); default true. False (a free run) records the breach and goes on.
 */

/**
 * @callback CreateScorer
 * @param {RulesBundle} bundle Rules bundle.
 * @param {GameMap} map Map.
 * @param {VehicleInfo} vehicleInfo Vehicle.
 * @param {ScorerOptions} [options] Run options.
 * @returns {Scorer} Scorer.
 */

/**
 * Folds `createScorer` over frames; must equal the live fold.
 * @callback ScoreRun
 * @param {RulesBundle} bundle Rules bundle.
 * @param {GameMap} map Map.
 * @param {VehicleInfo} vehicleInfo Vehicle.
 * @param {Frame[]} frames Frames in tick order.
 * @param {ScoreRunOptions} options Quit flag and an optional start state.
 * @returns {ScoreReport} Report.
 */

/**
 * @typedef {object} ScoreRunOptions
 * @property {boolean} quit The player quit after the last frame.
 * @property {unknown} [initialState] Scorer state to fold from instead of `scorer.initial`: the
 *   state saved at a checkpoint, so a windowed replay folds only the frames after it.
 * @property {boolean} [endOnPedestrianHit] Passed to `createScorer`; default true.
 */

/**
 * Headless simulation: physics plus `src/world`, one `Frame` per fixed step.
 * @typedef {object} Sim
 * @property {(input: import('./controls.js').ControlInput) => Frame} step Advance one DT.
 * @property {() => void} reset Place the ego back at the last passed checkpoint, or the start, on
 *   the next step, which emits `reset`; run time and route progress are kept. With the route off
 *   the ego goes instead to the nearest lane centreline point to where it was, facing along that
 *   lane; the same reset happens when it strays far outside the lanes. A full restart of the
 *   run creates a new sim.
 * @property {() => void} dispose Free physics resources.
 * @property {() => number | null} [trafficMs] Wall time the last step spent in the world step
 *   (scripted actors and traffic) and the traffic mirror, by `SimOptions.now`; null without that
 *   clock or before the first step (diagnostics, never part of a frame).
 * @property {(added: EndlessChunk[], removed: string[]) => void} [applyChunks] Endless maps only
 *   (`map.kind === 'endless'`): mirror a window change the caller already made to the map
 *   (`applyToWindowMap`): drop the static colliders of the removed chunk keys, build those of the
 *   added chunks and, with traffic running, move the traffic onto the new window. Call it between
 *   steps. Throws on any other map.
 */

/**
 * @typedef {object} SimOptions
 * @property {'map' | 'off'} [traffic] `map` runs the map's traffic block, `off` (the default) runs
 *   scripted actors only, exactly as a map without traffic.
 * @property {number} [runSeed] 32-bit unsigned run seed for the traffic.
 * @property {import('./traffic.js').TrafficParams} [params] Compiled traffic parameters; needed
 *   when `traffic` is `map`.
 * @property {import('./controls.js').ControlAssists} [assists] Driving assists; default all off.
 * @property {() => number} [now] Wall clock in milliseconds for `Sim.trafficMs`; leave it out to
 *   time nothing.
 * @property {'map' | 'off'} [route] `map` (the default) runs the map route: checkpoints, finish,
 *   time limit and navigation. `off` runs none of it: no route events and `frame.route` null. The
 *   map keeps its route either way; the start pose is still `map.route.start`.
 */

/**
 * @callback CreateSim
 * @param {unknown} rapier Initialised `@dimforge/rapier3d-compat` module.
 * @param {GameMap} map Map.
 * @param {VehicleInfo} vehicleInfo Vehicle.
 * @param {SimOptions} [options] Traffic and assist options.
 * @returns {Sim} Simulation.
 */

/**
 * @typedef {object} Renderer
 * @property {(prev: Frame | null, frame: Frame, alpha: number) => void} render Draw, interpolating
 *   from `prev` to `frame` by `alpha` in 0..1.
 * @property {(width: number, height: number) => void} resize Resize the drawing buffer.
 * @property {() => void} dispose Free GPU resources.
 * @property {() => number} [drawCalls] Draw calls of the last `render`, every pass included
 *   (diagnostics).
 * @property {(mode: import('./controls.js').CameraMode) => void} [setCameraMode] Switch the camera;
 *   redraws the last frame at once when one was drawn, so a switch while paused shows. Does nothing
 *   after `dispose`.
 * @property {(added: EndlessChunk[], removed: string[]) => void} [applyChunks] Endless maps only:
 *   mirror a window change: unload the removed chunk keys at once and queue the added chunks, built
 *   over the next frames within a time budget. Does nothing after `dispose`; throws on any other map.
 * @property {(input: LookInput) => void} [look] Free-look: turn the view around the vehicle by the
 *   given angles while `held`; once released the view eases back behind the vehicle. View-only, like
 *   the camera mode: it never reaches a frame, the scorer, the HUD state or the replay. While no
 *   frame is being rendered (paused) it redraws the last frame itself. Does nothing after `dispose`.
 */

/**
 * One free-look update. Positive `dyaw` turns the view to the left, positive `dpitch` tilts it down
 * (the chase camera rises over the vehicle).
 * @typedef {object} LookInput
 * @property {number} [dyaw] Yaw change in radians.
 * @property {number} [dpitch] Pitch change in radians.
 * @property {boolean} held Whether free-look is held; false lets the view ease back.
 */

/**
 * @callback CreateRenderer
 * @param {HTMLCanvasElement} canvas Canvas.
 * @param {GameMap} map Map.
 * @param {VehicleInfo} vehicleInfo Vehicle.
 * @returns {Renderer} Renderer.
 */

export {};
