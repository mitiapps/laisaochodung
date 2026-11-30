# SPDX-License-Identifier: GPL-2.0-or-later
"""Debris door: a car's front door torn off in a crash, lying flat on the road, outer skin up.

The door panel is a gently curved skin (convex across its height, as on the car) given its
thickness as a slab under it; its front edge is the hinge side. Above it the window frame rises
in a slanted trapezium with the cracked window still in it. A chrome handle and the black belt
strip sit on the skin; the inner trim faces the road.

Lying flat: the door's length runs along x (hinge side at +x), its height along z (sill at -z).
"""

import math
import sys
from pathlib import Path

import bmesh
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import V, model_spec, new_bmesh, new_object, paint_by, reset_scene  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import box, finish, join, panel, recentre  # noqa: E402

KEY = 'debris-door'
PAINT = 'paint-silver'
reset_scene()
spec = model_spec(KEY)
LENGTH, _, SPAN = spec['size']   # along x, (thickness up), door height along z
THICK = 0.075
SILL, BELT, TOP = -SPAN / 2, 0.13, SPAN / 2
HINGE, REAR = LENGTH / 2, -LENGTH / 2

# Door skin stations: along the door (x) and up the door (z, sill to belt), with the height of
# the outer skin above the road (the skin bows out at the shoulder below the belt).
SKIN_X = [REAR, -0.26, 0.0, 0.26, HINGE]
SKIN_Z = [SILL, -0.32, -0.12, 0.04, BELT]
SKIN_Y = [THICK + 0.004, THICK + 0.022, THICK + 0.03, THICK + 0.026, THICK + 0.012]
# Front and rear edges turn down a little, as the skin wraps the door's shut faces.
EDGE_DROP = {REAR: 0.008, HINGE: 0.012}


def thick_sheet(name, grid, thickness):
    """Closed slab under a grid of vehicle-frame points (rows of columns): the grid is the top
    skin, a copy `thickness` straight below it the underside, and walls close the rim. Faces are
    made one by one, so the exported bytes are the same on every run."""
    bm = new_bmesh()
    top = [[bm.verts.new(V(x, y, z)) for x, y, z in row] for row in grid]
    low = [[bm.verts.new(V(x, y - thickness, z)) for x, y, z in row] for row in grid]
    rows, cols = len(grid), len(grid[0])
    for r in range(rows - 1):
        for c in range(cols - 1):
            bm.faces.new((top[r][c], top[r][c + 1], top[r + 1][c + 1], top[r + 1][c]))
            bm.faces.new((low[r][c], low[r + 1][c], low[r + 1][c + 1], low[r][c + 1]))
    rim = ([(0, c) for c in range(cols)] + [(r, cols - 1) for r in range(1, rows)]
           + [(rows - 1, c) for c in range(cols - 2, -1, -1)] + [(r, 0) for r in range(rows - 2, 0, -1)])
    for (r0, c0), (r1, c1) in zip(rim, rim[1:] + rim[:1]):
        bm.faces.new((top[r0][c0], low[r0][c0], low[r1][c1], top[r1][c1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return new_object(name, bm)


skin = thick_sheet('skin', [[(x, y - EDGE_DROP.get(x, 0.0), z) for x in SKIN_X] for z, y in zip(SKIN_Z, SKIN_Y)], THICK)
# The bottom of the solidified skin must sit on the road.
bottom = min(v.co.z for v in skin.data.vertices)
skin.data.transform(Matrix.Translation((0, 0, -bottom)))


def skin_cell(c, n):
    x, y, z = c
    if n[1] < -0.5:
        return 'interior'                       # inner door trim, facing the road
    if n[1] < 0.5:
        return 'dark-grey'                      # shut faces round the edge
    return PAINT


paint_by(skin, skin_cell)

# Window frame: a slanted trapezium (the A pillar side leans back towards the rear) of thin bars,
# with the window glass inside.
FRAME_Y = 0.03
BAR = 0.035
FRONT_TOP = HINGE - 0.28          # the frame's front post leans back from the hinge corner
corners = [(HINGE - 0.04, BELT), (FRONT_TOP, TOP - BAR / 2), (REAR + 0.06, TOP - BAR / 2), (REAR + 0.02, BELT)]


def bar(name, a, b):
    """Frame bar between two (x, z) points, lying flat."""
    (x0, z0), (x1, z1) = a, b
    length = ((x1 - x0) ** 2 + (z1 - z0) ** 2) ** 0.5
    obj = box(name, (length + BAR, FRAME_Y, BAR), ((x0 + x1) / 2, FRAME_Y / 2, (z0 + z1) / 2), PAINT)
    # Turn the bar from along x onto the segment's direction about the vertical (Blender's -y is
    # the vehicle's z, hence the sign).
    angle = -math.atan2(z1 - z0, x1 - x0)
    centre = V((x0 + x1) / 2, 0, (z0 + z1) / 2)
    obj.data.transform(Matrix.Translation(centre) @ Matrix.Rotation(angle, 4, 'Z') @ Matrix.Translation(-centre))
    return obj


frame = [bar(f'frame-{i}', corners[i], corners[i + 1]) for i in range(3)]
paint_by(frame[1], lambda c, n: 'trim-black' if n[1] > 0.5 else None)   # black upper rail seal
glass = panel('glass', [(x, FRAME_Y * 0.6, z) for x, z in reversed(corners)], 'glass-light')
if glass.data.polygons[0].normal.z < 0:
    glass.data.flip_normals()

# Belt strip along the top of the skin, the door handle, and the mirror sail at the hinge corner.
skin_top = THICK + 0.012
details = [
    box('belt-strip', (LENGTH - 0.06, 0.012, 0.03), (0, skin_top + 0.004, BELT - 0.02), 'trim-black'),
    box('handle', (0.16, 0.014, 0.035), (-0.3, THICK + 0.026 + 0.008, 0.0), 'chrome', bevel=0.004),
    box('mirror-sail', (0.11, 0.03, 0.08), (HINGE - 0.17, FRAME_Y / 2 + 0.002, BELT + 0.055), 'trim-black'),
]

body = finish(join('body', [skin, *frame, glass, *details]))
recentre([body])
export_model(KEY, body)
