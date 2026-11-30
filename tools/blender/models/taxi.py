# SPDX-License-Identifier: GPL-2.0-or-later
"""Taxi: the four-door city sedan of the taxi fleets on Vietnamese streets, with a roof sign.

The body is the city sedan's shape (about 4.5 m long, a short hood over a tall front face, a short
deck and a gently sloping rear window), all of its painted panels in paint cells so the game's
fleet liveries replace them. The roof sign is a blank light box with rounded edges in fixed cells
(no text), and the number plates are the yellow plates of commercial vehicles.

The body is one loft from the rear bumper to the nose. Each cross section is worked out from
side-profile tables (centre-line height, belt line, widths, sill), so the glasshouse, the hood and
the trunk deck come out of the same surface. The wheel arches are cut by raising the sill over
each axle, with a small flare of the lower side; windows, pillars and door shut lines are bands
of that surface in their own cells. Lamps, grille and handles are decals laid onto the shell.
"""

import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import (  # noqa: E402
    FAR, V, detail, fill_cell, model_spec, new_bmesh, new_object, paint_by, reset_scene, wheel_spec,
)
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    cylinder, decal, door_mirror, extrude, finish, join, lens, loft, mirror_ring, pair, panel, plate, recentre,
    wheel,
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
REAR_GLASS = -1.5581      # base of the rear window, on a station of the rear arch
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
# The roof crowns between the screens, and both screens bow out a little from their chords.
TOP = [(TAIL, 0.86), (-2.21, 0.97), (-2.17, 1.0), (DECK_END, 1.02), (REAR_GLASS, 1.045), (REAR_MID, 1.265),
       (-1.0, 1.365), (ROOF_BACK, 1.44), (-0.55, 1.462), (-0.35, 1.47), (ROOF_FRONT, 1.462),
       (0.6, 1.25), (SCREEN, 1.0), (1.5, 0.965), (1.9, 0.905), (HOOD_END, 0.865), (FACE[0], 0.835),
       (FACE[1], 0.75), (NOSE, 0.68)]
# Belt line (bottom of the side windows); on the deck and the hood, their side edge.
BELT = [(TAIL, 0.83), (-2.21, 0.935), (-2.17, 0.965), (DECK_END, 0.985), (REAR_GLASS, 1.0), (ROOF_BACK, 0.99),
        (SCREEN, 0.965), (1.5, 0.92), (1.9, 0.855), (HOOD_END, 0.82), (FACE[0], 0.795),
        (FACE[1], 0.73), (NOSE, 0.665)]
# Half width at the belt (the glasshouse stands inboard of it, the shoulder falls outboard).
BELT_HALF = [(TAIL, 0.68), (-2.21, 0.75), (-2.17, 0.77), (DECK_END, 0.78), (REAR_GLASS, 0.80), (ROOF_BACK, 0.805),
             (SCREEN, 0.805), (HOOD_END, 0.775), (FACE[0], 0.745), (FACE[1], 0.69), (NOSE, 0.635)]
# Half width of the roof flat (or of the hood and deck crown).
# The screens widen a little from the roof down to their bases, inside the body-coloured pillars.
ROOF_HALF = [(TAIL, 0.55), (DECK_END, 0.63), (REAR_GLASS, 0.64), (REAR_MID, 0.605), (-1.0, 0.595),
             (ROOF_BACK, 0.585), (ROOF_FRONT, 0.585), (0.6, 0.61), (SCREEN, 0.645), (HOOD_END, 0.60), (NOSE, 0.42)]
# Half width at the shoulder crease, the widest line of the body side.
# The ends fall away in a wide curve, so the corners are round seen from above.
SIDE = [(TAIL, 0.75), (-2.21, 0.82), (-2.17, 0.84), (DECK_END, 0.852), (-1.95, 0.867), (-1.7, 0.875), (1.7, 0.875),
        (1.9, 0.866), (HOOD_END, 0.85),
        (FACE[0], 0.818), (FACE[1], 0.765), (NOSE, 0.71)]
# Bottom edge without the arches: bumpers sit a little higher for the approach angles.
BOTTOM = [(TAIL, 0.34), (-2.12, 0.24), (-1.9, CLEARANCE), (1.9, CLEARANCE), (2.14, 0.24), (NOSE, 0.30)]
CREASE_DROP = 0.09        # shoulder crease below the belt
# Drop of the roof edge (the pillar tops) below the centre line between the screen bases: shallow
# along both screens and a little deeper over the roof, so it keeps a crown without a dip.
RAIL_DROP = [(REAR_MID, 0.014), (ROOF_BACK, 0.02), (-0.35, 0.03), (ROOF_FRONT, 0.02), (0.6, 0.014)]
# Inset of the lower side from the crease, and the share of the arch flare it takes, by depth
# below the crease as a fraction of the crease-to-sill height away from the arches.
LOWER_INSET = [(0.0, 0.0), (0.2, 0.005), (0.4, 0.012), (0.6, 0.021), (0.75, 0.03), (0.9, 0.045), (0.95, 0.06),
               (1.0, 0.085)]
LOWER_FLARE = [(0.0, 1.0), (0.9, 1.0), (1.0, 0.5)]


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
    # Roof, hood and deck crown: the middle stands proud of the edges, so the panels read domed.
    # Over the screens the pillar tops rise almost to the centre line, so seen from the side the
    # screens tuck in behind the pillars; the side-window top keeps the roof's line.
    edge = min(0.065, 0.75 * green)
    drop = min(edge, table(z, RAIL_DROP)) if REAR_GLASS < z < SCREEN else edge
    crown = 0.3 * drop if green > 0.2 else min(0.3 * drop, 0.18 * green)
    rail = (rh, top - drop)
    glass = (rail[0] + 0.4 * (bh - rail[0]), top - edge + 0.22 * (belt - top + edge))
    crease = belt - min(CREASE_DROP, 0.35 * (belt - bot))
    h = crease - bot
    f = flare(z)
    # The lower side keeps one profile by height, from the crease down to the plain sill, so over
    # an arch the cut-out only trims it and the panel round the arch shades like the rest.
    plain = crease - table(z, BOTTOM)

    def lower(y):
        u = min(1.0, (crease - y) / plain)
        inset = table(u, LOWER_INSET)
        return (side - inset + f * table(u, LOWER_FLARE), y)

    return [
        (0.0, top),
        (0.55 * rh, top - crown),
        rail,
        glass,
        (bh, belt),
        (side, crease),
        lower(bot + 0.6 * h),
        lower(bot + 0.1 * h),
        lower(bot),
        (0.0, bot),
    ]


ARCH_STEPS = [ARCH * math.cos(math.pi * i / 4) for i in range(5)]
ZS = sorted({
    TAIL, -2.21, DECK_END, REAR_GLASS, REAR_MID, ROOF_BACK, ROOF_FRONT, SCREEN, 1.5, HOOD_END, *FACE, NOSE,
    B_PILLAR[0], *[g for gap in DOOR_GAPS for g in gap],
    *[round(FRONT_AXLE + d, 4) for d in ARCH_STEPS], *[round(REAR_AXLE + d, 4) for d in ARCH_STEPS],
    # Near only: the rounded rear corners, the bowed screens and the roof crown take their own
    # stations, each on a knot of the tables above.
    *(detail(lambda: [-2.17, -1.95, -1.0, -0.55, -0.35, 0.6, 1.9]) or []),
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
    if b == B_ROCKER and (in_arch(zm) or REAR_AXLE < zm < FRONT_AXLE):
        return 'trim-black'                      # inner lip of the arch, and the sill between the arches
    if (z0, z1) in DOOR_GAPS and B_SHOULDER <= b <= B_ROCKER:
        return 'dark-grey'                       # door shut lines
    if ROOF_FRONT < zm < SCREEN:                 # windscreen, front side glass, mirror sail
        if b == B_WINDOW:
            return 'glass' if zm < FRONT_DOOR[0] else PAINT
        return 'glass' if b in B_CENTRE else PAINT
    if ROOF_BACK < zm < ROOF_FRONT:              # roof, side windows, B pillar
        if b == B_WINDOW:
            return 'trim-black' if B_PILLAR[0] < zm < B_PILLAR[1] else 'glass'
        return PAINT
    if REAR_GLASS < zm < ROOF_BACK:              # rear window, C pillar
        return 'glass' if b in B_CENTRE else PAINT
    return PAINT


shell = loft('shell', SECTIONS, body_cell, cap_cell=PAINT, smooth=True, max_steps=2, corner_angle=80,
             corners=(P_GLASS, P_BELT, P_SILL, RING - P_GLASS, RING - P_BELT, RING - P_SILL),
             station_corners=(ZS.index(SCREEN), ZS.index(REAR_GLASS)))


def keep_glass_creases(obj):
    """The windscreen and rear-window bases stay hard edges only above the belt: below it their
    stations run down the fenders, where a hard edge would split the shading in a vertical band.
    The crease where the side glass meets the pillars and the roof rail stays only along the
    glasshouse; over the hood and the deck that line runs down their sides, which stay smooth."""
    mesh = obj.data
    hard = mesh.attributes.get('hard')
    if hard is None:
        return
    for edge, item in zip(mesh.edges, hard.data):
        if item.value:
            a, b = (mesh.vertices[v].co for v in edge.vertices)
            z = -(a.y + b.y) / 2          # vehicle-frame z of the edge (Blender y points back)
            if min(a.z, b.z) < table(z, BELT) - 0.005 and abs(a.y - b.y) < 1e-4:
                item.value = 0
            elif abs(a.y - b.y) >= 1e-4 and min(a.z, b.z) > table(z, BELT) + 0.005 and not REAR_GLASS < z < SCREEN:
                item.value = 0


keep_glass_creases(shell)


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
# Columns round the corner are cast from one point inside it, like the tail lamp's, so the lens
# lies flush on the curved corner; it narrows to a rounded tip on the fender.
HEAD_CORNER = (0.45, 2.0)


def head_column(angle, ys):
    a = math.radians(angle)
    out = (math.sin(a), 0.15, math.cos(a))
    return column(HEAD_CORNER[0] + 0.4 * out[0], HEAD_CORNER[1] + 0.4 * out[2], out, ys)


def head_heights(ys):
    """Heights of a headlamp column (lens foot, bezel top, middle, top); the near model adds a
    height in each lens row, so the lens follows the rolled face instead of cutting across it."""
    foot, bezel, mid, top = ys
    return detail(lambda: [foot, bezel, (bezel + mid) / 2, mid, (mid + top) / 2, top]) or list(ys)


HEAD_INNER = [
    column(0.33, 2.3, (0, 0.3, 1), head_heights((0.655, 0.67, 0.71, 0.75))),
    column(0.52, 2.3, (0.12, 0.25, 1), head_heights((0.62, 0.635, 0.70, 0.77))),
]
# Near: six columns round the corner; far: three, within its tighter cap.
HEAD_CORNER_COLS = detail(lambda: [
    (35, (0.615, 0.63, 0.70, 0.775)), (48, (0.615, 0.63, 0.70, 0.776)), (60, (0.623, 0.638, 0.704, 0.776)),
    (70, (0.638, 0.652, 0.71, 0.768)), (78, (0.658, 0.67, 0.714, 0.755)), (84, (0.692, 0.70, 0.716, 0.732)),
]) or [(42, (0.615, 0.63, 0.70, 0.775)), (63, (0.628, 0.642, 0.706, 0.775)), (76, (0.66, 0.672, 0.714, 0.764))]
head_cols = HEAD_INNER + [head_column(a, head_heights(ys)) for a, ys in HEAD_CORNER_COLS]
# Projector at the grille end of the lower lens row(s).
HEAD_CELLS = {(r, 0): 'glass-light' for r in range(1, (len(head_cols[0]) - 1) // 2 + 1)}


def head_cell(r, c):
    return 'trim-black' if r == 0 else HEAD_CELLS.get((r, c), 'headlamp')


# The far shell is not resampled, so its corner is cut in a few facets: the lens stands further out
# to clear them.
headlamp = pair(decal('headlamp', shell, rows_of(head_cols), head_cell, offset=detail(lambda: 0.013) or 0.019))
indicator = pair(decal('indicator-front', shell, rows_of([
    column(0.6, 2.3, (0.15, 0, 1), (0.53, 0.59)),
    column(0.7, 2.28, (0.6, 0, 1), (0.53, 0.59)),
    column(0.78, 2.18, (1, 0, 0.5), (0.53, 0.59)),
]), 'indicator', offset=0.012, skirt=None))
# Upper grille slot between the headlamps: three chrome slats on a dark ground.
grille = decal('grille', shell, rows_of([
    column(x, 2.3, (0, 0.3, 1), [0.636 + 0.016 * k for k in range(8)]) for x in (-0.3, 0.0, 0.3)
]), lambda r, c: 'chrome' if r % 2 else 'trim-black', skirt=None)


def intake_decal():
    """Lower intake laid on the bumper face, wider at the foot, with dark slats."""
    rows = [[((x * (1 + 0.5 * (0.51 - y)), y, 2.3), (0, 0, 1)) for x in (-0.54, -0.27, 0.0, 0.27, 0.54)]
            for y in (0.36, 0.39, 0.42, 0.45, 0.48, 0.51)]
    return decal('intake', shell, rows, lambda r, c: 'dark-grey' if r % 2 else 'trim-black', offset=0.006)


# The near model lays the intake on the bumper; the far one keeps a plain block.
intake = detail(intake_decal) or lens('intake', (0, 0.43, 2.248), (1.08, 0.16), 'trim-black', depth=0.03, bevel=0.0)
front_plate = plate('plate-front', (0, 0.445, 2.264), cell='plate-yellow')

# Rear: tail lamps wrapping onto the quarter panels (the brake glow sits in their middle row),
# plate, bumper insert.
# Columns round the corner are cast from one point inside it, so they land in order on the
# rounded corner and the lamp never folds.
TAIL_CORNER = (0.72, -2.12)


def corner_column(angle, ys):
    a = math.radians(angle)
    out = (math.sin(a), 0, -math.cos(a))
    return column(TAIL_CORNER[0] + 0.1 * out[0], TAIL_CORNER[1] + 0.1 * out[2], out, ys)


# The lens lies flush (8 mm proud, a little more on the faceted far shell; its rim in the lens
# colour), with a column every 15 degrees round the corner, and its outline is rounded: the inner
# end closes in a round nose and the tip on the quarter panel eases in, short of the widest line
# of the body side. In the near model the amber and clear segments fill the nose, split from the
# red by a slanted line.
tail_cols = detail(lambda: [
    column(0.345, -2.3, (0, 0, -1), (0.74, 0.758, 0.776)),
    column(0.375, -2.3, (0, 0, -1), (0.71, 0.757, 0.80)),
    [((0.445, 0.695, -2.3), (0, 0, -1)), ((0.43, 0.754, -2.3), (0, 0, -1)), ((0.415, 0.81, -2.3), (0, 0, -1))],
    column(0.5, -2.3, (0, 0, -1), (0.682, 0.75, 0.815)),
    column(0.6, -2.3, (0, 0, -1), (0.668, 0.747, 0.82)),
    column(0.68, -2.3, (0, 0, -1), (0.662, 0.748, 0.823)),
    corner_column(15, (0.66, 0.749, 0.824)),
    corner_column(30, (0.66, 0.75, 0.825)),
    corner_column(45, (0.662, 0.752, 0.826)),
    corner_column(60, (0.666, 0.755, 0.827)),
    corner_column(75, (0.672, 0.759, 0.828)),
    corner_column(90, (0.684, 0.766, 0.826)),
    column(1.2, -2.05, (1, 0, 0), (0.725, 0.78, 0.815)),
]) or [
    # The far shell's corner is two facets: the columns sit on its edges (the rear face's rim and
    # the next two stations), so the lens lies on the facets instead of cutting across them.
    column(0.38, -2.3, (0, 0, -1), (0.715, 0.758, 0.80)),
    column(0.5, -2.3, (0, 0, -1), (0.682, 0.75, 0.815)),
    column(0.74, -2.3, (0, 0, -1), (0.664, 0.75, 0.824)),
    column(1.2, -2.21, (1, 0, 0), (0.664, 0.755, 0.827)),
    column(1.2, DECK_END, (1, 0, 0), (0.68, 0.765, 0.828)),
    column(1.2, -2.04, (1, 0, 0), (0.722, 0.782, 0.824)),
]
TAIL_CELLS = detail(lambda: {
    (0, 0): 'indicator', (0, 1): 'indicator', (1, 0): 'lamp-clear', (1, 1): 'lamp-clear',
}) or {(0, 0): 'indicator', (1, 0): 'lamp-clear'}
tail = pair(decal('tail-lamp', shell, rows_of(tail_cols), lambda r, c: TAIL_CELLS.get((r, c), 'tail-lamp'),
                  offset=detail(lambda: 0.008) or 0.012, skirt='tail-lamp'))
rear_plate = plate('plate-rear', (0, 0.56, -2.257), facing='rear', cell='plate-yellow')
diffuser = lens('diffuser', (0, 0.37, -2.245), (1.2, 0.06), 'trim-black', facing='rear', depth=0.03, bevel=0.0)

# Sides: door handles below the crease, door mirrors at the A pillar foot.
handles = pair(join('handles', [
    decal(f'handle-{z}', shell, [[((0.9, 0.85, z - 0.065), (1, 0, 0)), ((0.9, 0.85, z + 0.065), (1, 0, 0))],
                                  [((0.9, 0.875, z - 0.065), (1, 0, 0)), ((0.9, 0.875, z + 0.065), (1, 0, 0))]],
          'chrome', offset=0.006, skirt=None)
    for z in (0.3, -0.6)
]))
# Body-coloured housings standing on the sail between the front side glass and the windscreen base.
mirrors = door_mirror('mirror', (0.82, 0.995, 0.99), size=(0.16, 0.09, 0.08), cell=PAINT, stalk=False)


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


def arch_lip(zc):
    """Rolled lip round a wheel arch in the body colour: a bead 3 cm wide on a ten-degree step,
    its edges on the side and its middle 1 cm proud straight out, so its outline follows the arch
    round without a rim and without the steps that offsets along facet normals would make."""
    bpy.context.view_layer.update()
    bm = new_bmesh()
    rows = []
    for rad, proud in ((ARCH + 0.006, 0.002), (ARCH + 0.021, 0.011), (ARCH + 0.036, 0.002)):
        row = []
        for k in range(19):
            t = math.pi * k / 18
            point = (R + rad * math.sin(t), zc + rad * math.cos(t))
            hit, loc, _, _ = shell.ray_cast(V(1.2, *point), V(-1, 0, 0))
            if not hit:
                raise ValueError(f'arch-lip-{zc}: no surface under {point}')
            row.append(bm.verts.new(loc + V(proud, 0, 0)))
        rows.append(row)
    faces = [bm.faces.new((a[k], a[k + 1], b[k + 1], b[k])) for a, b in zip(rows, rows[1:]) for k in range(18)]
    faces += [bm.faces.new([row[k] for row in rows]) for k in (0, 18)]
    for face in faces:
        face.normal_update()
        if face.normal.x < 0:
            face.normal_flip()
    fill_cell(bm, faces, PAINT)
    return new_object(f'arch-lip-{zc}', bm)


# The side windows run from the C pillar to the mirror sail at the A pillar foot.
GLASS_BACK, GLASS_FRONT = ROOF_BACK + 0.015, FRONT_DOOR[0] - 0.005


def belt_strip():
    """Dark window seal along the belt line, under the side windows."""
    zs = [GLASS_BACK + k * (GLASS_FRONT - GLASS_BACK) / 6 for k in range(7)]
    rows = [[((1.2, table(z, BELT) - d, z), (1, 0, 0)) for z in zs] for d in (0.004, 0.024)]
    return pair(decal('belt-strip', shell, rows, 'trim-black', offset=0.006))


def window_top():
    """Dark seal along the top of the side windows and down the A pillar to the mirror sail."""
    zs = [GLASS_BACK + k * (GLASS_FRONT - GLASS_BACK) / 10 for k in range(11)]
    rows = [[((1.2, section(z)[P_GLASS][1] + d, z), (1, 0, 0)) for z in zs] for d in (0.012, -0.012)]
    return pair(decal('window-top', shell, rows, 'trim-black', offset=0.006))


def exhaust():
    """Exhaust tip under the left end of the rear bumper."""
    return join('exhaust', [
        cylinder('exhaust-pipe', (0.5, 0.27, -2.05), (0.5, 0.27, -2.2), 0.032, 'chrome', segments=14),
        cylinder('exhaust-bore', (0.5, 0.27, -2.18), (0.5, 0.27, -2.205), 0.022, 'trim-black', segments=14),
    ])


def front_lip():
    """Lower lip of the front bumper, a dark rounded splitter under the intake."""
    return extrude('front-lip', [(2.0, 0.205), (2.2, 0.215), (2.245, 0.232), (2.24, 0.255), (2.2, 0.262),
                                 (2.0, 0.24)], 1.36, 'trim-black', smooth=True)


def rear_lip():
    """Dark valance under the rear bumper, between the exhaust tips."""
    return extrude('rear-lip', [(-2.04, 0.268), (-2.2, 0.292), (-2.24, 0.285), (-2.243, 0.258), (-2.2, 0.242),
                                (-2.04, 0.232)], 0.8, 'trim-black', smooth=True)


def roof_lip(name, z_edge, toward):
    """Roof edge over the top of a screen, in the body colour: it reaches furthest over the glass
    in the middle, so the roof outline is round seen from above and the screen top bows with it.
    `toward` is +1 at the windscreen and -1 at the rear window."""
    xs = [0.57 * (k - 4) / 4 for k in range(9)]
    out = (0, 1, 0.3 * toward)
    rows = [[((x, 1.6, z_edge - 0.03 * toward), out) for x in xs],
            [((x, 1.6, z_edge + toward * 0.065 * (1 - (x / 0.6) ** 2)), out) for x in xs]]
    return decal(name, shell, rows, PAINT, offset=0.004, skirt=PAINT)


# Roof sign: a light box across the roof over the front seats with rounded edges, its foot sunk
# into the roof crown on a dark pad. Yellow sides and top, white lit faces front and back, black
# foot; blank, no text. Its top sets the model's height, so it is in both models (plain edges in
# the far one, which has no triangles to spare). The foot sinks 3 cm at the centre line, so its
# ends stay inside the crowned roof.
SIGN_Z = -0.22
SIGN_TOP = spec['size'][1]
SIGN_FOOT = table(SIGN_Z, TOP) - 0.03
sign = extrude('roof-sign', [
    (SIGN_Z + 0.14, SIGN_FOOT), (SIGN_Z + 0.075, SIGN_TOP), (SIGN_Z - 0.075, SIGN_TOP), (SIGN_Z - 0.14, SIGN_FOOT),
], 0.62, 'accent-yellow', bevel=0.0 if FAR else 0.022, segments=3)


def sign_cell(centre, normal):
    if normal[1] < -0.5 or centre[1] < SIGN_FOOT + 0.03:
        return 'trim-black'
    if abs(normal[2]) > 0.5 and abs(normal[0]) < 0.5 and centre[1] < SIGN_TOP - 0.03:
        return 'white'
    return None


paint_by(sign, sign_cell)


def sign_pad():
    """Dark rubber pad under the sign, a rounded slab on the roof crown."""
    return extrude('sign-pad', [(SIGN_Z + 0.17, SIGN_FOOT - 0.005), (SIGN_Z + 0.16, SIGN_FOOT + 0.03),
                                (SIGN_Z - 0.16, SIGN_FOOT + 0.03), (SIGN_Z - 0.17, SIGN_FOOT - 0.005)],
                   0.66, 'trim-black', bevel=0.01)


extras = [*detail([pair(arch_lip(z)) for z in (FRONT_AXLE, REAR_AXLE)]),
          detail(lambda: roof_lip('roof-lip-front', ROOF_FRONT, 1)),
          detail(lambda: roof_lip('roof-lip-back', ROOF_BACK, -1)),
          detail(belt_strip), detail(window_top), detail(exhaust), detail(front_lip), detail(rear_lip),
          detail(sign_pad)]

body = finish(join('body', [shell, headlamp, indicator, grille, intake, front_plate, tail, rear_plate, diffuser,
                            handles, mirrors, *wells, sign, *extras]))
wheels = {
    'wheel-front-left': wheel('wfl', 'car', (TRACK, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', 'car', (-TRACK, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', 'car', (TRACK, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', 'car', (-TRACK, R, REAR_AXLE), right=True),
}
recentre([body, *wheels.values()])
export_model(KEY, body, wheels)
