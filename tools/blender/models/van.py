# SPDX-License-Identifier: GPL-2.0-or-later
"""Van: a 16-seat high-roof minibus of the kind that runs intercity and shuttle routes on
Vietnamese roads (about 6 m long, a short sloping hood, a steep windscreen and a tall, slab-sided
passenger body with a row of side windows).

The body is one loft from the rear doors to the nose, each cross section worked out from
side-profile tables as in the sedan: centre-line height, belt line, window top, roof and belt
widths, sill. The near model resamples that cage into a smooth surface, so the roof edges, the
rear corners, the roof-to-windscreen bend and the nose come out round; the belt and the sill stay
crisp. Windows and pillars are bands of that surface in their own cells; the wheel arches are cut
by raising the sill over each axle, with the lower side keeping its lines down to the cut, and
are framed by dark swept mouldings (`arch_flare` from `truck.py`) that cover the cut edge. The
passenger sliding door is on the right (-x), the kerb side; its seams, handle and rail are built
on that side only.

Lamps, grille, seams, handles and window seals are decals laid onto the shell. The bumpers wrap
round the corners as small lofts of rounded sections, the door mirrors are rounded housings on
two arms. The far model keeps the cage unsmoothed and simple blocks for the bumpers, mirrors and
seams, with the same extremes.
"""

import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True   # importing models.truck must leave no cache folder in models/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import FAR, detail, model_spec, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    box, cylinder, decal, door_mirror, finish, join, lens, loft, mirror_ring, mirrored, pair, panel, plate,
    recentre, wheel,
)
from models.truck import arch_flare  # noqa: E402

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
SIDE_HALF = 0.95      # half width of the body side; the mirrors reach the declared 2.1 m
TRACK = SIDE_HALF - 0.02 - WIDTH / 2   # wheel centre; the tyre face sits just inside the side
CLEARANCE = 0.30

# Key z positions along the body, back to front.
TAIL, NOSE = -2.92, 2.94
ROOF_BACK = -2.84         # rear roof edge rounds down into the rear doors
ROOF_FRONT = 1.10         # roof starts to fall into the windscreen
SCREEN_TOP = 1.22         # top of the windscreen
SCREEN_MID = 1.58         # halfway down the windscreen; lets the glass bow out a little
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


# Centre-line top: rear doors, flat high roof, windscreen bowed a little, short hood, upright nose.
TOP = [(TAIL, 2.30), (-2.89, 2.40), (ROOF_BACK, 2.45), (ROOF_FRONT, 2.45), (SCREEN_TOP, 2.40),
       (SCREEN_MID, 1.90), (COWL, 1.36), (2.05, 1.33), (2.62, 1.17), (HOOD_END, 1.10), (FACE[0], 1.04),
       (FACE[1], 0.94), (NOSE, 0.80)]
# Belt line (bottom of the side windows); on the hood, its side edge.
BELT = [(TAIL, 1.30), (COWL, 1.30), (2.05, 1.28), (2.62, 1.13), (HOOD_END, 1.06), (FACE[0], 1.0),
        (FACE[1], 0.90), (NOSE, 0.77)]
# Half width at the belt; the glass leans in a little above it.
BELT_HALF = [(TAIL, 0.86), (-2.89, 0.915), (ROOF_BACK, 0.935), (2.62, 0.935), (HOOD_END, 0.92),
             (FACE[0], 0.89), (FACE[1], 0.85), (NOSE, 0.79)]
# Half width of the roof flat (or of the hood crown).
ROOF_HALF = [(TAIL, 0.70), (ROOF_BACK, 0.76), (ROOF_FRONT, 0.76), (COWL, 0.80), (HOOD_END, 0.76),
             (NOSE, 0.60)]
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
    rh = min(table(z, ROOF_HALF), bh - 0.12)
    side = table(z, SIDE)
    bot = bottom(z)
    flat = table(z, BOTTOM)      # the sill line without the arches
    green = top - belt           # glasshouse height; small on the hood
    # The roof and the windscreen crown a little; the roof edge is a wide round falling to the
    # window top, so the high roof reads soft from the front and the rear.
    edge = min(0.035, 0.3 * green)
    roof_y = top - edge
    wx = bh - 0.025
    wtop = min(belt + 0.70 * green, roof_y - 0.12 * green)
    corner = (rh + 0.80 * (wx - rh), roof_y - 0.35 * (roof_y - wtop))
    shoulder = belt - min(0.08, 0.3 * (belt - flat))
    h = shoulder - flat
    # The lower side keeps its lines over the arches and only gives way within a few centimetres
    # of each cut, under the arch moulding, so the panels above the wheels stay flat and evenly lit.
    return [
        (0.0, top),
        (rh, roof_y),
        corner,
        (wx, wtop),
        (bh, belt),
        (side, shoulder),
        (side, max(flat + 0.45 * h, bot + 0.035)),
        (side - 0.01, max(flat + 0.1 * h, bot + 0.012)),
        (side - 0.05, bot),
        (0.0, bot),
    ]


ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]
ZS = sorted({
    TAIL, -2.89, ROOF_BACK, ROOF_FRONT, SCREEN_TOP, SCREEN_MID, COWL, 2.62, HOOD_END, *FACE, NOSE,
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
        return 'trim-black'                      # sill cladding
    if SCREEN_TOP < zm < COWL:                   # windscreen and the front door glass
        return 'glass' if b in (*B_CENTRE, B_WINDOW) else PAINT
    if b == B_WINDOW and in_window(zm):
        return 'glass'
    return PAINT


shell = loft('shell', SECTIONS, body_cell, cap_cell=PAINT, smooth=True, max_steps=2, corner_angle=80,
             corners=(P_BELT, P_SILL, RING - P_BELT, RING - P_SILL),
             station_corners=(ZS.index(COWL),))


def column(x, z, out, ys):
    """One decal column: points at heights `ys` at (x, z), all cast along `out`."""
    return [((x, y, z), out) for y in ys]


def rows_of(columns):
    """Decal grid (rows of points) from columns listed inner to outer."""
    return [list(r) for r in zip(*columns)]


def side_strip(name, z0, z1, y0, y1, cell, count=2, x=1.3, offset=0.005, skirt=None):
    """Decal on the left side from z0 to z1 between heights y0 and y1 (cast along +x)."""
    zs = [z0 + (z1 - z0) * k / count for k in range(count + 1)]
    return decal(name, shell, [[((x, y, z), (1, 0, 0)) for z in zs] for y in (y0, y1)], cell, offset=offset,
                 skirt=skirt)


# Front: tall headlamps at the nose corners wrapping onto the fenders, framed by a dark bezel,
# a grille between them with chrome slats, a wrap-round bumper with the plate.
NOSE_CORNER = (0.76, 2.76)   # (x, z) centre of the nose corner seen from above


def corner_column(angle, ys):
    """Decal column on the nose corner, cast towards the corner centre from `angle` degrees off
    the front, so neighbouring columns land in order round the curve."""
    t = math.radians(angle)
    out = (math.sin(t), 0.0, math.cos(t))
    return column(NOSE_CORNER[0] + 0.3 * out[0], NOSE_CORNER[1] + 0.3 * out[2], out, ys)


head_cols = [
    column(0.47, 3.1, (0, 0.1, 1), (0.63, 0.65, 0.69, 0.87, 0.92, 0.94)),
    column(0.55, 3.1, (0, 0.1, 1), (0.62, 0.64, 0.68, 0.88, 0.93, 0.95)),
    column(0.65, 3.1, (0.05, 0.1, 1), (0.62, 0.64, 0.68, 0.88, 0.935, 0.955)),
    column(0.74, 3.1, (0.15, 0.1, 1), (0.62, 0.64, 0.68, 0.885, 0.94, 0.96)),
    corner_column(30, (0.62, 0.64, 0.68, 0.89, 0.95, 0.97)),
    corner_column(55, (0.64, 0.66, 0.70, 0.895, 0.95, 0.97)),
    corner_column(80, (0.66, 0.68, 0.72, 0.90, 0.95, 0.97)),
]


def head_cell(r, c):
    if r in (0, 4):
        return 'trim-black'                      # bezel below and above the lens
    if c >= 4:
        return 'indicator'                       # amber corner wrapping onto the fender
    if r == 2 and c in (1, 2):
        return 'headlamp'                        # the reflector
    return 'glass-light'


def near_headlamp():
    return pair(decal('headlamp', shell, rows_of(head_cols), head_cell, offset=0.014))


def far_headlamp():
    cols = [
        column(0.47, NOSE, (0, 0.1, 1), (0.63, 0.69, 0.87, 0.94)),
        column(0.55, NOSE, (0, 0.1, 1), (0.62, 0.68, 0.88, 0.95)),
        column(0.73, NOSE, (0.1, 0.1, 1), (0.62, 0.68, 0.88, 0.96)),
        corner_column(30, (0.62, 0.68, 0.89, 0.97)),
        corner_column(80, (0.66, 0.72, 0.90, 0.97)),
    ]

    def cell(r, c):
        if c == 3:
            return 'indicator'
        return 'headlamp' if r == 1 and c in (1, 2) else 'glass-light'
    return pair(decal('headlamp', shell, rows_of(cols), cell))


headlamp = detail(near_headlamp) or far_headlamp()


def near_grille():
    ys = [0.60 + 0.026 * k for k in range(11)]
    return decal('grille', shell, rows_of([column(x, 3.1, (0, 0, 1), ys) for x in (-0.44, -0.22, 0.0, 0.22, 0.44)]),
                 lambda r, c: 'chrome' if r % 2 else 'trim-black', skirt='dark-grey', offset=0.012)


grille = detail(near_grille) or decal('grille', shell, rows_of([
    column(x, NOSE, (0, 0, 1), (0.60, 0.70, 0.735, 0.86)) for x in (-0.45, 0.0, 0.45)
]), lambda r, c: 'chrome' if r == 1 else 'trim-black', skirt='dark-grey')


def bumper_ring(half, top, bot, r):
    """Closed rounded-box ring (x, y) of a bumper section: half width `half`, edges rounded by
    radius `r` (the near model resamples each corner into an arc), mirrored about x = 0."""
    return mirror_ring([(0.0, top), (half - r, top), (half, top - r), (half, bot + r), (half - r, bot), (0.0, bot)])


def wrap_bumper(name, stations, cell, smooth=True):
    """Bumper wrapping round the body corners: a loft through (z, half width, top, bottom, radius)
    stations from the back to the front, smoothed in the near model."""
    sections = [(z, bumper_ring(h, t, b, r)) for z, h, t, b, r in stations]
    return loft(name, sections, cell, smooth=smooth, max_steps=2)


# Front bumper: from 2.87 to 3.03 m, as the far block; its face rounds back into the wings.
front_bumper = detail(lambda: wrap_bumper('bumper-front', [
    (2.74, 0.90, 0.60, 0.34, 0.04), (2.84, 0.955, 0.62, 0.32, 0.06), (2.94, 0.93, 0.62, 0.32, 0.07),
    (3.0, 0.86, 0.615, 0.325, 0.065), (3.03, 0.74, 0.60, 0.34, 0.05),
], 'trim-black')) or box('bumper-front', (1.90, 0.30, 0.16), (0, 0.47, 2.95), 'trim-black', bevel=0.03)
front_plate = plate('plate-front', (0, 0.47, 3.037), cell='plate-yellow')
# Lower lip of the front bumper and a dark intake slot over the plate.
front_lip = detail(lambda: wrap_bumper('front-lip', [
    (2.78, 0.82, 0.345, 0.31, 0.012), (2.95, 0.84, 0.345, 0.305, 0.015), (3.035, 0.70, 0.34, 0.31, 0.012),
], 'dark-grey', smooth=False))

# Rear: two door windows in a dark surround, the door split, handle and hinges, tall lamp
# clusters wrapping round the rear corners (brake lamp in the middle, reversing lamp below,
# indicator above), a high-mounted brake lamp under the roof edge, the bumper and the plate.
rear_glass = pair(lens('rear-glass', (0.42, 1.86, TAIL - 0.004), (0.68, 0.52), 'glass', facing='rear',
                       depth=0.012, bevel=0.0))
rear_surround = detail(lambda: pair(lens('rear-surround', (0.42, 1.86, TAIL - 0.001), (0.72, 0.56), 'trim-black',
                                         facing='rear', depth=0.008, bevel=0.0)))
rear_split = box('rear-split', (0.014, 1.68, 0.014), (0, 1.40, TAIL), 'dark-grey')
rear_handle = detail(lambda: box('rear-handle', (0.13, 0.04, 0.03), (-0.1, 1.24, TAIL - 0.01), 'chrome',
                                 bevel=0.008, segments=1)) or box('rear-handle', (0.12, 0.035, 0.03),
                                                                  (-0.1, 1.24, TAIL - 0.01), 'chrome')
hinges = detail(lambda: pair(join('hinges', [
    box(f'hinge-{y}', (0.035, 0.09, 0.03), (0.84, y, TAIL + 0.004), 'dark-grey')
    for y in (1.45, 2.05)
])))
tail_cols = [
    column(0.70, TAIL - 0.2, (0, 0, -1), (0.70, 0.72, 0.86, 1.01, 1.16, 1.32, 1.34)),
    column(0.76, TAIL - 0.2, (0.08, 0, -1), (0.70, 0.72, 0.86, 1.01, 1.16, 1.32, 1.34)),
    column(0.83, TAIL - 0.2, (0.3, 0, -1), (0.70, 0.72, 0.86, 1.01, 1.16, 1.32, 1.34)),
    column(0.89, -2.86, (0.8, 0, -0.6), (0.70, 0.72, 0.86, 1.01, 1.16, 1.32, 1.34)),
    column(0.93, -2.80, (1, 0, -0.2), (0.70, 0.72, 0.86, 1.01, 1.16, 1.32, 1.34)),
]
TAIL_ROWS = {0: 'trim-black', 1: 'lamp-clear', 2: 'tail-lamp', 3: 'tail-lamp', 4: 'indicator', 5: 'trim-black'}


def near_tail():
    return pair(decal('tail-lamp', shell, rows_of(tail_cols), lambda r, c: TAIL_ROWS[r], offset=0.014))


def far_tail():
    cols = [
        column(0.70, TAIL, (0, 0, -1), (0.72, 0.86, 1.16, 1.32)),
        column(0.80, TAIL, (0.2, 0, -1), (0.72, 0.86, 1.16, 1.32)),
        column(0.92, -2.88, (1, 0, -0.6), (0.72, 0.86, 1.16, 1.32)),
    ]
    cells = {0: 'lamp-clear', 1: 'tail-lamp', 2: 'indicator'}
    return pair(decal('tail-lamp', shell, rows_of(cols), lambda r, c: cells[r]))


tail = detail(near_tail) or far_tail()
high_brake = lens('brake-high', (0, 2.34, TAIL - 0.01), (0.32, 0.05), 'tail-lamp', facing='rear', depth=0.02,
                  bevel=0.0)
# Rear bumper: its back face at -3.02 m sets the rear extreme, as the far block does.
rear_bumper = detail(lambda: wrap_bumper('bumper-rear', [
    (-3.02, 0.80, 0.545, 0.355, 0.05), (-2.99, 0.90, 0.555, 0.345, 0.065), (-2.93, 0.925, 0.56, 0.34, 0.06),
    (-2.84, 0.94, 0.55, 0.35, 0.04), (-2.72, 0.90, 0.53, 0.37, 0.03),
], 'trim-black')) or box('bumper-rear', (1.84, 0.22, 0.14), (0, 0.45, TAIL - 0.03), 'trim-black')
rear_step = detail(lambda: box('rear-step', (0.9, 0.035, 0.12), (0, 0.565, -2.955), 'dark-grey', bevel=0.012,
                               segments=1))
rear_plate = plate('plate-rear', (0, 0.70, TAIL - 0.007), facing='rear', cell='plate-yellow')

# Sides: door shut lines on the body side, handles, the sliding door (right side only) with its
# rail along the rear quarter, door mirrors at the windscreen foot.
SEAM = 0.012


def seam(name, z, y0, y1, x=SIDE_HALF):
    """Vertical door shut line on the side at z, from y0 up to y1 (far model)."""
    return box(name, (SEAM, y1 - y0, SEAM), (x, (y0 + y1) / 2, z), 'dark-grey')


def seam_decal(name, z, y0, y1):
    """Vertical door shut line laid on the side at z, from y0 up to y1 (near model)."""
    return side_strip(name, z - SEAM / 2, z + SEAM / 2, y0, y1, 'dark-grey', count=1, offset=0.003)


def handle_decal(name, z):
    """Door pull handle laid on the side: a dark recess with a chrome grip in front of it."""
    return join(name, [
        side_strip(f'{name}-recess', z - 0.08, z + 0.08, 1.135, 1.19, 'trim-black', count=2, offset=0.003),
        side_strip(f'{name}-grip', z - 0.065, z + 0.065, 1.15, 1.175, 'chrome', count=2, offset=0.01,
                   skirt='chrome'),
    ])


def near_front_door():
    return pair(join('front-door', [
        seam_decal('door-front-edge', 1.56, 0.42, 1.29),
        seam_decal('door-rear-edge', 0.43, 0.42, 1.29),
        handle_decal('door-handle', 0.58),
    ]))


front_doors = detail(near_front_door) or pair(join('front-door', [
    seam('door-front-edge', 1.56, 0.40, 1.29),
    seam('door-rear-edge', 0.43, 0.40, 1.29),
    box('door-handle', (0.02, 0.035, 0.13), (SIDE_HALF, 1.16, 0.58), 'chrome'),
]))


def near_slider():
    return mirrored(join('slider', [
        seam_decal('slider-front', 0.38, 0.42, 1.29),
        seam_decal('slider-rear', -0.52, 0.42, 1.29),
        handle_decal('slider-handle', 0.22),
        side_strip('slider-rail', -2.32, -0.52, 1.30, 1.33, 'trim-black', count=6, offset=0.012, skirt='trim-black'),
    ]), 'slider-right')


slider = detail(near_slider) or mirrored(join('slider', [
    seam('slider-front', 0.38, 0.40, 1.29),
    seam('slider-rear', -0.52, 0.40, 1.29),
    box('slider-handle', (0.02, 0.035, 0.13), (SIDE_HALF, 1.16, 0.22), 'chrome'),
    box('slider-rail', (0.02, 0.03, 1.80), (SIDE_HALF, 1.315, -1.42), 'trim-black'),
]), 'slider-right')
# Fuel filler flap on the left rear quarter.
filler = detail(lambda: side_strip('filler', -1.12, -0.96, 0.92, 1.06, PAINT, count=2, offset=0.004,
                                   skirt='dark-grey'))
# Side indicator repeaters on the front wings, behind the arch.
repeaters = detail(lambda: pair(side_strip('repeater', 1.62, 1.70, 1.02, 1.05, 'indicator', count=1, offset=0.006,
                                           skirt='trim-black')))

MIRROR = (0.985, 1.56, 1.80)       # housing centre of the left mirror (far block and near head alike)
MIRROR_SIZE = (0.13, 0.26, 0.07)   # out along x, height, depth along z


def mirror_head():
    """Left door mirror: a rounded housing (a loft of super-ellipse rings, glass face to the rear)
    on two arms back to the A pillar. Its outer face is where the far block's is."""
    sx, sy, sz = MIRROR_SIZE
    x, y, z = MIRROR
    cx, hx, hy = x + 0.012, sx / 2 - 0.012, sy / 2

    def ring(scale, inset=0.0):
        pts = []
        for k in range(12):
            t = 2 * math.pi * k / 12
            c, s = math.cos(t), math.sin(t)
            px = abs(c) ** 0.5 * math.copysign(1, c)
            py = abs(s) ** 0.5 * math.copysign(1, s)
            pts.append((cx + (hx - inset) * scale * px, y + (hy - inset) * scale * py))
        return pts

    housing = loft('mirror-housing', [
        (z - sz / 2, ring(1.0, 0.006)), (z - sz / 2 + 0.012, ring(1.0)), (z + sz / 4, ring(0.97)),
        (z + sz / 2, ring(0.82)),
    ], lambda i, j: 'trim-black', cap_cell=lambda end: 'glass-light' if end == 'back' else 'trim-black')
    arms = [cylinder(f'mirror-arm-{dy}', (0.89, y + dy, z + 0.10), (cx - hx + 0.015, y + dy * 0.8, z), 0.014,
                     'trim-black', segments=8) for dy in (-0.09, 0.09)]
    foot = box('mirror-foot', (0.04, 0.26, 0.08), (0.895, y, z + 0.10), 'trim-black', bevel=0.012, segments=1)
    return pair(join('mirror', [housing, *arms, foot]))


mirrors = detail(mirror_head) or door_mirror('mirror', MIRROR, size=MIRROR_SIZE)


def well(z):
    """Dark wheel-well liner behind the tyre, so the arch reads deep."""
    x = TRACK - WIDTH / 2 - 0.02
    n = 6 if FAR else 12
    pts = [(x, R, z + ARCH)] + [(x, R + ARCH * math.sin(math.pi * k / n), z + ARCH * math.cos(math.pi * k / n))
                                for k in range(1, n)] + [(x, R, z - ARCH)]
    obj = panel(f'well-{z}', pts, 'trim-black')
    if obj.data.polygons[0].normal.x < 0:
        obj.data.flip_normals()
    return obj


wells = [pair(well(z)) for z in (FRONT_AXLE, REAR_AXLE)]


def arch_moulding(zc):
    """Dark moulding round a wheel arch, from the sill line on one side over the top to the
    other, in the cladding colour."""
    t0 = -math.asin((R - CLEARANCE) / ARCH)
    return arch_flare(f'arch-flare-{zc}', zc, SIDE_HALF, ARCH, t0, math.pi - t0, 14, axle_y=R)


def window_seals():
    """Dark seals along the belt and the window top, from the rear corner to the A pillar."""
    zs = [-2.80 + k * (COWL - 0.05 + 2.80) / 10 for k in range(11)]
    belt = [[((1.3, table(z, BELT) - d, z), (1, 0, 0)) for z in zs] for d in (0.004, 0.026)]
    top = [[((1.3, section(z)[P_WTOP][1] + d, z), (1, 0, 0)) for z in zs[:-2]] for d in (0.014, -0.010)]
    return pair(join('seals', [decal('belt-seal', shell, belt, 'trim-black', offset=0.006),
                               decal('window-top-seal', shell, top, 'trim-black', offset=0.006)]))


def rubbing_strip():
    """Dark protective strip along the lower side between the arches."""
    return pair(side_strip('rub-strip', REAR_AXLE + ARCH + 0.1, FRONT_AXLE - ARCH - 0.1, 0.70, 0.76,
                           'trim-black', count=4, offset=0.01, skirt='trim-black'))


def exhaust():
    """Exhaust tip under the left rear corner, turned down behind the bumper."""
    return join('exhaust', [
        cylinder('exhaust-pipe', (0.55, 0.30, -2.55), (0.55, 0.30, -2.92), 0.035, 'chrome', segments=12),
        cylinder('exhaust-bore', (0.55, 0.30, -2.90), (0.55, 0.30, -2.925), 0.024, 'trim-black', segments=12),
    ])


extras = [*[pair(arch_moulding(z)) for z in (FRONT_AXLE, REAR_AXLE)], detail(window_seals),
          detail(rubbing_strip), detail(exhaust)]

body = finish(join('body', [shell, headlamp, grille, front_bumper, front_lip, front_plate, rear_glass,
                            rear_surround, rear_split, rear_handle, hinges, tail, high_brake, rear_bumper,
                            rear_step, rear_plate, front_doors, slider, filler, repeaters, mirrors, *wells,
                            *extras]))
wheels = {
    'wheel-front-left': wheel('wfl', KIND, (TRACK, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', KIND, (-TRACK, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', KIND, (TRACK, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', KIND, (-TRACK, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
