# SPDX-License-Identifier: GPL-2.0-or-later
"""Debris bumper: a car's front bumper cover torn off in a crash, lying on its back on the road.

The cover is a curved shell: its outer face (now facing up) bows out across the middle and its
wrap-around ends bend down to the ground; the upper lip and the lower lip fall away to either
side. The shell is a thin slab under that surface. Painted outer face, an unpainted black
lower grille strip along one lip, a blank plate recess and dark plastic underneath.
"""

import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import V, model_spec, new_bmesh, new_object, paint_by, reset_scene  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import finish, recentre  # noqa: E402

KEY = 'debris-bumper'
PAINT = 'paint-silver'
reset_scene()
spec = model_spec(KEY)
THICK = 0.022

# Across the car (x): stations from the middle out; at the ends the cover wraps round the corner,
# which on its back means it bends down to the road.
XS = [0.0, 0.26, 0.52, 0.68, 0.78, 0.85]
# Share of the face height lost towards the ends; the very end edge rests on the road.
DROP = [0.0, 0.0, 0.05, 0.2, 0.5, 1.0]
# Up the bumper face (now along z): stations from the lower lip to the upper lip and the
# height of the outer face above the road at each.
VS = [-0.18, -0.13, -0.05, 0.04, 0.12, 0.18]
CROWN = [0.07, 0.22, 0.3, 0.32, 0.27, 0.18]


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


xs = sorted({-x for x in XS} | set(XS))
grid = []
for v, crown in zip(VS, CROWN):
    row = []
    for x in xs:
        drop = DROP[XS.index(abs(x))]
        y = THICK + (crown - THICK) * (1.0 - drop)
        row.append((x, y, v))
    grid.append(row)
shell = thick_sheet('shell', grid, THICK)


def cell(c, n):
    x, y, z = c
    if n[1] < -0.2:
        return 'dark-grey'                       # bare plastic underneath
    if abs(n[1]) < 0.4 and abs(n[0]) < 0.6:
        return 'dark-grey'                       # cut edges of the lips
    if z < VS[1] + 0.01:
        return 'trim-black'                      # lower grille strip
    if abs(x) < 0.27 and VS[2] - 0.01 < z < VS[3] + 0.01:
        return 'trim-black'                      # plate recess
    return PAINT


paint_by(shell, cell)
body = finish(shell)
recentre([body])
export_model(KEY, body)
