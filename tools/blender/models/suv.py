# SPDX-License-Identifier: GPL-2.0-or-later
"""SUV: a seven-seat crossover of the size common on Vietnamese streets (about 4.5 m long), with
a tall upright nose, a long flat roof with roof rails, three side windows ending in a D pillar,
an upright tailgate, extra ground clearance and black cladding round the arches and sills.

The body is one loft from the tailgate to the nose. Each cross section comes from smooth
side-profile curves (centre-line height, belt line, widths, sill), so the glasshouse, the hood and
the tailgate come out of the same surface. The wheel arches are cut by raising the sill over each
axle, with a flare of the lower side and a cladding lip on circles concentric with the arch;
windows, pillars, the pillars' top faces beside the glass and the cladding are bands of that
surface in their own cells. Lamps, grille, the black lower valance, fog lamps, handles and (in
the near model) the windscreen and the door shut lines are decals laid onto the shell.
"""

import math
import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import FAR, V, detail, fill_cell, model_spec, new_bmesh, new_object, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    box, cylinder, decal, door_mirror, extrude, finish, join, lens, loft, mirror_ring, pair, panel, plate, recentre,
    wheel,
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
ARCH_Y = R + 0.01     # height of the arch centre; its ends stand 9 cm over the sill and drop straight to it
LIP = 0.07            # width of the black cladding lip round each arch, on a circle concentric with it
FLARE = 0.035         # outward flare of the lower side over each axle
TRACK = 0.77          # wheel centre from the middle; the tyre face sits flush with the side
CLEARANCE = 0.23
ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]
# Stations over each arch: the near model takes one every 22.5 degrees, so the cut-out reads round
# (16 faces after the spline); the far one every 45.
ARCH_STATIONS = detail(lambda: [ARCH * math.cos(math.pi * i / 8) for i in range(9)]) or ARCH_STEPS
# Near model: a station where the cladding lip meets the sill line, at the arch ends facing the
# doors (towards the bumpers the next sections are close enough).
LIP_ENDS = detail(lambda: [round(FRONT_AXLE - ARCH - 0.05, 4), round(REAR_AXLE + ARCH + 0.05, 4)]) or []
# The arch ends facing the bumpers, where the sill drops off the arch.
OUTER_ENDS = [round(FRONT_AXLE + ARCH, 4), round(REAR_AXLE - ARCH, 4)]
# Near model: a station just ahead of the front arch end. That end is a corner of the spline
# along the body, so the surface leaves it along the chord to the next section; with that section
# close, the chord runs along the fender's own curve and the fender shades without a seam there.
FENDER_ZS = detail(lambda: [round(FRONT_AXLE + ARCH + 0.06, 4)]) or []

# Key z positions along the body, back to front.
TAIL, NOSE = -2.25, 2.25
GATE_LIP = -2.22          # top of the tailgate panel, under the rear window
REAR_GLASS = -2.19        # base of the near-upright rear window
ROOF_BACK = -2.06         # top of the rear window
QUARTER = round(REAR_AXLE + ARCH_STEPS[4], 4)   # rear end of the third-row glass; the D pillar behind
ROOF_FRONT = 0.14         # top of the windscreen
SCREEN = 1.0              # base of the windscreen (A pillar foot)
HOOD_END = 2.06           # leading edge of the hood
FACE = (2.15, 2.225)      # sections down the upright nose face (far model)
# Near model: more sections from the hood's leading edge to the nose, on a quarter ellipse, so the
# bonnet rolls round onto the face and the fender corners read round.
NOSE_ZS = detail(lambda: [2.11, 2.155, 2.19, 2.22, 2.243]) or list(FACE)

# Door shut lines (1.2 cm, belt to cladding) and the black B and C pillars in the window band. The
# far model cuts the shut lines as bands between stations; the near one lays them on as strips.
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


def nose(start, end, far):
    """Knots of a profile table from the hood's leading edge (value `start`) to the nose
    (`end`): on a quarter ellipse at the near model's nose sections, `far` at the far model's."""
    if FAR:
        return [*zip(FACE, far), (NOSE, end)]
    span = NOSE - HOOD_END
    return [*((z, end + (start - end) * math.sqrt(1 - ((z - HOOD_END) / span) ** 2)) for z in NOSE_ZS), (NOSE, end)]


# Centre-line top: rear face, tailgate lip, upright rear window, long flat roof, windscreen, high
# hood, upright nose.
# The windscreen and the rear window break the curve; the roof and the hood run smooth.
GLASS_BREAKS = (TAIL, GATE_LIP, REAR_GLASS, ROOF_BACK, ROOF_FRONT, SCREEN)
TOP = curve([(TAIL, 0.98), (GATE_LIP, 1.08), (REAR_GLASS, 1.12), (ROOF_BACK, 1.615), (-1.8, 1.645),
             (-0.6, 1.665), (ROOF_FRONT, 1.655), (SCREEN, 1.11), (1.5, 1.05), (1.85, 1.0), (HOOD_END, 0.96),
             *nose(0.96, 0.70, (0.925, 0.80))], GLASS_BREAKS)
# Belt line (bottom of the side windows); on the hood and the tailgate, their side edge.
BELT = curve([(TAIL, 0.95), (GATE_LIP, 1.05), (REAR_GLASS, 1.09), (ROOF_BACK, 1.13), (QUARTER, 1.13),
              (SCREEN, 1.08), (1.5, 1.025), (1.85, 0.975), (HOOD_END, 0.935),
              *nose(0.935, 0.685, (0.90, 0.78))], (TAIL, GATE_LIP, REAR_GLASS, QUARTER, SCREEN))
# Half width at the belt (the glasshouse stands inboard of it, the shoulder falls outboard).
BELT_HALF = curve([(TAIL, 0.72), (GATE_LIP, 0.775), (REAR_GLASS, 0.795), (ROOF_BACK, 0.81), (SCREEN, 0.81),
                   (HOOD_END, 0.79), *nose(0.79, 0.70, (0.77, 0.735))])
# Half width of the roof flat (or of the hood and tailgate crown).
ROOF_HALF = curve([(TAIL, 0.6), (GATE_LIP, 0.64), (REAR_GLASS, 0.66), (ROOF_BACK, 0.64), (ROOF_FRONT, 0.64),
                   (SCREEN, 0.70), (HOOD_END, 0.66), *nose(0.66, 0.52, (0.5937, 0.5384))], GLASS_BREAKS)
# Half width at the shoulder crease, the widest line of the body side.
# The ends fall away in a curve, so the corners are round seen from above (less than a sedan's:
# the nose and the tailgate stay upright and square). At the front the turn-in starts over the
# front wheel and eases in, so the fender's bend does not change at once at the arch end, which
# would read as a seam down the wing.
SIDE = curve([(TAIL, 0.79), (GATE_LIP, 0.835), (REAR_GLASS, 0.855), (-2.0, 0.872), (-1.8, 0.875), (1.1, 0.875),
              (1.8, 0.868), (HOOD_END, 0.855), *nose(0.855, 0.76, (0.835, 0.80))])
# Bottom edge without the arches: high sills, bumpers higher still for the approach angles.
BOTTOM = curve([(TAIL, 0.42), (-2.1, 0.31), (-1.85, CLEARANCE), (1.85, CLEARANCE), (2.1, 0.31), (NOSE, 0.40)])
CREASE_DROP = 0.08        # shoulder crease below the belt
# Inset of the lower side from the crease, and the share of the arch flare it takes, by depth
# below the crease as a fraction of the crease-to-sill height away from the arches.
LOWER_INSET = [(0.0, 0.0), (0.3, 0.008), (0.9, 0.032), (1.0, 0.08)]
LOWER_FLARE = [(0.0, 1.0), (0.9, 1.0), (1.0, 0.5)]


def over_arch(z, y, radius, reach=None):
    """`y` raised onto the circle of `radius` round the nearest arch centre, where that is higher,
    within `reach` of the centre (default the whole circle)."""
    for zc in (FRONT_AXLE, REAR_AXLE):
        d = z - zc
        if abs(d) <= min(radius, reach or radius):
            y = max(y, ARCH_Y + math.sqrt(radius * radius - d * d))
    return y


def bottom(z):
    """Sill height, raised in a half circle over each axle."""
    return over_arch(z, BOTTOM(z), ARCH)


def flare(z):
    """Outward flare of the lower side, smooth over each arch."""
    for zc in (FRONT_AXLE, REAR_AXLE):
        d = abs(z - zc) / (ARCH + 0.12)
        if d < 1:
            return FLARE * 0.5 * (1 + math.cos(math.pi * d))
    return 0.0


# Points of a half ring, top centre to bottom centre; band k runs from point k to point k + 1.
P_TOP, P_CROWN, P_RAIL, P_GLASS, P_BELT, P_CREASE, P_DOOR, P_LOWER, P_SILL, P_BOTTOM = range(10)
B_GLASS = P_TOP                 # windscreen and rear window, between the pillars' top faces (band P_CROWN)
PILLAR_TOP = 0.18               # width of a pillar's top face beside the windscreen and the rear window
RAIL_DROP = 0.02                # drop of the pillar tops under the centre line beside the glass
RIDGE = 0.012                   # height of the pillar tops over the glass edge beside them, eased to nil
                                # where the glasshouse is shallow, at the screen base and the tailgate lip
B_WINDOW = P_GLASS              # side windows
B_SHOULDER = P_BELT             # belt down to the crease
B_DOOR = P_CREASE               # crease down to the top of the cladding
B_CLAD = (P_DOOR, P_LOWER)      # black cladding along the sills, round the arches and bumper corners
B_UNDER = P_SILL                # underside and wheel wells


def glass_zone(z):
    """Share of the glass at z: 1 inside the windscreen and the rear window, easing to nil over
    30 cm of roof and 12 cm of bonnet, and at once on the tailgate, whose lip is the next section
    below the rear window."""
    def dip(z0, z1, back, front):
        return smoothstep(z0 - back, z0, z) * (1 - smoothstep(z1, z1 + front, z))
    return max(dip(ROOF_FRONT, SCREEN, 0.3, 0.12), dip(REAR_GLASS, ROOF_BACK, 0.03, 0.3))


def section(z):
    """Left half of the cross section at z, top centre to bottom centre."""
    top = TOP(z)
    belt = BELT(z)
    bh = BELT_HALF(z)
    rh = min(ROOF_HALF(z), bh - 0.06)
    side = SIDE(z)
    bot = bottom(z)
    green = top - belt  # glasshouse height; small on the hood and tailgate
    # Roof, hood and tailgate crown: the middle stands proud of the edges, so the panels read domed.
    edge_drop = min(0.05, 0.7 * green)
    crown = min(0.024, 0.4 * green)
    # Over the glass the pillar tops rise to 2 cm under the centre line and stand RIDGE over the
    # glass edge, and the glass keeps a crown between them, so the glass lies sunk between its
    # pillars: seen from the side, and from a little above, the near pillar covers the glass edge
    # and the far one turns its face to the eye. The drop eases back over the roof, so the roof
    # edge runs on without a step.
    g = glass_zone(z)
    drop = edge_drop + g * (min(edge_drop, RAIL_DROP) - edge_drop)
    rail = (rh, top - drop)
    # Over the glass the crown point moves out to PILLAR_TOP inside the rail, the strip between
    # them being the pillar's top face, so seen from above the glass sits inside a body-coloured
    # frame.
    crown_point = (0.55 * rh + g * (0.45 * rh - PILLAR_TOP), top - (1 - g) * 0.4 * crown - g * (drop + RIDGE * smoothstep(0.02, 0.12, green)))
    # The side-window top keeps the roof edge's line, so the A and D pillars show a face of their
    # own above the side glass.
    roof_edge = top - edge_drop
    glass = (rh + 0.3 * (bh - rh), roof_edge + 0.22 * (belt - roof_edge))
    crease = belt - min(CREASE_DROP, 0.3 * (belt - bot))
    edge = (bh, belt)
    # Ahead of the windscreen the belt is the bonnet's side edge: the turn from the bonnet onto
    # the wing is spread over the glass and belt points, so the edge reads round, not folded.
    hood = smoothstep(SCREEN, SCREEN + 0.25, z)
    if hood > 0:
        glass = (glass[0] + hood * (rh + 0.75 * (bh - rh) - glass[0]),
                 glass[1] + hood * (rail[1] + 0.5 * (belt - rail[1]) - glass[1]))
        edge = (bh + 0.35 * hood * (side - bh), belt + 0.35 * hood * (crease - belt))
    f = flare(z)
    # The lower side keeps one profile by height, from the crease down to the plain sill, so over
    # an arch the cut-out only trims it and the panel round the arch shades like the rest.
    sill = BOTTOM(z)
    plain = crease - sill
    h = crease - bot

    def lower(y):
        u = min(1.0, (crease - y) / plain)
        return (side - table(u, LOWER_INSET) + f * table(u, LOWER_FLARE), y)

    # The cladding's top edge and the lip's outer edge run on circles concentric with the arch,
    # so the band round the arch keeps one width all the way round.
    # The far model has no section where the lip meets the sill, so its lip ends at the arch ends.
    door = min(over_arch(z, sill + 0.3 * plain, ARCH + LIP, reach=ARCH - 0.01 if FAR else None),
               crease - 0.3 * (crease - bot))
    lip = min(over_arch(z, sill + 0.07 * plain, ARCH + 0.012), bot + 0.5 * (door - bot))
    return [
        (0.0, top),
        crown_point,
        rail,
        glass,
        edge,
        (side, crease),
        lower(door),
        lower(max(lip, bot + 0.07 * h)),
        lower(bot),
        (0.0, bot),
    ]


ZS = sorted({
    TAIL, GATE_LIP, REAR_GLASS, ROOF_BACK, ROOF_FRONT, SCREEN, HOOD_END, *NOSE_ZS, NOSE,
    *LIP_ENDS, *FENDER_ZS,
    B_PILLAR[0], B_PILLAR[1], *([g for gap in DOOR_GAPS for g in gap] if FAR else []),
    *[round(zc + d, 4) for zc in (FRONT_AXLE, REAR_AXLE) for d in ARCH_STATIONS], C_PILLAR[0],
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
    if ROOF_FRONT < zm < SCREEN:                 # windscreen, front side glass, mirror sail
        if b == B_WINDOW:
            # The side glass ends at the mirror; the pillar foot ahead of it is a body-coloured
            # sail, so the glass has no sliver running into the bonnet's edge.
            return 'glass' if zm < FRONT_DOOR[1] else PAINT
        # The near model lays the windscreen on as a decal with a rounded outline.
        return 'glass' if FAR and b == B_GLASS else PAINT
    if QUARTER < zm < ROOF_FRONT:                # roof, three side windows, B and C pillars
        if b == B_WINDOW:
            pillar = B_PILLAR[0] < zm < B_PILLAR[1] or C_PILLAR[0] < zm < C_PILLAR[1]
            return 'trim-black' if pillar else 'glass'
        return PAINT
    if REAR_GLASS < zm < ROOF_BACK:              # rear window, D pillar
        return 'glass' if b == B_GLASS else PAINT
    return PAINT


shell = loft('shell', SECTIONS, body_cell, cap_cell=PAINT, smooth=True, max_steps=2, corner_angle=80,
             corners=(P_BELT, P_SILL, RING - P_BELT, RING - P_SILL),
             station_corners=(ZS.index(REAR_GLASS), *(ZS.index(z) for z in (*LIP_ENDS, *OUTER_ENDS))))


def keep_glass_creases(obj):
    """The belt line and the rear-window base stay hard edges only round the glass. Below the belt
    the rear-window station runs down the quarters, the sections at the cladding lip ends and at
    the arch ends facing the bumpers (kept as corners of the spline along the body, so the sill
    does not swing past the arch ends and fold) run round the whole body, and ahead of the
    windscreen and behind the rear window the belt is the edge of the bonnet and the tailgate: a
    hard edge there would split the shading in a band, so those shade smooth."""
    mesh = obj.data
    hard = mesh.attributes.get('hard')
    if hard is None:
        return
    for edge, item in zip(mesh.edges, hard.data):
        if item.value:
            a, b = (mesh.vertices[v].co for v in edge.vertices)
            z = -(a.y + b.y) / 2          # vehicle-frame z of the edge (Blender y points back)
            ends = (-a.y, -b.y)
            on_belt = all(abs(co.z - section(-co.y)[P_BELT][1]) < 0.01 for co in (a, b))
            off_glass = min(ends) > SCREEN - 0.005 or max(ends) < REAR_GLASS - 0.005
            across = abs(a.y - b.y) < 1e-4    # an edge round a section, not along the body
            lip_end = any(abs(z - zl) < 1e-4 for zl in (*LIP_ENDS, *OUTER_ENDS))
            if across and (lip_end or min(a.z, b.z) < BELT(z) - 0.005) or on_belt and off_glass:
                item.value = 0


keep_glass_creases(shell)


def column(x, z, out, ys):
    """One decal column: points at heights `ys` at (x, z), all cast along `out`."""
    return [((x, y, z), out) for y in ys]


def rows_of(columns):
    """Decal grid (rows of points) from columns listed inner to outer."""
    return [list(r) for r in zip(*columns)]


# Headlamp: a slim lens high on the nose, wrapping round the corner onto the fender. Columns round
# the corner are cast from one point inside it, like the tail lamp's, so the lens lies flush on the
# rounded corner and never folds.
HEAD_CORNER = (0.5, 2.0)


def head_column(angle, ys):
    a = math.radians(angle)
    out = (math.sin(a), 0.15, math.cos(a))
    return column(HEAD_CORNER[0] + 0.4 * out[0], HEAD_CORNER[1] + 0.4 * out[2], out, ys)


def head_heights(ys):
    """Heights of a headlamp column (foot, middle, top); the near model adds a height in each lens
    row, so the lens follows the rolled face instead of cutting across it."""
    foot, mid, top = ys
    return detail(lambda: [foot, (foot + mid) / 2, mid, (mid + top) / 2, top]) or list(ys)


def smooth_head_column(t):
    """Near-model lens column at t, from the grille end (0) to the fender end (1): a short flat run
    across the nose, then even steps round the corner. Every column is cast level, so its points
    land at the heights given, and the heights come from one outline (a level top, a bottom edge
    that dips in a curve and rises to round ends, the inner one on a quarter ellipse beside the
    grille, and the fender one rounded the same way), so the edges run smooth."""
    # Cast from a point close inside the corner, so the columns spread evenly round it and no
    # chord between two of them cuts under the rounded surface.
    centre = (0.6, 2.08)
    if t < 0.25:
        x = 0.42 + (centre[0] - 0.42) * t / 0.25
        place = lambda ys: column(x, 2.3, (0, 0, 1), ys)  # noqa: E731
    else:
        a = math.radians(88 * (t - 0.25) / 0.75)
        out = (math.sin(a), 0, math.cos(a))
        place = lambda ys: column(centre[0] + 0.4 * out[0], centre[1] + 0.4 * out[2], out, ys)  # noqa: E731
    bulge = math.sin(math.pi * (0.1 + 0.85 * t))
    top = 0.808 + 0.008 * bulge
    foot = 0.748 - 0.056 * bulge
    end = 0.3 + 0.7 * math.sqrt(1 - (1 - min(1.0, t / 0.2)) ** 2)
    end *= 0.3 + 0.7 * math.sqrt(1 - (max(0.0, t - 0.8) / 0.2) ** 2)
    foot = top - (top - foot) * end
    return place([foot + (top - foot) * k / 4 for k in range(5)])


# Near: thirteen columns on one smooth outline; far: two flat columns and seven round the corner,
# two of them on the corners of its coarse nose.
head_cols = detail(lambda: [smooth_head_column(k / 12) for k in range(13)]) or [
    column(0.42, 2.3, (0, 0.2, 1), head_heights((0.776, 0.791, 0.806))),
    column(0.52, 2.3, (0, 0.2, 1), head_heights((0.72, 0.767, 0.814))),
] + [head_column(a, head_heights(ys)) for a, ys in [
    (20, (0.70, 0.756, 0.816)), (35, (0.69, 0.751, 0.817)), (46, (0.688, 0.75, 0.817)),
    (53, (0.688, 0.75, 0.816)), (62, (0.69, 0.751, 0.815)), (72, (0.70, 0.756, 0.813)),
    (82, (0.725, 0.766, 0.808))]]
LENS_ROWS = len(head_cols[0]) - 1
# Amber indicator: in the near model the lens's rounded fender end, so its outline is the lens's
# own; in the far model the fender end of the lower rows. The rest of the lens is one colour.
INDICATOR_COLS = detail(lambda: (len(head_cols) - 3, len(head_cols) - 2)) or (len(head_cols) - 2,)
INDICATOR_ROWS = detail(lambda: LENS_ROWS) or LENS_ROWS // 2
HEAD_CELLS = {(r, c): 'indicator' for r in range(INDICATOR_ROWS) for c in INDICATOR_COLS}
# The far shell is coarse, so its lenses stand further proud to stay clear of it; the headlamps
# only a little, as they set the front of the model, which both levels share.
LENS_OFFSET = detail(lambda: 0.008) or 0.018
# The near headlamp's rim is in the lens colour, so no dark edge shows where the lens meets the
# rolled bonnet edge.
headlamp = pair(decal('headlamp', shell, rows_of(head_cols), lambda r, c: HEAD_CELLS.get((r, c), 'headlamp'),
                      offset=detail(lambda: 0.008) or 0.009, skirt=detail(lambda: 'headlamp') or 'trim-black'))
# Tall upright grille between the lamps with three bright bars, fog lamps and a skid plate.
grille = decal('grille', shell, rows_of([
    column(x, 2.3, (0, 0.15, 1), (0.6, 0.63, 0.65, 0.68, 0.70, 0.73, 0.75, 0.80)) for x in (-0.42, 0.0, 0.42)
]), lambda r, c: 'chrome' if r in (1, 3, 5) else 'trim-black', skirt=None)
NOSE_TURN = 0.6               # x where the nose face starts to turn round its corner


def nose_cast(x, y):
    """Decal point at (x, y) on the nose face: cast straight on across the face, and past the
    start of the corner tilted out with it, each ray through (x, y) on the face's plane, so the
    points keep their spacing and meet the rounded corner square on."""
    a = math.radians(50) * max(0.0, x - NOSE_TURN) / 0.2
    return ((x, y, NOSE), (math.sin(a), 0, math.cos(a)))


def rounded_grid(columns, rows, point, round_=1.0):
    """Decal grid on a rounded outline: the square of (s, u) in [-1, 1] at the given columns and
    rows, mapped part way (`round_`, 1 for a full ellipse) onto a disc, so the corners of the
    outline round off and no edge of it ends square. `point(s, u)` places a mapped point."""
    grid = []
    for u in rows:
        grid.append([point(s * (1 - round_ + round_ * math.sqrt(1 - u * u / 2)),
                           u * (1 - round_ + round_ * math.sqrt(1 - s * s / 2))) for s in columns])
    return grid


def fog_lamp():
    """Fog lamp low on the bumper corner: an oval lens laid flush on the rounded nose."""
    centre, (w, h) = (0.66, 0.52), (0.13, 0.06)
    return decal('fog-lamp', shell, rounded_grid((-1, -0.6, 0, 0.6, 1), (-1, -0.45, 0.45, 1),
                                                 lambda s, u: nose_cast(centre[0] + s * w / 2, centre[1] + u * h / 2)),
                 'lamp-clear', offset=0.007, skirt=None)


# The near model lays the fog lamps on as oval lenses; the far one keeps flat blocks.
fog_lamps = pair(detail(fog_lamp) or lens('fog-lamp', (0.66, 0.52, 2.242), (0.13, 0.06), 'lamp-clear', depth=0.03,
                                          bevel=0.0))


def valance():
    """Black lower edge of the front bumper, laid across the face and round both corners onto the
    wings, so the cladding along the sills runs on round the nose instead of stopping at it."""
    centre = (0.6, 2.08)

    def col(x=None, angle=None):
        if angle is None:
            return column(x, 2.3, (0, 0, 1), (0.4008, 0.463))
        a = math.radians(angle)
        out = (math.sin(a), 0, math.cos(a))
        return column(centre[0] + 0.4 * out[0], centre[1] + 0.4 * out[2], out, (0.4008, 0.463))

    def mirror(c):
        return [((-x, y, z), (-ox, oy, oz)) for (x, y, z), (ox, oy, oz) in c]

    half = [col(x=x) for x in (0.3, 0.6)] + [col(angle=a) for a in (20, 40, 55, 70, 85)]
    cols = [mirror(c) for c in reversed(half)] + [col(x=0.0)] + half
    return decal('valance', shell, rows_of(cols), 'trim-black', offset=0.004)


def front_skid_plate():
    """Skid plate wrapping from the bumper face under the nose, in bare metal."""
    return extrude('skid-front', [(1.98, 0.268), (2.2, 0.358), (2.26, 0.392), (2.26, 0.422), (2.232, 0.43),
                                  (2.12, 0.37), (1.98, 0.30)], 0.9, 'light-grey', bevel=0.008, segments=1)


# The near model wraps the skid plates under the bumpers; the far one keeps flat blocks of the
# same extent.
front_skid = detail(front_skid_plate) or lens('skid-front', (0, 0.37, 2.24), (0.9, 0.07), 'light-grey', depth=0.04,
                                              bevel=0.0)
front_plate = plate('plate-front', (0, 0.5, 2.25))

# Rear: tail lamps on the corners, wrapping onto the quarter panels (the brake glow sits in their
# middle row), plate on the tailgate, black bumper and a skid plate.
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
    (flat_column(0.46), (0.795, 0.85, 0.915)),
    *[(round_column(a), (0.78, 0.854, 0.928)) for a in (14, 26, 37, 47)],
    (round_column(52), (0.782, 0.856, 0.928)),
    (round_column(57), (0.785, 0.857, 0.928)),
    (round_column(66), (0.795, 0.862, 0.928)),
    (round_column(74), (0.81, 0.869, 0.928)),
    (round_column(81), (0.825, 0.876, 0.926)),
]) or [
    (flat_column(0.50), (0.79, 0.85, 0.92)),
    (flat_column(0.58), (0.78, 0.85, 0.928)),
    *[(round_column(a), (0.78, 0.855, 0.928)) for a in (30, 40, 48, 56)],
    (round_column(67), (0.795, 0.862, 0.928)),
    (round_column(78), (0.82, 0.875, 0.926)),
]]
# Indicator (lower half) and reversing lamp (upper half) at the inner end.
TAIL_ROWS = len(tail_cols[0]) - 1
TAIL_CELLS = {(r, 0): 'indicator' if r < TAIL_ROWS // 2 else 'lamp-clear' for r in range(TAIL_ROWS)}
tail = pair(decal('tail-lamp', shell, rows_of(tail_cols), lambda r, c: TAIL_CELLS.get((r, c), 'tail-lamp'),
                  offset=LENS_OFFSET, skirt='tail-lamp'))
rear_plate = plate('plate-rear', (0, 0.66, -2.256), facing='rear')
rear_bumper = lens('bumper-rear', (0, 0.50, -2.246), (1.36, 0.10), 'trim-black', facing='rear', depth=0.03, bevel=0.0)


def rear_skid_plate():
    """Skid plate wrapping from the rear bumper under the tail."""
    return extrude('skid-rear', [(-1.98, 0.37), (-2.1, 0.40), (-2.262, 0.455), (-2.277, 0.44), (-2.277, 0.405),
                                 (-2.22, 0.36), (-1.98, 0.335)], 0.8, 'light-grey', bevel=0.008, segments=1)


rear_skid = detail(rear_skid_plate) or lens('skid-rear', (0, 0.43, -2.262), (0.8, 0.05), 'light-grey', facing='rear',
                                            depth=0.03, bevel=0.0)

# Roof rails along the roof edges, their foot sunk into the roof; they count in the height.
RAIL_Y = spec['size'][1] - 0.03
RAIL_TOP = RAIL_Y + 0.03


def rail_bars():
    """Roof rail: a rounded bar on a foot at each end, with a gap under it over the roof."""
    return pair(extrude('roof-rail', [
        (-1.9, RAIL_TOP - 0.13), (-1.72, RAIL_TOP - 0.13), (-1.62, RAIL_TOP - 0.05), (-0.28, RAIL_TOP - 0.05),
        (-0.18, RAIL_TOP - 0.13), (0.0, RAIL_TOP - 0.13), (0.0, RAIL_TOP - 0.04), (-0.05, RAIL_TOP),
        (-1.85, RAIL_TOP), (-1.9, RAIL_TOP - 0.04),
    ], 0.045, 'dark-grey', x=0.56, bevel=0.012, segments=1))


# The near model's rails stand on feet; the far one keeps a plain bar of the same extent.
rails = detail(rail_bars) or pair(box('roof-rail', (0.045, 0.13, 1.9), (0.56, RAIL_Y - 0.035, -0.95), 'dark-grey'))

# Sides: door handles below the crease, door mirrors at the A pillar foot.
handles = pair(join('handles', [
    decal(f'handle-{z}', shell, [[((0.9, 0.99, z - 0.065), (1, 0, 0)), ((0.9, 0.99, z + 0.065), (1, 0, 0))],
                                  [((0.9, 1.015, z - 0.065), (1, 0, 0)), ((0.9, 1.015, z + 0.065), (1, 0, 0))]],
          'chrome', offset=0.006, skirt=None)
    for z in (0.28, -0.72)
]))
MIRROR_AT, MIRROR_SIZE = (0.84, 1.13, 0.88), (0.16, 0.12, 0.09)


def skin(name, rings, cell, caps):
    """Closed surface through rings of vehicle-frame points (closed loops of one count), joined
    in order, with the first and last rings capped in the two cells of `caps`. `cell` is one
    name or a function `cell(ring, point)` of the quad after that ring and point."""
    bm = new_bmesh()
    verts = [[bm.verts.new(V(*p)) for p in ring] for ring in rings]
    n = len(rings[0])
    for r, (a, b) in enumerate(zip(verts, verts[1:])):
        for i in range(n):
            j = (i + 1) % n
            fill_cell(bm, [bm.faces.new((a[i], a[j], b[j], b[i]))], cell(r, i) if callable(cell) else cell)
    fill_cell(bm, [bm.faces.new(verts[0])], caps[0])
    fill_cell(bm, [bm.faces.new(verts[-1])], caps[1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return new_object(name, bm)


def mirror_pod(at, size):
    """Door mirror of the near model: a rounded housing (a squared-off oval seen from behind,
    ten points round) that swells from its glass at the back and closes round to the front.
    Its inner side stays on one line sunk in the pillar foot, so it grows out of the door; its
    outer edge is where the far model's mirror ends, as mirrors set the declared width."""
    x, y, z = at
    sx, sy, sz = size
    inner = x - sx / 2

    def ring(dz, scale):
        pts = []
        for k in range(10):
            a = 2 * math.pi * k / 10
            c, s = math.cos(a), math.sin(a)
            px = sx / 2 * math.copysign(abs(c) ** 0.8, c)
            py = sy / 2 * math.copysign(abs(s) ** 0.8, s)
            pts.append((inner + (x + px - inner) * scale, y + py * (0.4 + 0.6 * scale), z - sz / 2 + dz * sz))
        return pts

    rings = [ring(dz, k) for dz, k in ((0.0, 1.0), (0.3, 1.0), (0.68, 0.88), (1.0, 0.5))]
    return pair(skin('mirror', rings, 'trim-black', ('glass-light', 'trim-black')))


# The near model's mirrors are rounded pods; the far one keeps the light chamfered housing.
mirrors = detail(lambda: mirror_pod(MIRROR_AT, MIRROR_SIZE)) or door_mirror('mirror', MIRROR_AT, size=MIRROR_SIZE,
                                                                           stalk=False)
# The window seals end inside the mirror's housing, so no seal end shows under it.
SEAL_END = MIRROR_AT[2] - 0.02


def well(z):
    """Dark wheel-well liner behind the tyre, so the arch reads deep; 3 cm larger than the cut-out,
    so no light shows between the two round the rolled lip."""
    x = TRACK - WIDTH / 2 - 0.02
    y0 = ARCH_Y
    r = ARCH + 0.03
    n = 6 if FAR else 12
    pts = [(x, y0, z + r)] + [(x, y0 + r * math.sin(math.pi * k / n), z + r * math.cos(math.pi * k / n))
                              for k in range(1, n)] + [(x, y0, z - r)]
    obj = panel(f'well-{z}', pts, 'trim-black')
    if obj.data.polygons[0].normal.x < 0:
        obj.data.flip_normals()
    return obj


wells = [pair(well(z)) for z in (FRONT_AXLE, REAR_AXLE)]


def belt_strip():
    """Bright window seal along the belt line, from inside the mirror to the D pillar."""
    zs = [QUARTER + 0.06 + k * (SEAL_END - QUARTER - 0.06) / 5 for k in range(6)]
    rows = [[((1.2, BELT(z) - d, z), (1, 0, 0)) for z in zs] for d in (0.004, 0.022)]
    return pair(decal('belt-strip', shell, rows, 'chrome', offset=0.006))


def window_top():
    """Dark seal along the top of the side windows: columns along the flat roof, at the top of
    the A pillar, where the line turns down, and down the pillar."""
    zs = [QUARTER + 0.08, -0.5, ROOF_FRONT - 0.1, ROOF_FRONT, (ROOF_FRONT + SEAL_END) / 2, SEAL_END]
    rows = [[((1.2, section(z)[P_GLASS][1] + d, z), (1, 0, 0)) for z in zs] for d in (0.012, -0.012)]
    return pair(decal('window-top', shell, rows, 'trim-black', offset=0.006))


def exhaust():
    """Exhaust tip under the left end of the rear bumper."""
    return join('exhaust', [
        cylinder('exhaust-pipe', (0.5, 0.31, -1.98), (0.5, 0.31, -2.15), 0.034, 'chrome', segments=8),
        cylinder('exhaust-bore', (0.5, 0.31, -2.13), (0.5, 0.31, -2.155), 0.024, 'trim-black', segments=8),
    ])


def tailgate_spoiler():
    """Small black lip over the rear window, under the roof line; its foot reaches down past the
    roof edges, so the ends sit on the domed roof."""
    y = TOP(ROOF_BACK)
    return extrude('gate-spoiler', [(ROOF_BACK + 0.06, y - 0.06), (ROOF_BACK + 0.04, y + 0.008),
                                    (ROOF_BACK - 0.09, y - 0.005), (ROOF_BACK - 0.08, y - 0.06)],
                   1.1, 'trim-black', bevel=0.01)


def surface_y(x, z):
    """Height of the authored section at z, x out from the centre line, on the top of the body."""
    ring = section(z)[:P_BELT + 1]
    x = abs(x)
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ring[-1][1]


def windscreen():
    """Windscreen of the near model, laid on the painted shell between the pillars' top faces:
    its outline has round corners and bows at the header and the base, so its ends follow the
    roof and the bonnet instead of ending square, and a body-coloured frame shows all round it,
    the A pillars beside it, the roof edge over it and a cowl under it."""
    z0, z1 = ROOF_FRONT + 0.005, SCREEN - 0.045

    def point(s, u):
        z = (z0 + z1) / 2 + u * (z1 - z0) / 2
        x = s * section(z)[P_CROWN][0]
        slope = (TOP(z + 0.01) - TOP(z - 0.01)) / 0.02
        return ((x, surface_y(x, z), z), (0, 1, -slope))

    # Rows close together down the screen, which bows between the roof and the cowl, so no chord
    # dips under the shell.
    grid = rounded_grid((-1, -0.88, -0.55, 0, 0.55, 0.88, 1), (-1, -0.86, -0.5, -0.17, 0.17, 0.5, 0.86, 1), point, 0.45)
    return decal('windscreen', shell, grid, 'glass', offset=0.005, skirt=None)


def shut_line(z):
    """Door shut line laid on the side from the belt down to the cladding, 1.2 cm wide."""
    ring = section(z)
    belt, crease, foot = ring[P_BELT][1], ring[P_CREASE][1], ring[P_DOOR][1]
    # Rows close together under the crease, where the side curves most, so the strip never dips
    # under the shell.
    ys = ([belt - 0.004 + (crease - belt + 0.004) * k / 4 for k in range(4)]
          + [crease + (foot + 0.004 - crease) * u for u in (0.03, 0.08, 0.16, 0.3, 0.5, 0.75, 1.0)])
    return decal(f'shut-{z}', shell, [[((1.2, y, z - SHUT / 2), (1, 0, 0)), ((1.2, y, z + SHUT / 2), (1, 0, 0))]
                                      for y in ys], 'dark-grey', offset=0.006, skirt=None)


def bumper_split(z, top, bottom):
    """Shut line between a bumper and the wing, from the shoulder crease down to the cladding."""
    ys = [bottom + (top - bottom) * k / 5 for k in range(6)]
    return decal(f'bumper-split-{z}', shell, [[((1.2, y, z - 0.006), (1, 0, 0)), ((1.2, y, z + 0.006), (1, 0, 0))]
                                              for y in ys], 'dark-grey', offset=0.004, skirt=None)


extras = [*detail([pair(shut_line(round((z0 + z1) / 2, 4))) for z0, z1 in DOOR_GAPS]),
          *detail([pair(bumper_split(1.95, 0.86, 0.52)), pair(bumper_split(-1.92, 1.0, 0.54))]),
          detail(belt_strip), detail(window_top), detail(exhaust), detail(tailgate_spoiler), detail(windscreen)]

body = finish(join('body', [shell, headlamp, grille, detail(valance), fog_lamps, front_skid, front_plate, tail,
                            rear_plate, rear_bumper, rear_skid, rails, handles, mirrors, *wells, *extras]))
wheels = {
    'wheel-front-left': wheel('wfl', 'car', (TRACK, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', 'car', (-TRACK, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', 'car', (TRACK, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', 'car', (-TRACK, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
