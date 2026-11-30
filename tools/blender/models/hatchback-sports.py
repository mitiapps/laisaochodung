# SPDX-License-Identifier: GPL-2.0-or-later
"""Hatchback-sports: a small five-door city hatchback in a sporty trim, drawn out to the 4.5 m
traffic footprint of the car family: short overhangs, a short hood, a long roof that runs nearly
to the tail and a steep tailgate under a black roof spoiler.

The body is one loft from the tailgate to the nose. Each cross section comes from side-profile
tables (centre-line height, belt line, widths, sill), so the glasshouse, the hood and the tailgate
come out of the same surface. The wheel arches are cut by raising the sill over each axle, with a
wider flare than a family car's; windows, pillars, door shut lines and the black side skirts are
bands of that surface in their own cells. Lamps, grille and handles are decals on the shell.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import model_spec, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    decal, door_mirror, extrude, finish, join, lens, loft, mirror_ring, pair, panel, plate, recentre, wheel,
)

KEY = 'hatchback-sports'
PAINT = 'paint-blue'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']
WIDTH = wheel_spec(spec['wheel'])['width']

FRONT_AXLE = 1.46
REAR_AXLE = -1.40
ARCH = 0.37           # wheel-arch radius over the axle
FLARE = 0.03          # outward flare of the lower side over each axle
TRACK = 0.77          # wheel centre from the middle; the tyre face sits flush with the side
CLEARANCE = 0.18

# Key z positions along the body, back to front.
TAIL, NOSE = -2.25, 2.25
GATE_LIP = -2.22          # top of the tailgate panel, under the rear window
REAR_GLASS = -2.17        # base of the rear window
GLASS_MID = -2.0          # halfway up the raked rear window
ROOF_BACK = -1.80         # top of the rear window, under the spoiler
QUARTER = round(REAR_AXLE + ARCH * math.cos(math.pi / 4), 4)  # rear end of the side glass, over the arch; the thick C pillar runs behind it
ROOF_FRONT = 0.16         # top of the windscreen
SCREEN = 1.14             # base of the windscreen (A pillar foot), far forward over a short hood
HOOD_END = 2.08           # leading edge of the hood
FACE = (2.17, 2.235)      # sections down the raked nose face

# Door shut lines (1.2 cm, belt to sill) and the black B pillar in the window band.
SHUT = 0.012
FRONT_DOOR = (SCREEN - 0.062, SCREEN - 0.05)
B_SHUT = (-0.06, -0.06 + SHUT)
B_PILLAR = (-0.13, B_SHUT[1])
REAR_DOOR = (-0.99, -0.99 + SHUT)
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


# Centre-line top: rear face, tailgate lip, steep rear window, long roof, windscreen, short hood, nose.
TOP = [(TAIL, 0.87), (GATE_LIP, 0.99), (REAR_GLASS, 1.02), (GLASS_MID, 1.2), (ROOF_BACK, 1.365),
       (-1.2, 1.425), (-0.5, 1.445), (ROOF_FRONT, 1.432), (SCREEN, 0.975), (1.5, 0.895), (1.85, 0.795),
       (HOOD_END, 0.69), (FACE[0], 0.625), (FACE[1], 0.525), (NOSE, 0.46)]
# Belt line (bottom of the side windows), rising towards the rear; on the hood, its side edge.
BELT = [(TAIL, 0.84), (GATE_LIP, 0.96), (REAR_GLASS, 1.0), (ROOF_BACK, 1.04), (QUARTER, 1.05),
        (REAR_DOOR[0], 1.0), (SCREEN, 0.945), (1.5, 0.87), (1.85, 0.77), (HOOD_END, 0.665), (FACE[0], 0.60), (FACE[1], 0.505),
        (NOSE, 0.45)]
# Half width at the belt (the glasshouse stands inboard of it, the shoulder falls outboard).
BELT_HALF = [(TAIL, 0.73), (GATE_LIP, 0.775), (REAR_GLASS, 0.79), (ROOF_BACK, 0.80), (SCREEN, 0.805),
             (HOOD_END, 0.79), (FACE[0], 0.77), (FACE[1], 0.73), (NOSE, 0.68)]
# Half width of the roof flat (or of the hood and tailgate crown); the roof narrows to the rear.
ROOF_HALF = [(TAIL, 0.55), (GATE_LIP, 0.6), (REAR_GLASS, 0.6), (ROOF_BACK, 0.56), (QUARTER, 0.58),
             (ROOF_FRONT, 0.60), (SCREEN, 0.68), (HOOD_END, 0.60), (NOSE, 0.42)]
# Half width at the shoulder crease, the widest line of the body side.
SIDE = [(TAIL, 0.80), (GATE_LIP, 0.85), (-2.0, 0.875), (1.7, 0.875), (HOOD_END, 0.86), (FACE[0], 0.845),
        (FACE[1], 0.82), (NOSE, 0.78)]
# Bottom edge without the arches: low sills, bumpers a little higher for the approach angles.
BOTTOM = [(TAIL, 0.36), (-2.13, 0.24), (-1.92, CLEARANCE), (1.95, CLEARANCE), (2.15, 0.22), (NOSE, 0.27)]
CREASE_DROP = 0.08        # shoulder crease below the belt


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


def between_arches(z):
    return REAR_AXLE + ARCH < z < FRONT_AXLE - ARCH


# Points of a half ring, top centre to bottom centre; band k runs from point k to point k + 1.
P_TOP, P_CROWN, P_RAIL, P_GLASS, P_BELT, P_CREASE, P_DOOR, P_LOWER, P_SILL, P_BOTTOM = range(10)
B_CENTRE = (P_TOP, P_CROWN)     # roof, windscreen, rear window, hood and tailgate middle
B_WINDOW = P_GLASS              # side windows
B_SHOULDER = P_BELT             # belt down to the crease
B_SKIRT = P_DOOR                # lower door into the sill: black side skirt between the arches
B_ROCKER = P_LOWER              # sill; the arch lip over the wheels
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
    glass = (rail[0] + 0.24 * (bh - rail[0]), rail[1] + 0.22 * (belt - rail[1]))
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
        (side - 0.015 + f, bot + 0.3 * h),
        (side - 0.02 + f, bot + 0.07 * h),
        (side - 0.075 + 0.5 * f, bot),
        (0.0, bot),
    ]


ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]
ZS = sorted({
    TAIL, GATE_LIP, REAR_GLASS, GLASS_MID, ROOF_BACK, QUARTER, ROOF_FRONT, SCREEN, 1.5, HOOD_END, *FACE, NOSE,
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
    if b in (B_SKIRT, B_ROCKER) and in_arch(zm):
        return 'trim-black'                      # inner lip of the arch
    if b == B_ROCKER and between_arches(zm):
        return 'trim-black'                      # side skirt
    if (z0, z1) in DOOR_GAPS and B_SHOULDER <= b <= B_SKIRT:
        return 'dark-grey'                       # door shut lines
    if ROOF_FRONT < zm < SCREEN:                 # windscreen and front side glass
        return 'glass' if b in (*B_CENTRE, B_WINDOW) else PAINT
    if QUARTER < zm < ROOF_FRONT:                # roof, door windows, B pillar
        if b == B_WINDOW:
            return 'trim-black' if B_PILLAR[0] < zm < B_PILLAR[1] else 'glass'
        return PAINT
    if REAR_GLASS < zm < ROOF_BACK:              # steep rear window, C pillar
        return 'glass' if b in B_CENTRE else PAINT
    return PAINT


shell = loft('shell', SECTIONS, body_cell, cap_cell=PAINT)


def column(x, z, out, ys):
    """One decal column: points at heights `ys` at (x, z), all cast along `out`."""
    return [((x, y, z), out) for y in ys]


def rows_of(columns):
    """Decal grid (rows of points) from columns listed inner to outer."""
    return [list(r) for r in zip(*columns)]


# Headlamp: a slim swept lens, narrow at the grille and rising along the fender top.
head_cols = [
    column(0.36, 2.3, (0, 0.35, 1), (0.60, 0.625, 0.648)),
    column(0.54, 2.3, (0.1, 0.3, 1), (0.56, 0.61, 0.665)),
    column(0.70, 2.3, (0.4, 0.25, 1), (0.535, 0.60, 0.672)),
    column(0.83, 2.24, (1, 0.2, 0.8), (0.56, 0.62, 0.672)),
    column(0.89, 2.02, (1, 0.1, 0.3), (0.62, 0.65, 0.68)),
]
HEAD_CELLS = {(0, 0): 'glass-light', (1, 0): 'glass-light', (0, 3): 'indicator'}
headlamp = pair(decal('headlamp', shell, rows_of(head_cols), lambda r, c: HEAD_CELLS.get((r, c), 'headlamp')))
# Thin upper grille slot, then a wide lower intake in a black frame across the bumper.
grille = decal('grille', shell, rows_of([
    column(x, 2.3, (0, 0.35, 1), (0.595, 0.615, 0.632)) for x in (-0.34, 0.0, 0.34)
]), 'trim-black', skirt=None)
intake = lens('intake', (0, 0.38, 2.244), (1.34, 0.17), 'trim-black', depth=0.03, bevel=0.0)
splitter = lens('splitter', (0, 0.285, 2.236), (1.5, 0.03), 'dark-grey', depth=0.05, bevel=0.0)
front_plate = plate('plate-front', (0, 0.39, 2.262))

# Rear: tall tail lamps on the corners of the tailgate, wrapping onto the quarter panels (the
# brake glow sits in their lower row), plate, black diffuser with a chrome tailpipe.
tail_cols = [
    column(0.48, -2.3, (0, 0, -1), (0.66, 0.73, 0.80)),
    column(0.64, -2.3, (0.15, 0, -1), (0.65, 0.73, 0.815)),
    column(0.76, -2.3, (0.4, 0, -1), (0.65, 0.735, 0.825)),
    column(0.84, -2.26, (1, 0, -1), (0.66, 0.745, 0.835)),
    column(0.89, -2.17, (1, 0, -0.3), (0.70, 0.765, 0.84)),
]
TAIL_CELLS = {(1, 0): 'lamp-clear', (0, 0): 'indicator'}
tail = pair(decal('tail-lamp', shell, rows_of(tail_cols), lambda r, c: TAIL_CELLS.get((r, c), 'tail-lamp')))
rear_plate = plate('plate-rear', (0, 0.6, -2.256), facing='rear')
diffuser = lens('diffuser', (0, 0.37, -2.246), (1.3, 0.09), 'trim-black', facing='rear', depth=0.03, bevel=0.0)
tailpipe = lens('tailpipe', (0.45, 0.33, -2.262), (0.12, 0.06), 'chrome', facing='rear', depth=0.03, bevel=0.0)

# Roof spoiler over the rear window, in black like the skirts; its top stays at the roof line.
SPOILER_Y = table(ROOF_BACK + 0.06, TOP)
spoiler = extrude('spoiler', [
    (ROOF_BACK + 0.10, SPOILER_Y - 0.015), (ROOF_BACK + 0.06, SPOILER_Y + 0.03),
    (ROOF_BACK - 0.15, SPOILER_Y + 0.015), (ROOF_BACK - 0.13, SPOILER_Y - 0.02),
], 1.1, 'trim-black')

# Sides: door handles below the crease, door mirrors at the A pillar foot.
handles = pair(join('handles', [
    decal(f'handle-{z}', shell, [[((0.9, 0.86, z - 0.06), (1, 0, 0)), ((0.9, 0.86, z + 0.06), (1, 0, 0))],
                                  [((0.9, 0.885, z - 0.06), (1, 0, 0)), ((0.9, 0.885, z + 0.06), (1, 0, 0))]],
          'chrome', offset=0.006, skirt=None)
    for z in (0.33, -0.66)
]))
mirrors = door_mirror('mirror', (0.85, 0.975, 1.02), stalk=False)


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

body = finish(join('body', [shell, headlamp, grille, intake, splitter, front_plate, tail, rear_plate, diffuser,
                            tailpipe, spoiler, handles, mirrors, *wells]))
wheels = {
    'wheel-front-left': wheel('wfl', 'car', (TRACK, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', 'car', (-TRACK, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', 'car', (TRACK, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', 'car', (-TRACK, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
