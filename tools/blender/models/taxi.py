# SPDX-License-Identifier: GPL-2.0-or-later
"""Taxi: the four-door city sedan of the taxi fleets on Vietnamese streets, with a roof sign.

The body is the city sedan's shape (about 4.5 m long, a short hood over a tall front face, a short
deck and a gently sloping rear window), all of its painted panels in paint cells so the game's
fleet liveries replace them. The roof sign is a blank tapered light box in fixed cells (no text),
and the number plates are the yellow plates of commercial vehicles.

The body is one loft from the rear bumper to the nose. Each cross section is worked out from
side-profile tables (centre-line height, belt line, widths, sill), so the glasshouse, the hood and
the trunk deck come out of the same surface. The wheel arches are cut by raising the sill over
each axle, with a small flare of the lower side; windows, pillars and door shut lines are bands
of that surface in their own cells. Lamps, grille and handles are decals laid onto the shell.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import model_spec, paint_by, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    decal, door_mirror, extrude, finish, join, lens, loft, mirror_ring, pair, panel, plate, recentre, wheel,
)

KEY = 'taxi'
PAINT = 'paint-white'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']
WIDTH = wheel_spec(spec['wheel'])['width']

FRONT_AXLE = 1.38
REAR_AXLE = -1.30
ARCH = 0.365          # wheel-arch radius over the axle
FLARE = 0.02          # outward flare of the lower side over each axle
TRACK = 0.77          # wheel centre from the middle; the tyre face sits flush with the side
CLEARANCE = 0.2

# Key z positions along the body, back to front.
TAIL, NOSE = -2.25, 2.25
DECK_END = -2.13          # trunk lid meets the rear face
REAR_GLASS = -1.56        # base of the rear window
REAR_MID = -1.18          # halfway up the rear window; lets the C pillar flow into the deck
ROOF_BACK = -0.82         # top of the rear window
ROOF_FRONT = 0.12         # top of the windscreen
SCREEN = 1.06             # base of the windscreen (A pillar foot)
HOOD_END = 2.10           # leading edge of the hood
FACE = (2.18, 2.235)      # sections down the front face, below the hood's leading edge

# Door shut lines (1.2 cm, belt to sill) and the black B pillar in the window band.
SHUT = 0.012
FRONT_DOOR = (0.918, 0.93)    # behind the A pillar foot, clear of the front wheel arch
B_SHUT = (-0.097, -0.097 + SHUT)
B_PILLAR = (-0.16, B_SHUT[1])
REAR_DOOR = (-0.905, -0.905 + SHUT)
DOOR_GAPS = [FRONT_DOOR, B_SHUT, REAR_DOOR]


def table(z, points):
    """Piecewise-linear value of a (z, value) table at z (ends held)."""
    if z <= points[0][0]:
        return points[0][1]
    for (z0, v0), (z1, v1) in zip(points, points[1:]):
        if z <= z1:
            t = (z - z0) / (z1 - z0)
            return v0 + (v1 - v0) * t
    return points[-1][1]


# Centre-line top: rear face, deck lip, deck, rear window, roof, windscreen, hood, raked nose.
TOP = [(TAIL, 0.86), (-2.21, 0.97), (DECK_END, 1.02), (REAR_GLASS, 1.045), (REAR_MID, 1.265),
       (ROOF_BACK, 1.44), (-0.35, 1.47), (ROOF_FRONT, 1.462), (SCREEN, 1.0), (1.5, 0.965),
       (1.9, 0.905), (HOOD_END, 0.865), (FACE[0], 0.835), (FACE[1], 0.75), (NOSE, 0.68)]
# Belt line (bottom of the side windows); on the deck and the hood, their side edge.
BELT = [(TAIL, 0.83), (-2.21, 0.935), (DECK_END, 0.985), (REAR_GLASS, 1.0), (ROOF_BACK, 0.99),
        (SCREEN, 0.965), (1.5, 0.935), (1.9, 0.875), (HOOD_END, 0.84), (FACE[0], 0.81),
        (FACE[1], 0.73), (NOSE, 0.665)]
# Half width at the belt (the glasshouse stands inboard of it, the shoulder falls outboard).
BELT_HALF = [(TAIL, 0.72), (-2.21, 0.77), (DECK_END, 0.79), (REAR_GLASS, 0.80), (ROOF_BACK, 0.805),
             (SCREEN, 0.805), (HOOD_END, 0.79), (FACE[0], 0.77), (FACE[1], 0.73), (NOSE, 0.68)]
# Half width of the roof flat (or of the hood and deck crown).
ROOF_HALF = [(TAIL, 0.55), (DECK_END, 0.63), (REAR_GLASS, 0.65), (REAR_MID, 0.63), (ROOF_BACK, 0.60),
             (ROOF_FRONT, 0.60), (SCREEN, 0.68), (HOOD_END, 0.60), (NOSE, 0.42)]
# Half width at the shoulder crease, the widest line of the body side.
SIDE = [(TAIL, 0.79), (-2.21, 0.845), (DECK_END, 0.862), (-1.7, 0.875), (1.7, 0.875), (HOOD_END, 0.86),
        (FACE[0], 0.845), (FACE[1], 0.82), (NOSE, 0.78)]
# Bottom edge without the arches: bumpers sit a little higher for the approach angles.
BOTTOM = [(TAIL, 0.34), (-2.12, 0.24), (-1.9, CLEARANCE), (1.9, CLEARANCE), (2.14, 0.24), (NOSE, 0.30)]
CREASE_DROP = 0.09        # shoulder crease below the belt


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
        d = abs(z - zc) / (ARCH + 0.12)
        if d < 1:
            return FLARE * 0.5 * (1 + math.cos(math.pi * d))
    return 0.0


def in_arch(z):
    return any(abs(z - zc) < ARCH - 1e-6 for zc in (FRONT_AXLE, REAR_AXLE))


# Points of a half ring, top centre to bottom centre; band k runs from point k to point k + 1.
P_TOP, P_CROWN, P_RAIL, P_GLASS, P_BELT, P_CREASE, P_DOOR, P_LOWER, P_SILL, P_BOTTOM = range(10)
B_CENTRE = (P_TOP, P_CROWN)     # roof, windscreen, rear window, hood and deck middle
B_RAIL = P_RAIL                 # roof rail, A and C pillars
B_WINDOW = P_GLASS              # side windows
B_SHOULDER = P_BELT             # belt down to the crease
B_DOOR = (P_CREASE, P_DOOR)     # crease down to the lower side
B_ROCKER = P_LOWER              # lower side into the sill; the arch lip over the wheels
B_UNDER = P_SILL                # underside and wheel wells


def section(z):
    """Left half of the cross section at z, top centre to bottom centre."""
    top = table(z, TOP)
    belt = table(z, BELT)
    bh = table(z, BELT_HALF)
    rh = min(table(z, ROOF_HALF), bh - 0.06)
    side = table(z, SIDE)
    bot = bottom(z)
    green = top - belt  # glasshouse height; small on the hood and deck
    crown = 0.012 if green > 0.2 else 0.02
    rail = (rh, top - min(0.035, 0.4 * green))
    glass = (rail[0] + 0.22 * (bh - rail[0]), rail[1] + 0.22 * (belt - rail[1]))
    crease = belt - min(CREASE_DROP, 0.35 * (belt - bot))
    h = crease - bot
    f = flare(z)
    return [
        (0.0, top),
        (0.5 * rh, top - crown * 0.5),
        rail,
        glass,
        (bh, belt),
        (side, crease),
        (side - 0.02 + f, bot + 0.6 * h),
        (side - 0.04 + f, bot + 0.09 * h),
        (side - 0.085 + 0.5 * f, bot),
        (0.0, bot),
    ]


ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]
ZS = sorted({
    TAIL, -2.21, DECK_END, REAR_GLASS, REAR_MID, ROOF_BACK, ROOF_FRONT, SCREEN, 1.5, HOOD_END, *FACE, NOSE,
    B_PILLAR[0], *[g for gap in DOOR_GAPS for g in gap],
    *[round(FRONT_AXLE + d, 4) for d in ARCH_STEPS], *[round(REAR_AXLE + d, 4) for d in ARCH_STEPS],
})
SECTIONS = [(z, mirror_ring(section(z))) for z in ZS]
HALF = len(section(0.0))      # points in a half ring
RING = 2 * HALF - 2


def band(j):
    """Band of a ring edge, counted on the left half from the top centre (0) to the underside."""
    return j if j < HALF - 1 else RING - 1 - j


def body_cell(i, j):
    """Cell of the loft quad between sections i and i + 1, ring edge j."""
    z0, z1 = ZS[i], ZS[i + 1]
    zm = (z0 + z1) / 2
    b = band(j)
    if b == B_UNDER:
        return 'trim-black'                      # underside and wheel wells
    if b == B_ROCKER and in_arch(zm):
        return 'trim-black'                      # inner lip of the arch
    if (z0, z1) in DOOR_GAPS and B_SHOULDER <= b <= B_ROCKER:
        return 'dark-grey'                       # door shut lines
    if ROOF_FRONT < zm < SCREEN:                 # windscreen and front side glass
        return 'glass' if b in (*B_CENTRE, B_WINDOW) else PAINT
    if ROOF_BACK < zm < ROOF_FRONT:              # roof, side windows, B pillar
        if b == B_WINDOW:
            return 'trim-black' if B_PILLAR[0] < zm < B_PILLAR[1] else 'glass'
        return PAINT
    if REAR_GLASS < zm < ROOF_BACK:              # rear window, C pillar
        return 'glass' if b in B_CENTRE else PAINT
    return PAINT


shell = loft('shell', SECTIONS, body_cell, cap_cell=PAINT)


def column(x, z, out, ys):
    """One decal column: points at heights `ys` at (x, z), all cast along `out`."""
    return [((x, y, z), out) for y in ys]


def rows_of(columns):
    """Decal grid (rows of points) from columns listed inner to outer."""
    return [list(r) for r in zip(*columns)]


# Headlamp under the hood's leading edge: narrow at the grille, tall at the corner, wrapping back
# along the fender. A dark bezel along its lower edge frames the lit lens, so it reads on a light
# body, with a dark projector at the grille end. The front indicator sits below it in the bumper
# corner, where the game draws its glow (0.38 x height up).
head_cols = [
    column(0.33, 2.3, (0, 0.3, 1), (0.65, 0.665, 0.705, 0.745)),
    column(0.6, 2.3, (0.25, 0.22, 1), (0.60, 0.615, 0.69, 0.775)),
    column(0.83, 2.25, (1, 0.15, 0.8), (0.625, 0.64, 0.71, 0.78)),
    column(0.9, 2.06, (1, 0.1, 0.3), (0.69, 0.70, 0.735, 0.772)),
]
HEAD_CELLS = {(1, 0): 'glass-light'}


def head_cell(r, c):
    return 'trim-black' if r == 0 else HEAD_CELLS.get((r, c), 'headlamp')


headlamp = pair(decal('headlamp', shell, rows_of(head_cols), head_cell, offset=0.018))
indicator = pair(decal('indicator-front', shell, rows_of([
    column(0.68, 2.3, (0.3, 0, 1), (0.53, 0.60)),
    column(0.79, 2.3, (0.8, 0, 1), (0.53, 0.60)),
    column(0.86, 2.15, (1, 0, 0.3), (0.53, 0.60)),
]), 'indicator', offset=0.012, skirt=None))
# Narrow upper grille slot with a bright bar, and the lower intake round the front plate.
grille = decal('grille', shell, rows_of([
    column(x, 2.3, (0, 0.3, 1), (0.655, 0.69, 0.705)) for x in (-0.3, 0.0, 0.3)
]), lambda r, c: 'chrome' if r == 1 else 'trim-black', skirt=None)
intake = lens('intake', (0, 0.43, 2.248), (1.08, 0.16), 'trim-black', depth=0.03, bevel=0.0)
front_plate = plate('plate-front', (0, 0.445, 2.264), cell='plate-yellow')

# Rear: tail lamps wrapping onto the quarter panels (the brake glow sits in their middle row),
# plate, bumper insert.
tail_cols = [
    column(0.40, -2.3, (0, 0, -1), (0.72, 0.76, 0.80)),
    column(0.62, -2.3, (0.15, 0, -1), (0.66, 0.74, 0.815)),
    column(0.75, -2.3, (0.4, 0, -1), (0.65, 0.74, 0.82)),
    column(0.84, -2.26, (1, 0, -1), (0.66, 0.745, 0.825)),
    column(0.9, -2.21, (1, 0, -0.3), (0.68, 0.755, 0.83)),
    column(0.92, -2.1, (1, 0, -0.1), (0.71, 0.77, 0.83)),
    column(0.92, -1.98, (1, 0, 0), (0.76, 0.795, 0.83)),
]
TAIL_CELLS = {(0, 0): 'indicator', (1, 0): 'lamp-clear'}
tail = pair(decal('tail-lamp', shell, rows_of(tail_cols), lambda r, c: TAIL_CELLS.get((r, c), 'tail-lamp')))
rear_plate = plate('plate-rear', (0, 0.56, -2.257), facing='rear', cell='plate-yellow')
diffuser = lens('diffuser', (0, 0.37, -2.245), (1.2, 0.06), 'trim-black', facing='rear', depth=0.03, bevel=0.0)

# Sides: door handles below the crease, door mirrors at the A pillar foot.
handles = pair(join('handles', [
    decal(f'handle-{z}', shell, [[((0.9, 0.85, z - 0.065), (1, 0, 0)), ((0.9, 0.85, z + 0.065), (1, 0, 0))],
                                  [((0.9, 0.875, z - 0.065), (1, 0, 0)), ((0.9, 0.875, z + 0.065), (1, 0, 0))]],
          'chrome', offset=0.006, skirt=None)
    for z in (0.3, -0.6)
]))
mirrors = door_mirror('mirror', (0.83, 1.0, 0.92), size=(0.14, 0.1, 0.08), stalk=False)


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

# Roof sign: a tapered light box across the roof over the front seats, its foot sunk into the
# roof crown. Yellow sides and top, white lit faces front and back, black foot; blank, no text.
SIGN_Z = -0.22
SIGN_TOP = spec['size'][1]
SIGN_FOOT = table(SIGN_Z, TOP) - 0.02
sign = extrude('roof-sign', [
    (SIGN_Z + 0.14, SIGN_FOOT), (SIGN_Z + 0.075, SIGN_TOP), (SIGN_Z - 0.075, SIGN_TOP), (SIGN_Z - 0.14, SIGN_FOOT),
], 0.62, 'accent-yellow')


def sign_cell(centre, normal):
    if normal[1] < -0.5:
        return 'trim-black'
    if abs(normal[2]) > 0.5:
        return 'white'
    return None


paint_by(sign, sign_cell)

body = finish(join('body', [shell, headlamp, indicator, grille, intake, front_plate, tail, rear_plate, diffuser,
                            handles, mirrors, *wells, sign]))
wheels = {
    'wheel-front-left': wheel('wfl', 'car', (TRACK, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', 'car', (-TRACK, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', 'car', (TRACK, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', 'car', (-TRACK, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
