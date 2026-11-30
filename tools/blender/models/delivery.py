# SPDX-License-Identifier: GPL-2.0-or-later
"""Delivery: a light delivery truck of the kind that carries goods round Vietnamese towns (a short
semi-cab-over cab with the front wheels under the doors, a ladder frame, and a closed aluminium
cargo box whose roof stays below the cab roof).

The cab is one loft from its back wall to the short nose, each cross section worked out from
side-profile tables as in the sedan; the near model resamples that cage into a smooth surface,
so the crowned roof, its edges, the roof-to-windscreen bend and the nose come out round, with
the belt and the sill crisp. The front wheel arch is cut by raising the cab sill over the axle,
with the lower side keeping its lines down to the cut, and is framed by a dark swept moulding
(`arch_flare` from `truck.py`) that covers the cut edge. Lamps, grille, door seams, handles and
window seals are decals laid onto the cab shell; the bumper wraps round the cab corners as a
small loft of rounded sections and the mirrors are rounded housings on two arms.

The cargo box is a block with rounded edges in fixed cells (white panels, light-grey rails,
posts and ribs), so a paint variant recolours only the cab; its rear doors carry hinges, lock
bars and handles. Under it sit the frame rails, the fuel tank with its straps, side guards,
mudguards over the rear wheels, mud flaps behind both axles, the exhaust and the rear under-run
bar. The far model keeps the cab cage unsmoothed and plain blocks for the bumper, mirrors and
box fittings, with the same extremes.
"""

import math
import sys
from pathlib import Path

import bmesh

sys.dont_write_bytecode = True   # importing models.truck must leave no cache folder in models/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import FAR, V, detail, fill_cell, model_spec, new_bmesh, new_object, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    box, cylinder, decal, door_mirror, finish, join, lens, loft, mirror_ring, pair, panel, plate, recentre, wheel,
)
from models.truck import arch_flare, rounded_bar  # noqa: E402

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
SCREEN_MID = 2.56         # halfway down the windscreen; lets the glass bow out a little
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
TOP = [(CAB_BACK, 2.24), (1.25, 2.30), (ROOF_FRONT, 2.30), (SCREEN_TOP, 2.25), (SCREEN_MID, 1.85), (COWL, 1.42),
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


P_TOP, P_CROWN, P_ROOF, P_CORNER, P_WTOP, P_BELT, P_SHOULDER, P_DOOR, P_LOWER, P_SILL, P_BOTTOM = range(11)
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
    flat = table(z, BOTTOM)      # the sill line without the arch
    green = top - belt
    edge = min(0.035, 0.3 * green)
    roof_y = top - edge
    wx = bh - 0.025
    wtop = min(belt + 0.72 * green, roof_y - 0.12 * green)
    corner = (rh + 0.85 * (wx - rh), roof_y - 0.45 * (roof_y - wtop))
    shoulder = belt - min(0.07, 0.3 * (belt - flat))
    h = shoulder - flat
    # The lower side keeps its lines over the arch and only gives way within a few centimetres of
    # the cut, under the arch moulding, so the door panel above the wheel stays flat and evenly lit.
    return [
        (0.0, top),
        (0.55 * rh, top - min(0.012, 0.1 * green)),   # the roof crowns a little across
        (rh, roof_y),
        corner,
        (wx, wtop),
        (bh, belt),
        (side, shoulder),
        (side, max(flat + 0.4 * h, bot + 0.035)),
        (side - 0.01, max(flat + 0.12 * h, bot + 0.012)),
        (side - 0.05, bot),
        (0.0, bot),
    ]


ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]
ZS = sorted({
    CAB_BACK, 1.25, B_PILLAR, ROOF_FRONT, SCREEN_TOP, SCREEN_MID, COWL, *FACE, NOSE,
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
    if SCREEN_TOP < zm < COWL:
        return 'glass' if b in (P_TOP, P_CROWN, B_WINDOW) else PAINT
    if b == B_WINDOW and B_PILLAR < zm < SCREEN_TOP:
        return 'glass'
    return PAINT


cab = loft('cab', SECTIONS, cab_cell, cap_cell=PAINT, smooth=True, max_steps=2, corner_angle=80,
           corners=(P_BELT, P_SILL, RING - P_BELT, RING - P_SILL), station_corners=(ZS.index(COWL),))


def column(x, z, out, ys):
    """One decal column: points at heights `ys` at (x, z), all cast along `out`."""
    return [((x, y, z), out) for y in ys]


def rows_of(columns):
    """Decal grid (rows of points) from columns listed inner to outer."""
    return [list(r) for r in zip(*columns)]


def cab_strip(name, z0, z1, y0, y1, cell, count=2, offset=0.005, skirt=None):
    """Decal on the left cab side from z0 to z1 between heights y0 and y1 (cast along +x)."""
    zs = [z0 + (z1 - z0) * k / count for k in range(count + 1)]
    return decal(name, cab, [[((1.3, y, z), (1, 0, 0)) for z in zs] for y in (y0, y1)], cell, offset=offset,
                 skirt=skirt)


# Front: square headlamps at the nose corners in a dark bezel (a bright reflector, the indicator
# wrapping onto the side), a black grille with chrome slats, a wrap-round bumper with the plate.
NOSE_CORNER = (0.76, 2.84)   # (x, z) centre of the nose corner seen from above


def corner_column(angle, ys):
    """Decal column on the nose corner, cast towards the corner centre from `angle` degrees off
    the front, so neighbouring columns land in order round the curve."""
    t = math.radians(angle)
    out = (math.sin(t), 0.0, math.cos(t))
    return column(NOSE_CORNER[0] + 0.3 * out[0], NOSE_CORNER[1] + 0.3 * out[2], out, ys)


head_cols = [
    column(0.46, 3.1, (0, 0.1, 1), (0.65, 0.665, 0.71, 0.87, 0.905, 0.92)),
    column(0.53, 3.1, (0, 0.1, 1), (0.65, 0.665, 0.71, 0.87, 0.905, 0.92)),
    column(0.62, 3.1, (0.05, 0.1, 1), (0.65, 0.665, 0.71, 0.87, 0.905, 0.92)),
    column(0.70, 3.1, (0.1, 0.1, 1), (0.65, 0.665, 0.71, 0.87, 0.905, 0.92)),
    corner_column(25, (0.655, 0.67, 0.715, 0.87, 0.905, 0.92)),
    corner_column(55, (0.665, 0.68, 0.72, 0.87, 0.905, 0.92)),
    corner_column(85, (0.68, 0.695, 0.73, 0.87, 0.905, 0.92)),
]


def head_cell(r, c):
    if r in (0, 4):
        return 'trim-black'                      # bezel below and above the lens
    if c >= 4:
        return 'indicator'
    if r == 2 and c in (1, 2):
        return 'headlamp'
    return 'glass-light'


def far_headlamp():
    cols = [
        column(0.46, NOSE, (0, 0.1, 1), (0.66, 0.71, 0.87, 0.92)),
        column(0.53, NOSE, (0, 0.1, 1), (0.66, 0.71, 0.87, 0.92)),
        column(0.70, NOSE, (0.1, 0.1, 1), (0.66, 0.71, 0.87, 0.92)),
        corner_column(25, (0.66, 0.71, 0.87, 0.92)),
        corner_column(85, (0.68, 0.73, 0.87, 0.92)),
    ]

    def cell(r, c):
        if c == 3:
            return 'indicator'
        return 'headlamp' if r == 1 and c in (1, 2) else 'glass-light'
    return pair(decal('headlamp', cab, rows_of(cols), cell))


headlamp = detail(lambda: pair(decal('headlamp', cab, rows_of(head_cols), head_cell, offset=0.014))) or far_headlamp()


def near_grille():
    ys = [0.64 + 0.026 * k for k in range(11)]
    return decal('grille', cab, rows_of([column(x, 3.1, (0, 0, 1), ys) for x in (-0.40, -0.20, 0.0, 0.20, 0.40)]),
                 lambda r, c: 'chrome' if r % 2 else 'trim-black', skirt='dark-grey', offset=0.012)


grille = detail(near_grille) or decal('grille', cab, rows_of([
    column(x, NOSE, (0, 0, 1), (0.64, 0.74, 0.77, 0.90)) for x in (-0.40, 0.0, 0.40)
]), lambda r, c: 'chrome' if r == 1 else 'trim-black', skirt='dark-grey')


def bumper_ring(half, top, bot, r):
    """Closed rounded-box ring (x, y) of a bumper section: half width `half`, edges rounded by
    radius `r` (the near model resamples each corner into an arc), mirrored about x = 0."""
    return mirror_ring([(0.0, top), (half - r, top), (half, top - r), (half, bot + r), (half - r, bot), (0.0, bot)])


def wrap_bumper(name, stations, cell, smooth=True):
    """Bumper wrapping round the cab corners: a loft through (z, half width, top, bottom, radius)
    stations from the back to the front, smoothed in the near model."""
    sections = [(z, bumper_ring(h, t, b, r)) for z, h, t, b, r in stations]
    return loft(name, sections, cell, smooth=smooth, max_steps=2)


# Front bumper: its face at 3.02 m, as the far block's; it rounds back into the cab corners.
front_bumper = detail(lambda: wrap_bumper('bumper-front', [
    (2.80, 0.86, 0.59, 0.37, 0.035), (2.88, 0.915, 0.60, 0.36, 0.055), (2.96, 0.89, 0.60, 0.36, 0.06),
    (3.0, 0.83, 0.595, 0.365, 0.055), (3.02, 0.72, 0.58, 0.38, 0.04),
], 'dark-grey')) or box('bumper-front', (1.84, 0.24, 0.14), (0, 0.48, 2.95), 'dark-grey', bevel=0.025)
front_lip = detail(lambda: wrap_bumper('front-lip', [
    (2.84, 0.80, 0.375, 0.345, 0.01), (2.97, 0.82, 0.375, 0.34, 0.012), (3.024, 0.68, 0.37, 0.345, 0.01),
], 'trim-black', smooth=False))
front_plate = plate('plate-front', (0, 0.48, 3.027), cell='plate-yellow')

# Cab sides: door shut lines, handle, a step behind the front wheel, big truck mirrors on arms.
SEAM = 0.012


def near_doors():
    return pair(join('door', [
        cab_strip('door-rear', 1.30 - SEAM / 2, 1.30 + SEAM / 2, 0.78, 1.40, 'dark-grey', count=1, offset=0.003),
        cab_strip('door-front', 2.62 - SEAM / 2, 2.62 + SEAM / 2, 1.0, 1.38, 'dark-grey', count=1, offset=0.003),
        cab_strip('handle-recess', 1.37, 1.53, 1.275, 1.325, 'trim-black', offset=0.003),
        cab_strip('handle-grip', 1.385, 1.515, 1.29, 1.31, 'chrome', offset=0.01, skirt='chrome'),
        box('step', (0.12, 0.05, 0.34), (0.83, CAB_SILL - 0.03, 1.40), 'trim-black', bevel=0.012, segments=2),
        cab_strip('repeater', 2.42, 2.48, 1.10, 1.13, 'indicator', count=1, offset=0.006, skirt='trim-black'),
    ]))


doors = detail(near_doors) or pair(join('door', [
    box('door-rear', (SEAM, 1.40 - 0.78, SEAM), (CAB_HALF, 1.09, 1.30), 'dark-grey'),
    box('door-front', (SEAM, 1.38 - 1.0, SEAM), (CAB_HALF, 1.19, 2.62), 'dark-grey'),
    box('door-handle', (0.02, 0.035, 0.12), (CAB_HALF, 1.30, 1.45), 'chrome'),
    box('step', (0.12, 0.06, 0.34), (0.83, CAB_SILL - 0.03, 1.40), 'trim-black'),
]))

MIRROR = (0.985, 1.72, 2.55)       # housing centre of the left mirror (far block and near head alike)
MIRROR_SIZE = (0.13, 0.30, 0.06)   # out along x, height, depth along z


def mirror_head():
    """Left truck mirror: a tall rounded housing (a loft of super-ellipse rings, glass face to
    the rear) on two arms back to the A pillar. Its outer face is where the far block's is."""
    sx, sy, sz = MIRROR_SIZE
    x, y, z = MIRROR
    cx, hx, hy = x + 0.012, sx / 2 - 0.012, sy / 2

    def ring(scale, inset=0.0):
        pts = []
        for k in range(16):
            t = 2 * math.pi * k / 16
            c, s = math.cos(t), math.sin(t)
            px = abs(c) ** 0.5 * math.copysign(1, c)
            py = abs(s) ** 0.5 * math.copysign(1, s)
            pts.append((cx + (hx - inset) * scale * px, y + (hy - inset) * scale * py))
        return pts

    housing = loft('mirror-housing', [
        (z - sz / 2, ring(1.0, 0.006)), (z - sz / 2 + 0.012, ring(1.0)), (z + sz / 4, ring(0.97)),
        (z + sz / 2, ring(0.82)),
    ], lambda i, j: 'trim-black', cap_cell=lambda end: 'glass-light' if end == 'back' else 'trim-black')
    arms = [cylinder(f'mirror-arm-{dy}', (0.86, y + dy, z + 0.10), (cx - hx + 0.015, y + dy * 0.8, z), 0.014,
                     'trim-black', segments=8) for dy in (-0.11, 0.11)]
    foot = box('mirror-foot', (0.04, 0.30, 0.08), (0.865, y, z + 0.10), 'trim-black', bevel=0.012, segments=1)
    return pair(join('mirror', [housing, *arms, foot]))


mirrors = detail(mirror_head) or door_mirror('mirror', MIRROR, size=MIRROR_SIZE)
cab_glass = lens('cab-back-glass', (0, 1.86, CAB_BACK - 0.004), (0.9, 0.30), 'glass', facing='rear', depth=0.01,
                 bevel=0.0)


def well():
    """Dark wheel-well liner behind the front tyre."""
    x = TRACK_FRONT - WIDTH / 2 - 0.02
    z = FRONT_AXLE
    n = 6 if FAR else 12
    pts = [(x, R, z + ARCH)] + [(x, R + ARCH * math.sin(math.pi * k / n), z + ARCH * math.cos(math.pi * k / n))
                                for k in range(1, n)] + [(x, R, z - ARCH)]
    obj = panel('well', pts, 'trim-black')
    if obj.data.polygons[0].normal.x < 0:
        obj.data.flip_normals()
    return obj


well_pair = pair(well())


def arch_moulding():
    """Dark moulding round the front wheel arch, from the sill over the top to the sill."""
    t0 = math.asin((CAB_SILL - R) / ARCH) - math.radians(4)
    return pair(arch_flare('arch-flare', FRONT_AXLE, CAB_HALF, ARCH, t0, math.pi - t0, 10, axle_y=R))


def window_seals():
    """Dark seals along the door glass: the belt and the window top, from the B pillar to the
    A pillar."""
    zs = [B_PILLAR + 0.03 + k * (COWL - 0.06 - B_PILLAR - 0.03) / 8 for k in range(9)]
    belt = [[((1.3, table(z, BELT) - d, z), (1, 0, 0)) for z in zs] for d in (0.004, 0.026)]
    top = [[((1.3, section(z)[P_WTOP][1] + d, z), (1, 0, 0)) for z in zs[:-3]] for d in (0.014, -0.010)]
    return pair(join('seals', [decal('belt-seal', cab, belt, 'trim-black', offset=0.006),
                               decal('window-top-seal', cab, top, 'trim-black', offset=0.006)]))


cab_extras = [arch_moulding(), detail(window_seals)]

# Cargo box: white panels with rounded edges, light-grey rails top and bottom, corner posts and
# side ribs.
cargo = box('cargo', (2 * BOX_HALF, BOX_TOP - BOX_FLOOR, BOX_LEN), (0, (BOX_FLOOR + BOX_TOP) / 2, BOX_MID), 'white',
            bevel=0.02 if FAR else 0.035, segments=None if FAR else 3)
RAIL = 0.07
RAIL_BEVEL = {} if FAR else {'bevel': 0.012, 'segments': 1}
rails = [
    box('rail-bottom', (2 * BOX_HALF + 0.016, RAIL, BOX_LEN + 0.016), (0, BOX_FLOOR + RAIL / 2, BOX_MID), 'light-grey',
        **RAIL_BEVEL),
    # Its top sits 4 mm under the box roof, so the two faces never fight.
    box('rail-top', (2 * BOX_HALF + 0.016, RAIL * 0.8, BOX_LEN + 0.016), (0, BOX_TOP - RAIL * 0.4 - 0.004, BOX_MID),
        'light-grey', **RAIL_BEVEL),
]
POST = 0.06
posts = pair(join('posts', [
    rounded_bar(f'post-{z}', (POST, BOX_TOP - BOX_FLOOR, POST),
                (BOX_HALF - POST / 2 + 0.008, (BOX_FLOOR + BOX_TOP) / 2, z - math.copysign(POST / 2 - 0.008, z - BOX_MID)),
                'light-grey', 0.018, 'y')
    for z in (BOX_FRONT, BOX_BACK)
]))
RIB_ZS = [BOX_BACK + BOX_LEN * k / 7 for k in range(1, 7)]
ribs = pair(join('ribs', [
    box(f'rib-{k}', (0.014, BOX_TOP - BOX_FLOOR - 2 * RAIL, 0.035), (BOX_HALF + 0.005, (BOX_FLOOR + BOX_TOP) / 2, z),
        'light-grey')
    for k, z in enumerate(RIB_ZS)
]))
# Small amber side marker lamps along the bottom rail.
markers = detail(lambda: pair(join('markers', [
    lens(f'marker-{z}', (BOX_HALF + 0.012, BOX_FLOOR + RAIL / 2, z), (0.06, 0.035), 'indicator', facing='left',
         depth=0.012, bevel=0.0)
    for z in (BOX_FRONT - 0.25, BOX_MID, BOX_BACK + 0.25)
])))

# Box rear: two doors with a split, lock bars and handles, hinges on the outer edges; lamp clusters
# at the lower corners (brake lamp, indicator outboard, reversing lamp inboard) in a dark
# housing, and the plate between them.
BACK = BOX_BACK - 0.008
rear_split = box('rear-split', (0.012, BOX_TOP - BOX_FLOOR - 2 * RAIL, 0.012), (0, (BOX_FLOOR + BOX_TOP) / 2, BOX_BACK),
                 'dark-grey')


def near_locks():
    return pair(join('locks', [
        *[cylinder(f'lock-{x}', (x, 0.97, BACK - 0.008), (x, 1.99, BACK - 0.008), 0.0125, 'chrome', segments=8)
          for x in (0.22, 0.62)],
        *[box(f'keeper-{x}-{y}', (0.05, 0.03, 0.02), (x, y, BACK - 0.004), 'metal-dark')
          for x in (0.22, 0.62) for y in (1.0, 1.96)],
        *[box(f'handle-{x}', (0.035, 0.12, 0.04), (x + 0.035, 1.36, BACK - 0.015), 'metal-dark', bevel=0.008,
              segments=1) for x in (0.22, 0.62)],
        *[box(f'hinge-{y}', (0.05, 0.10, 0.022), (BOX_HALF - 0.075, y, BACK - 0.004), 'metal-dark')
          for y in (1.20, 1.55, 1.90)],
    ]))


lock_bars = detail(near_locks) or pair(join('locks', [
    box(f'lock-{x}', (0.025, 1.02, 0.025), (x, 1.48, BACK - 0.008), 'chrome') for x in (0.22, 0.62)
] + [
    box(f'handle-{x}', (0.035, 0.12, 0.04), (x + 0.035, 1.36, BACK - 0.015), 'metal-dark') for x in (0.22, 0.62)
]))
LAMP_BEVEL = 0.0 if FAR else 0.008
lamps = pair(join('rear-lamps', [
    lens('tail-lamp', (0.82, 0.98, BACK), (0.14, 0.13), 'tail-lamp', facing='rear', depth=0.025, bevel=LAMP_BEVEL),
    lens('indicator', (0.925, 0.98, BACK), (0.07, 0.13), 'indicator', facing='rear', depth=0.025, bevel=LAMP_BEVEL),
    lens('reverse', (0.71, 0.98, BACK), (0.07, 0.13), 'lamp-clear', facing='rear', depth=0.025, bevel=LAMP_BEVEL),
    *detail([lens('lamp-housing', (0.818, 0.98, BACK + 0.004), (0.31, 0.16), 'trim-black', facing='rear',
                  depth=0.02, bevel=0.0)]),
]))
rear_plate = plate('plate-rear', (0, 1.06, BACK - 0.004), facing='rear', cell='plate-yellow', size=(0.33, 0.165))

# Under the box: frame rails, cross bearers, the fuel tank on the left, side guards between the
# axles, mudguards over and mudflaps behind the rear wheels, the exhaust on the right and a rear
# under-run bar.
FRAME_Y = 0.66
UNDER_BEVEL = {} if FAR else {'bevel': 0.01, 'segments': 1}
frame = pair(box('frame', (0.09, 0.18, 4.9), (0.42, FRAME_Y, -0.05), 'metal-dark', **UNDER_BEVEL))
bearers = join('bearers', [
    box(f'bearer-{z}', (1.86, 0.05, 0.07), (0, BOX_FLOOR - 0.025, z), 'metal-dark') for z in (0.9, -0.1, -2.2, -2.8)
])


def near_tank():
    """Round fuel tank with domed ends and two straps up to the frame."""
    return join('tank', [
        cylinder('tank-body', (0.64, 0.56, 0.53), (0.64, 0.56, -0.03), 0.15, 'metal-dark', segments=16),
        cylinder('tank-front', (0.64, 0.56, 0.53), (0.64, 0.56, 0.55), 0.15, 'metal-dark', segments=16,
                 radius_b=0.11),
        cylinder('tank-back', (0.64, 0.56, -0.03), (0.64, 0.56, -0.05), 0.15, 'metal-dark', segments=16,
                 radius_b=0.11),
        *[cylinder(f'tank-strap-{z}', (0.64, 0.56, z - 0.02), (0.64, 0.56, z + 0.02), 0.157, 'trim-black',
                   segments=16, caps=False) for z in (0.38, 0.12)],
        cylinder('tank-cap', (0.64, 0.71, 0.30), (0.64, 0.735, 0.30), 0.035, 'chrome', segments=12),
    ])


tank = detail(near_tank) or cylinder('tank', (0.64, 0.56, 0.55), (0.64, 0.56, -0.05), 0.15, 'metal-dark', segments=8)
guards = pair(join('guard', [
    box('guard-bar', (0.03, 0.07, 1.95), (0.93, 0.56, 0.22), 'metal-dark', **UNDER_BEVEL),
    box('guard-post-a', (0.03, 0.24, 0.04), (0.93, 0.69, 1.05), 'metal-dark'),
    box('guard-post-b', (0.03, 0.24, 0.04), (0.93, 0.69, -0.65), 'metal-dark'),
]))


def fender(name, zc, x, width, radius, thick, a0, a1, segments, cell):
    """Curved mudguard over a wheel: a strip `width` across x centred on `x`, from `radius` out
    to `radius + thick` round the axle at (zc, R), from angle a0 to a1 (radians from the front,
    over the top)."""
    bm = new_bmesh()
    loops = []
    for i in range(segments + 1):
        t = a0 + (a1 - a0) * i / segments
        loop = []
        for rad in (radius, radius + thick):
            for dx in (width / 2, -width / 2):
                loop.append(bm.verts.new(V(x + dx, R + rad * math.sin(t), zc + rad * math.cos(t))))
        loops.append(loop)   # inner-left, inner-right, outer-left, outer-right
    for a, b in zip(loops, loops[1:]):
        for i, j in ((2, 3), (1, 0), (0, 2), (3, 1)):
            bm.faces.new((a[i], a[j], b[j], b[i]))
    for loop, flip in ((loops[0], False), (loops[-1], True)):
        quad = [loop[0], loop[2], loop[3], loop[1]]
        bm.faces.new(list(reversed(quad)) if flip else quad)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, cell)
    return new_object(name, bm)


mudguards = detail(lambda: pair(join('mudguards', [
    fender('mudguard', REAR_AXLE, TRACK_REAR, WIDTH + 0.08, R + 0.05, 0.02, math.radians(15), math.radians(165), 14,
           'trim-black'),
])))
mudflaps = pair(box('mudflap', (0.26, 0.66, 0.012), (TRACK_REAR, 0.48, REAR_AXLE - 0.52), 'rubber'))
# Mud flap behind the front wheel, hung from the cab sill.
front_flaps = pair(box('mudflap-front', (0.22, 0.46, 0.012), (TRACK_FRONT, CAB_SILL - 0.24, FRONT_AXLE - ARCH - 0.012),
                        'rubber'))


def exhaust():
    """Exhaust pipe along the right frame rail, the tip turned out behind the rear axle."""
    return join('exhaust', [
        cylinder('exhaust-pipe', (-0.62, 0.50, 0.40), (-0.62, 0.50, -0.70), 0.035, 'metal-dark', segments=12),
        cylinder('exhaust-tip', (-0.62, 0.50, -0.70), (-0.62, 0.50, -0.86), 0.04, 'chrome', segments=12),
        cylinder('exhaust-bore', (-0.62, 0.50, -0.85), (-0.62, 0.50, -0.865), 0.028, 'trim-black', segments=12),
    ])


underrun = rounded_bar('underrun', (1.70, 0.10, 0.08), (0, 0.46, BOX_BACK + 0.08), 'metal-dark', 0.025, 'x')
underrun_posts = pair(box('underrun-post', (0.06, 0.28, 0.06), (0.42, 0.62, BOX_BACK + 0.08), 'metal-dark',
                          **UNDER_BEVEL))

body = finish(join('body', [
    cab, headlamp, grille, front_bumper, front_lip, front_plate, doors, mirrors, cab_glass, well_pair, *cab_extras,
    cargo, *rails, posts, ribs, markers, rear_split, lock_bars, lamps, rear_plate,
    frame, bearers, tank, guards, mudguards, mudflaps, front_flaps, detail(exhaust), underrun, underrun_posts,
]))
wheels = {
    'wheel-front-left': wheel('wfl', KIND, (TRACK_FRONT, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', KIND, (-TRACK_FRONT, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', KIND, (TRACK_REAR, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', KIND, (-TRACK_REAR, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
