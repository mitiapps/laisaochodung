# SPDX-License-Identifier: GPL-2.0-or-later
"""Debris door: a car's front door torn off in a crash, lying flat on the road, outer skin up.

It is the sedan's front door: painted skin, a black window frame and belt seal as the sedan's
black pillars and seals, a soft shoulder line about 9 cm under the belt and a flush pull handle,
a chrome strip laid onto the skin. The door panel is a solid slab whose top is the outer
skin: it bows up across the door's height to the shoulder line and rolls over in a 3 cm radius at
every edge onto the shut faces; its corners are round in plan. Above it the window frame rises
from the belt with rounded corners all round: both posts stand on the belt in a round curve, clear
of the skin's rolled edge, and the front post leans back a little and rolls into the top in a wide
one. It is a round black bar swept round the outline with the cracked window still in it. Two
hinge knuckles, half barrels with domed ends, stand on the front edge and a rounded mirror sail
fills the frame's front corner. The faces that rest on the road (the inner trim and the bar's
underside) are left out, since debris only turns about the vertical.

Lying flat: the door's length runs along x (hinge side at +x), its height along z (sill at -z).
"""

import math
import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import V, fill_cell, model_spec, new_bmesh, new_object, reset_scene  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import decal, finish, join, panel, recentre  # noqa: E402

KEY = 'debris-door'
PAINT = 'paint-silver'
reset_scene()
spec = model_spec(KEY)
LENGTH, _, SPAN = spec['size']   # along x, (thickness up), door height along z
SILL, BELT, TOP = -SPAN / 2, 0.13, SPAN / 2
HINGE, REAR = LENGTH / 2, -LENGTH / 2

Y0 = 0.068           # skin height at the sill line before the crown
EDGE_R = 0.03        # radius of the skin's roll onto the shut faces
CREASE = BELT - 0.09  # shoulder line, the skin's highest line across the door
CROWN = 0.045        # skin height gained from the sill up to the shoulder line
BELT_CROWN = 0.018   # what is left of it at the belt
ROLL = [EDGE_R * (1 - math.cos(math.radians(a))) for a in (0, 30, 60, 90)]
CORNER = EDGE_R     # plan radius of the skin's corners, ending on the grid lines of the roll


def crown(z):
    """Skin height gained across the door: rising from the sill to the shoulder line, falling
    towards the belt, with a small break in slope at the shoulder."""
    if z <= CREASE:
        t = (z - SILL) / (CREASE - SILL)
        return CROWN * (0.5 * t * (2 - t) + 0.5 * t)
    u = (z - CREASE) / (BELT - CREASE)
    return CROWN - (CROWN - BELT_CROWN) * (0.6 * u + 0.4 * u * u)


def drop(d):
    """How far the skin has rolled down at distance d from an edge."""
    if d >= EDGE_R:
        return 0.0
    return EDGE_R - math.sqrt(max(0.0, EDGE_R ** 2 - (EDGE_R - d) ** 2))


def rounded(x, z):
    """Moves a grid point of the skin onto the plan outline with round corners: a point in a
    corner square goes radially onto the quarter disc, so the square's edge lands on the arc.
    Returns the point and its distance from the outline."""
    edge = min(x - REAR, HINGE - x, z - SILL, BELT - z)
    cx = min(max(x, REAR + CORNER), HINGE - CORNER)
    cz = min(max(z, SILL + CORNER), BELT - CORNER)
    vx, vz = x - cx, z - cz
    if vx == 0 or vz == 0:
        return x, z, edge
    length = math.hypot(vx, vz)
    scale = max(abs(vx), abs(vz)) / length
    vx, vz = vx * scale, vz * scale
    return cx + vx, cz + vz, CORNER - math.hypot(vx, vz)


def skin_point(x, z):
    """Vehicle-frame point of the skin over grid point (x, z)."""
    px, pz, edge = rounded(x, z)
    return px, Y0 + crown(pz) - drop(edge), pz


XS = [REAR + d for d in ROLL] + [HINGE - d for d in reversed(ROLL)]
ZS = ([SILL + d for d in ROLL] + [SILL + 0.5 * (CREASE - SILL), CREASE, CREASE + 0.5 * (BELT - EDGE_R - CREASE)]
      + [BELT - d for d in reversed(ROLL)])
BELT_SEAL = ZS.index(BELT - ROLL[-1])   # rows from here to the belt carry the black seal
# The seal runs between the door's end rolls; round each belt corner the skin stays painted, so
# the paint turns down round the whole corner in one piece and the seal stops square across the
# belt's roll, where the end rolls start.
SEAL_COLUMNS = range(len(ROLL) - 1, len(XS) - len(ROLL))


def skin_slab():
    """Slab under the skin grid: the skin on top and shut faces straight down from its rim to the
    road. The inner trim would rest on the road, unseen, so it is left out."""
    bm = new_bmesh()
    top = [[bm.verts.new(V(*skin_point(x, z))) for x in XS] for z in ZS]
    rows, cols = len(ZS), len(XS)
    for r in range(rows - 1):
        for c in range(cols - 1):
            face = bm.faces.new((top[r][c], top[r][c + 1], top[r + 1][c + 1], top[r + 1][c]))
            fill_cell(bm, [face], 'trim-black' if r >= BELT_SEAL and c in SEAL_COLUMNS else PAINT)
    rim = ([(0, c) for c in range(cols)] + [(r, cols - 1) for r in range(1, rows)]
           + [(rows - 1, c) for c in range(cols - 2, -1, -1)] + [(r, 0) for r in range(rows - 2, 0, -1)])
    low = [bm.verts.new(V(top[r][c].co.x, 0.0, -top[r][c].co.y)) for r, c in rim]
    for k, (r, c) in enumerate(rim):
        r1, c1 = rim[(k + 1) % len(rim)]
        face = bm.faces.new((top[r][c], top[r1][c1], low[(k + 1) % len(rim)], low[k]))
        fill_cell(bm, [face], 'dark-grey')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return new_object('skin', bm)


skin = skin_slab()

# Window frame: an outline with rounded corners (the front post leaning back a little from the
# hinge corner), as a round bar swept round it, lying flat.
FRAME_Y = 0.03
BAR = 0.035
FRONT_TOP = HINGE - 0.12   # the front post leans back only a little from its foot
CORNER_R = 0.09
FRONT_R = 0.14             # the front post rolls into the top of the frame in a wide curve
FOOT_R = 0.06              # both posts stand on the belt in a round curve
top_z = TOP - BAR / 2
rear_x = REAR + 0.06
corner = [(rear_x + CORNER_R * (1 - math.sin(math.radians(a))), top_z - CORNER_R * (1 - math.cos(math.radians(a))))
          for a in (0, 30, 60, 90)]


def round_corner(a, apex, b, back, steps=3):
    """Points rounding the corner of the outline a, apex, b: a quadratic curve with the apex as
    its control point, from `back` before the apex to `back` after it, tangent to both edges."""
    def toward(p, q):
        length = math.hypot(q[0] - p[0], q[1] - p[1])
        return (p[0] + back * (q[0] - p[0]) / length, p[1] + back * (q[1] - p[1]) / length)

    start, end = toward(apex, a), toward(apex, b)
    pts = []
    for k in range(steps + 1):
        t = k / steps
        pts.append(tuple((1 - t) ** 2 * s + 2 * t * (1 - t) * c + t * t * e for s, c, e in zip(start, apex, end)))
    return pts


# The posts stand on the belt clear of the skin's rolled edge, so the bar's outer side stays on
# the flat of the skin.
POST_FOOT = (HINGE - 0.05, BELT)
REAR_FOOT = (REAR + 0.05, BELT)
OUTLINE = [*round_corner(REAR_FOOT, POST_FOOT, (FRONT_TOP, top_z), FOOT_R, steps=4),
           *round_corner(POST_FOOT, (FRONT_TOP, top_z), corner[0], FRONT_R, steps=5), *corner,
           *round_corner(corner[-1], REAR_FOOT, POST_FOOT, FOOT_R)]
# Bar section (in-plane offset, height): round on top; its flat underside lies on the road, unseen,
# and is left out.
PROFILE = [(-BAR / 2, 0.0), (BAR / 2, 0.0)] + [
    (0.5 * BAR * math.cos(math.radians(a)), 0.45 * FRAME_Y + 0.55 * FRAME_Y * math.sin(math.radians(a)))
    for a in (0, 45, 90, 135, 180)]


def offset_outline(points, dist):
    """Closed outline (x, z) moved `dist` outwards (mitred corners); also the outward direction
    at each point."""
    n = len(points)
    area = sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1] for i in range(n))
    turn = 1 if area > 0 else -1        # outward normal of an edge is (dz, -dx) * turn
    out, dirs = [], []
    for i in range(n):
        a, p, b = points[i - 1], points[i], points[(i + 1) % n]
        normals = []
        for (x0, z0), (x1, z1) in ((a, p), (p, b)):
            length = math.hypot(x1 - x0, z1 - z0)
            normals.append((turn * (z1 - z0) / length, -turn * (x1 - x0) / length))
        mx, mz = normals[0][0] + normals[1][0], normals[0][1] + normals[1][1]
        m = math.hypot(mx, mz)
        mx, mz = mx / m, mz / m
        scale = 1 / max(0.3, mx * normals[0][0] + mz * normals[0][1])
        dirs.append((mx * scale, mz * scale))
        out.append((p[0] + dist * mx * scale, p[1] + dist * mz * scale))
    return out, dirs


def frame_bar():
    bm = new_bmesh()
    _, dirs = offset_outline(OUTLINE, 0.0)
    loops = [[bm.verts.new(V(x + o * dx, y, z + o * dz)) for o, y in PROFILE]
             for (x, z), (dx, dz) in zip(OUTLINE, dirs)]
    n = len(PROFILE)
    for k in range(len(loops)):
        a, b = loops[k], loops[(k + 1) % len(loops)]
        for i in range(1, n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, 'trim-black')
    return new_object('frame', bm)


frame = frame_bar()
inner, _ = offset_outline(OUTLINE, -(BAR / 2 - 0.006))
glass = panel('glass', [(x, 0.6 * FRAME_Y, z) for x, z in inner], 'glass-light')
if glass.data.polygons[0].normal.z < 0:
    glass.data.flip_normals()


def cracks():
    """Cracks spreading from an impact point on the glass: thin white wedges just above it."""
    cx, cz = -0.12, 0.33
    y = 0.6 * FRAME_Y + 0.004
    bm = new_bmesh()
    for k, (angle, length) in enumerate(((10, 0.2), (75, 0.11), (140, 0.16), (205, 0.19), (290, 0.1))):
        t = math.radians(angle)
        ux, uz = math.cos(t), math.sin(t)
        tip = (cx + length * ux, cz + length * uz)
        w = 0.01
        verts = [bm.verts.new(V(cx - w * uz, y, cz + w * ux)), bm.verts.new(V(tip[0], y, tip[1])),
                 bm.verts.new(V(cx + w * uz, y, cz - w * ux))]
        face = bm.faces.new(verts)
        face.normal_update()
        if face.normal.z < 0:
            face.normal_flip()
    fill_cell(bm, bm.faces, 'white')
    return new_object('cracks', bm)


def handle():
    """Flush pull handle under the shoulder line, as on the sedan: a chrome strip 13 by 1.8 cm
    laid onto the skin, following its crown, its ends rounded off in plan."""
    x0, x1, half, end = -0.365, -0.235, 0.009, 0.008
    cols = [(x0, 0.45), (x0 + end, 1.0), (x1 - end, 1.0), (x1, 0.45)]
    rows = [[((x, 0.3, side * half * share), (0, 1, 0)) for x, share in cols] for side in (-1, 1)]
    return decal('handle', skin, rows, 'chrome', offset=0.006, skirt=None)


SAIL = [(HINGE - 0.05, BELT), (HINGE - 0.13, BELT + 0.12), (HINGE - 0.23, BELT)]
SAIL_OUTLINE = [p for k in range(3) for p in round_corner(SAIL[k - 1], SAIL[k], SAIL[(k + 1) % 3], 0.05, 2)]
SAIL_H = 0.034
# The sail's sides roll over into its top on a quarter ellipse, 1.2 cm in and the full height up:
# (inset from the outline, height) of each ring, turning by under 50 degrees at each.
SAIL_ROLL = [(0.012 * (1 - math.cos(math.radians(a))), SAIL_H * math.sin(math.radians(a))) for a in (0, 45, 90)]


def mirror_sail():
    """Rounded triangle of black plastic in the frame's front corner: round corners in plan, its
    sides rolling over into the top. The underside rests on the road and is left out."""
    bm = new_bmesh()
    rings = []
    for inset, y in SAIL_ROLL:
        outline, _ = offset_outline(SAIL_OUTLINE, -inset)
        rings.append([bm.verts.new(V(x, y, z)) for x, z in outline])
    n = len(SAIL_OUTLINE)
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, 'trim-black')
    return new_object('mirror-sail', bm)


def knuckle(z, radius=0.012, length=0.07, y=0.03, steps=5):
    """Hinge knuckle on the front edge: half a round barrel along the door's height, standing
    out of the shut face with its flat side against it, its ends domed over."""
    bm = new_bmesh()
    # (distance along the barrel from its middle, share of the radius) of each ring; the dome
    # closes on a single point at each end.
    domes = [(math.radians(a), math.sin(math.radians(a))) for a in (40, 75)]
    ends = [(-(length / 2 - radius * (1 - math.cos(a))), share) for a, share in domes]
    ends += [(-dz, share) for dz, share in reversed(ends)]

    def arc(dz, share):
        return [bm.verts.new(V(HINGE + share * radius * math.sin(math.pi * k / steps),
                               y + share * radius * math.cos(math.pi * k / steps), z + dz)) for k in range(steps + 1)]

    rings = [arc(dz, share) for dz, share in ends]
    tips = [bm.verts.new(V(HINGE, y, z - length / 2)), bm.verts.new(V(HINGE, y, z + length / 2))]
    for a, b in zip(rings, rings[1:]):
        for k in range(steps):
            bm.faces.new((a[k], a[k + 1], b[k + 1], b[k]))
    for tip, ring in zip(tips, (rings[0], rings[-1])):
        for k in range(steps):
            bm.faces.new((tip, ring[k + 1], ring[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, 'metal-dark')
    return new_object(f'hinge-{z}', bm)


details = [
    handle(),
    mirror_sail(),
    *[knuckle(z) for z in (-0.32, -0.02)],
    cracks(),
]

# Every edge of the door is a rounded one, the round bar's and the sail's turning by up to 50
# degrees between faces, so the smoothing angle sits above that.
body = finish(join('body', [skin, frame, glass, *details]), angle=55)
recentre([body])
export_model(KEY, body)
