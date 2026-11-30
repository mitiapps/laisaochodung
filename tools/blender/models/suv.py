# SPDX-License-Identifier: GPL-2.0-or-later
"""SUV: a seven-seat crossover of the size common on Vietnamese streets (about 4.5 m long), with
a tall upright nose, a long flat roof with roof rails, three side windows ending in a D pillar,
an upright tailgate, extra ground clearance and black cladding round the arches and sills.

The body is one loft from the tailgate to the nose. Each cross section comes from side-profile
tables (centre-line height, belt line, widths, sill), so the glasshouse, the hood and the tailgate
come out of the same surface. The wheel arches are cut by raising the sill over each axle, with a
flare of the lower side; windows, pillars, door shut lines and the cladding are bands of that
surface in their own cells. Lamps, grille and handles are decals laid onto the shell.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import model_spec, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    box, decal, door_mirror, finish, join, lens, loft, mirror_ring, pair, panel, plate, recentre, wheel,
)

KEY = 'suv'
PAINT = 'paint-white'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']
WIDTH = wheel_spec(spec['wheel'])['width']

FRONT_AXLE = 1.40
REAR_AXLE = -1.40
ARCH = 0.40           # wheel-arch radius over the axle; the gap over the tyre shows the clearance
FLARE = 0.035         # outward flare of the lower side over each axle
TRACK = 0.77          # wheel centre from the middle; the tyre face sits flush with the side
CLEARANCE = 0.23
ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]

# Key z positions along the body, back to front.
TAIL, NOSE = -2.25, 2.25
GATE_LIP = -2.22          # top of the tailgate panel, under the rear window
REAR_GLASS = -2.19        # base of the near-upright rear window
ROOF_BACK = -2.06         # top of the rear window
QUARTER = round(REAR_AXLE + ARCH_STEPS[4], 4)   # rear end of the third-row glass; the D pillar behind
ROOF_FRONT = 0.14         # top of the windscreen
SCREEN = 1.0              # base of the windscreen (A pillar foot)
HOOD_END = 2.06           # leading edge of the hood
FACE = (2.15, 2.225)      # sections down the upright nose face

# Door shut lines (1.2 cm, belt to cladding) and the black B and C pillars in the window band.
SHUT = 0.012
FRONT_DOOR = (SCREEN - 0.062, SCREEN - 0.05)
B_SHUT = (-0.10, -0.10 + SHUT)
B_PILLAR = (-0.17, B_SHUT[1])
REAR_DOOR = (-1.0, -1.0 + SHUT)
C_PILLAR = (round(REAR_AXLE + ARCH_STEPS[1], 4), round(REAR_AXLE + ARCH_STEPS[0], 4))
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


# Centre-line top: rear face, tailgate lip, upright rear window, long flat roof, windscreen, high
# hood, upright nose.
TOP = [(TAIL, 0.98), (GATE_LIP, 1.08), (REAR_GLASS, 1.12), (ROOF_BACK, 1.615), (-1.8, 1.645),
       (-0.6, 1.665), (ROOF_FRONT, 1.655), (SCREEN, 1.11), (1.5, 1.05), (1.85, 1.0), (HOOD_END, 0.96),
       (FACE[0], 0.925), (FACE[1], 0.80), (NOSE, 0.70)]
# Belt line (bottom of the side windows); on the hood and the tailgate, their side edge.
BELT = [(TAIL, 0.95), (GATE_LIP, 1.05), (REAR_GLASS, 1.09), (ROOF_BACK, 1.13), (QUARTER, 1.13),
        (SCREEN, 1.08), (1.5, 1.025), (1.85, 0.975), (HOOD_END, 0.935), (FACE[0], 0.90), (FACE[1], 0.78),
        (NOSE, 0.685)]
# Half width at the belt (the glasshouse stands inboard of it, the shoulder falls outboard).
BELT_HALF = [(TAIL, 0.76), (GATE_LIP, 0.79), (REAR_GLASS, 0.80), (ROOF_BACK, 0.81), (SCREEN, 0.81),
             (HOOD_END, 0.80), (FACE[0], 0.79), (FACE[1], 0.77), (NOSE, 0.74)]
# Half width of the roof flat (or of the hood and tailgate crown).
ROOF_HALF = [(TAIL, 0.6), (GATE_LIP, 0.64), (REAR_GLASS, 0.66), (ROOF_BACK, 0.64), (ROOF_FRONT, 0.64),
             (SCREEN, 0.70), (HOOD_END, 0.66), (NOSE, 0.52)]
# Half width at the shoulder crease, the widest line of the body side.
SIDE = [(TAIL, 0.83), (GATE_LIP, 0.855), (-2.0, 0.875), (1.8, 0.875), (HOOD_END, 0.865), (FACE[0], 0.855),
        (FACE[1], 0.84), (NOSE, 0.81)]
# Bottom edge without the arches: high sills, bumpers higher still for the approach angles.
BOTTOM = [(TAIL, 0.42), (-2.1, 0.31), (-1.85, CLEARANCE), (1.85, CLEARANCE), (2.1, 0.31), (NOSE, 0.40)]
CREASE_DROP = 0.08        # shoulder crease below the belt


def bottom(z):
    """Sill height, raised in a half circle over each axle."""
    y = table(z, BOTTOM)
    for zc in (FRONT_AXLE, REAR_AXLE):
        d = z - zc
        if abs(d) <= ARCH:
            y = max(y, R + 0.02 + math.sqrt(ARCH * ARCH - d * d))
    return y


def flare(z):
    """Outward flare of the lower side, smooth over each arch."""
    for zc in (FRONT_AXLE, REAR_AXLE):
        d = abs(z - zc) / (ARCH + 0.12)
        if d < 1:
            return FLARE * 0.5 * (1 + math.cos(math.pi * d))
    return 0.0


# Points of a half ring, top centre to bottom centre; band k runs from point k to point k + 1.
P_TOP, P_CROWN, P_RAIL, P_GLASS, P_BELT, P_CREASE, P_DOOR, P_LOWER, P_SILL, P_BOTTOM = range(10)
B_CENTRE = (P_TOP, P_CROWN)     # roof, windscreen, rear window, hood and tailgate middle
B_WINDOW = P_GLASS              # side windows
B_SHOULDER = P_BELT             # belt down to the crease
B_DOOR = P_CREASE               # crease down to the top of the cladding
B_CLAD = (P_DOOR, P_LOWER)      # black cladding along the sills, round the arches and bumper corners
B_UNDER = P_SILL                # underside and wheel wells


def section(z):
    """Left half of the cross section at z, top centre to bottom centre."""
    top = table(z, TOP)
    belt = table(z, BELT)
    bh = table(z, BELT_HALF)
    rh = min(table(z, ROOF_HALF), bh - 0.06)
    side = table(z, SIDE)
    bot = bottom(z)
    green = top - belt  # glasshouse height; small on the hood and tailgate
    crown = 0.012 if green > 0.2 else 0.02
    rail = (rh, top - min(0.035, 0.4 * green))
    glass = (rail[0] + 0.3 * (bh - rail[0]), rail[1] + 0.22 * (belt - rail[1]))
    crease = belt - min(CREASE_DROP, 0.3 * (belt - bot))
    h = crease - bot
    f = flare(z)
    return [
        (0.0, top),
        (0.5 * rh, top - crown * 0.5),
        rail,
        glass,
        (bh, belt),
        (side, crease),
        (side - 0.01 + f, bot + 0.3 * h),
        (side - 0.02 + f, bot + 0.06 * h),
        (side - 0.08 + 0.5 * f, bot),
        (0.0, bot),
    ]


ZS = sorted({
    TAIL, GATE_LIP, REAR_GLASS, ROOF_BACK, ROOF_FRONT, SCREEN, 1.5, HOOD_END, *FACE, NOSE,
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
    if b == B_UNDER or b in B_CLAD:
        return 'trim-black'                      # underside, wheel wells and cladding
    if (z0, z1) in DOOR_GAPS and B_SHOULDER <= b <= B_DOOR:
        return 'dark-grey'                       # door shut lines
    if ROOF_FRONT < zm < SCREEN:                 # windscreen and front side glass
        return 'glass' if b in (*B_CENTRE, B_WINDOW) else PAINT
    if QUARTER < zm < ROOF_FRONT:                # roof, three side windows, B and C pillars
        if b == B_WINDOW:
            pillar = B_PILLAR[0] < zm < B_PILLAR[1] or C_PILLAR[0] < zm < C_PILLAR[1]
            return 'trim-black' if pillar else 'glass'
        return PAINT
    if REAR_GLASS < zm < ROOF_BACK:              # rear window, D pillar
        return 'glass' if b in B_CENTRE else PAINT
    return PAINT


shell = loft('shell', SECTIONS, body_cell, cap_cell=PAINT)


def column(x, z, out, ys):
    """One decal column: points at heights `ys` at (x, z), all cast along `out`."""
    return [((x, y, z), out) for y in ys]


def rows_of(columns):
    """Decal grid (rows of points) from columns listed inner to outer."""
    return [list(r) for r in zip(*columns)]


# Headlamp: a slim lens high on the nose, wrapping round the corner onto the fender.
head_cols = [
    column(0.46, 2.3, (0, 0.2, 1), (0.73, 0.77, 0.80)),
    column(0.62, 2.3, (0.1, 0.2, 1), (0.66, 0.74, 0.815)),
    column(0.75, 2.3, (0.4, 0.15, 1), (0.65, 0.735, 0.82)),
    column(0.86, 2.2, (1, 0.1, 0.6), (0.71, 0.77, 0.825)),
    column(0.9, 2.04, (1, 0.05, 0.2), (0.76, 0.795, 0.83)),
]
HEAD_CELLS = {(0, 0): 'glass-light', (1, 0): 'glass-light', (0, 3): 'indicator'}
headlamp = pair(decal('headlamp', shell, rows_of(head_cols), lambda r, c: HEAD_CELLS.get((r, c), 'headlamp')))
# Tall upright grille between the lamps with two bright bars, a lower intake and a skid plate.
grille = decal('grille', shell, rows_of([
    column(x, 2.3, (0, 0.15, 1), (0.6, 0.66, 0.72, 0.80)) for x in (-0.42, 0.0, 0.42)
]), lambda r, c: 'chrome' if r == 1 else 'trim-black', skirt=None)
fog_lamps = pair(lens('fog-lamp', (0.66, 0.52, 2.235), (0.13, 0.06), 'lamp-clear', depth=0.03, bevel=0.0))
front_skid = lens('skid-front', (0, 0.37, 2.24), (0.9, 0.07), 'light-grey', depth=0.04, bevel=0.0)
front_plate = plate('plate-front', (0, 0.5, 2.25))

# Rear: tail lamps on the corners, wrapping onto the quarter panels (the brake glow sits in their
# middle row), plate on the tailgate, black bumper and a skid plate.
tail_cols = [
    column(0.52, -2.3, (0, 0, -1), (0.79, 0.85, 0.92)),
    column(0.68, -2.3, (0.15, 0, -1), (0.78, 0.85, 0.93)),
    column(0.78, -2.3, (0.4, 0, -1), (0.78, 0.855, 0.935)),
    column(0.85, -2.26, (1, 0, -1), (0.79, 0.86, 0.94)),
    column(0.89, -2.16, (1, 0, -0.3), (0.82, 0.88, 0.945)),
]
TAIL_CELLS = {(0, 0): 'indicator', (1, 0): 'lamp-clear'}
tail = pair(decal('tail-lamp', shell, rows_of(tail_cols), lambda r, c: TAIL_CELLS.get((r, c), 'tail-lamp')))
rear_plate = plate('plate-rear', (0, 0.66, -2.256), facing='rear')
rear_bumper = lens('bumper-rear', (0, 0.50, -2.246), (1.36, 0.10), 'trim-black', facing='rear', depth=0.03, bevel=0.0)
rear_skid = lens('skid-rear', (0, 0.43, -2.262), (0.8, 0.05), 'light-grey', facing='rear', depth=0.03, bevel=0.0)

# Roof rails along the roof edges, their foot sunk into the roof; they count in the height.
RAIL_Y = spec['size'][1] - 0.03
rails = pair(box('roof-rail', (0.045, 0.13, 1.9), (0.56, RAIL_Y - 0.035, -0.95), 'dark-grey'))

# Sides: door handles below the crease, door mirrors at the A pillar foot.
handles = pair(join('handles', [
    decal(f'handle-{z}', shell, [[((0.9, 0.99, z - 0.065), (1, 0, 0)), ((0.9, 0.99, z + 0.065), (1, 0, 0))],
                                  [((0.9, 1.015, z - 0.065), (1, 0, 0)), ((0.9, 1.015, z + 0.065), (1, 0, 0))]],
          'chrome', offset=0.006, skirt=None)
    for z in (0.28, -0.72)
]))
mirrors = door_mirror('mirror', (0.84, 1.13, 0.88), size=(0.16, 0.12, 0.09), stalk=False)


def well(z):
    """Dark wheel-well liner behind the tyre, so the arch reads deep."""
    x = TRACK - WIDTH / 2 - 0.02
    y0 = R + 0.02
    pts = [(x, y0, z + ARCH)] + [(x, y0 + ARCH * math.sin(math.pi * k / 6), z + ARCH * math.cos(math.pi * k / 6))
                                 for k in range(1, 6)] + [(x, y0, z - ARCH)]
    obj = panel(f'well-{z}', pts, 'trim-black')
    if obj.data.polygons[0].normal.x < 0:
        obj.data.flip_normals()
    return obj


wells = [pair(well(z)) for z in (FRONT_AXLE, REAR_AXLE)]

body = finish(join('body', [shell, headlamp, grille, fog_lamps, front_skid, front_plate, tail, rear_plate,
                            rear_bumper, rear_skid, rails, handles, mirrors, *wells]))
wheels = {
    'wheel-front-left': wheel('wfl', 'car', (TRACK, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', 'car', (-TRACK, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', 'car', (TRACK, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', 'car', (-TRACK, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
