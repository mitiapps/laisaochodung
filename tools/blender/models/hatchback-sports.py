# SPDX-License-Identifier: GPL-2.0-or-later
"""Hatchback-sports: a small five-door city hatchback in a sporty trim, drawn out to the 4.5 m
traffic footprint of the car family: short overhangs, a short hood, a long roof that runs nearly
to the tail and a steep tailgate under a black roof spoiler.

The body is one loft from the tailgate to the nose. Each cross section comes from smooth
side-profile curves (centre-line height, belt line, widths, sill), so the arched roof, the
glasshouse, the hood and the tailgate come out of the same surface. The wheel arches are cut by
raising the sill over each axle, with a wider flare than a family car's and a body-coloured lip on
circles concentric with the arch; windows, the pillars' top faces beside the glass and the black
side skirts are bands of that surface in their own cells. Lamps, grille and handles, and in the
near model the door shut lines, the leaning B pillar and the swept C pillar edge, are decals on
the shell.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import FAR, detail, model_spec, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    cylinder, decal, door_mirror, extrude, finish, join, lens, loft, mirror_ring, pair, panel, plate, recentre,
    wheel,
)

KEY = 'hatchback-sports'
PAINT = 'paint-blue'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']
WIDTH = wheel_spec(spec['wheel'])['width']

FRONT_AXLE = 1.46
REAR_AXLE = -1.40
ARCH = 0.40           # wheel-arch radius over the axle
ARCH_Y = 0.26         # height of the arch centre; its ends stand 8 cm over the sill and drop straight to it
LIP = 0.05            # width of the rolled lip round each arch, on a circle concentric with it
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
ROOF_PEAK = B_PILLAR_FOOT = -0.13   # highest point of the roof, over the B pillar (a station of both models)
SCREEN_TOP = 0.21         # near model: a section just down the windscreen, where the glass lies flush
GATE_TOP = -1.85          # near model: a section just down the rear window, the same way
SCREEN = 1.14             # base of the windscreen (A pillar foot), far forward over a short hood
SCREEN_MID = 0.65         # halfway down the windscreen, where it bows out from its chord
HOOD_END = 2.08           # leading edge of the hood
FACE = (2.17, 2.235)      # sections down the raked nose face

# Door shut lines (1.2 cm, belt to sill) and the black B pillar in the window band.
SHUT = 0.012
FRONT_DOOR = (round(FRONT_AXLE - ARCH, 4) - SHUT, round(FRONT_AXLE - ARCH, 4))  # ends on the front arch
B_SHUT = (-0.06, -0.06 + SHUT)
B_PILLAR = (B_PILLAR_FOOT, B_SHUT[1])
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


def curve(knots, corners=()):
    """Smooth profile through (z, value) knots: a monotone cubic (it never overshoots a knot, so
    the extremes stay at the knots), broken only at the z positions in `corners`. Sections fall
    between the knots, so a piecewise-linear table would fold the surface at every knot."""
    zs = [k[0] for k in knots]
    vs = [k[1] for k in knots]
    n = len(knots)
    d = [(vs[i + 1] - vs[i]) / (zs[i + 1] - zs[i]) for i in range(n - 1)]
    left, right = [0.0] * n, [0.0] * n     # tangent arriving at and leaving each knot
    for i in range(n):
        if i == 0 or i == n - 1 or zs[i] in corners:
            left[i] = d[i - 1] if i > 0 else 0.0
            right[i] = d[i] if i < n - 1 else 0.0
        elif d[i - 1] * d[i] <= 0:
            left[i] = right[i] = 0.0
        else:
            h0, h1 = zs[i] - zs[i - 1], zs[i + 1] - zs[i]
            w0, w1 = 2 * h1 + h0, h1 + 2 * h0
            left[i] = right[i] = (w0 + w1) / (w0 / d[i - 1] + w1 / d[i])

    def value(z):
        if z <= zs[0]:
            return vs[0]
        for i in range(n - 1):
            if z <= zs[i + 1]:
                h = zs[i + 1] - zs[i]
                t = (z - zs[i]) / h
                return ((2 * t ** 3 - 3 * t ** 2 + 1) * vs[i] + (t ** 3 - 2 * t ** 2 + t) * h * right[i]
                        + (-2 * t ** 3 + 3 * t ** 2) * vs[i + 1] + (t ** 3 - t ** 2) * h * left[i + 1])
        return vs[-1]

    return value


def smoothstep(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


# Centre-line top: rear face, tailgate lip, steep rear window, long roof, windscreen, short hood, nose.
# The roof arches from the windscreen to the spoiler with its peak over the B pillar, rolls into the
# windscreen without a break, and the windscreen bows out about 5 cm from its chord.
GLASS_BREAKS = (TAIL, GATE_LIP, REAR_GLASS, ROOF_BACK, SCREEN)
TOP = curve([(TAIL, 0.87), (GATE_LIP, 0.99), (REAR_GLASS, 1.02), (GLASS_MID, 1.215), (ROOF_BACK, 1.345),
             (-1.4, 1.405), (-0.9, 1.437), (ROOF_PEAK, 1.452), (ROOF_FRONT, 1.415), (0.4, 1.352), (SCREEN_MID, 1.25),
             (SCREEN, 0.975), (1.5, 0.895), (1.85, 0.795), (HOOD_END, 0.69), (FACE[0], 0.625), (FACE[1], 0.525),
             (NOSE, 0.46)], GLASS_BREAKS)
# Belt line (bottom of the side windows), rising towards the rear; on the hood, its side edge.
BELT = curve([(TAIL, 0.84), (GATE_LIP, 0.96), (REAR_GLASS, 1.0), (ROOF_BACK, 1.04), (QUARTER, 1.05),
              (REAR_DOOR[0], 1.0), (SCREEN, 0.945), (1.5, 0.86), (1.85, 0.755), (HOOD_END, 0.65), (FACE[0], 0.59),
              (FACE[1], 0.50), (NOSE, 0.45)], (TAIL, GATE_LIP, REAR_GLASS, SCREEN))
# Half width at the belt (the glasshouse stands inboard of it, the shoulder falls outboard).
BELT_HALF = curve([(TAIL, 0.69), (GATE_LIP, 0.755), (REAR_GLASS, 0.78), (ROOF_BACK, 0.80), (SCREEN, 0.805),
                   (HOOD_END, 0.775), (FACE[0], 0.745), (FACE[1], 0.69), (NOSE, 0.635)])
# Half width of the roof flat (or of the hood and tailgate crown); the roof narrows to the rear.
# The A pillars bow out a little between the roof and the screen base.
ROOF_HALF = curve([(TAIL, 0.55), (GATE_LIP, 0.6), (REAR_GLASS, 0.6), (ROOF_BACK, 0.56), (QUARTER, 0.58),
                   (ROOF_FRONT, 0.60), (SCREEN_MID, 0.658), (SCREEN, 0.68), (HOOD_END, 0.60), (NOSE, 0.42)],
                  GLASS_BREAKS)
# Half width at the shoulder crease, the widest line of the body side.
# The ends fall away in a wide curve, so the corners are round seen from above.
SIDE = curve([(TAIL, 0.76), (GATE_LIP, 0.83), (REAR_GLASS, 0.855), (-2.0, 0.872), (-1.8, 0.875), (1.7, 0.875),
              (HOOD_END, 0.85), (FACE[0], 0.818), (FACE[1], 0.765), (NOSE, 0.71)])
# Bottom edge without the arches: low sills, bumpers a little higher for the approach angles.
BOTTOM = curve([(TAIL, 0.36), (-2.13, 0.24), (-1.92, CLEARANCE), (1.95, CLEARANCE), (2.15, 0.22), (NOSE, 0.27)])
CREASE_DROP = 0.08        # shoulder crease below the belt
# Inset of the lower side from the crease, and the share of the arch flare it takes, by depth
# below the crease as a fraction of the crease-to-sill height away from the arches.
LOWER_INSET = [(0.0, 0.0), (0.3, 0.012), (0.6, 0.02), (0.92, 0.035), (1.0, 0.075)]
LOWER_FLARE = [(0.0, 1.0), (0.92, 1.0), (1.0, 0.5)]


def over_arch(z, y, radius):
    """`y` raised onto the circle of `radius` round the nearest arch centre, where that is higher."""
    for zc in (FRONT_AXLE, REAR_AXLE):
        d = z - zc
        if abs(d) <= radius:
            y = max(y, ARCH_Y + math.sqrt(radius * radius - d * d))
    return y


def bottom(z):
    """Sill height, raised in a half circle over each axle."""
    return over_arch(z, BOTTOM(z), ARCH)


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
B_GLASS = P_TOP                 # windscreen and rear window, between the pillars' top faces (band P_CROWN)
PILLAR_TOP = 0.09               # width of a pillar's top face beside the windscreen and the rear window
B_WINDOW = P_GLASS              # side windows
B_SHOULDER = P_BELT             # belt down to the crease
B_SKIRT = P_DOOR                # lower door into the sill; the rolled lip round the arches
B_ROCKER = P_LOWER              # black side skirt between the arches; the thin return into each arch
B_UNDER = P_SILL                # underside and wheel wells


def flush(z):
    """Share of the roof's edge drop and crown kept at z. Inside the windscreen and the rear window
    it is nil, so the glass lies flush with its pillars and the side view shows the pillar, not
    the glass standing above it, as the outline."""
    # The roof's edge drop comes back over 30 cm of roof from each glass, so the pillars run into
    # the roof edge without a step; over 12 cm of bonnet, and at once on the tailgate, whose lip is
    # the next section below the rear window.
    def dip(z0, z1, back, front):
        return smoothstep(z0 - back, z0, z) * (1 - smoothstep(z1, z1 + front, z))
    return 1 - max(dip(ROOF_FRONT, SCREEN, 0.3, 0.12), dip(REAR_GLASS, ROOF_BACK, 0.05, 0.3))


def section(z):
    """Left half of the cross section at z, top centre to bottom centre."""
    top = TOP(z)
    belt = BELT(z)
    bh = BELT_HALF(z)
    rh = min(ROOF_HALF(z), bh - 0.06)
    side = SIDE(z)
    bot = bottom(z)
    green = top - belt  # glasshouse height; small on the hood and tailgate
    keep = flush(z)
    # Roof, hood and tailgate crown: the middle stands proud of the edges, so the panels read domed.
    crown = min(0.045, 0.45 * green) * keep
    rail = (rh, top - min(0.065, 0.75 * green) * keep)
    glass = (rail[0] + 0.24 * (bh - rail[0]), rail[1] + 0.22 * (belt - rail[1]))
    crease = belt - min(CREASE_DROP, 0.35 * (belt - bot))
    h = crease - bot
    f = flare(z)
    # The lower side keeps one profile by height, from the crease down to the plain sill, so over
    # an arch the cut-out only trims it and the panel round the arch shades like the rest.
    sill = BOTTOM(z)
    plain = crease - sill

    def lower(y):
        u = min(1.0, (crease - y) / plain)
        return (side - table(u, LOWER_INSET) + f * table(u, LOWER_FLARE), y)

    # The lip's outer edge and the start of the return into the arch run on circles concentric
    # with the arch, so the lip keeps one width all the way round.
    door = min(over_arch(z, sill + 0.3 * plain, ARCH + LIP), crease - 0.3 * (crease - bot))
    lip = min(over_arch(z, sill + 0.08 * plain, ARCH + 0.012), bot + 0.5 * (door - bot))
    return [
        (0.0, top),
        # Over the glass the near model moves the crown point out to 9 cm inside the rail: the strip
        # between them is the pillar's top face, flush with the glass, so seen from above the glass
        # sits inside a body-coloured frame. The far model keeps that band glass.
        (0.55 * rh + (0 if FAR else 1 - keep) * (0.45 * rh - PILLAR_TOP), top - crown * 0.4),
        rail,
        glass,
        (bh, belt),
        # The crease takes most of the flare too, so over the arch the wing swells from the
        # shoulder down instead of folding in under the crease.
        (side + 0.7 * f, crease),
        lower(door),
        lower(max(lip, bot + 0.08 * h)),
        # The sill corner keeps its inset at the arch ends too, where the side steps up into the
        # arch, so the step stays a flat wall.
        (side - LOWER_INSET[-1][1] + 0.5 * f, bot),
        (0.0, bot),
    ]


ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]
# Stations over each arch: the near model takes one every 22.5 degrees, so the cut-out reads round
# (16 faces after the spline); the far one every 45.
ARCH_STATIONS = detail(lambda: [ARCH * math.cos(math.pi * i / 8) for i in range(9)]) or ARCH_STEPS
# Near model: a station where the lip meets the sill line, at the arch ends facing the doors.
LIP_ENDS = detail(lambda: [round(FRONT_AXLE - ARCH - 0.05, 4), round(REAR_AXLE + ARCH + 0.05, 4)]) or []
KEY_ZS = {
    TAIL, GATE_LIP, REAR_GLASS, GLASS_MID, ROOF_BACK, QUARTER, ROOF_FRONT, SCREEN, HOOD_END, *FACE, NOSE, ROOF_PEAK,
    # The far model cuts the door shut lines and the B pillar as bands between stations; the near
    # one lays them on as strips.
    *([B_PILLAR[1], *[g for gap in DOOR_GAPS for g in gap]] if FAR else []),
    # Near only: the windscreen bow and the roof arch take their own stations, the glass its flush
    # sections, and the lip its ends.
    *(detail(lambda: [0.4, SCREEN_MID, 0.9, SCREEN_TOP, GATE_TOP, 0.02, -0.5]) or []), *LIP_ENDS,
}
# Every station's sill lies on the arch circle, so an arch station within 1 cm of another station
# is left out rather than making a sliver of a section.
ZS = sorted(KEY_ZS | {z for z in (round(zc + d, 4) for zc in (FRONT_AXLE, REAR_AXLE) for d in ARCH_STATIONS)
                      if all(abs(z - k) >= 0.01 for k in KEY_ZS)})
SECTIONS = [(z, mirror_ring(section(z))) for z in ZS]
# The sill drops straight down at each end of an arch: those sections stay corners of the spline
# along the body, so it does not overshoot there and fold the sill.
ARCH_ENDS = [ZS.index(round(zc + d, 4)) for zc in (FRONT_AXLE, REAR_AXLE) for d in (ARCH, -ARCH)
             if round(zc + d, 4) in ZS]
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
    if b == B_ROCKER and (in_arch(zm) or between_arches(zm)):
        return 'trim-black'                      # side skirt, and the thin return into each arch
    if (z0, z1) in DOOR_GAPS and B_SHOULDER <= b <= B_SKIRT:
        return 'dark-grey'                       # door shut lines
    if ROOF_FRONT < zm < SCREEN:                 # windscreen and front side glass
        return 'glass' if b in (B_GLASS, B_WINDOW) or FAR and b == P_CROWN else PAINT
    if QUARTER < zm < ROOF_FRONT:                # roof, door windows, B pillar
        if b == B_WINDOW:
            return 'trim-black' if FAR and B_PILLAR[0] < zm < B_PILLAR[1] else 'glass'
        return PAINT
    if REAR_GLASS < zm < ROOF_BACK:              # steep rear window, C pillar
        return 'glass' if b == B_GLASS or FAR and b == P_CROWN else PAINT
    return PAINT


shell = loft('shell', SECTIONS, body_cell, cap_cell=PAINT, smooth=True, max_steps=2, corner_angle=80,
             corners=(P_BELT, P_SILL, RING - P_BELT, RING - P_SILL),
             station_corners=(ZS.index(REAR_GLASS), *ARCH_ENDS, *(ZS.index(z) for z in LIP_ENDS)))


def keep_glass_creases(obj):
    """The belt line and the rear-window base stay hard edges only round the glass. Below the belt
    the rear-window station runs down the quarters, the arch-end and lip-end sections run round
    the whole body, and ahead of the windscreen and behind the rear window the belt is the edge of
    the hood and tailgate: a hard edge there would split the shading in a band, so those shade
    smooth."""
    mesh = obj.data
    hard = mesh.attributes.get('hard')
    if hard is None:
        return
    for edge, item in zip(mesh.edges, hard.data):
        if item.value:
            a, b = (mesh.vertices[v].co for v in edge.vertices)
            z = -(a.y + b.y) / 2          # vehicle-frame z of the edge (Blender y points back)
            ends = (-a.y, -b.y)
            on_belt = all(abs(co.z - BELT(-co.y)) < 0.01 for co in (a, b))
            off_glass = min(ends) > SCREEN + 0.005 or max(ends) < REAR_GLASS - 0.005
            across = abs(a.y - b.y) < 1e-4    # an edge round a section, not along the body
            at_screen = abs(z - REAR_GLASS) < 1e-4
            below_belt = min(a.z, b.z) < BELT(z) - 0.005
            if across and (below_belt or not at_screen) or (on_belt and off_glass):
                item.value = 0


keep_glass_creases(shell)


def column(x, z, out, ys):
    """One decal column: points at heights `ys` at (x, z), all cast along `out`."""
    return [((x, y, z), out) for y in ys]


def rows_of(columns):
    """Decal grid (rows of points) from columns listed inner to outer."""
    return [list(r) for r in zip(*columns)]


# Headlamp: a slim swept lens on the raked nose, narrow at the grille and wrapping round the corner
# onto the fender, under the hood's edge. Columns round the corner are cast from one point inside
# it, tilted up as the nose rakes back, so the lens lies flush and never folds.
HEAD_CORNER = (0.45, 2.0)


def head_column(angle, ys):
    a = math.radians(angle)
    out = (math.sin(a), 0.08 + 0.55 * math.cos(a), math.cos(a))
    return column(HEAD_CORNER[0] + 0.4 * out[0], HEAD_CORNER[1] + 0.4 * out[2], out, ys)


def head_heights(ys):
    """Heights of a headlamp column (foot, middle, top); the near model adds a height in each lens
    row, so the lens follows the rolled corner instead of cutting across it."""
    foot, mid, top = ys
    return detail(lambda: [foot, (foot + mid) / 2, mid, (mid + top) / 2, top]) or list(ys)


def smooth_head_column(t):
    """Near-model lens column at t, from the grille end (0) to the fender end (1): a short flat run
    across the nose, then even steps round the corner, all cast from the same distance and tilting
    smoothly from the raked face to the upright fender. The heights come from one outline that thins to round ends and
    keeps the top about 2 cm under the bonnet's edge, so the lens has no angular end or step and
    never stands past the bonnet."""
    if t < 0.12:
        x = 0.39 + (HEAD_CORNER[0] - 0.39) * t / 0.12
        place = lambda ys: column(x, HEAD_CORNER[1] + 0.4, (0, 0.63, 1), ys)  # noqa: E731
    else:
        place = lambda ys: head_column(82 * (t - 0.12) / 0.88, ys)  # noqa: E731
    # The tilted casts land lower than their points the further they travel, most at the grille end.
    top = 0.608 + 0.06 * (1 - t) ** 2
    foot = top - (0.014 + 0.044 * math.sin(math.pi * (0.04 + 0.88 * t)))
    return place([foot + (top - foot) * k / 4 for k in range(5)])


# Near: thirteen columns on one smooth outline; far: one flat column and six round the corner, as
# its coarse corner needs them to stay clear.
head_cols = detail(lambda: [smooth_head_column(k / 12) for k in range(13)]) or [
    column(0.33, 2.3, (0, 0.6, 1), head_heights((0.575, 0.592, 0.607))),
] + [head_column(a, head_heights(ys)) for a, ys in [
    (15, (0.535, 0.569, 0.604)), (30, (0.53, 0.568, 0.606)), (45, (0.533, 0.573, 0.612)),
    (58, (0.543, 0.582, 0.622)), (70, (0.56, 0.598, 0.635)), (80, (0.592, 0.622, 0.65))]]
LENS_ROWS = len(head_cols[0]) - 1
# Projector at the grille end, amber indicator at the fender end of the lower rows.
INDICATOR_COLS = detail(lambda: (len(head_cols) - 3, len(head_cols) - 2)) or (len(head_cols) - 2,)
HEAD_CELLS = {**{(r, 0): 'glass-light' for r in range(LENS_ROWS)},
              **{(r, c): 'indicator' for r in range(LENS_ROWS // 2) for c in INDICATOR_COLS}}
# The far shell is coarse, so its lenses stand further proud to stay clear of it.
LENS_OFFSET = detail(lambda: 0.008) or 0.018
# The near headlamp lies nearly flush, its rim in the lens colour, so no dark housing edge shows.
headlamp = pair(decal('headlamp', shell, rows_of(head_cols), lambda r, c: HEAD_CELLS.get((r, c), 'headlamp'),
                      offset=detail(lambda: 0.005) or LENS_OFFSET, skirt=detail(lambda: 'headlamp') or 'trim-black'))
# Thin upper grille slot, then a wide lower intake in a black frame across the bumper.
grille = decal('grille', shell, rows_of([
    column(x, 2.3, (0, 0.35, 1), (0.588, 0.6, 0.612, 0.624, 0.636)) for x in (-0.32, 0.0, 0.32)
]), lambda r, c: 'dark-grey' if r % 2 else 'trim-black', skirt=None)


def intake_decal():
    """Wide lower intake laid on the bumper face, wider at the foot, with a honeycomb of slats."""
    rows = [[((x * (1 + 0.4 * (0.46 - y)), y, 2.3), (0, 0, 1)) for x in (-0.64, -0.32, 0.0, 0.32, 0.64)]
            for y in (0.30, 0.33, 0.36, 0.39, 0.42, 0.45)]
    return decal('intake', shell, rows, lambda r, c: 'dark-grey' if (r + c) % 2 else 'trim-black', offset=0.006)


def front_lip():
    """Splitter under the nose, a dark rounded blade."""
    return extrude('front-lip', [(2.0, 0.255), (2.2, 0.262), (2.252, 0.275), (2.248, 0.298), (2.2, 0.305),
                                 (2.0, 0.285)], 1.5, 'dark-grey', smooth=True)


# The near model lays the intake on the bumper and rounds the splitter; the far one keeps blocks.
intake = detail(intake_decal) or lens('intake', (0, 0.38, 2.244), (1.34, 0.17), 'trim-black', depth=0.03, bevel=0.0)
splitter = detail(front_lip) or lens('splitter', (0, 0.285, 2.236), (1.5, 0.03), 'dark-grey', depth=0.05, bevel=0.0)
front_plate = plate('plate-front', (0, 0.39, 2.262))

# Rear: tall tail lamps on the corners of the tailgate, wrapping onto the quarter panels (the
# brake glow sits in their lower row), plate, black diffuser with a chrome tailpipe.
# Columns round the corner are cast from one point inside it, so they land in order on the
# rounded corner and the lamp never folds.
TAIL_CORNER = (0.5, -1.98)


def corner_column(angle, ys):
    a = math.radians(angle)
    out = (math.sin(a), 0, -math.cos(a))
    return column(TAIL_CORNER[0] + 0.45 * out[0], TAIL_CORNER[1] + 0.45 * out[2], out, ys)


# The lens lies flush (8 mm proud in the near model, its rim in the lens colour); the near model adds columns round
# the corner and a height in each row, so no chord dips under the rounded surface.


def tail_column(column_of, ys):
    foot, mid, top = ys
    return column_of(detail(lambda: [foot, (foot + mid) / 2, mid, (mid + top) / 2, top]) or list(ys))


def flat_column(x):
    return lambda ys: column(x, -2.3, (0, 0, -1), ys)


def round_column(angle):
    return lambda ys: corner_column(angle, ys)


tail_cols = [tail_column(c, ys) for c, ys in detail(lambda: [
    (flat_column(0.44), (0.66, 0.73, 0.80)),
    *[(round_column(a), (0.65, 0.733, 0.815)) for a in (14, 26, 37, 47, 52)],
    (round_column(57), (0.655, 0.737, 0.818)),
    (round_column(66), (0.663, 0.742, 0.82)),
    (round_column(74), (0.675, 0.75, 0.822)),
    (round_column(81), (0.695, 0.76, 0.822)),
]) or [
    (flat_column(0.44), (0.66, 0.73, 0.80)),
    (flat_column(0.54), (0.65, 0.73, 0.815)),
    *[(round_column(a), (0.65, 0.735, 0.818)) for a in (30, 42, 55)],
    (round_column(67), (0.663, 0.742, 0.82)),
    (round_column(78), (0.69, 0.758, 0.822)),
]]
# Indicator (lower half) and reversing lamp (upper half) at the inner end.
TAIL_ROWS = len(tail_cols[0]) - 1
TAIL_CELLS = {(r, 0): 'indicator' if r < TAIL_ROWS // 2 else 'lamp-clear' for r in range(TAIL_ROWS)}
tail = pair(decal('tail-lamp', shell, rows_of(tail_cols), lambda r, c: TAIL_CELLS.get((r, c), 'tail-lamp'),
                  offset=LENS_OFFSET, skirt='tail-lamp'))
rear_plate = plate('plate-rear', (0, 0.6, -2.256), facing='rear')
diffuser = lens('diffuser', (0, 0.37, -2.246), (1.3, 0.09), 'trim-black', facing='rear', depth=0.03, bevel=0.0)

# Roof spoiler over the rear window, in black like the skirts; its top stays at the roof line.
SPOILER_Y = TOP(ROOF_BACK + 0.06)
# Its foot reaches down past the roof rails, so the ends sit on the domed roof.
# The near model rounds it into a wing section: a full leading edge, a crowned top and a thin
# trailing lip, with only its ends bevelled; the far one keeps a plain four-sided blade.
spoiler = detail(lambda: extrude('spoiler', [
    (ROOF_BACK + 0.10, SPOILER_Y - 0.05), (ROOF_BACK + 0.09, SPOILER_Y + 0.005), (ROOF_BACK + 0.06, SPOILER_Y + 0.027),
    (ROOF_BACK - 0.03, SPOILER_Y + 0.03), (ROOF_BACK - 0.12, SPOILER_Y + 0.02), (ROOF_BACK - 0.152, SPOILER_Y + 0.01),
    (ROOF_BACK - 0.145, SPOILER_Y - 0.004), (ROOF_BACK - 0.13, SPOILER_Y - 0.05),
], 1.06, 'trim-black', bevel=0.008, smooth=True, corners=(0, 6, 7))) or extrude('spoiler', [
    (ROOF_BACK + 0.10, SPOILER_Y - 0.05), (ROOF_BACK + 0.06, SPOILER_Y + 0.03),
    (ROOF_BACK - 0.15, SPOILER_Y + 0.015), (ROOF_BACK - 0.13, SPOILER_Y - 0.05),
], 1.06, 'trim-black', bevel=0.0)

# Sides: door handles below the crease, door mirrors at the A pillar foot.
handles = pair(join('handles', [
    decal(f'handle-{z}', shell, [[((0.9, 0.86, z - 0.06), (1, 0, 0)), ((0.9, 0.86, z + 0.06), (1, 0, 0))],
                                  [((0.9, 0.885, z - 0.06), (1, 0, 0)), ((0.9, 0.885, z + 0.06), (1, 0, 0))]],
          'chrome', offset=0.006, skirt=None)
    for z in (0.33, -0.66)
]))
mirrors = door_mirror('mirror', (0.85, 0.975, 1.02), stalk=False)


def well(z):
    """Dark wheel-well liner behind the tyre, so the arch reads deep; 3 cm larger than the cut-out,
    so no light shows between the two round the rolled lip."""
    x = TRACK - WIDTH / 2 - 0.02
    r = ARCH + 0.03
    n = 6 if FAR else 12
    pts = ([(x, ARCH_Y, z + r)]
           + [(x, ARCH_Y + r * math.sin(math.pi * k / n), z + r * math.cos(math.pi * k / n)) for k in range(1, n)]
           + [(x, ARCH_Y, z - r)])
    obj = panel(f'well-{z}', pts, 'trim-black')
    if obj.data.polygons[0].normal.x < 0:
        obj.data.flip_normals()
    return obj


wells = [pair(well(z)) for z in (FRONT_AXLE, REAR_AXLE)]


def belt_strip():
    """Dark window seal along the belt line, from the A pillar foot to the rear quarter glass."""
    zs = [QUARTER + 0.06 + k * (SCREEN - 0.06 - QUARTER - 0.06) / 14 for k in range(15)]
    rows = [[((1.2, BELT(z) - d, z), (1, 0, 0)) for z in zs] for d in (0.004, 0.024)]
    return pair(decal('belt-strip', shell, rows, 'trim-black', offset=0.006))


C_SWEEP = 0.14     # how far the C pillar's front edge sweeps forward at the top of the side glass


def c_pillar():
    """Body-coloured C pillar laid over the rear of the side glass: its front edge sweeps forward
    in a curve towards the roof, so the glass ends in a fastback line instead of an upright cut."""
    rows = []
    for k in range(6):
        u = k / 5
        z = QUARTER + C_SWEEP * u ** 1.6
        y = BELT(z) + 0.002 + u * (section(z)[P_GLASS][1] + 0.004 - BELT(z) - 0.002)
        rows.append([((1.2, y, QUARTER - 0.01), (1, 0, 0)), ((1.2, y, z), (1, 0, 0))])
    # No rim: over the paint behind it the panel blends in, and along the glass it reads as a seal.
    return decal('c-pillar', shell, rows, PAINT, offset=0.003, skirt=None)


def window_top():
    """Dark seal along the top of the side windows, from the C pillar's swept edge forward."""
    start = detail(lambda: C_SWEEP + 0.02) or 0.1
    zs = [QUARTER + start + k * (SCREEN - 0.08 - QUARTER - start) / 16 for k in range(17)]
    rows = [[((1.2, section(z)[P_GLASS][1] + d, z), (1, 0, 0)) for z in zs] for d in (0.012, -0.012)]
    return pair(decal('window-top', shell, rows, 'trim-black', offset=0.006))


def exhaust():
    """Sports exhaust: a wide chrome tip under the left end of the diffuser, ending where the far
    model's tailpipe ends, so both models keep the same length."""
    return join('exhaust', [
        cylinder('exhaust-pipe', (0.45, 0.33, -2.1), (0.45, 0.33, -2.271), 0.034, 'chrome', segments=16),
        cylinder('exhaust-bore', (0.45, 0.33, -2.25), (0.45, 0.33, -2.277), 0.025, 'trim-black', segments=16),
    ])


def shut_line(z):
    """Door shut line laid on the side from the belt down to the skirt, 1.2 cm wide."""
    ring = section(z)
    belt, crease, foot = ring[P_BELT][1], ring[P_CREASE][1], ring[P_LOWER][1]
    # Rows close together under the crease, where the side curves most, so the strip never dips
    # under the shell.
    ys = ([belt - 0.004 + (crease - belt + 0.004) * k / 4 for k in range(4)]
          + [crease + (foot + 0.012 - crease) * u for u in (0.03, 0.08, 0.16, 0.3, 0.5, 0.75, 1.0)])
    return decal(f'shut-{z}', shell, [[((1.2, y, z - SHUT / 2), (1, 0, 0)), ((1.2, y, z + SHUT / 2), (1, 0, 0))]
                                      for y in ys], 'dark-grey', offset=0.006, skirt=None)


def b_pillar():
    """Black B pillar laid on the side glass: 7 cm wide at the belt, tapering to 5.5 cm under the
    roof and leaning 3 cm forward, so it follows the arched roof instead of standing as a band."""
    rows = []
    for k in range(5):
        u = k / 4
        z = B_SHUT[0] - 0.03 + 0.03 * u
        y = BELT(z) + 0.004 + u * (section(z)[P_GLASS][1] - 0.006 - BELT(z) - 0.004)
        half = 0.035 - 0.0075 * u
        rows.append([((1.2, y, z - half), (1, 0, 0)), ((1.2, y, z + half), (1, 0, 0))])
    return decal('b-pillar', shell, rows, 'trim-black', offset=0.004, skirt='trim-black')


def bumper_split(z, top, bottom):
    """Shut line between a bumper and the wing, from the shoulder crease down the side."""
    ys = [bottom + (top - bottom) * k / 5 for k in range(6)]
    return decal(f'bumper-split-{z}', shell, [[((1.2, y, z - 0.006), (1, 0, 0)), ((1.2, y, z + 0.006), (1, 0, 0))]
                                              for y in ys], 'dark-grey', offset=0.004, skirt=None)


extras = [*detail([pair(shut_line(round((z0 + z1) / 2, 4))) for z0, z1 in DOOR_GAPS]),
          detail(lambda: pair(b_pillar())), detail(lambda: pair(c_pillar())),
          *detail([pair(bumper_split(1.97, 0.6, 0.27)), pair(bumper_split(-1.86, 0.86, 0.34))]),
          detail(belt_strip), detail(window_top)]
# The near model's round exhaust replaces the far one's tailpipe block.
tailpipe = detail(exhaust) or lens('tailpipe', (0.45, 0.33, -2.262), (0.12, 0.06), 'chrome', facing='rear',
                                   depth=0.03, bevel=0.0)

body = finish(join('body', [shell, headlamp, grille, intake, splitter, front_plate, tail, rear_plate, diffuser,
                            tailpipe, spoiler, handles, mirrors, *wells, *extras]))
wheels = {
    'wheel-front-left': wheel('wfl', 'car', (TRACK, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', 'car', (-TRACK, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', 'car', (TRACK, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', 'car', (-TRACK, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
