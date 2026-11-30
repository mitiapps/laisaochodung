# SPDX-License-Identifier: GPL-2.0-or-later
"""Delivery: a light delivery truck of the kind that carries goods round Vietnamese towns (a short
semi-cab-over cab with the front wheels under the doors, a ladder frame, and a closed aluminium
cargo box whose roof stays below the cab roof).

The cab is one loft from its back wall to the short nose, each cross section worked out from
side-profile tables as in the sedan; the front wheel arches are cut by raising the cab sill over
the axle. The cargo box is a bevelled block in fixed cells (white panels, light-grey rails, posts
and ribs), so a paint variant recolours only the cab. Frame rails, the fuel tank, side guards,
mudflaps and the rear under-run bar are simple blocks under the box. Lamps and grille are decals
laid onto the cab shell.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import model_spec, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    box, cylinder, decal, door_mirror, finish, join, lens, loft, mirror_ring, pair, panel, plate, recentre, wheel,
)

KEY = 'delivery'
PAINT = 'paint-blue'
reset_scene()
spec = model_spec(KEY)
KIND = spec['wheel']
R = wheel_spec(KIND)['radius']
WIDTH = wheel_spec(KIND)['width']

FRONT_AXLE = 2.10
REAR_AXLE = -1.35
ARCH = 0.46            # front wheel-arch radius over the axle
CAB_HALF = 0.90        # half width of the cab side
BOX_HALF = 0.97        # half width of the cargo box
TRACK_FRONT = CAB_HALF - 0.02 - WIDTH / 2
TRACK_REAR = 0.80
CAB_SILL = 0.72

# Key z positions along the cab, back to front.
CAB_BACK, NOSE = 1.20, 2.96
B_PILLAR = 1.40           # rear edge of the door glass
ROOF_FRONT = 2.25         # roof starts to fall into the windscreen
SCREEN_TOP = 2.33         # top of the windscreen
COWL = 2.78               # base of the windscreen
FACE = (2.86, 2.93)       # sections down the short nose

# Cargo box: from just behind the cab to the rear, floor over the frame, roof below the cab roof.
BOX_FRONT, BOX_BACK = 1.10, -2.95
BOX_FLOOR, BOX_TOP = 0.82, 2.10
BOX_LEN = BOX_FRONT - BOX_BACK
BOX_MID = (BOX_FRONT + BOX_BACK) / 2


def table(z, points):
    """Piecewise-linear value of a (z, value) table at z (ends held)."""
    if z <= points[0][0]:
        return points[0][1]
    for (z0, v0), (z1, v1) in zip(points, points[1:]):
        if z <= z1:
            t = (z - z0) / (z1 - z0)
            return v0 + (v1 - v0) * t
    return points[-1][1]


# Centre-line top: back wall, flat roof, raked windscreen, short nose.
TOP = [(CAB_BACK, 2.24), (1.25, 2.30), (ROOF_FRONT, 2.30), (SCREEN_TOP, 2.25), (COWL, 1.42),
       (FACE[0], 1.35), (FACE[1], 1.18), (NOSE, 0.98)]
# Belt line (bottom of the door glass); on the nose, its side edge.
BELT = [(CAB_BACK, 1.42), (COWL, 1.40), (FACE[0], 1.32), (FACE[1], 1.15), (NOSE, 0.95)]
BELT_HALF = [(CAB_BACK, 0.85), (1.25, 0.875), (COWL, 0.875), (FACE[0], 0.86), (FACE[1], 0.82), (NOSE, 0.77)]
ROOF_HALF = [(CAB_BACK, 0.72), (1.25, 0.76), (ROOF_FRONT, 0.76), (COWL, 0.80), (NOSE, 0.64)]
SIDE = [(CAB_BACK, 0.87), (1.25, CAB_HALF), (COWL, CAB_HALF), (FACE[0], 0.885), (FACE[1], 0.85), (NOSE, 0.80)]
# Cab bottom: the sill over the frame, dropping to a front apron ahead of the wheels.
BOTTOM = [(CAB_BACK, CAB_SILL), (2.58, CAB_SILL), (2.80, 0.56), (NOSE, 0.52)]


def bottom(z):
    """Sill height, raised in a half circle over the front axle."""
    y = table(z, BOTTOM)
    d = z - FRONT_AXLE
    if abs(d) <= ARCH:
        y = max(y, R + math.sqrt(ARCH * ARCH - d * d))
    return y


def in_arch(z):
    return abs(z - FRONT_AXLE) < ARCH - 1e-6


P_TOP, P_ROOF, P_CORNER, P_WTOP, P_BELT, P_SHOULDER, P_DOOR, P_LOWER, P_SILL, P_BOTTOM = range(10)
B_WINDOW = P_WTOP
B_STEP = P_LOWER              # black step panel along the cab sill
B_UNDER = P_SILL


def section(z):
    """Left half of the cab cross section at z, top centre to bottom centre."""
    top = table(z, TOP)
    belt = table(z, BELT)
    bh = table(z, BELT_HALF)
    rh = min(table(z, ROOF_HALF), bh - 0.08)
    side = table(z, SIDE)
    bot = bottom(z)
    green = top - belt
    edge = min(0.035, 0.3 * green)
    roof_y = top - edge
    wx = bh - 0.025
    wtop = min(belt + 0.72 * green, roof_y - 0.12 * green)
    corner = (rh + 0.85 * (wx - rh), roof_y - 0.45 * (roof_y - wtop))
    shoulder = belt - min(0.07, 0.3 * (belt - bot))
    h = shoulder - bot
    return [
        (0.0, top),
        (rh, roof_y),
        corner,
        (wx, wtop),
        (bh, belt),
        (side, shoulder),
        (side, bot + 0.4 * h),
        (side - 0.01, bot + 0.12 * h),
        (side - 0.05, bot),
        (0.0, bot),
    ]


ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]
ZS = sorted({
    CAB_BACK, 1.25, B_PILLAR, ROOF_FRONT, SCREEN_TOP, COWL, *FACE, NOSE,
    *[round(FRONT_AXLE + d, 4) for d in ARCH_STEPS],
})
SECTIONS = [(z, mirror_ring(section(z))) for z in ZS]
HALF = len(section(2.0))
RING = 2 * HALF - 2


def band(j):
    return j if j < HALF - 1 else RING - 1 - j


def cab_cell(i, j):
    """Cell of the cab loft quad between sections i and i + 1, ring edge j."""
    zm = (ZS[i] + ZS[i + 1]) / 2
    b = band(j)
    if b == B_UNDER:
        return 'trim-black'
    if b == B_STEP:
        return 'trim-black'
    if b == P_DOOR and in_arch(zm):
        return 'trim-black'
    if SCREEN_TOP < zm < COWL:
        return 'glass' if b in (P_TOP, B_WINDOW) else PAINT
    if b == B_WINDOW and B_PILLAR < zm < SCREEN_TOP:
        return 'glass'
    return PAINT


cab = loft('cab', SECTIONS, cab_cell, cap_cell=PAINT)


def column(x, z, out, ys):
    return [((x, y, z), out) for y in ys]


def rows_of(columns):
    return [list(r) for r in zip(*columns)]


# Front: square headlamps at the nose corners (a dark lens round a bright reflector, indicator
# wrapping onto the side), a black grille with a bright bar, a bumper with the plate.
head_cols = [
    column(0.46, NOSE, (0, 0.1, 1), (0.66, 0.71, 0.87, 0.92)),
    column(0.53, NOSE, (0, 0.1, 1), (0.66, 0.71, 0.87, 0.92)),
    column(0.70, NOSE, (0.1, 0.1, 1), (0.66, 0.71, 0.87, 0.92)),
    column(0.78, NOSE, (0.4, 0.1, 1), (0.66, 0.71, 0.87, 0.92)),
    column(0.86, 2.88, (1, 0.05, 0.4), (0.68, 0.73, 0.87, 0.92)),
]


def head_cell(r, c):
    if c == 3:
        return 'indicator'
    return 'headlamp' if r == 1 and c in (1, 2) else 'glass-light'


headlamp = pair(decal('headlamp', cab, rows_of(head_cols), head_cell))
grille = decal('grille', cab, rows_of([
    column(x, NOSE, (0, 0, 1), (0.64, 0.74, 0.77, 0.90)) for x in (-0.40, 0.0, 0.40)
]), lambda r, c: 'chrome' if r == 1 else 'trim-black', skirt='dark-grey')
front_bumper = box('bumper-front', (1.84, 0.24, 0.14), (0, 0.48, 2.95), 'dark-grey', bevel=0.025)
front_plate = plate('plate-front', (0, 0.48, 3.027), cell='plate-yellow')

# Cab sides: door shut lines, handle, a step behind the front wheel, big truck mirrors on stalks.
SEAM = 0.012
doors = pair(join('door', [
    box('door-rear', (SEAM, 1.40 - 0.78, SEAM), (CAB_HALF, 1.09, 1.30), 'dark-grey'),
    box('door-front', (SEAM, 1.38 - 1.0, SEAM), (CAB_HALF, 1.19, 2.62), 'dark-grey'),
    box('door-handle', (0.02, 0.035, 0.12), (CAB_HALF, 1.30, 1.45), 'chrome'),
    box('step', (0.12, 0.06, 0.34), (0.83, CAB_SILL - 0.03, 1.40), 'trim-black'),
]))
mirrors = door_mirror('mirror', (0.985, 1.72, 2.55), size=(0.13, 0.30, 0.06))
cab_glass = lens('cab-back-glass', (0, 1.86, CAB_BACK - 0.004), (0.9, 0.30), 'glass', facing='rear', depth=0.01,
                 bevel=0.0)


def well():
    """Dark wheel-well liner behind the front tyre."""
    x = TRACK_FRONT - WIDTH / 2 - 0.02
    z = FRONT_AXLE
    pts = [(x, R, z + ARCH)] + [(x, R + ARCH * math.sin(math.pi * k / 6), z + ARCH * math.cos(math.pi * k / 6))
                                for k in range(1, 6)] + [(x, R, z - ARCH)]
    obj = panel('well', pts, 'trim-black')
    if obj.data.polygons[0].normal.x < 0:
        obj.data.flip_normals()
    return obj


well_pair = pair(well())

# Cargo box: white panels, light-grey rails top and bottom, corner posts and side ribs.
cargo = box('cargo', (2 * BOX_HALF, BOX_TOP - BOX_FLOOR, BOX_LEN), (0, (BOX_FLOOR + BOX_TOP) / 2, BOX_MID), 'white',
            bevel=0.02)
RAIL = 0.07
rails = [
    box('rail-bottom', (2 * BOX_HALF + 0.016, RAIL, BOX_LEN + 0.016), (0, BOX_FLOOR + RAIL / 2, BOX_MID), 'light-grey'),
    box('rail-top', (2 * BOX_HALF + 0.016, RAIL * 0.8, BOX_LEN + 0.016), (0, BOX_TOP - RAIL * 0.4, BOX_MID),
        'light-grey'),
]
POST = 0.06
posts = pair(join('posts', [
    box(f'post-{z}', (POST, BOX_TOP - BOX_FLOOR, POST), (BOX_HALF - POST / 2 + 0.008, (BOX_FLOOR + BOX_TOP) / 2,
                                                         z - math.copysign(POST / 2 - 0.008, z - BOX_MID)),
        'light-grey')
    for z in (BOX_FRONT, BOX_BACK)
]))
RIB_ZS = [BOX_BACK + BOX_LEN * k / 7 for k in range(1, 7)]
ribs = pair(join('ribs', [
    box(f'rib-{k}', (0.014, BOX_TOP - BOX_FLOOR - 2 * RAIL, 0.035), (BOX_HALF + 0.005, (BOX_FLOOR + BOX_TOP) / 2, z),
        'light-grey')
    for k, z in enumerate(RIB_ZS)
]))

# Box rear: two doors with a split, lock bars and handles; lamp clusters at the lower corners
# (brake lamp, indicator outboard, reversing lamp inboard) and the plate between them.
BACK = BOX_BACK - 0.008
rear_split = box('rear-split', (0.012, BOX_TOP - BOX_FLOOR - 2 * RAIL, 0.012), (0, (BOX_FLOOR + BOX_TOP) / 2, BOX_BACK),
                 'dark-grey')
lock_bars = pair(join('locks', [
    box(f'lock-{x}', (0.025, 1.02, 0.025), (x, 1.48, BACK - 0.008), 'chrome') for x in (0.22, 0.62)
] + [
    box(f'handle-{x}', (0.035, 0.12, 0.04), (x + 0.035, 1.36, BACK - 0.015), 'metal-dark') for x in (0.22, 0.62)
]))
lamps = pair(join('rear-lamps', [
    lens('tail-lamp', (0.82, 0.98, BACK), (0.14, 0.13), 'tail-lamp', facing='rear', depth=0.025, bevel=0.0),
    lens('indicator', (0.925, 0.98, BACK), (0.07, 0.13), 'indicator', facing='rear', depth=0.025, bevel=0.0),
    lens('reverse', (0.71, 0.98, BACK), (0.07, 0.13), 'lamp-clear', facing='rear', depth=0.025, bevel=0.0),
]))
rear_plate = plate('plate-rear', (0, 1.06, BACK - 0.004), facing='rear', cell='plate-yellow', size=(0.33, 0.165))

# Under the box: frame rails, cross bearers, the fuel tank on the left, side guards between the
# axles, mudflaps behind the rear wheels and a rear under-run bar.
FRAME_Y = 0.66
frame = pair(box('frame', (0.09, 0.18, 4.9), (0.42, FRAME_Y, -0.05), 'metal-dark'))
bearers = join('bearers', [
    box(f'bearer-{z}', (1.86, 0.05, 0.07), (0, BOX_FLOOR - 0.025, z), 'metal-dark') for z in (0.9, -0.1, -2.2, -2.8)
])
tank = cylinder('tank', (0.64, 0.56, 0.55), (0.64, 0.56, -0.05), 0.15, 'metal-dark', segments=8)
guards = pair(join('guard', [
    box('guard-bar', (0.03, 0.07, 1.95), (0.93, 0.56, 0.22), 'metal-dark'),
    box('guard-post-a', (0.03, 0.24, 0.04), (0.93, 0.69, 1.05), 'metal-dark'),
    box('guard-post-b', (0.03, 0.24, 0.04), (0.93, 0.69, -0.65), 'metal-dark'),
]))
mudflaps = pair(box('mudflap', (0.26, 0.66, 0.012), (TRACK_REAR, 0.48, REAR_AXLE - 0.52), 'rubber'))
underrun = box('underrun', (1.70, 0.10, 0.08), (0, 0.46, BOX_BACK + 0.08), 'metal-dark')
underrun_posts = pair(box('underrun-post', (0.06, 0.28, 0.06), (0.42, 0.62, BOX_BACK + 0.08), 'metal-dark'))

body = finish(join('body', [
    cab, headlamp, grille, front_bumper, front_plate, doors, mirrors, cab_glass, well_pair,
    cargo, *rails, posts, ribs, rear_split, lock_bars, lamps, rear_plate,
    frame, bearers, tank, guards, mudflaps, underrun, underrun_posts,
]))
wheels = {
    'wheel-front-left': wheel('wfl', KIND, (TRACK_FRONT, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', KIND, (-TRACK_FRONT, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', KIND, (TRACK_REAR, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', KIND, (-TRACK_REAR, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
