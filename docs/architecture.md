# Architecture

## Data flow

```
ControlInput ─► sim.step (physics + src/world, fixed DT) ─► Frame ─┬─► scorer.step ─► Breach[], ScoreContext, runEnded ─► HudState ─► Svelte HUD
frame-builder (src/world, no physics) ─► Frame ──────────────────┘    (tests only)
map JSON ─────► sim, renderer, scorer, frame-builder (read-only)    └─► renderer.render(prev, curr, alpha)
rules JSON (rules + clauses + collisionPolicy) ─► scorer
```

- **Fixed step.** Physics and the world simulation advance at `DT = 1/60` s and emit one
  plain-JSON `Frame` per step (`src/contracts/telemetry.js`): ego state, actor poses, traffic-light
  states, route navigation, clock and events.
- **Shared world logic.** `src/world/` holds light cycles (`signalState`), scripted actors with
  hold-when-blocked (`stepActors`), the NPC traffic (`src/world/traffic/`), route progress
  (`stepRoute`) and the clock. `stepWorld` is the one composite step, scripted actors then
  traffic. The sim and the kinematic frame builder (`src/testing/frame-builder.js`) both call it,
  so live frames and test frames follow the same rules.
- **Pure scorer.** The scorer is a reducer `step(state, frame) -> {state, breaches, context,
  runEnded}` with no engine or UI import. The game folds it per step; tests fold it over recorded
  or built frames with `scoreRun`, with identical results.
- **Legal data.** Penalties live once in a clause table keyed by `D6.3.a`-style ids; rules point at
  clauses. `src/generated/rules.json` is one `RulesBundle` (`src/contracts/rule.js`) and the only
  rule input the game loads. Collision clauses are chosen through `collisionPolicy`.
- **Read-only consumers.** The renderer and the HUD read frames and scorer output only.
- **Renderer loaded on demand.** `src/main.js` loads the renderer (three.js and `src/render/`) in
  its own chunk through `loadRenderer()` (`src/game/browser.js`), which the session awaits with
  the map, the rules and Rapier before it builds the view, so the home page never downloads it.
- **Low-cost path on software GL.** Before it creates its WebGL context, the renderer reads the
  rasteriser's name from a throwaway context (`detectRenderQuality`), since antialiasing is fixed
  at context creation. On a software rasteriser (`softwareRenderer`: SwiftShader, llvmpipe) it
  draws without antialiasing, at half a drawing-buffer pixel per CSS pixel, with Lambert scenery
  materials, no shadows, and a 150 m far plane (`LOW_FAR_M`) with the clear-day fog thickened to
  hide it. Its measured frame rates are in [known-issues.md](known-issues.md#physics-and-maps).
  A hardware GPU keeps antialiasing, standard materials, the device pixel
  ratio (at most 2), shadows and the 300 m far plane.
- **Vehicle detail levels.** Traffic is instanced, one draw call per model and part
  (`src/render/actors.js`). Each vehicle model ships as a near `<key>.glb` and a far
  `<key>.far.glb` with the same nodes and anchors ([assets.md](assets.md#vehicle-models)).
  Traffic draws the far files. On a hardware GPU, the 20 vehicles nearest the player
  (`DETAIL_SLOTS`) draw the near files, in sets of their own named with a `:near` suffix. Each
  tick ranks the vehicles by distance to the player: one turns near below rank 20 and far again
  at rank 24 (`DETAIL_HYSTERESIS`) or beyond, so at most 24 are near and none flickers. A vehicle
  draws far until its near file has loaded. The software path has no slots and never fetches a
  near file. The player's own vehicle always uses the near file. Budget for the 120-agent stress
  mix, riders included (`src/render/actors-instanced.test.js`): 250,000 triangles with no slots,
  400,000 with the near slots filled by the costliest vehicles. The near slots add at most 12 body
  and 5 wheel sets.
- **Camera.** The renderer draws one of two views (`CameraMode`, `src/contracts/controls.js`): a
  smoothed chase camera high behind the vehicle, or a rigid cockpit camera at the driver's or
  rider's eyes, where the body, the rider and the lamp lenses hide (the headlight spots stay) and
  a two-draw-call dash and wheel or handlebar (`src/render/cockpit.js`) show instead. The rig
  numbers are `CHASE_RIG` and `COCKPIT_RIG` in `src/render/scene.js`. The mode lives outside the
  session in one camera control (`src/game/camera-control.js`), which the key, the HUD button and
  the home page share. `src/main.js` builds it over the `localStorage` store
  (`src/ui/lib/camera-mode-store.js`) and passes it in, so the control holds no storage code, and
  hands each run's renderer the mode before its first frame; `setCameraMode` redraws the last
  frame so a switch shows while paused. Free-look (hold C with the mouse, or drag empty HUD space)
  goes through the same control: `src/game/free-look.js` turns the C hold, which the input mixer
  reports through `onLook`, and the mouse into pixel moves, the HUD's `dragLook` action
  (`src/ui/hud/drag-look.js`) does the same for a drag, and the control forwards them to the
  optional `Renderer.look` as angles. The rig adds the offset after the chase smoothing (an orbit
  in chase, a head turn in cockpit) and eases it back on release; at zero offset the camera is
  placed exactly as without it. While no frame is rendered (paused), the renderer redraws the last
  frame itself for a look change. Neither the mode nor the look offset ever reaches a frame, the
  input, the scorer, the HUD state or the replay.
- **Run modes.** `StartOptions.mode` (`RunMode`, `src/contracts/hud.js`) is `scored` (Chấm
  điểm, the default) or `free` (Lái tự do), fixed for a run and carried in the play hash
  (`mode=free`; any other value means scored). A free run is a run option, not a map change:
  `MapRoute` stays required, the session starts the sim with `SimOptions.route: 'off'`, so
  `Frame.route` and `HudState.nav` are null and no checkpoint, finish or timeout happens, and it
  creates the scorer with `endOnPedestrianHit: false`, so only quitting ends the run. The scorer
  runs unchanged and breaches still show; the HUD shows `HudState.breachCount` (distinct breach
  episodes, escalations counted once) as `N lỗi` instead of the score, toasts and the result list
  leave out the score deduction, and the result screen reads "Kết thúc lái tự do" with no score
  or licence line. A scooter fall, or an ego more than 60 m outside the lane polygons' bounding
  box, resets to the nearest lane centreline point instead of a checkpoint, slid along the lane
  (or onto the next nearest lane, else the route start) until the ego clears every obstacle and
  scripted actor. Dev builds take replay
  checkpoints in every free run, so a free run, which has no time limit, never keeps every frame.
- **Endless map.** A map of `kind: 'endless'` is the one map that is not read-only: one
  `GameMap` window of 5 × 5 chunks cut from prebuilt tiles, changed in place as the ego moves
  (`src/world/endless/`, [maps.md](maps.md#endless-map)), free mode only, with no scripted actors,
  shipped without traffic (`endless`) and with it (`endless-traffic`). Callers update the map-query index (`setMapIndexParts`, one index per chunk)
  after each change. It has no
  edge, so free mode never resets an ego for leaving the lanes' bounding box there, and the sim
  builds no kerb on a chunk border. Its ids `endless` and `endless-traffic` are reserved: `loadMap`
  builds them from the tiles (with the traffic parameters for `endless-traffic`), the session
  forces free mode (and no traffic on `endless`), and a streamer (`src/game/endless.js`)
  applies at most one window change per animation frame, before that frame's first sim step, to the map, the map-query index, the sim
  (`Sim.applyChunks`: per-chunk ground and colliders from a pool, then the traffic onto the new
  window) and the renderer (`Renderer.applyChunks`: a
  chunk manager with shared materials, pooled props and chunk groups, building chunks in steps
  under a few-ms budget per frame, so one chunk lands over several frames). The scorer reads the same map object. Dev builds skip the replay check on it, since no
  fixed map replays a moving window.
- **Junction data.** A signal's `pos` is its near-side post; far-side heads are
  `Signal.repeaters` (`SignalHead`: a post or a mast arm) of the same signal, so frames, stop lines
  and crosswalks stay keyed by one signal id. `GameMap.laneArrows` carries the painted turn arrows
  and `Crosswalk.walkSignalId` the cross-axis signal that times a crosswalk's pedestrian heads.
  How the map build fills them is in [maps.md](maps.md#junctions).
- **Chunk budgets.** The production build fails when a chunk passes its budget (`chunkBudget` in
  `vite.config.js`): 500 kB of minified code for every chunk, 900 kB for `render` (three.js and
  the scene code) and 4600 kB for `rapier` (the compat build, wasm inlined). Both large chunks
  load only when a run starts, so the home page downloads only the entry chunk.

## Traffic

NPC traffic runs on maps with a `traffic` block ([maps.md](maps.md#traffic)), the endless map
`endless-traffic` included, in every release run with a fresh random run seed. `createSim` defaults to traffic off, so tests opt in with
`{traffic: 'map', runSeed, params}`.

- **Traffic module (`src/world/traffic/`).** Seeded agents on the map's lane graph (lanes,
  junction connectors, conflict zones, `laneJoins`), stepped at the fixed `DT`; pure and
  deterministic in the map, the parameters, the run seed and the inputs. Each step applies
  contacts, despawns and spawns; makes lateral decisions (mandatory lane changes, MOBIL lane
  changes of cars, lateral slots of motorbikes); computes IDM accelerations against the perceived
  leader, hold points, the ego, scripted actors and static obstacles, with reaction delay,
  perception error and distraction; grants junction claims, with the ego a party to gap
  acceptance; integrates every agent in ascending spawn index in two phases; and detects NPC
  contacts. Violations (red-light runs, early starts, yellow gambles, speeding, tailgating,
  unsafe lane changes, failing to yield) are drawn per driver and latched on the pose as flags for
  `crashCauseWindowS`. The header of `src/world/traffic/index.js` gives the full step order.
- **Sliding window.** On the endless window map the map changes under the traffic. Between two
  steps, after `applyToWindowMap`, `rebaseTraffic(state, map)` (called by `sim.applyChunks`, so it
  lands before the next `world.step`) rebuilds the lane graph of the new window and moves every
  agent onto it by lane and connector id. Agents on lanes that left the window despawn (`window`);
  those lanes are two chunk rings behind, so agents there have usually despawned behind the ego
  already. A lane that was a window-edge sink and gained a seam join gets a next edge chosen. Sources
  keep their streams by lane id, new ones draw a first emission, and the grid, ring stations and
  step scratch are rebuilt. The mirror parks the bodies of removed agents at its next update, as
  for any agent gone from the poses. A step on a map whose roads no longer match the graph throws.
  A warm rebase takes about 4 ms on the 5 × 5 window (median over a 5 km drive, one chunk per
  step; the first few take up to about 15 ms), and a recentre is about five of them, one per
  animation frame in the game. Determinism holds for a fixed seed and input sequence. Wrecks, NPC incidents and the fault
  table work there as on any map; the cap (`maxAgents`) stays the same as the window moves, so the
  renderer's actor pool, sized once at the start, holds every agent.
- **Parameters.** Driver and vehicle parameters live once in `data/traffic/params.yaml`, every
  number with a `paramBasis`; `npm run build:traffic` (`scripts/traffic/build.js`) checks and
  compiles them to `src/generated/traffic-params.json` (`TrafficParams`,
  `src/contracts/traffic.js`), adding the TT 38 default limits from
  `data/legal/speed-defaults.yaml` as `speedDefaults` ([maps.md](maps.md) lists the groups). Per-map values (density, sources, sinks, mix, `maxAgents`) are in
  the map; the endless window map derives its own from the `endless` group, with seam joins
  between chunks ([maps.md](maps.md#endless-map)).
- **Scripted violations.** A scripted actor's pose carries the `violations` its map actor declares,
  while the actor is active, plus `wrong-way` for a car against its lane. The fault table reads them
  as it reads a traffic agent's latched flags, and nothing else acts on them.
- **Frame actor order.** `frame.actors` lists the scripted actors in map order, then the traffic
  agents in ascending spawn index (`npc-<spawnIndex>`).
- **Mirror and contacts.** Traffic motion stays in `src/world/`. The sim mirrors the agents near
  the ego into a fixed pool of `maxMirrored` kinematic Rapier bodies (`src/sim/traffic-mirror.js`).
  When an agent's swept footprint reaches the ego, its body moves at the momentum-share velocity
  `v · m_npc / (m_npc + m_ego)` instead of following the agent, so a light rider cannot launch a
  car. When the ego itself drives into the body, the push is capped at the perfectly inelastic
  common velocity of the two, and the contact sends the ego back no faster than that, so it does
  not bounce off an oncoming or standing agent and can still reverse away. The touched agent becomes a wreck on the next
  traffic step and stops dead; a car wrecked by another agent slides on, and its body follows the
  slide until it stops. A wreck no longer raises `red-light` or `no-yield`: the latch carries
  them for `LATCH_S` (`src/world/traffic/violations.js`). The wreck leaves `wreckClearS` after
  the contact, or earlier once it is more than `wreckClearDistM` from the player and not ahead of
  it, out of view in both cameras unless free-look turns the view back (both in
  `data/traffic/params.yaml`). With traffic running, each
  `collision` event carries the striker, whether the other party came from behind, its latched
  violations and its model.
- **NPC incidents.** Contacts between agents make wrecks and a `TrafficIncident`
  (`{t, agentIds, causes}`, `src/world/traffic/contacts.js`); every incident names at least one
  latched violation as its cause. The rate is tuned into `incidentBand`.
- **Fault table and notices.** The scorer judges each ego contact with a vehicle through the
  collision policy's fault table ([rules-data.md](rules-data.md#fault-table)): a contact the
  player did not cause yields a `Notice` (shown as a toast and on the result screen) instead of a
  crash breach.
- **Windowed replay.** Dev builds check every finished run by replaying the kept frames through
  `scoreRun`. On maps with traffic they keep only the frames since the previous replay
  checkpoint (every `REPLAY_CHECKPOINT_S`, 10 s) and fold them from the scorer state saved there
  (`scoreRun(…, {initialState})`), so a long run does not keep every frame. `debugInfo()` reports
  the check, the agent count, `drawCalls`, `simStepMs` and `trafficStepMs`.

## Conventions

Defined in `src/contracts/units.js` and the typedef comments:

- Metres, seconds, radians; m/s in frames, km/h only for display, rule parameters and zone values.
- Axes: +X east, +Y up, +Z south. Heading θ: forward = (cos θ, 0, −sin θ); 0 east, π/2 north.
  Right-hand traffic.
- Polygons are rings of `[x, z]` listed once (closing edge implied). Lane centrelines run in the
  direction of travel. Footprints list corners front-left, front-right, rear-right, rear-left.
- Light cycles run green → yellow → red; `offset` is the cycle position at `t = 0`.
- `reset` and `fall` events are discontinuities: no episode, previous position or line-crossing
  test spans them. The one exception is the crash episode, which a `fall` (not a `reset`) leaves
  open so that a contact followed by a fall is one episode; a crash on the fall's own step may
  still take its cause from before the fall.

## Modules

| Directory | Role | Pure |
| --- | --- | --- |
| `src/contracts/` | JSDoc typedefs, constants, `assertFrame`, `assertMap` | yes |
| `src/geometry/` | Ground-plane geometry: polygons, segments, polylines, footprints | yes |
| `src/world/` | Light cycles, scripted actors, traffic, route progress, clock, endless-map chunks | yes |
| `src/testing/` | Kinematic frame builder for tests | yes |
| `src/rules/`, `src/scoring/`, `src/map-query/` | Rule validation, scorer, map lookups | yes |
| `src/physics/`, `src/sim/` | Rapier vehicle and the headless sim | no |
| `src/render/` | Three.js renderer | no |
| `src/ui/`, `src/App.svelte` | Svelte screens and HUD | no |
| `src/game/`, `src/main.js` | Integration: loop, input, `GameApi` | no |
| `scripts/` | Build-time data pipelines (Node) | no |

The purity rules are enforced by ESLint; see [CLAUDE.md](../CLAUDE.md).

## Deployment

The build is a static site with no backend: `dist/` holds everything the game needs.
Routing is hash-only (`#/...`), so there is no single-page fallback: a missing asset is a real 404.
`public/_headers` sets the Content-Security-Policy and other security headers; `vite preview`
applies the same file, so the Playwright smoke test runs under the policy. The build also emits
`third-party-licenses.md` (Vite `build.license`), linked from the credits page.

`npm run release:check` (`scripts/release-check.js`) is the release gate. It fails on unverified
legal data, unchecked sign figures, missing contact channels or a set donate QR whose image is missing (`src/config/site.js`),
uncredited files in `public/models/` or `public/signs/`, a credit whose licence is not on the
allowlist (`ALLOWED_LICENCES`: CC0 1.0 and Apache-2.0), a traffic model key with neither a
credited model file nor a procedural builder, an OSM map without attribution, or a missing
`data/maps/LICENSE-ODbL.md`. `npm run build` runs it after the data build and before the Vite
bundle, so no build, and no deploy, gets past a failing gate.

Two hosts serve the same build:

- **Cloudflare Pages**, at the root path, through its Git integration: build command
  `npm run build`, output directory `dist`, Node from `.node-version`.
  It applies `public/_headers`.
- **GitHub Pages**, at `/<repo>/`: the `pages` jobs in `.github/workflows/ci.yml` run after the
  `check` job passes on a push to `main`, build with `SITE_BASE=/<repo>/` (Vite's `base`) and publish
  `dist/`. GitHub Pages ignores `_headers`, so the security headers apply on Cloudflare only.
