# Assets

Every file under `public/models/` and `public/signs/` has a record in
[`data/credits/credits.json`](../data/credits/credits.json) (`Credit[]`, `src/contracts/catalog.js`).
`src/render/assets-coverage.test.js` fails when a shipped file lacks a record, a record names a
missing file, or the model payload reaches 6 MB. The release gate (`scripts/release-check.js`)
also fails on any credit whose licence is not on its allowlist, `ALLOWED_LICENCES`: `CC0 1.0` and
`Apache-2.0`, both free for commercial use with no conditions on the game. A new licence needs a
deliberate edit there.

## Models

| Files | Source | Licence | Used as |
| --- | --- | --- | --- |
| `models/vehicles/scooter.glb`, `underbone.glb`, `sportbike.glb` (each with its `.far.glb`) | Own work, built by [`tools/blender/`](../tools/blender/README.md) | Apache-2.0 | Traffic motorbikes (one per variant) and the player's scooter |
| `models/vehicles/sedan.glb`, `sedan.far.glb` | same | Apache-2.0 | Player car (`car-sedan`), traffic `car` |
| `models/vehicles/taxi.glb`, `hatchback-sports.glb` (each with its `.far.glb`) | same | Apache-2.0 | Traffic `taxi` and `car`; scripted cars (`npc-sedan`, `npc-hatchback`) |
| `models/vehicles/suv.glb`, `suv.far.glb` | same | Apache-2.0 | Traffic `car` |
| `models/vehicles/van.glb`, `truck.glb`, `delivery.glb`, `truck-flat.glb` (each with its `.far.glb`) | same | Apache-2.0 | Traffic `truck` |
| `models/vehicles/bus.glb`, `bus.far.glb` | same | Apache-2.0 | Traffic `bus` |
| `models/vehicles/debris-bumper.glb`, `debris-door.glb`, `debris-tire.glb` | same | Apache-2.0 | Debris beside a wreck |
| `models/vehicles/palette.png` | same | Apache-2.0 | The one palette every vehicle model, wheel and debris piece samples |
| `models/mini-characters/character-male-b.glb`, `character-female-b.glb` | [Kenney Mini Characters 2.0](https://kenney.nl/assets/mini-characters) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | Motorbike riders (`drive` clip baked), the player's rider, fallen riders (`die` clip) |
| `models/mini-characters/character-female-e.glb` | same | CC0 1.0 | Pillion passengers (`sit` clip baked); a pedestrian |
| `models/mini-characters/character-male-a.glb`, `character-female-c.glb`, `character-male-e.glb` | same | CC0 1.0 | Scripted pedestrians (`walk` and `idle` clips) |
| `models/mini-characters/Textures/colormap.png` | same | CC0 1.0 | The characters' texture, also sampled by the procedural motorbikes and bus |
| `models/city-kit/roads/light-curved.glb`, `light-square.glb`, `electricity-pole.glb`, `electricity-wires.glb`, `dumpster.glb`, `Textures/colormap.png` | [Kenney City Kit Roads 2.2](https://kenney.nl/assets/city-kit-roads) | CC0 1.0 | Street props |
| `models/city-kit/commercial/detail-awning.glb`, `detail-awning-wide.glb`, `detail-parasol-a.glb`, `detail-parasol-b.glb`, `Textures/colormap.png` | [Kenney City Kit Commercial 2.1](https://kenney.nl/assets/city-kit-commercial) | CC0 1.0 | Shop-front props |
| `models/city-kit/suburban/tree-large.glb`, `tree-small.glb`, `planter.glb`, `Textures/colormap.png` | [Kenney City Kit Suburban 2.0](https://kenney.nl/assets/city-kit-suburban) | CC0 1.0 | Trees and planters |

The Kenney licences were read on each Kenney page and in each kit's `License.txt`. Each kit ships
its own `colormap.png` under the same relative name, so each City Kit has its own folder.

### Vehicle models

Every vehicle body, its wheels and the debris are built from scratch by one Blender script per
model in [`tools/blender/models/`](../tools/blender/models), from shared builders in
`tools/blender/lib/`; no other model, scan or generated mesh is used as a base. The GLBs and the
palette are committed, so Blender is not part of `npm run build` or CI. The contract (frame,
nodes, wheel kinds, palette cells, triangle caps) is in
[`tools/blender/README.md`](../tools/blender/README.md), its data in
`tools/blender/manifest.json`, and `src/render/vehicles/model-structure.test.js` checks every GLB
against it.

- Front +Z, left +X, up +Y, metres, ground at y = 0. Cars, trucks and the bus match their
  traffic footprint; motorbikes are 1.9 m long (`MOTORBIKE_LENGTH_M`).
- Wheels are separate nodes (`wheel-front-left` and so on for cars, trucks and the bus,
  `wheel-front` and `wheel-back` for motorbikes), so they spin, and the player's steer. Bodies
  with the same wheel kind share one instanced wheel set.
- Motorbikes carry `seat` and `pillion` empties, where `src/render/rider-bake.js` bakes the rider
  and the passenger.
- No image, texture or glTF extension in the files: every face has flat UVs into one cell of
  `public/models/vehicles/palette.png` (8 × 4 cells), and the game puts one material with that
  palette on every vehicle mesh.
- Shading comes from the exported normals: curved panels are smooth (resampled curves,
  multi-segment bevels, round wheels) and only real seams and steps are hard edges. The game
  uses the normals as they are, with no flat shading and no recomputed normals.
- Every model but the debris ships at two detail levels with the same nodes, pivots, anchors
  and size: the near `<key>.glb` and the far `<key>.far.glb`, under the triangle caps of the
  manifest. The player always drives the near model. Traffic draws the far model, and on a
  hardware GPU the 20 vehicles nearest the player draw the near one
  ([architecture](architecture.md#data-flow)). Head and tail lamp lenses are modelled in both.

The scripts are GPL-2.0-or-later, because they call Blender's Python API
([`tools/blender/LICENSE`](../tools/blender/LICENSE)); what they generate is own work under the
game's Apache-2.0 licence.

#### Rebuilding a model

Edit `tools/blender/models/<key>.py` (or `lib/`), then run from the repository root
`tools/blender/build.sh <key>`, which writes its near `<key>.glb` and (all but the debris) its
far `<key>.far.glb` (no key rebuilds the palette and both files of every model), and run
`npx vitest run src/render/vehicles/model-structure.test.js`, which checks both files and that
they agree. `tools/blender/README.md` gives the
headless command, trial output with a render sheet, and the Blender version the files were built
with. A new model key goes into `tools/blender/manifest.json` first.

### Procedural models

`src/render/vehicles/` also builds a scooter and an underbone (`motorbike.js`, extruded
side-profile outlines plus rods, with a baked rider; the underbone also stands in for the sport
bike) and a 10.5 m city bus in a green and white livery (`bus.js`). They are drawn until the
vehicle model of the same key loads, and for good when it fails. Their UVs point at cells of the
Mini Characters colour map, so a procedural motorbike and its baked rider share one material.

### Riders, pedestrians and paint

- `src/render/rider-bake.js` poses a Mini Character on the CPU and bakes it into static geometry,
  with adult proportions (smaller head, longer legs, torso and arms) and a helmet. Scripted
  pedestrians stay skinned and animated, at most 8 at once.
- Variant colours touch only the paint: the top row of the vehicle palette holds the paint cells
  (`PAINT_CELLS` in `src/render/vehicles/index.js`), and the shader patch in
  `src/render/vehicles/look-material.js` repaints only those texels, so glass, tyres and lamps
  keep their colour. Traffic cars and trucks take paint variants, taxis their fleet liveries,
  motorbikes a body and a helmet colour; the bus keeps its fixed livery.

Any car or truck whose GLB is missing or fails to load is drawn as a generated box car of its
footprint size, and the console shows the error; a rider or passenger that fails to load is left
out.

### Adding a model

1. A vehicle: add its key to `tools/blender/manifest.json` with its `triCap` and, unless it is
   debris, its `farTriCap`, and write its script, as in "Rebuilding a model". Any other model: check the licence on the source page itself; it must be
   on the release gate's allowlist (prefer CC0). Note what you checked.
2. Copy it under `public/models/` (Blender writes vehicles to `public/models/vehicles/`) and add
   its `Credit` record, one for each of a vehicle's near and far files.
3. Point a config at it: a player vehicle in `src/render/vehicles/<vehicleId>.js` (registered in
   `src/render/vehicles/index.js`), or a body in `CAR_BODIES` or `SWAP_BODIES` there, with a model
   key that uses it in `resolveLook`.

## Signs

Own drawings, Apache-2.0, one SVG per code of `data/signs/signs.yaml`, named by the code as written
(`public/signs/P.127.svg`). Plate sizes follow QCVN 41:2024/BGTVT Điều 12, Bảng 1 (round D 700 with
a 100 red border, or a 50 blue one on DP.134 per Phụ lục M, triangle L 700 with a 50 border, octagon D 600); `src/render/sign-art.js` holds the
size and shape per code. P.127 and DP.134 get the map sign `value` painted on at runtime.

Names and codes were checked against the sign table. Each drawing was compared with its figure in
the official annex (Phụ lục B to E) and, where the annex gives one, the dimensioned drawing in
Phụ lục M (in units of z; z = 50 or 70 for urban roads). Where neither gives a dimension, the
proportions were measured on the annex figure. The date is `figureChecked` in
`data/signs/signs.yaml`.

| Code | Name | Official figure | Figure compared |
| --- | --- | --- | --- |
| P.101 | Đường cấm | Hình B.1 | 2026-11-23 |
| P.102 | Cấm đi ngược chiều | Hình B.2 | 2026-11-23 |
| P.123a | Cấm rẽ trái | Hình B.23 a) | 2026-11-23 |
| P.124a | Cấm quay đầu xe | Hình B.24 a) | 2026-11-23 |
| P.127 | Tốc độ tối đa cho phép | Hình B.27b | 2026-11-23 |
| DP.134 | Hết tốc độ tối đa cho phép | Hình B.34, Phụ lục M | 2026-11-23 |
| P.130 | Cấm dừng xe và đỗ xe | Hình B.30 | 2026-11-23 |
| R.122 | Dừng lại | Hình D.1 | 2026-11-23 |
| R.420 | Bắt đầu khu đông dân cư | Hình D.19, Phụ lục M | 2026-11-23 |
| W.208 | Giao nhau với đường ưu tiên (đường chính) | Hình C.10 | 2026-11-23 |
| I.401 | Bắt đầu đường ưu tiên | Hình E.1 | 2026-11-23 |
| I.407a | Đường một chiều | Hình E.7 a), Phụ lục M | 2026-11-23 |

R.420 uses the Phụ lục M plate, 24z x 20z at z = 50 (1.2 x 1.0 m). DP.134 paints its runtime value
black and redraws the stripe band over it (`bandOver` in `src/render/sign-art.js`), as the official
figure layers it.

Known difference from the official figures:

- **P.127, DP.134**: the runtime value uses bold Arial at 0.4 of the plate height (digits about
  200 mm tall), not the condensed sign typeface of Phụ lục K; Phụ lục M boxes the DP.134 "50" at
  5z x 4,6z (350 x 322 mm at z = 70). The SVGs carry no digits, so this does not hold back
  `figureChecked` for P.127.

### Adding a sign

A new code is added to `data/signs/signs.yaml` first (through the maintainer). Then draw
`public/signs/<code>.svg` with a `viewBox` in millimetres and explicit `width`/`height` in pixels,
add its row to `SIGN_ART`, its `Credit` record, and its row above.

## Road markings

Markings are generated from map data in `src/render/markings.js`: centre lines 1.1–1.4 (yellow,
between opposing lanes), lane lines 2.1–2.2 (white), stop line 7.1, give-way line 7.2 and zebra
7.3. The 15 cm width and the dash ratios of 1.1 (1:2) and 2.1 (1:3) follow QCVN 41 Phụ lục G; the
same width for the other lines, dash lengths, stripe widths, the stop-line width and the 7.2 pattern are drawing choices until
compared with the annex figures.

## Preview

`dev/render-preview.html` plays the fixture frames on the fixture map in `npm run dev`
(`/dev/render-preview.html`). Its query options (vehicle, night, rain, lights, indicators, skid,
shift) are listed at the top of the file; the status line shows the draw calls of the last frame.
