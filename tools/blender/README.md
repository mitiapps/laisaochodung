# Vehicle models in Blender

Scripts that build every vehicle model of the game from scratch, headless, and write them to
`public/models/vehicles/`: a detailed near model `<key>.glb` and, for every model but debris, a
light far model `<key>.far.glb` from the same script. The GLBs and the palette are committed; Blender is not part of
`npm run build` or CI. Built and checked with **Blender 5.3.0** (glTF exporter 5.3.43).

| Path | What |
| --- | --- |
| `manifest.json` | The one list of model keys, families, declared sizes, triangle caps, canonical wheels and palette cells. The Python helpers and `src/render/vehicles/model-structure.test.js` both read it. |
| `make_palette.py` | Writes `public/models/vehicles/palette.png` from the manifest (standard library only). |
| `lib/core.py` | Scene reset, the vehicle frame (`V`), manifest access, palette cells and UVs, the detail level (`FAR`) and `detail(...)`. |
| `lib/shapes.py` | Builders: `box`, `loft` with `mirror_ring`, `extrude` with `arch` (wheel-arch cut-outs), `cylinder`, `lens` (lamps), `plate`, `panel` (glass), `side_mirror`, `door_mirror`, `decal`, `wheel` and `wheel_mesh`, `anchor`, `mirrored` and `pair` (left part plus its mirror), `join`, `recentre`, `finish`; `bevel_segments` gives the default bevel segments. |
| `lib/export.py` | `export_model`: checks names, caps and cells, bakes transforms, writes the GLB and prints triangles, vertices and vertices per triangle of each mesh. |
| `lib/preview.py` | Render sheet (front, left side, rear, three-quarter, top), a close three-quarter view, and a sheet of the wheels alone. |
| `models/<key>.py` | One script per model key. |
| `build.sh` | Rebuilds the palette and the near and far GLBs of all (or the named) models; the debris have a near model only. |

## Running

```sh
tools/blender/build.sh                 # palette, every near model and every far model
tools/blender/build.sh sedan scooter   # palette and the near and far models of the named keys
python3 tools/blender/make_palette.py  # palette only

# One model; --out writes the GLB to a trial folder instead of public/, --preview renders the
# sheet and the close view; --far builds the far model <key>.far.glb instead of <key>.glb
blender --background --factory-startup --python tools/blender/models/sedan.py -- \
  --out .tmp/blender-trial --preview .tmp/blender-trial
blender --background --factory-startup --python tools/blender/models/sedan.py -- --far

# The five wheels alone, near above and far below
blender --background --factory-startup --python-expr "import sys; sys.path.insert(0, 'tools/blender'); \
  from lib.preview import render_wheel_sheet; render_wheel_sheet('.tmp/blender-trial/wheels.png')"
npx vitest run src/render/vehicles/model-structure.test.js
```

Run from the repository root. Keep trial output under `.tmp/<topic>/`. Never run more than about
five Blender processes at once. Two runs of the same script write the same bytes.

A model script starts like this:

```python
# SPDX-License-Identifier: GPL-2.0-or-later
"""Sedan: a four-door city sedan."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import model_spec, paint_by, reset_scene, wheel_spec
from lib.export import export_model
from lib.shapes import anchor, box, finish, join, loft, mirror_ring, mirrored, wheel

reset_scene()
spec = model_spec('sedan')          # size, family, wheel kind, triangle cap of this detail level
r = wheel_spec(spec['wheel'])['radius']
# ... build parts in the vehicle frame, give every face a palette cell ...
body = finish(join('body', parts))
export_model('sedan', body, {
    'wheel-front-left': wheel('wfl', 'car', (0.79, r, 1.36)),
    'wheel-front-right': wheel('wfr', 'car', (-0.79, r, 1.36), right=True),
    'wheel-back-left': wheel('wbl', 'car', (0.79, r, -1.32)),
    'wheel-back-right': wheel('wbr', 'car', (-0.79, r, -1.32), right=True),
})
```

## Contract

### Near and far models

Each model script builds the near model by default and the far model with `--far`
(`lib.core.FAR`). Debris has only a near model. Both files of a key obey this whole contract:
the same nodes, wheel pivots and rider anchors (within 1 mm) and the same size (within 2 %).
`recentre` counts a wheel as its round tyre, not its polygon, so both levels shift alike. The near
model is for the agents nearest the player and the player's own vehicle, the far model for every
other agent. A part that sets the model's extreme in x or z belongs in both levels, never in
`detail(...)`.

In far mode the builders keep the light recipe: no curve resampling (`smooth` is ignored), one
bevel segment, 6-segment arches, sharp edges above 35°, the 12- and 10-segment wheels, and parts
wrapped in `detail(...)` left out (`detail` of a list gives an empty list there, so
`[*detail([...])]` works at both levels). A script needs no far-specific code beyond `detail`.

### Frame, units, ground

- **Vehicle frame** (the glTF file's frame): **front +Z, left +X, up +Y**, metres. Every builder
  takes vehicle-frame points; `V(x, y, z)` converts one to Blender (front −Y, left +X, up +Z) and
  the Y-up export converts back. Do not rotate the scene to fix a model's heading.
- **Ground** at y = 0: the lowest point of the model, tyres included, is at y = 0.
- **Centred**: the bounding box of the whole model (body and wheels) is centred on x = 0 and
  z = 0.
- **Size**: the bounding box matches `size` `[width x, height y, length z]` in the manifest:
  width and length within 5 %, height within 8 %. Mirrors and handlebars count in the width.
- Cars, trucks and the bus are fitted per axis to their traffic footprint (car and taxi
  4.5 × 1.8 m, the truck group 6.0 × 2.1 m, bus 10.5 × 2.5 m) and the wheels take the same scale.
  The declared sizes are those footprints, so the fit is 1:1 and the wheels stay round; do not
  change a size's length-to-width ratio. Motorbikes are scaled uniformly to their pose length,
  so they are 1.9 m long (`MOTORBIKE_LENGTH_M`).

### Nodes

Each GLB holds only these nodes, all at the scene root, each with a translation only (no
rotation, scale, matrix or children):

| Family | Keys | Mesh nodes | Empty nodes |
| --- | --- | --- | --- |
| `car` | sedan, taxi, hatchback-sports, suv, van, truck, delivery, truck-flat | `body`, `wheel-front-left`, `wheel-front-right`, `wheel-back-left`, `wheel-back-right` | — |
| `bus` | bus | same as `car` | — |
| `bike` | scooter, underbone, sportbike | `body`, `wheel-front`, `wheel-back` | `seat`, `pillion` |
| `debris` | debris-bumper, debris-door, debris-tire | `body` | — |

- `body` is one joined mesh with one primitive.
- One material, `palette`, a placeholder: the GLB carries **no image, texture, sampler or glTF
  extension**, and no compression. The game puts its own material with the palette on every mesh.
- Every primitive has `POSITION`, `NORMAL` and `TEXCOORD_0` and nothing else.

### Wheels

- Each wheel node sits on its axle: the node origin is the wheel centre, at y = the tyre radius,
  so the tyre touches the ground. The runtime reads the radius from that height.
- Wheels come only from `wheel(...)` with a canonical kind from the manifest, never resized by
  hand. Identical wheel geometry lets every body of a kind share one instanced wheel set; a
  one-off wheel adds a draw call per body.

  | Kind | Radius | Width | Used by |
  | --- | --- | --- | --- |
  | `car` | 0.31 | 0.205 | sedan, taxi, hatchback-sports, suv (and debris-tire) |
  | `truck` | 0.38 | 0.235 | van, truck, delivery, truck-flat |
  | `bus` | 0.50 | 0.30 | bus |
  | `bike-small` | 0.265 | 0.11 | scooter |
  | `bike-large` | 0.30 | 0.09 | underbone, sportbike |

- The axle runs along x and the outer face (rim and spokes) faces +x. A right-hand wheel is the
  left one turned half round about the vertical, baked into the mesh (`right=True`), because the
  game overwrites a wheel node's rotation to spin and steer it and draws instanced right wheels as
  the left wheel turned half round.
- Near wheels: car, truck and bus 24 segments, one face shown; bike wheels 20 segments, both
  faces shown, centred on x = 0. A tyre with a rounded shoulder and a sidewall, a rim lip, a
  dished rim face (`rim-dark`) with five raised `chrome` spokes and a domed hub cap: 462
  triangles a car, truck or bus wheel, 460 a bike wheel, under the 500 cap.
- Far wheels: 12 segments (car, truck, bus) or 10 (bikes) with alternating spoke faces, 120
  triangles each, the far cap.
- Front wheels at z > 0, rear at z < 0, left at x > 0, right at x < 0.

### Rider anchors (bikes)

`seat` and `pillion` are empties at the rider's and the passenger's hip point, on x = 0, with
`seat` ahead of `pillion`, both between y = 0.5 and 1.1 m. The game bakes a Mini Character there
(`rider-bake.js`, `bakeRider(gltf, clip, [z, y], legPitch)`) with the type's leg angle from
`motorbike.js` (scooter 1.2 rad, feet on the floorboard; underbone 0.85 rad, feet on the pegs),
so leave room for the legs: the procedural bikes use seat `[-0.3, 0.8]`, pillion `[-0.66, 0.83]`
(scooter) and `[-0.28, 0.83]`, `[-0.66, 0.85]` (underbone). Keep `pillion` at least 0.42 m behind
`seat`, or the rider's and the passenger's helmets meet, and the rider's hands within a few
centimetres of the grips (they reach about 0.8 m ahead of the hip point).

### Bus and debris

- Bus: HCMC city bus in a fixed green and white livery (`bus-green`, `white`), not paintable;
  the passenger doors are on the right side (−x); two axles, the rear tyre drawn as one wide
  wheel.
- Debris: real size, lying on the ground as it would after a crash (bumper on its back, door
  flat, tyre on its side). `debris-tire` is `wheel_mesh('...', 'car')` turned flat.

### Palette and paint cells

`public/models/vehicles/palette.png` is 256 × 128 px: 8 columns × 4 rows of flat 32 × 32 px cells.
Cells are `[column, row]` counted from the top left, as glTF UVs (v down) and `paintFromUv`
(`col = floor(u · 8)`, `row = floor(v · 4)`) count them. Each face gets one cell by name
(`set_cell`, `paint_by`, or the `cell` argument of a builder); `export_model` writes every UV of
the face to the cell centre and fails on a face with no cell.

| Row | Cells (column 0 → 7) |
| --- | --- |
| 0, **paint** | `paint-white`, `paint-silver`, `paint-red`, `paint-blue`, `paint-yellow`, `paint-green`, `paint-orange`, `paint-teal` |
| 1, trim | `white`, `trim-black`, `dark-grey`, `mid-grey`, `chrome`, `rubber`, `bus-green`, `accent-yellow` |
| 2, glass and lamps | `glass`, `glass-light`, `headlamp`, `tail-lamp`, `indicator`, `lamp-clear`, `plate-white`, `plate-yellow` |
| 3, materials | `seat-black`, `seat-brown`, `interior`, `wood`, `tarp-blue`, `metal-dark`, `rim-dark`, `light-grey` |

- **Row 0 is the paint row.** Its cells are the paint cells of every paintable body:
  `[[0, 0], [1, 0], [2, 0], [3, 0], [4, 0], [5, 0], [6, 0], [7, 0]]`. A variant colour replaces
  them; the cell's hue is only the colour shown when a pose keeps the model's own paint (scripted
  cars). Every paint cell has a linear maximum channel of 0.8 (`PAINT_VALUE_REF`), so a variant
  colour lands exactly.
- Use paint only for painted body panels (and a bike's painted covers). Glass, lamps, plates,
  tyres, trim, seats and the bus livery use the fixed rows. Wheels never use paint.
- Lamps are coloured geometry: `headlamp` lenses at the front and `tail-lamp` lenses at the rear
  (the test checks their side), `indicator` at the corners. The game draws the lit glows itself:
  for cars at the front corners about 0.38 × height up (at most 0.75 m) and the brake lamps
  about 0.48 × height up (at most 1.0 m), 0.22 m in from the sides; place the lenses there.
  Bikes and the bus take their glow points from the procedural models (`lamps` in
  `src/render/vehicles/motorbike.js` and `bus.js`: scooter brake lamp at `[0, 0.68, -0.97]`,
  front indicators near `[±0.13, 0.89, 0.64]`; bus brake lamps at `[±1.0, 1.25, rear]`, front
  indicators at `[±1.12, 0.78, front]`); keep lenses near them, or tell the integrator to move
  the glow points.

### Shape and budgets

- Model real proportions from profiles and sections (`loft`, `extrude`), with bevels on visible
  edges, then `finish` (smooth shading, sharp edges above 40° in the near model and 35° in the
  far one, plus edges a builder marked hard, and face-weighted normals). Glass, lamps, number
  plates (blank, no text), mirrors, grilles and door lines are geometry in their own cells. No
  brand marks, logos or text.
- **Smooth curves.** Author a few sections or outline points as control points and pass
  `smooth=True` to `loft` or `extrude`: the near model inserts points on a centripetal
  Catmull-Rom spline through them, so authored points, sizes, arch positions and wheel fits hold.
  Density rule: on a curve of radius above 5 cm neighbouring faces turn by at most 15°, on a
  smaller one by at most 30°, with at most `max_steps` pieces per authored span (default 2; raise
  it where the cap allows). Points listed in `corners` (ring points) or `station_corners`
  (sections), and any point that turns by more than `corner_angle` (55°), stay hard, and listed
  corners stay sharp edges whatever their angle. A loft's `cell(i, j)` still gets authored
  indices. Do not use a subdivision-surface modifier on a shell: it shrinks the cage and breaks
  the size and arch fit.
- **Bevels.** `box` and `extrude` default to two bevel segments in the near model (`bevel_segments`)
  and one on parts thinner than 3 cm and in the far model; pass three on large radii (cab and
  cargo-box corners, a bus roof edge, bumpers). Arches default to 12 segments in the near model.
  Cylinders thicker than 4 cm take 12–16 segments; exhausts, fork tubes and mirror stalks stay 8.
- Hard edges only where a real vehicle has one: glass recess, shut lines, lamp housings, bumper
  splits, cargo-box edges. Thin parts stay at least 2 cm thick and decals keep their offset, so
  nothing shimmers or z-fights. Spend triangles on curvature, not on small parts; no interior
  (the glass is opaque), no wipers or aerials.
- Triangle caps (the manifest's `triCap` for the near body, `farTriCap` for the far body,
  `wheelTriCap` and `wheelFarTriCap` per wheel):

  | Part | Near | Far |
  | --- | --- | --- |
  | Bike body (scooter, underbone, sportbike) | 2,000 | 800 |
  | Car body (sedan, taxi, hatchback-sports, suv) | 6,000 | 1,500 |
  | Truck group body (van, truck, delivery, truck-flat) | 6,500 | 1,800 |
  | Bus body | 8,000 | 2,000 |
  | Wheel, every kind | 500 | 120 |
  | Debris | 600 | none |

- The caps come from the 400,000-triangle budget of the 120-agent mix in
  `src/render/actors-instanced.test.js` (90 motorbikes, 21 cars and taxis, 6 trucks, 3 buses).
  At most 24 agents are drawn with near models; in the worst case those are the 3 buses, 6 trucks
  and 15 cars: 3 × (8,000 + 2,000) + 6 × (6,500 + 2,000) + 15 × (6,000 + 2,000) = 201,000. The
  other 96 are far models: 90 × (800 + 240) + 6 × (1,500 + 480) = 105,480. The baked riders
  (Mini Characters of 690–800 triangles plus a helmet, one per bike and a pillion on about one in
  five) take about 86,000, for a total of about 392,500. Do not raise a cap without redoing this
  sum. A cap is a ceiling, not a target. The wheel kinds make five far wheel sets plus at most
  five near ones; the integrator checks the set cap.
- `export_model` prints vertices per triangle for each mesh. A smooth near body comes out near
  0.9 or less for cars and bikes and 1.1 or less for the truck group and the bus; a much higher
  number means most edges are split and the body still shades flat.
- Never use another model, scan or generated mesh as a base, reference layer, bake source or
  texture. Every shape comes from the script.

### Checks

`src/render/vehicles/model-structure.test.js` reads each near and far GLB the manifest lists and
checks the rules above: no extension or image, the node set and translation-only nodes, ground,
centre and size, the triangle caps of its level, every triangle inside one cell, unit normals that
never face away from their triangle (a flipped or folded face fails), paint-row triangles on
paintable bodies only, headlamps ahead of tail lamps, wheels on their axles and sides, and bike
anchors; and that a key's near and far files agree on nodes, pivots, anchors and size. A file not
built yet shows as a todo; a file in the folder that is not in the manifest fails.

## Licence

The scripts in this folder are **GPL-2.0-or-later** (SPDX header in each file, note in
[`LICENSE`](LICENSE), full text in [`COPYING`](COPYING)), because they call Blender's Python API. What they generate, the GLBs and
the palette under `public/models/vehicles/`, is own work under the game's **Apache-2.0** licence.
