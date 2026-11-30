# SPDX-License-Identifier: GPL-2.0-or-later
"""Van: a 16-seat high-roof minibus of the kind that runs intercity and shuttle routes on
Vietnamese roads (about 6 m long, a short sloping hood, a steep windscreen and a tall, slab-sided
passenger body with a row of side windows).

The body is one loft from the rear doors to the nose, each cross section worked out from
side-profile tables as in the sedan: centre-line height, belt line, window top, roof and belt
widths, sill. Windows and pillars are bands of that surface in their own cells; the wheel arches
are cut by raising the sill over each axle. The passenger sliding door is on the right (-x), the
kerb side; its seams and rail are built on that side only. Lamps and grille are decals laid onto
the shell; bumpers, plates and mirrors are separate parts joined into the body.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import model_spec, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    box, decal, door_mirror, finish, join, lens, loft, mirror_ring, mirrored, pair, panel, plate, recentre, wheel,
)

KEY = 'van'
PAINT = 'paint-white'
reset_scene()
spec = model_spec(KEY)
KIND = spec['wheel']
R = wheel_spec(KIND)['radius']
WIDTH = wheel_spec(KIND)['width']

FRONT_AXLE = 2.05
REAR_AXLE = -1.70
ARCH = 0.46           # wheel-arch radius over the axle
FLARE = 0.015         # outward flare of the lower side over each axle
SIDE_HALF = 0.95      # half width of the body side; the mirrors reach the declared 2.1 m
TRACK = SIDE_HALF - 0.02 - WIDTH / 2   # wheel centre; the tyre face sits just inside the side
CLEARANCE = 0.30

# Key z positions along the body, back to front.
TAIL, NOSE = -2.92, 2.94
ROOF_BACK = -2.84         # rear roof edge rounds down into the rear doors
ROOF_FRONT = 1.10         # roof starts to fall into the windscreen
SCREEN_TOP = 1.22         # top of the windscreen
COWL = 1.95               # base of the windscreen
HOOD_END = 2.80           # leading edge of the short hood
FACE = (2.88, 2.92)       # sections down the upright nose face

# Side windows (z ranges in the window band); the bands between them are body-colour pillars.
WINDOWS = [(-2.78, -2.45), (-2.35, -1.52), (-1.42, -0.55), (-0.45, 0.38), (0.48, SCREEN_TOP)]


def table(z, points):
    """Piecewise-linear value of a (z, value) table at z (ends held)."""
    if z <= points[0][0]:
        return points[0][1]
    for (z0, v0), (z1, v1) in zip(points, points[1:]):
        if z <= z1:
            t = (z - z0) / (z1 - z0)
            return v0 + (v1 - v0) * t
    return points[-1][1]


# Centre-line top: rear doors, flat high roof, windscreen, short hood, upright nose.
TOP = [(TAIL, 2.30), (-2.89, 2.40), (ROOF_BACK, 2.45), (ROOF_FRONT, 2.45), (SCREEN_TOP, 2.40),
       (COWL, 1.36), (2.05, 1.33), (2.62, 1.17), (HOOD_END, 1.10), (FACE[0], 1.04), (FACE[1], 0.94),
       (NOSE, 0.80)]
# Belt line (bottom of the side windows); on the hood, its side edge.
BELT = [(TAIL, 1.30), (COWL, 1.30), (2.05, 1.28), (2.62, 1.13), (HOOD_END, 1.06), (FACE[0], 1.0),
        (FACE[1], 0.90), (NOSE, 0.77)]
# Half width at the belt; the glass leans in a little above it.
BELT_HALF = [(TAIL, 0.86), (-2.89, 0.915), (ROOF_BACK, 0.935), (2.62, 0.935), (HOOD_END, 0.92),
             (FACE[0], 0.89), (FACE[1], 0.85), (NOSE, 0.79)]
# Half width of the roof flat (or of the hood crown).
ROOF_HALF = [(TAIL, 0.74), (ROOF_BACK, 0.80), (ROOF_FRONT, 0.80), (COWL, 0.84), (HOOD_END, 0.78),
             (NOSE, 0.62)]
# Half width of the body side below the belt, the widest line of the shell.
SIDE = [(TAIL, 0.88), (-2.89, 0.93), (ROOF_BACK, SIDE_HALF), (2.62, SIDE_HALF), (HOOD_END, 0.94),
        (FACE[0], 0.91), (FACE[1], 0.87), (NOSE, 0.81)]
# Bottom edge without the arches: the overhangs rise for the approach and departure angles.
BOTTOM = [(TAIL, 0.48), (-2.70, 0.36), (-2.40, CLEARANCE), (2.45, CLEARANCE), (2.75, 0.40), (NOSE, 0.44)]


def bottom(z):
    """Sill height, raised in a half circle over each axle."""
    y = table(z, BOTTOM)
    for zc in (FRONT_AXLE, REAR_AXLE):
        d = z - zc
        if abs(d) <= ARCH:
            y = max(y, R + math.sqrt(ARCH * ARCH - d * d))
    return y


def flare(z):
    """Outward flare of the lower side, smooth over each arch."""
    for zc in (FRONT_AXLE, REAR_AXLE):
        d = abs(z - zc) / (ARCH + 0.14)
        if d < 1:
            return FLARE * 0.5 * (1 + math.cos(math.pi * d))
    return 0.0


def in_arch(z):
    return any(abs(z - zc) < ARCH - 1e-6 for zc in (FRONT_AXLE, REAR_AXLE))


# Points of a half ring, top centre to bottom centre; band k runs from point k to point k + 1.
P_TOP, P_ROOF, P_CORNER, P_WTOP, P_BELT, P_SHOULDER, P_DOOR, P_LOWER, P_SILL, P_BOTTOM = range(10)
B_CENTRE = (P_TOP,)              # roof, windscreen and hood middle
B_WINDOW = P_WTOP                # side windows
B_CLAD = P_LOWER                 # black lower cladding along the sill
B_UNDER = P_SILL                 # underside and wheel wells


def section(z):
    """Left half of the cross section at z, top centre to bottom centre."""
    top = table(z, TOP)
    belt = table(z, BELT)
    bh = table(z, BELT_HALF)
    rh = min(table(z, ROOF_HALF), bh - 0.08)
    side = table(z, SIDE)
    bot = bottom(z)
    green = top - belt           # glasshouse height; small on the hood
    edge = min(0.03, 0.3 * green)
    roof_y = top - edge
    wx = bh - 0.02
    wtop = min(belt + 0.70 * green, roof_y - 0.12 * green)
    corner = (rh + 0.85 * (wx - rh), roof_y - 0.45 * (roof_y - wtop))
    shoulder = belt - min(0.08, 0.3 * (belt - bot))
    h = shoulder - bot
    f = flare(z)
    return [
        (0.0, top),
        (rh, roof_y),
        corner,
        (wx, wtop),
        (bh, belt),
        (side, shoulder),
        (side + f, bot + 0.45 * h),
        (side - 0.01 + f, bot + 0.1 * h),
        (side - 0.05 + 0.5 * f, bot),
        (0.0, bot),
    ]


ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]
ZS = sorted({
    TAIL, -2.89, ROOF_BACK, ROOF_FRONT, SCREEN_TOP, COWL, 2.62, HOOD_END, *FACE, NOSE,
    *[w for win in WINDOWS for w in win],
    *[round(FRONT_AXLE + d, 4) for d in ARCH_STEPS], *[round(REAR_AXLE + d, 4) for d in ARCH_STEPS],
})
SECTIONS = [(z, mirror_ring(section(z))) for z in ZS]
HALF = len(section(0.0))
RING = 2 * HALF - 2


def band(j):
    """Band of a ring edge, counted on the left half from the top centre (0) to the underside."""
    return j if j < HALF - 1 else RING - 1 - j


def in_window(z):
    return any(z0 < z < z1 for z0, z1 in WINDOWS)


def body_cell(i, j):
    """Cell of the loft quad between sections i and i + 1, ring edge j."""
    zm = (ZS[i] + ZS[i + 1]) / 2
    b = band(j)
    if b == B_UNDER:
        return 'trim-black'                      # underside and wheel wells
    if b == B_CLAD:
        return 'trim-black'                      # sill cladding and the inner arch lip
    if b == P_DOOR and in_arch(zm):
        return 'trim-black'
    if SCREEN_TOP < zm < COWL:                   # windscreen and the front door glass
        return 'glass' if b in (*B_CENTRE, B_WINDOW) else PAINT
    if b == B_WINDOW and in_window(zm):
        return 'glass'
    return PAINT


shell = loft('shell', SECTIONS, body_cell, cap_cell=PAINT)


def column(x, z, out, ys):
    """One decal column: points at heights `ys` at (x, z), all cast along `out`."""
    return [((x, y, z), out) for y in ys]


def rows_of(columns):
    """Decal grid (rows of points) from columns listed inner to outer."""
    return [list(r) for r in zip(*columns)]


# Front: tall headlamps at the nose corners wrapping onto the fenders, a grille between them with
# a bright bar, a wide black bumper with the plate.
# The lamp unit is a dark lens round two bright reflectors, so it reads on any paint.
head_cols = [
    column(0.47, NOSE, (0, 0.1, 1), (0.63, 0.69, 0.87, 0.94)),
    column(0.55, NOSE, (0, 0.1, 1), (0.62, 0.68, 0.88, 0.95)),
    column(0.73, NOSE, (0.1, 0.1, 1), (0.62, 0.68, 0.88, 0.96)),
    column(0.82, NOSE, (0.35, 0.1, 1), (0.62, 0.68, 0.89, 0.97)),
    column(0.91, 2.84, (1, 0.05, 0.4), (0.66, 0.72, 0.90, 0.97)),
]


def head_cell(r, c):
    if c == 3:
        return 'indicator'
    return 'headlamp' if r == 1 and c in (1, 2) else 'glass-light'


headlamp = pair(decal('headlamp', shell, rows_of(head_cols), head_cell))
grille = decal('grille', shell, rows_of([
    column(x, NOSE, (0, 0, 1), (0.60, 0.70, 0.735, 0.86)) for x in (-0.45, 0.0, 0.45)
]), lambda r, c: 'chrome' if r == 1 else 'trim-black', skirt='dark-grey')
front_bumper = box('bumper-front', (1.90, 0.30, 0.16), (0, 0.47, 2.95), 'trim-black', bevel=0.03)
front_plate = plate('plate-front', (0, 0.47, 3.037), cell='plate-yellow')

# Rear: two door windows, the door split and handle, tall lamp clusters wrapping round the
# rear corners (brake lamp in the middle, reversing lamp below, indicator above), a high-mounted
# brake lamp under the roof edge, bumper and plate.
rear_glass = pair(lens('rear-glass', (0.42, 1.86, TAIL - 0.004), (0.68, 0.52), 'glass', facing='rear',
                       depth=0.012, bevel=0.0))
rear_split = box('rear-split', (0.014, 1.68, 0.014), (0, 1.40, TAIL), 'dark-grey')
rear_handle = box('rear-handle', (0.12, 0.035, 0.03), (-0.1, 1.24, TAIL - 0.01), 'chrome')
tail_cols = [
    column(0.70, TAIL, (0, 0, -1), (0.72, 0.86, 1.16, 1.32)),
    column(0.80, TAIL, (0.2, 0, -1), (0.72, 0.86, 1.16, 1.32)),
    column(0.92, -2.88, (1, 0, -0.6), (0.72, 0.86, 1.16, 1.32)),
]
TAIL_CELLS = {0: 'lamp-clear', 1: 'tail-lamp', 2: 'indicator'}
tail = pair(decal('tail-lamp', shell, rows_of(tail_cols), lambda r, c: TAIL_CELLS[r]))
high_brake = lens('brake-high', (0, 2.34, TAIL - 0.01), (0.32, 0.05), 'tail-lamp', facing='rear', depth=0.02,
                  bevel=0.0)
rear_bumper = box('bumper-rear', (1.84, 0.22, 0.14), (0, 0.45, TAIL - 0.03), 'trim-black')
rear_plate = plate('plate-rear', (0, 0.70, TAIL - 0.007), facing='rear', cell='plate-yellow')

# Sides: door shut lines on the body side, handles, the sliding door (right side only) with its
# rail along the rear quarter, door mirrors at the windscreen foot.
SEAM = 0.012


def seam(name, z, y0, y1, x=SIDE_HALF):
    """Vertical door shut line on the side at z, from y0 up to y1."""
    return box(name, (SEAM, y1 - y0, SEAM), (x, (y0 + y1) / 2, z), 'dark-grey')


front_doors = pair(join('front-door', [
    seam('door-front-edge', 1.56, 0.40, 1.29),
    seam('door-rear-edge', 0.43, 0.40, 1.29),
    box('door-handle', (0.02, 0.035, 0.13), (SIDE_HALF, 1.16, 0.58), 'chrome'),
]))
slider = mirrored(join('slider', [
    seam('slider-front', 0.38, 0.40, 1.29),
    seam('slider-rear', -0.52, 0.40, 1.29),
    box('slider-handle', (0.02, 0.035, 0.13), (SIDE_HALF, 1.16, 0.22), 'chrome'),
    box('slider-rail', (0.02, 0.03, 1.80), (SIDE_HALF, 1.315, -1.42), 'trim-black'),
]), 'slider-right')
mirrors = door_mirror('mirror', (0.985, 1.56, 1.80), size=(0.13, 0.26, 0.07))


def well(z):
    """Dark wheel-well liner behind the tyre, so the arch reads deep."""
    x = TRACK - WIDTH / 2 - 0.02
    pts = [(x, R, z + ARCH)] + [(x, R + ARCH * math.sin(math.pi * k / 6), z + ARCH * math.cos(math.pi * k / 6))
                                for k in range(1, 6)] + [(x, R, z - ARCH)]
    obj = panel(f'well-{z}', pts, 'trim-black')
    if obj.data.polygons[0].normal.x < 0:
        obj.data.flip_normals()
    return obj


wells = [pair(well(z)) for z in (FRONT_AXLE, REAR_AXLE)]

body = finish(join('body', [shell, headlamp, grille, front_bumper, front_plate, rear_glass, rear_split,
                            rear_handle, tail, high_brake, rear_bumper, rear_plate, front_doors, slider,
                            mirrors, *wells]))
wheels = {
    'wheel-front-left': wheel('wfl', KIND, (TRACK, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', KIND, (-TRACK, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', KIND, (TRACK, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', KIND, (-TRACK, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
