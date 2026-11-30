# Vehicle models in Blender

Scripts that build every vehicle model of the game from scratch, headless, and write them to
`public/models/vehicles/`. The GLBs and the palette are committed; Blender is not part of
`npm run build` or CI. Built and checked with **Blender 5.3.0** (glTF exporter 5.3.43).

| Path | What |
| --- | --- |
| `manifest.json` | The one list of model keys, families, declared sizes, triangle caps, canonical wheels and palette cells. The Python helpers and `src/render/vehicles/model-structure.test.js` both read it. |
| `make_palette.py` | Writes `public/models/vehicles/palette.png` from the manifest (standard library only). |
| `lib/core.py` | Scene reset, the vehicle frame (`V`), manifest access, palette cells and UVs. |
| `lib/shapes.py` | Builders: `box`, `loft` with `mirror_ring`, `extrude` with `arch` (wheel-arch cut-outs), `cylinder`, `lens` (lamps), `plate`, `panel` (glass), `side_mirror`, `wheel` and `wheel_mesh`, `anchor`, `mirrored` and `pair` (left part plus its mirror), `join`, `finish`. |
| `lib/export.py` | `export_model`: checks names, caps and cells, bakes transforms, writes the GLB. |
| `lib/preview.py` | Render sheet (front, left side, rear, three-quarter) for a look check. |
| `models/<key>.py` | One script per model key. |
| `build.sh` | Rebuilds the palette and all (or the named) models. |

## Running

```sh
tools/blender/build.sh                 # palette and every model
tools/blender/build.sh sedan scooter   # palette and the named models
python3 tools/blender/make_palette.py  # palette only

# One model; --out writes the GLB to a trial folder instead of public/, --preview renders a sheet
blender --background --factory-startup --python tools/blender/models/sedan.py -- \
  --out .tmp/blender-trial --preview .tmp/blender-trial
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
spec = model_spec('sedan')          # size, family, wheel kind, triangle cap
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
- Car, truck and bus wheels: 12 segments, one face shown. Bike wheels: 10 segments, both faces
  shown, centred on x = 0. Each is 120 triangles, the cap per wheel.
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
  edges, then `finish` (smooth shading, sharp edges above 35°, face-weighted normals). Glass,
  lamps, number plates (blank, no text), mirrors, grilles and door lines are geometry in their own
  cells. No brand marks, logos or text.
- Body triangle caps (the manifest's `triCap`): bike 800, car 1,500, truck group 1,800, bus 2,000,
  debris 300; wheels 120 each. They come from the 250,000-triangle budget of the 120-agent mix in
  `src/render/actors-instanced.test.js` (90 motorbikes, 21 cars and taxis, 6 trucks, 3 buses):
  at the caps the vehicles take 90 × (800 + 240) + 21 × (1,500 + 480) + 6 × (1,800 + 480) +
  3 × (2,000 + 480) ≈ 156,000 triangles, and the baked riders (Mini Characters of 690–800
  triangles plus a helmet, one per bike and a pillion on about one in five) about 86,000, which
  leaves under 10,000 for everything else. Do not raise a cap without redoing this sum. The wheel
  kinds add up to five wheel sets against the test's 40-set cap; the integrator checks that.
- Never use another model, scan or generated mesh as a base, reference layer, bake source or
  texture. Every shape comes from the script.

### Checks

`src/render/vehicles/model-structure.test.js` reads each GLB listed in the manifest and checks
the rules above: no extension or image, the node set and translation-only nodes, ground, centre
and size, triangle caps, every triangle inside one cell, paint-row triangles on paintable bodies
only, headlamps ahead of tail lamps, wheels on their axles and sides, and bike anchors. A key
whose GLB is not built yet shows as a todo; a file in the folder that is not in the manifest
fails.

## Licence

The scripts in this folder are **GPL-2.0-or-later** (SPDX header in each file, note in
[`LICENSE`](LICENSE), full text in [`COPYING`](COPYING)), because they call Blender's Python API. What they generate, the GLBs and
the palette under `public/models/vehicles/`, is own work under the game's **Apache-2.0** licence.
