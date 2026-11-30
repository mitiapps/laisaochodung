# SPDX-License-Identifier: GPL-2.0-or-later
"""Truck: a small cab-over box truck (xe tải thùng kín) of the 2-3.5 t class common on
Vietnamese streets, 6.0 m long and 2.1 m wide.

The cab is one smooth loft from its back wall to its front face: cross sections worked out from
side-profile tables give the crowned roof with its edges rounded on about 17 cm, the rounded
header over the raked windscreen, which bows forward, the side windows and the doors from one
surface. Seen from above, the front corners round in on a 22 cm radius, so the windscreen and the
front face wrap round them, and a crowned panel bows the front face forward between them. The
front wheel arch is cut by raising the sill over the axle and framed by a dark swept moulding
that covers the cut. The bumper is a wraparound moulding; lamps, grille and plate sit on the
crown, a step hangs under the door and mud flaps hang behind the wheels. Behind the cab, the
ladder frame carries the painted cargo box with rounded edges, aluminium corner posts, rails and
ribs, rear doors with lock bars and hinges, curved rear mudguards, a round fuel tank and the rear
lamp bar.

`truck-flat.py` builds its drop-side truck on the same cab and chassis: it imports `cab`,
`under_body`, `chassis`, `rear_lamps`, `truck_wheels`, `trim` and the layout constants
from here, and `van.py` and `delivery.py` import the arch moulding `arch_flare`, so this module
builds nothing at import time; the box truck is built only when the script runs.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bmesh  # noqa: E402

from lib.core import FAR, V, detail, fill_cell, new_bmesh, new_object, wheel_spec  # noqa: E402
from lib.shapes import (  # noqa: E402
    box, cylinder, decal, extrude, join, loft, mirror_ring, pair, panel, wheel,
)

WHEEL = 'truck'
R = wheel_spec(WHEEL)['radius']
WIDTH = wheel_spec(WHEEL)['width']

FRONT_AXLE = 2.0
REAR_AXLE = -1.40
FRONT_TRACK = 0.80        # wheel centre from the middle line
REAR_TRACK = 0.82
ARCH = 0.47               # front wheel-arch radius in the cab

# Cab, back to front (z). Seen from above, the front corners are a quarter circle of CORNER_R
# that starts at CORNER_Z and ends on the flat front face at CAB_FRONT.
CAB_BACK = 1.38
CAB_FRONT = 3.0
SIDE_HALF = 0.96          # half width of the cab sides
CORNER_R = 0.22
CORNER_Z = CAB_FRONT - CORNER_R
FACE_HALF = SIDE_HALF - CORNER_R   # half width of the front face between the corners
HEADER = 2.74             # roof starts to round down into the windscreen
SCREEN_TOP = 2.80         # top of the windscreen glass
SCREEN_MID = 2.8855       # halfway down the windscreen, 18 mm ahead of the chord, so the glass bows
SCREEN_BASE = round(CORNER_Z + CORNER_R * math.sin(math.radians(45)), 4)   # glass meets the cowl
COWL = round(CORNER_Z + CORNER_R * math.sin(math.radians(70)), 4)          # cowl meets the front face
SHUT = 0.012
DOOR_BACK = (1.50, 1.50 + SHUT)
DOOR_FRONT = (2.70, 2.70 + SHUT)
DOOR_GAPS = [DOOR_BACK, DOOR_FRONT]
WINDOW_BACK = DOOR_BACK[1]   # the door window starts at the rear shut line

# Cargo body (box or bed), back face and front face, and the rear lamp bar under it.
BODY_FRONT = 1.30
REAR_FACE = -2.81
LAMP_Y = 0.98             # centre of the rear lamp bar; the game's brake glow is at 1.0 m
LAMP_Z = REAR_FACE - 0.05

# Centre-line top: rounded back roof edge, roof, rounded header, raked windscreen, cowl, front face.
TOP = [(CAB_BACK, 2.15), (1.43, 2.23), (1.55, 2.25), (HEADER, 2.25), (2.775, 2.235), (SCREEN_TOP, 2.205),
       (SCREEN_MID, 1.826), (SCREEN_BASE, 1.44), (COWL, 1.40), (CAB_FRONT, 1.37)]
# Belt line (bottom of the side windows); on the front face, the top of the panel.
BELT = [(CAB_BACK, 1.36), (SCREEN_TOP, 1.36), (SCREEN_BASE, 1.40), (COWL, 1.38), (CAB_FRONT, 1.36)]
# Bottom edge of the cab, without the wheel arch.
BOTTOM = [(CAB_BACK, 0.62), (2.75, 0.58), (2.93, 0.50), (CAB_FRONT, 0.50)]


def table(z, points):
    """Piecewise-linear value of a (z, value) table at z (ends held)."""
    if z <= points[0][0]:
        return points[0][1]
    for (z0, v0), (z1, v1) in zip(points, points[1:]):
        if z <= z1:
            return v0 + (v1 - v0) * (z - z0) / (z1 - z0)
    return points[-1][1]


def half_width(z):
    """Half width of the cab sides at z: straight, then the rounded front corner."""
    if z <= CORNER_Z:
        return SIDE_HALF - (0.01 if z < 1.43 else 0.0)
    d = min(z - CORNER_Z, CORNER_R)
    return SIDE_HALF - CORNER_R + math.sqrt(CORNER_R * CORNER_R - d * d)


def bottom(z):
    """Cab bottom, raised in a half circle over the front axle."""
    d = z - FRONT_AXLE
    y = table(z, BOTTOM)
    if abs(d) <= ARCH:
        y = max(y, R + math.sqrt(ARCH * ARCH - d * d))
    return y


def in_arch(z):
    return abs(z - FRONT_AXLE) < ARCH - 1e-6


def section(z):
    """Left half of the cab section at z, top centre to bottom centre. Offsets scale with the
    glasshouse height, so the points stay apart where it closes at the windscreen base."""
    top, belt, half, bot = table(z, TOP), table(z, BELT), half_width(z), bottom(z)
    g = top - belt
    rh = half - 0.17
    return [
        (0.0, top),
        (0.5 * rh, top - min(0.01, 0.1 * g)),
        (rh, top - min(0.025, 0.25 * g)),
        (half - 0.05, top - min(0.075, 0.4 * g)),     # rounded roof edge, about 17 cm radius
        (half - 0.004, top - min(0.18, 0.6 * g)),     # top of the side window
        (half, belt),
        (half, bot + 0.10),
        (half - 0.02, bot + 0.025),
        (half - 0.07, bot),
        (0.0, bot),
    ]


# Bands of the half ring (band k runs from point k to point k + 1).
B_CENTRE = (0, 1)     # roof middle, windscreen
B_EDGE = 2            # roof edge, A pillar
B_FRAME = 3           # window frame
B_WINDOW = 4          # side window
B_DOOR = 5            # door panel
B_ROCKER = 6          # lower door; the arch lip over the wheel
B_SILL = 7            # black sill and step
B_UNDER = 8           # underside and wheel well
P_UNDER = 8           # ring point where the sill turns under

# Five stations over the arch: the moulding round the arch (`arch_flare`) covers the cut edge.
# The far model keeps fewer stations at the roof and the windscreen.
ARCH_STEPS = [round(FRONT_AXLE + ARCH * math.cos(math.pi * i / 4), 4) for i in range(5)]
CAB_ZS = sorted({CAB_BACK, 1.43, *DOOR_BACK, *ARCH_STEPS, *DOOR_FRONT, HEADER, SCREEN_TOP, CORNER_Z, SCREEN_BASE,
                 COWL, CAB_FRONT, *([] if FAR else [1.55, SCREEN_MID])})
HALF_POINTS = len(section(2.0))
RING = 2 * HALF_POINTS - 2


def band(j):
    return j if j < HALF_POINTS - 1 else RING - 1 - j


def cab_shell(paint):
    def cell(i, j):
        z0, z1 = CAB_ZS[i], CAB_ZS[i + 1]
        zm = (z0 + z1) / 2
        b = band(j)
        if b == B_UNDER:
            return 'trim-black'
        if b in (B_ROCKER, B_SILL) and in_arch(zm):
            return 'trim-black'                   # arch lip
        if b == B_SILL:
            return 'trim-black'
        if (z0, z1) in DOOR_GAPS and B_FRAME <= b <= B_ROCKER:
            return 'dark-grey'                    # door shut lines
        if SCREEN_TOP < zm < SCREEN_BASE:
            return 'glass' if b in (*B_CENTRE, B_WINDOW) else paint
        if SCREEN_BASE < zm < COWL and b in B_CENTRE:
            return 'trim-black'                   # cowl under the windscreen
        if WINDOW_BACK < zm < SCREEN_TOP and b == B_WINDOW:
            return 'glass'
        return paint

    sections = [(z, mirror_ring(section(z))) for z in CAB_ZS]
    return loft('cab-shell', sections, cell, cap_cell=paint, smooth=True, max_steps=2, corner_angle=60,
                corners=(P_UNDER, RING - P_UNDER))


def rounded_section(half_depth, y0, y1, radius=0.0):
    """Closed cross section of (out, y) points: a rectangle `2 * half_depth` deep from y0 to y1
    with its corners rounded on `radius`, three points a corner in the near model; a plain
    rectangle in the far model or without a radius."""
    if FAR or radius <= 0:
        return [(half_depth, y1), (-half_depth, y1), (-half_depth, y0), (half_depth, y0)]
    pts = []
    for cx, cy, a0 in ((half_depth - radius, y1 - radius, 0), (radius - half_depth, y1 - radius, 90),
                       (radius - half_depth, y0 + radius, 180), (half_depth - radius, y0 + radius, 270)):
        for k in range(3):
            a = math.radians(a0 + 45 * k)
            pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return pts


def wrap_sweep(name, centre, radius, front, end_z, section, cell):
    """Moulding that wraps round both front corners seen from above: `section` (out, y points)
    swept along a path across the front at z = `front`, round quarter circles of `radius` about
    (z = front - radius, x = +-`centre`), and back along the sides to `end_z`. Every face is a
    quad, with the two ends capped."""
    zc = front - radius
    steps = 2 if FAR else 6
    path = [((end_z, -(centre + radius)), (0.0, -1.0))]
    for k in range(steps, -1, -1):
        a = math.pi / 2 * k / steps
        path.append(((zc + radius * math.cos(a), -(centre + radius * math.sin(a))), (math.cos(a), -math.sin(a))))
    for k in range(steps + 1):
        a = math.pi / 2 * k / steps
        path.append(((zc + radius * math.cos(a), centre + radius * math.sin(a)), (math.cos(a), math.sin(a))))
    path.append(((end_z, centre + radius), (0.0, 1.0)))
    bm = new_bmesh()
    rings = [[bm.verts.new(V(x + nx * d, y, z + nz * d)) for d, y in section] for (z, x), (nz, nx) in path]
    n = len(section)
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(rings[0])
    bm.faces.new(list(reversed(rings[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, cell)
    return new_object(name, bm)


_FACING_DIMS = {'front': lambda w, h, d: (w, h, d), 'rear': lambda w, h, d: (w, h, d),
                'left': lambda w, h, d: (d, h, w), 'right': lambda w, h, d: (d, h, w),
                'up': lambda w, h, d: (w, d, h)}


def trim(name, size, at, cell, bevel=0.0):
    """Small block: its edges rounded with one bevel segment in the near model, plain in the far
    model. Small parts take few triangles; the budget goes to the large curves."""
    return box(name, size, at, cell, bevel=0.0 if FAR else bevel, segments=1)


def rounded_bar(name, size, at, cell, radius, axis):
    """Bar of `size` (x, y, z) centred on `at`, running along `axis` ('x', 'y' or 'z'), with its
    long edges rounded on `radius` by four points a corner, 30 degrees a face, so it shades round;
    its ends stay flat. A plain block in the far model."""
    if FAR:
        return box(name, size, at, cell)
    i = 'xyz'.index(axis)
    u, v = [k for k in range(3) if k != i]
    a, b = size[u] / 2, size[v] / 2
    ring = []
    for cu, cv, a0 in ((a - radius, b - radius, 0), (radius - a, b - radius, 90), (radius - a, radius - b, 180),
                       (a - radius, radius - b, 270)):
        for k in range(4):
            t = math.radians(a0 + 30 * k)
            ring.append((cu + radius * math.cos(t), cv + radius * math.sin(t)))
    bm = new_bmesh()
    ends = []
    for end in (-1, 1):
        loop = []
        for du, dv in ring:
            p = list(at)
            p[i] += end * size[i] / 2
            p[u] += du
            p[v] += dv
            loop.append(bm.verts.new(V(*p)))
        ends.append(loop)
    n = len(ring)
    for k in range(n):
        j = (k + 1) % n
        bm.faces.new((ends[0][k], ends[0][j], ends[1][j], ends[1][k]))
    bm.faces.new(ends[0])
    bm.faces.new(list(reversed(ends[1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, cell)
    return new_object(name, bm)


def lamp(name, at, size, cell, facing='front', depth=0.03, bevel=0.0):
    """Lamp lens or plate-sized block of `size` (width, height) facing `facing`, as `trim`."""
    w, h = size
    return trim(name, _FACING_DIMS[facing](w, h, depth), at, cell, bevel=min(bevel, depth / 2.5, w / 3, h / 3))


def wheel_well():
    """Dark liner behind the front tyre, so the arch reads deep."""
    x = FRONT_TRACK - WIDTH / 2 - 0.03
    z = FRONT_AXLE
    pts = [(x, R, z + ARCH)] + [(x, R + ARCH * math.sin(math.pi * k / 12), z + ARCH * math.cos(math.pi * k / 12))
                                for k in range(1, 12)] + [(x, R, z - ARCH)]
    obj = panel('well', pts, 'trim-black')
    if obj.data.polygons[0].normal.x < 0:
        obj.data.flip_normals()
    return pair(obj)


def arch_flare(name, zc, x, radius, a0, a1, segments, cell='trim-black', width=0.07, proud=0.024, axle_y=R):
    """Moulding round a wheel arch on a side face at `x`: a rounded section swept round the axle
    at (z = zc, y = axle_y) from angle a0 to a1 (radians from the front, over the top), its inner
    edge 12 mm inside `radius`, so it covers the faceted cut of the shell, and standing `proud`
    out of the side. The left part; mirror it for the right. The far model keeps a flat band of
    six faces on the side in its place."""
    bm = new_bmesh()
    if FAR:
        rows = []
        for i in range(7):
            t = a0 + (a1 - a0) * i / 6
            rows.append([bm.verts.new(V(x + 0.006, axle_y + rad * math.sin(t), zc + rad * math.cos(t)))
                         for rad in (radius - 0.012, radius + width)])
        for a, b in zip(rows, rows[1:]):
            bm.faces.new((a[0], a[1], b[1], b[0]))
        bm.normal_update()
        bm.faces.ensure_lookup_table()
        if bm.faces[0].normal.x < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        fill_cell(bm, bm.faces, cell)
        return new_object(name, bm)
    profile = [(-0.012, -0.05), (-0.012, 0.5 * proud), (0.016, proud), (width, 0.2 * proud), (width, -0.03)]
    rings = []
    for i in range(segments + 1):
        t = a0 + (a1 - a0) * i / segments
        rings.append([bm.verts.new(V(x + dx, axle_y + (radius + dr) * math.sin(t), zc + (radius + dr) * math.cos(t)))
                      for dr, dx in profile])
    n = len(profile)
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(rings[0])
    bm.faces.new(list(reversed(rings[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, cell)
    return new_object(name, bm)


def cab_arch():
    """Dark moulding round the front wheel arch, from the cab sill over the top to the sill."""
    t0 = math.asin((table(FRONT_AXLE - ARCH, BOTTOM) - R) / ARCH) - math.radians(4)
    return pair(arch_flare('arch-flare', FRONT_AXLE, SIDE_HALF, ARCH, t0, math.pi - t0, 12))


def belt_seal(shell):
    """Dark window seal along the belt line, from the door's rear shut line to the A pillar."""
    zs = [WINDOW_BACK + 0.03 + k * (2.76 - WINDOW_BACK - 0.03) / 10 for k in range(11)]
    rows = [[((1.3, table(z, BELT) + d, z), (1, 0, 0)) for z in zs] for d in (0.0, 0.025)]
    return pair(decal('belt-seal', shell, rows, 'trim-black', offset=0.006))


def corner_indicator(shell):
    """Amber indicator wrapping the front corner below the headlamp line, cast from the corner's
    centre so its columns land in order round the curve."""
    zc, xc = CORNER_Z, SIDE_HALF - CORNER_R
    cols = []
    for a in (20, 45, 70, 88):
        t = math.radians(a)
        out = (math.cos(t), 0, math.sin(t))
        cols.append([((xc + 0.3 * out[0], y, zc + 0.3 * out[2]), out) for y in (0.70, 0.82)])
    rows = [list(r) for r in zip(*cols)]
    return pair(decal('corner-indicator', shell, rows, 'indicator', offset=0.008,
                       skirt=None if FAR else 'trim-black'))


CROWN = 0.045            # the front face bows forward by this much in the middle


def face_z(x, y):
    """Front face z at (x, y): it crowns forward across the width and eases back to the cap's
    plane at the corners and under the cowl."""
    t = min(1.0, max(0.0, (1.36 - y) / 0.24))
    return CAB_FRONT + 0.002 + CROWN * (1 - (x / FACE_HALF) ** 2) * t * t * (3 - 2 * t)


def front_face(paint):
    """Crowned front panel over the flat front cap of the cab, between the rounded corners."""
    xs = [FACE_HALF * (2 * k / (4 if FAR else 8) - 1) for k in range(5 if FAR else 9)]
    ys = [0.56, 1.0, 1.36] if FAR else [0.56, 0.86, 1.08, 1.20, 1.29, 1.36]
    bm = new_bmesh()
    rows = [[bm.verts.new(V(x, y, face_z(x, y))) for x in xs] for y in ys]
    for a, b in zip(rows, rows[1:]):
        for i in range(len(xs) - 1):
            bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    fill_cell(bm, bm.faces, paint)
    obj = new_object('front-face', bm)
    if obj.data.polygons[0].normal.y > 0:      # Blender's front is -y
        obj.data.flip_normals()
    return obj


def headlamp(x, y, w, h):
    """Headlamp cluster on the front face: a dark housing with a rounded lens and a clear inner
    reflector."""
    f = face_z(x, y)
    parts = [
        trim('headlamp-housing', (w + 0.03, h + 0.03, 0.03), (x, y, f + 0.008), 'trim-black'),
        box('headlamp-lens', (w, h, 0.03), (x, y, f + 0.018), 'headlamp', bevel=0.0 if FAR else 0.012),
    ]
    parts += detail([trim('headlamp-reflector', (w * 0.36, h * 0.6, 0.01), (x - w * 0.24, y, f + 0.032), 'lamp-clear')])
    return pair(join('headlamp', parts))


def grille():
    """Grille between the headlamps: a dark surround with bright slats, set on the crown."""
    f = face_z(0, 1.02)
    parts = [trim('grille', (0.86, 0.28, 0.03), (0, 1.02, f + 0.006), 'trim-black', bevel=0.014)]
    slats = 4 if not FAR else 2
    for k in range(slats):
        y = 0.93 + (k + 0.5) * 0.18 / slats
        parts.append(trim(f'grille-slat-{k}', (0.80, 0.022, 0.014), (0, y, f + 0.024), 'chrome'))
    return join('grille', parts)


def bumper():
    """Wraparound front bumper in dark grey, with a black lower lip and the yellow plate."""
    return [
        wrap_sweep('bumper', 0.80, 0.19, 3.05, 2.80, rounded_section(0.045, 0.36, 0.58, 0.035), 'dark-grey'),
        detail(lambda: wrap_sweep('bumper-lip', 0.80, 0.17, 3.03, 2.86, rounded_section(0.03, 0.315, 0.37),
                                  'trim-black')),
        lamp('plate-front', (0, 0.47, 3.101), (0.52, 0.11), 'plate-yellow', depth=0.012, bevel=0.003),
    ]


def mirrors():
    """Tall mirrors on two arms ahead of the doors: a rounded housing with its glass to the rear."""
    x, y, z = 1.01, 1.72, 2.93
    d, h = 0.07, 0.30
    k = 0.025
    profile = [(z + d / 2, y + h / 2 - k), (z + d / 2 - k * 0.4, y + h / 2), (z - d / 2 + k * 0.4, y + h / 2),
               (z - d / 2, y + h / 2 - k), (z - d / 2, y - h / 2 + k), (z - d / 2 + k * 0.4, y - h / 2),
               (z + d / 2 - k * 0.4, y - h / 2), (z + d / 2, y - h / 2 + k)]
    parts = [
        trim('mirror-housing', (0.08, h, d), (x, y, z), 'trim-black') if FAR
        else extrude('mirror-housing', profile, 0.08, 'trim-black', x=x, smooth=True),
        lamp('mirror-glass', (x, y, z - d / 2 - 0.002), (0.064, h - 0.04), 'glass-light', facing='rear', depth=0.006,
             bevel=0.0),
    ]
    for ya in ((y,) if FAR else (y - 0.10, y + 0.10)):
        parts.append(cylinder(f'mirror-arm-{ya}', (0.93, ya, 2.86), (x - 0.03, ya, z), 0.011, 'trim-black',
                              segments=4 if FAR else 8))
    return pair(join('mirror', parts))


def cab(paint):
    """Cab shell with its front face, lamps, bumper, mirrors and handles, as a list of parts."""
    shell = cab_shell(paint)
    decals = [detail(lambda: belt_seal(shell)), corner_indicator(shell)]
    parts = [
        shell,
        *decals,
        cab_arch(),
        front_face(paint),
        wheel_well(),
        grille(),
        headlamp(0.58, 0.76, 0.26, 0.16),
        *bumper(),
        mirrors(),
        # Rear window in the cab's back wall.
        lamp('cab-rear-window', (0, 1.85, CAB_BACK - 0.004), (1.0, 0.32), 'glass', facing='rear', depth=0.01,
             bevel=0.0),
        pair(lamp('side-repeater', (0.962, 0.90, 2.80), (0.09, 0.045), 'indicator', facing='left', depth=0.012)),
        # Door handles and the grab handles beside the doors.
        pair(lamp('handle', (0.965, 1.22, 1.62), (0.13, 0.035), 'chrome', facing='left', depth=0.02)),
        *detail([pair(cylinder('grab', (0.985, 1.02, 1.44), (0.985, 1.55, 1.44), 0.012, 'chrome', segments=8))]),
        # Step under the door, behind the front wheel, on a hanger from the cab floor, and the
        # mud flap behind the front wheel.
        pair(join('step', [
            trim('step-tread', (0.15, 0.03, 0.14), (0.875, 0.42, 1.43), 'dark-grey'),
            *detail([trim('step-hanger', (0.02, 0.20, 0.12), (0.94, 0.53, 1.43), 'trim-black')]),
        ])),
        pair(trim('mud-flap-front', (0.24, 0.34, 0.012), (FRONT_TRACK, 0.39, FRONT_AXLE - ARCH - 0.01), 'rubber')),
    ]
    return parts


def chassis():
    """Ladder frame, side guards, round fuel tank, battery box, rear mudguards, mud flaps, exhaust
    and the rear underrun bar."""
    rail_len = FRONT_AXLE + 0.3 - (REAR_FACE + 0.05)
    rail_z = (FRONT_AXLE + 0.3 + REAR_FACE + 0.05) / 2
    guard_back, guard_front = REAR_AXLE + 0.52, CAB_BACK - 0.08
    seg = 8 if FAR else 16
    parts = [
        pair(trim('rail', (0.09, 0.22, rail_len), (0.45, 0.74, rail_z), 'metal-dark')),
        # Side guards: two tubes on two arms between the axles.
        pair(cylinder('guard-low', (0.975, 0.56, guard_back), (0.975, 0.56, guard_front), 0.025, 'light-grey',
                      segments=4 if FAR else 8)),
        pair(cylinder('guard-high', (0.975, 0.80, guard_back), (0.975, 0.80, guard_front), 0.025, 'light-grey',
                      segments=4 if FAR else 8)),
        pair(trim('guard-arm', (0.47, 0.30, 0.04), (0.725, 0.68, guard_back + 0.25), 'metal-dark')),
        # Round fuel tank on two straps, with its filler cap.
        cylinder('fuel-tank', (0.70, 0.62, 0.08), (0.70, 0.62, 0.80), 0.17, 'mid-grey', segments=seg),
        trim('battery-box', (0.30, 0.30, 0.45), (-0.70, 0.66, 0.55), 'trim-black'),
        # Curved mudguards over the rear wheels, and the mud flaps behind them.
        pair(mudguard()),
        pair(trim('mud-flap', (0.28, 0.32, 0.014), (REAR_TRACK, 0.32, REAR_AXLE - 0.50), 'rubber')),
        # Rear underrun bar on two struts.
        rounded_bar('underrun', (1.70, 0.10, 0.08), (0, 0.50, REAR_FACE + 0.03), 'mid-grey', 0.025, 'x'),
        pair(trim('underrun-strut', (0.06, 0.36, 0.06), (0.55, 0.73, REAR_FACE + 0.06), 'metal-dark')),
    ]
    parts += detail([
        *[cylinder(f'tank-strap-{z}', (0.70, 0.62, z - 0.02), (0.70, 0.62, z + 0.02), 0.176, 'metal-dark',
                   segments=seg, caps=False) for z in (0.25, 0.63)],
        cylinder('tank-cap', (0.70, 0.78, 0.70), (0.70, 0.81, 0.70), 0.04, 'chrome', segments=12),
        # Exhaust ending under the right side, ahead of the rear wheels.
        cylinder('exhaust', (-0.55, 0.42, 0.20), (-0.55, 0.42, -0.62), 0.035, 'metal-dark', segments=8, caps=False),
        cylinder('exhaust-tip', (-0.55, 0.42, -0.62), (-0.68, 0.40, -0.74), 0.035, 'chrome', segments=12),
        trim('battery-lid', (0.31, 0.02, 0.46), (-0.70, 0.815, 0.55), 'dark-grey'),
    ])
    return parts


def mudguard():
    """Rear mudguard following the tyre: an arc of 3 cm steel from front to back."""
    a0, a1, n = math.radians(12), math.radians(168), 6 if FAR else 12
    outer = [(REAR_AXLE + (R + 0.10) * math.cos(a0 + (a1 - a0) * k / n), R + (R + 0.10) * math.sin(a0 + (a1 - a0) * k / n))
             for k in range(n + 1)]
    inner = [(REAR_AXLE + (R + 0.07) * math.cos(a1 - (a1 - a0) * k / n), R + (R + 0.07) * math.sin(a1 - (a1 - a0) * k / n))
             for k in range(n + 1)]
    return extrude('mudguard', outer + inner, 0.30, 'trim-black', x=REAR_TRACK)


def rear_lamps():
    """Rear lamp bar under the cargo body: brake lamps where the game draws the brake glow
    (0.22 m in from the sides at 1.0 m), indicators outboard, reversing lamps inboard, and the
    two-line rear plate below."""
    z = LAMP_Z - 0.025
    parts = [
        rounded_bar('lamp-bar', (2.0, 0.16, 0.08), (0, LAMP_Y, LAMP_Z + 0.03), 'trim-black', 0.025, 'x'),
        pair(lamp('tail-lamp', (0.80, LAMP_Y, z), (0.26, 0.12), 'tail-lamp', facing='rear', bevel=0.01)),
        pair(lamp('rear-indicator', (0.965, LAMP_Y, z), (0.06, 0.12), 'indicator', facing='rear')),
        pair(lamp('reverse-lamp', (0.62, LAMP_Y, z), (0.08, 0.10), 'lamp-clear', facing='rear', depth=0.02)),
        trim('plate-bracket', (0.36, 0.20, 0.02), (0, 0.80, LAMP_Z + 0.02), 'trim-black'),
        lamp('plate-rear', (0, 0.80, LAMP_Z + 0.004), (0.33, 0.165), 'plate-yellow', facing='rear', depth=0.012,
             bevel=0.003),
    ]
    return parts


def truck_wheels():
    return {
        'wheel-front-left': wheel('wfl', WHEEL, (FRONT_TRACK, R, FRONT_AXLE)),
        'wheel-front-right': wheel('wfr', WHEEL, (-FRONT_TRACK, R, FRONT_AXLE), right=True),
        'wheel-back-left': wheel('wbl', WHEEL, (REAR_TRACK, R, REAR_AXLE)),
        'wheel-back-right': wheel('wbr', WHEEL, (-REAR_TRACK, R, REAR_AXLE), right=True),
    }


def under_body(floor_y, z_back, z_front):
    """Sub-frame on the rails and cross bearers under a cargo floor at `floor_y`."""
    length = z_front - z_back
    zc = (z_front + z_back) / 2
    parts = [pair(trim('sub-rail', (0.09, floor_y - 0.85, length), (0.45, (floor_y + 0.85) / 2, zc), 'metal-dark'))]
    for k in range(4):
        z = z_back + 0.2 + k * (length - 0.4) / 3
        parts.append(trim(f'bearer-{k}', (2.0, 0.06, 0.06), (0, floor_y - 0.03, z), 'metal-dark'))
    return parts


def cargo_box(paint):
    """Closed cargo box in the paint cells, its edges rounded, framed in aluminium."""
    floor_y, top_y, half = 1.08, 2.90, 1.01
    length = BODY_FRONT - REAR_FACE
    zc = (BODY_FRONT + REAR_FACE) / 2
    height = top_y - floor_y
    yc = (top_y + floor_y) / 2
    rx = half + 0.005
    parts = [
        box('box', (2 * half, height, length), (0, yc, zc), paint, bevel=0.035, segments=None if FAR else 3),
        *under_body(floor_y, REAR_FACE + 0.05, BODY_FRONT - 0.05),
        pair(rounded_bar('top-rail', (0.05, 0.05, length + 0.02), (rx, top_y - 0.03, zc), 'light-grey', 0.016, 'z')),
        pair(rounded_bar('bottom-rail', (0.05, 0.10, length + 0.02), (rx, floor_y + 0.05, zc), 'light-grey', 0.016,
                         'z')),
        trim('rear-header', (2 * half + 0.02, 0.08, 0.04), (0, top_y - 0.06, REAR_FACE - 0.01), 'light-grey',
            bevel=0.01),
        trim('rear-sill', (2 * half + 0.02, 0.10, 0.04), (0, floor_y + 0.05, REAR_FACE - 0.01), 'light-grey',
            bevel=0.01),
        trim('door-shut', (0.012, height - 0.2, 0.01), (0, yc, REAR_FACE - 0.008), 'dark-grey'),
    ]
    for z in (BODY_FRONT + 0.01, REAR_FACE - 0.01):
        parts.append(pair(rounded_bar(f'post-{z}', (0.05, height, 0.05), (rx, yc, z), 'light-grey', 0.016, 'y')))
    ribs = (-1.45, -0.05) if FAR else (-2.15, -1.45, -0.75, -0.05, 0.65)
    for k, z in enumerate(ribs):
        parts.append(pair(trim(f'rib-{k}', (0.02, height - 0.16, 0.045), (half + 0.006, yc, z), 'light-grey')))
    seg = 4 if FAR else 8
    for x in (0.18, 0.78):
        parts.append(pair(cylinder(f'lock-bar-{x}', (x, floor_y + 0.14, REAR_FACE - 0.03),
                                   (x, top_y - 0.14, REAR_FACE - 0.03), 0.014, 'chrome', segments=seg)))
    parts += detail([
        pair(trim('door-handle', (0.10, 0.03, 0.03), (0.28, 1.75, REAR_FACE - 0.03), 'chrome')),
        *[pair(trim(f'hinge-{k}', (0.06, 0.08, 0.022), (half - 0.045, y, REAR_FACE - 0.012), 'dark-grey'))
          for k, y in enumerate((1.30, 1.98, 2.66))],
        *[pair(trim(f'lock-keeper-{x}-{y}', (0.05, 0.04, 0.03), (x, y, REAR_FACE - 0.02), 'dark-grey'))
          for x in (0.18, 0.78) for y in (floor_y + 0.14, top_y - 0.14)],
        # Rear door panels framed by a pressed edge.
        *[pair(trim(f'door-frame-{y}', (0.92, 0.03, 0.012), (0.485, y, REAR_FACE - 0.006), 'light-grey'))
          for y in (floor_y + 0.25, top_y - 0.25)],
    ])
    # Red markers at the top rear corners and amber side markers on the bottom rail.
    parts.append(pair(lamp('top-marker', (0.90, top_y - 0.12, REAR_FACE - 0.012), (0.08, 0.05), 'tail-lamp',
                           facing='rear', depth=0.015)))
    parts += detail([pair(lamp(f'side-marker-{k}', (rx + 0.024, floor_y + 0.05, z), (0.07, 0.04), 'indicator',
                                facing='left', depth=0.012))
                     for k, z in enumerate((REAR_FACE + 0.25, BODY_FRONT - 0.25))])
    return parts


def main():
    from lib.core import model_spec, reset_scene
    from lib.export import export_model
    from lib.shapes import finish, recentre

    key = 'truck'
    paint = 'paint-white'
    reset_scene()
    model_spec(key)
    body = finish(join('body', [*cab(paint), *chassis(), *rear_lamps(), *cargo_box(paint)]))
    wheels = truck_wheels()
    recentre([body, *wheels.values()])
    export_model(key, body, wheels)


if __name__ == '__main__':
    main()
