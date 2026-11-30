# SPDX-License-Identifier: GPL-2.0-or-later
"""Debris bumper: a car's front bumper cover torn off in a crash, lying on the road the right way up.

The cover is the sedan's front bumper. Up its face, from the road: the black lower lip, the
lower intake (black slats on a dark ground) with the blank plate on its middle, then the paint of
the upper roll, which runs back over the top to the cut upper lip at the back. An indicator sits
at each end of the intake, level with it, as on the sedan. The intake is flush bands of the face
in their own cells; the plate and the indicators are thin panels laid onto the face.

It is one loft across the car (x) of a solid cross section: the outer face from the lower lip
up over the roll and down to the upper lip, closed under it by the underside on the road. The
face points are placed so the section turns by under 40 degrees at each, so it shades smooth.
Towards the ends the wrap-around corners sweep back and drop a little, in a curve that starts
gently, and each end closes in a rounded nose in paint: the last stations shrink the section on a
quarter-circle schedule towards the middle of its foot on the road, so the bottom stays on the
road and the cap left at the tip is tiny.
"""

import math
import sys
from pathlib import Path

from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import model_spec, reset_scene  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import decal, finish, join, loft, recentre  # noqa: E402

KEY = 'debris-bumper'
PAINT = 'paint-silver'
reset_scene()
spec = model_spec(KEY)
HALF = spec['size'][0] / 2

# Cross section as (w, y): w towards the front of the cover, y up. From the lower lip on the
# road (jutting a centimetre, as the sedan's splitter) up the near-vertical face, over the roll,
# down the back to the cut upper lip, and back to the road; the last span is the underside.
PROFILE = [(0.188, 0.0), (0.177, 0.062), (0.167, 0.100), (0.156, 0.138), (0.142, 0.176), (0.124, 0.214),
           (0.098, 0.252), (0.064, 0.284), (0.024, 0.305), (-0.02, 0.315), (-0.065, 0.308), (-0.108, 0.282),
           (-0.143, 0.236), (-0.167, 0.172), (-0.18, 0.08), (-0.176, 0.0)]
BACK = -0.18
LIP, INTAKE = 0, (1, 2, 3, 4)       # ring spans: the lower lip, then the intake's four slat bands
UNDERSIDE = len(PROFILE) - 1

INTAKE_HALF = 0.54
BEND_START, BEND_END = 0.45, 0.72   # the wrap-around corner sweeps back and drops between these
SWEEP, DROP = 0.2, 0.3              # share of the depth and of the height the corner loses by its end
# Stations across the car (x), the right half, closer together in the corner. Past BEND_END the
# end closes on a quarter circle: (x, scale of the section towards the middle of its foot); the
# last one stands at the half width.
XS = [0.26, BEND_START, INTAKE_HALF, 0.63, BEND_END]
NOSE = [(BEND_END + (HALF - BEND_END) * math.sin(math.radians(a)) / math.sin(math.radians(84)),
         math.cos(math.radians(a))) for a in (35, 62, 84)]


def bend(x):
    """How far the corner has bent at x: 0 up to BEND_START, rising from a flat start to 1 at
    BEND_END."""
    t = min(1.0, max(0.0, (abs(x) - BEND_START) / (BEND_END - BEND_START)))
    return 1 - math.cos(0.5 * math.pi * t)


def section(x, scale=1.0):
    """Closed cross section at x as (w, y); towards the ends the face sweeps back towards the
    upper lip and the section drops, and `scale` shrinks it towards the middle of its foot."""
    f = bend(x)
    depth, lift = 1 - SWEEP * f, 1 - DROP * f
    ring = [(BACK + (w - BACK) * depth, y * lift) for w, y in PROFILE]
    if scale == 1.0:
        return ring
    mid = (ring[0][0] + ring[-1][0]) / 2
    return [(mid + scale * (w - mid), scale * y) for w, y in ring]


half = [(x, 1.0) for x in XS] + NOSE
stations = sorted({(-x, s) for x, s in half} | set(half))
xs = [x for x, _ in stations]
# The loft runs along its own z: the ring's first coordinate is -w, so a quarter turn about the
# vertical afterwards brings the loft's z onto x and the section's w onto the front (+z).
SECTIONS = [(x, [(-w, y) for w, y in section(x, s)]) for x, s in stations]


def cell(i, j):
    """Cell of the quad between stations i and i + 1, ring span j."""
    xm = abs((xs[i] + xs[i + 1]) / 2)
    if j == UNDERSIDE:
        return 'dark-grey'                # bare plastic on the road
    if xm > BEND_END:
        return PAINT                      # the rounded nose closes in paint
    if j == LIP:
        return 'trim-black'
    if xm < INTAKE_HALF and j in INTAKE:
        return 'dark-grey' if j % 2 else 'trim-black'
    return PAINT


shell = loft('shell', SECTIONS, cell, cap_cell=PAINT)
shell.data.transform(Matrix.Rotation(math.pi / 2, 4, 'Z'))
shell.data.transform(Matrix.Translation((0, 0, -min(v.co.z for v in shell.data.vertices))))


def on_face(name, x0, x1, ys, cell_name):
    """Thin panel laid onto the face, seen from the front: from x0 to x1, with rows at heights
    `ys`."""
    cols = (x0, (x0 + x1) / 2, x1)
    return decal(name, shell, [[((x, y, 0.6), (0, 0, 1)) for x in cols] for y in ys], cell_name,
                 offset=0.006, skirt=cell_name)


# Blank plate on the intake's middle, its middle row on a face point; an indicator at each end of
# the intake, level with it.
plate = on_face('plate', -0.25, 0.25, (0.075, 0.138, 0.192), 'plate-white')
indicators = [on_face(f'indicator-{k}', x0, x0 + 0.09, (0.105, 0.17), 'indicator') for k, x0 in ((0, 0.585), (1, -0.675))]

body = finish(join('body', [shell, plate, *indicators]), weighted=False)
recentre([body])
export_model(KEY, body)
