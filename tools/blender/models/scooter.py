# SPDX-License-Identifier: GPL-2.0-or-later
"""Scooter (xe tay ga): a step-through automatic scooter of the kind that fills Vietnamese streets.

Every painted panel is a loft of rounded cross sections: the rear body over the engine, the
two-level seat cushion with its domed top and rolled sides, the front apron with its back edge
rolled in towards the leg shield, the handlebar cowl and the floorboard with its rolled edges. Each
section is a rounded box or a superellipse from a few numbers (top, bottom, half width, corner
radii), so the near model resamples the same cage into a smooth surface and the far model keeps the
cage. The rear body's sections are round from top to underside, and its side covers sweep down into
the floorboard in a concave curve that sinks under the floor's top; the floorboard sweeps up into
the leg shield in a fillet, has a rounded lower edge and narrows at its back end into a rounded
tip. The apron's lower edge rounds from its back rim into a short flat bottom and turns up round
the front wheel in a fillet, so its side outline has no corner. The leg shield is a dish inside the
apron's back rim, steep near the rim and shallow in the middle, carrying a storage pocket with
rounded corners and a rolled rim. Round parts (headlamp, mirror heads, muffler) are surfaces of
revolution, the front fender a crowned strip with rolled edges swept round the tyre, thinning at
its leading end into a rolled lip, and the drive case a domed shell of rounded sections beside the
rear wheel, closing in a point at its back, whose front eases into a sleeve round the floorboard.
Tubes, stalks and the curved shells shade round across every edge that turns by less than 65
degrees (`soft`); the curved shells take plain smooth normals while small flat parts keep
face-weighted ones (`finish_body`). The near wheels shade smooth across the tyre. The rider's
`seat` and the passenger's `pillion` anchors sit on the authored seat profile, so both detail
levels put them at the same height.
"""

import math
import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mathutils import Vector  # noqa: E402

from lib.core import (  # noqa: E402
    CELL_ATTR, FAR, V, cell_index, detail, fill_cell, model_spec, new_bmesh, new_object, paint_by, reset_scene,
    wheel_spec,
)
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    _catmull_rom, anchor, cylinder, decal, extrude, finish, join, lens, loft, mirror_ring, pair, panel, recentre,
    wheel,
)

KEY = 'scooter'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']

FRONT_AXLE = 0.66
REAR_AXLE = -0.60
PAINT = 'paint-red'
# Hip points of the rider and the passenger along the seat (z); heights are measured.
RIDER_Z = -0.36
PILLION_Z = -0.78
NEAR = not FAR


def segs(near, far):
    """A count for the near model and a lighter one for the far model."""
    return near if NEAR else far


def _corner_scale(n, k):
    """Radius scale of point k of a quarter corner cut into n faces. On the arc, a corner of two
    faces turns by 22.5, 45 and 22.5 degrees; pulling its middle point in to 0.634 of the radius
    along each side makes the turns 30 degrees each."""
    return 0.634 * math.sqrt(2) if n == 2 and k == 1 else 1.0


def rounded_half(top, bot, w, rt, rb, crown=0.0, n_top=6, n_bot=1):
    """Left half of a rounded-box cross section, top centre to bottom centre: a crowned top, a top
    corner of radius `rt` cut into `n_top` faces, a straight side and a bottom corner of radius
    `rb` cut into `n_bot` faces. The far model cuts the top corner once and leaves the bottom
    corner square. A corner of two faces has its middle point pulled in (`_corner_scale`), so it
    turns by 30 degrees at each of its three edges and stays under the sharp-edge angle."""
    n_top = segs(n_top, 1)
    h = top - bot
    rt = min(rt, 0.9 * w, 0.6 * h)
    rb = min(rb, 0.9 * w, 0.35 * h)
    cxt, cyt = w - rt, top - rt
    pts = [(0.0, top + crown)]
    for k in range(n_top + 1):
        a = 0.5 * math.pi * k / n_top
        f = _corner_scale(n_top, k)
        pts.append((cxt + f * rt * math.sin(a), cyt + f * rt * math.cos(a)))
    if FAR:
        return pts + [(w, bot), (0.0, bot)]
    cxb, cyb = w - rb, bot + rb
    for k in range(n_bot + 1):
        a = 0.5 * math.pi * k / n_bot
        f = _corner_scale(n_bot, k)
        pts.append((cxb + f * rb * math.cos(a), cyb - f * rb * math.sin(a)))
    return pts + [(0.0, bot)]


def cushion_half(top, base, w, n=4):
    """Left half of a seat cushion section, top centre to bottom centre: a domed top that rolls
    over into a full side (a superellipse quarter from the top centre down to the widest point,
    a third of the way up), then tucks in to the base. The near model spaces the points of the
    roll evenly along it, so the rim turns by the same small angle at every edge; the far model
    cuts the roll twice."""
    mid = base + 0.33 * (top - base)
    if FAR:
        pts = [(w * math.sin(a) ** 0.62, mid + (top - mid) * math.cos(a) ** 0.75)
               for a in (0.5 * math.pi * k / 2 for k in range(3))]
        return pts + [(0.93 * w, base), (0.0, base)]
    roll = even_half(top, 2 * mid - top, w, 2 * n, p_top=2.6, p_bot=2.6, mid=0.5)[:n + 1]
    return roll + [(0.93 * w, base), (0.0, base)]


def even_half(top, bot, w, n, p_top=3.2, p_bot=2.4, mid=0.45, crown=0.0):
    """Left half of a rounded cross section with no flat side and no corner, top centre to bottom
    centre: a superellipse of exponent `p_top` above the widest point (`mid` of the way up from
    the bottom) and `p_bot` below it, cut into `n` faces of equal length. Even faces keep the
    face-weighted normals from bunching into a lit crease where a flat side meets a corner."""
    yc = bot + mid * (top - bot)
    dense = []
    for k in range(241):
        t = math.pi * k / 240
        c, s = math.cos(t), math.sin(t)
        p = p_top if c >= 0 else p_bot
        x = w * abs(s) ** (2 / p)
        y = yc + (top - yc if c >= 0 else yc - bot) * math.copysign(abs(c) ** (2 / p), c)
        dense.append((x, y + crown * max(0.0, 1 - (x / w) ** 2) * (c > 0)))
    run = [0.0]
    for a, b in zip(dense, dense[1:]):
        run.append(run[-1] + math.dist(a, b))
    pts, i = [], 0
    for k in range(n + 1):
        goal = run[-1] * k / n
        while i < len(run) - 2 and run[i + 1] < goal:
            i += 1
        f = (goal - run[i]) / max(run[i + 1] - run[i], 1e-9)
        (x0, y0), (x1, y1) = dense[i], dense[i + 1]
        pts.append((x0 + f * (x1 - x0), y0 + f * (y1 - y0)))
    pts[0], pts[-1] = (0.0, pts[0][1]), (0.0, pts[-1][1])
    return pts


def soften_tyre(obj):
    """Smooth shading round the tyre of a near wheel from `wheel(...)`: clears the sharp mark on
    edges between two rubber faces, so the rounded shoulder shades round instead of in bands.
    Positions stay canonical; the far wheel keeps its hard tyre corners."""
    if FAR:
        return obj
    mesh = obj.data
    cells = mesh.attributes[CELL_ATTR].data
    sharp = mesh.attributes.get('sharp_edge')
    if sharp is None:
        return obj
    rubber = cell_index('rubber')
    faces_of = {}
    for poly in mesh.polygons:
        for key in poly.edge_keys:
            faces_of.setdefault(key, []).append(cells[poly.index].value)
    for edge in mesh.edges:
        around = faces_of.get(edge.key, [])
        if len(around) == 2 and all(v == rubber for v in around):
            sharp.data[edge.index].value = False
    return obj


SOFT_ATTR = 'soft'


def soft(obj):
    """Marks a part to shade round after `finish` (see `soften`): a thin tube, stalk or grip round
    its girth whatever the count of its faces, a curved shell across its rows. Returns it."""
    attr = obj.data.attributes.new(SOFT_ATTR, 'BOOLEAN', 'FACE')
    for item in attr.data:
        item.value = True
    return obj


def soften(body):
    """After `finish`: clears the sharp mark on edges between two faces of a part marked `soft`
    that turn by less than 65 degrees, so a tube shades round while its ends stay hard. Removes
    the mark."""
    mesh = body.data
    marks = mesh.attributes.get(SOFT_ATTR)
    sharp = mesh.attributes.get('sharp_edge')
    if marks is None:
        return body
    if sharp is not None:
        faces_of = {}
        for poly in mesh.polygons:
            if marks.data[poly.index].value:
                for key in poly.edge_keys:
                    faces_of.setdefault(key, []).append(poly.normal)
        limit = math.radians(65)
        for edge in mesh.edges:
            around = faces_of.get(edge.key, [])
            if len(around) == 2 and around[0].angle(around[1], 0.0) < limit:
                sharp.data[edge.index].value = False
    mesh.attributes.remove(mesh.attributes[SOFT_ATTR])
    return body


FLAT_GROUP = 'flat'


def finish_body(parts, curved):
    """Joins the parts into the body and shades it (see `finish`). Face-area weighted normals
    keep the flat faces of the small parts flat (lenses, plates, panels); the curved shells in
    `curved` keep the plain smooth normals, which turn evenly across their faces of unequal size
    instead of creasing where a large face meets small ones."""
    parts = [p for p in parts if p is not None]
    for obj in parts:
        if not any(obj is c for c in curved):
            obj.vertex_groups.new(name=FLAT_GROUP).add(range(len(obj.data.vertices)), 1.0, 'REPLACE')
    body = finish(join('body', parts), weighted=False)
    mod = body.modifiers.new('weighted-normals', 'WEIGHTED_NORMAL')
    mod.keep_sharp = True
    mod.mode = 'FACE_AREA'
    mod.vertex_group = FLAT_GROUP
    return soften(body)


def spline_rows(rows, steps, far_skip=()):
    """Rows of numbers (z first) resampled on a centripetal Catmull-Rom spline through them, span k
    cut into `steps[k]` pieces (an int applies to every span). The far model keeps the rows, less
    those in `far_skip`."""
    if FAR:
        return [tuple(r) for i, r in enumerate(rows) if i not in far_skip]
    n = len(rows)
    steps = steps if isinstance(steps, (list, tuple)) else [steps] * (n - 1)
    out = []
    for k in range(n - 1):
        p1, p2 = list(rows[k]), list(rows[k + 1])
        p0 = list(rows[k - 1]) if k > 0 else [2 * x - y for x, y in zip(p1, p2)]
        p3 = list(rows[k + 2]) if k + 2 < n else [2 * x - y for x, y in zip(p2, p1)]
        out.append(tuple(p1))
        out.extend(tuple(_catmull_rom(p0, p1, p2, p3, i / steps[k])) for i in range(1, steps[k]))
    out.append(tuple(rows[-1]))
    return out


def shell(name, rows, ring, steps, cell=PAINT, far_skip=(), **kw):
    """Mirrored loft through control rows (z, ...): the near model resamples the rows by `steps`
    and `ring(*row)` gives the left half of each cross section; the far model leaves out the rows
    in `far_skip`."""
    sections = [(r[0], mirror_ring(ring(*r))) for r in spline_rows(rows, steps, far_skip)]
    return loft(name, sections, cell, **kw)


def skin(name, rings, cell, cap_start=True):
    """Surface through rings of vehicle-frame points (a ring of one point is an apex), quads
    between neighbouring rings. Outward normals; the ends are capped as n-gons unless they are
    apexes (the first end only with `cap_start`)."""
    bm = new_bmesh()
    loops = [[bm.verts.new(V(*p)) for p in ring] for ring in rings]
    for a, b in zip(loops, loops[1:]):
        n = max(len(a), len(b))
        for i in range(n):
            j = (i + 1) % n
            if len(a) == 1:
                bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    for loop, flip in ((loops[0], True), (loops[-1], False)):
        if len(loop) > 2 and (cap_start or loop is not loops[0]):
            bm.faces.new(list(reversed(loop)) if flip else loop)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, cell)
    return new_object(name, bm)


def revolve(name, centre, axis, profile, cells, segments, scale=(1.0, 1.0), cap_start=True):
    """Round part about `axis` through `centre`: `profile` lists (distance along the axis, radius)
    from one end to the other (radius 0 is an apex), `cells` names the band after each point.
    `scale` stretches the section across (x-ish, y-ish) for an oval."""
    ax = Vector(axis).normalized()
    u = Vector((1, 0, 0)) if abs(ax.x) < 0.9 else Vector((0, 1, 0))
    u = (u - ax * u.dot(ax)).normalized()
    v = ax.cross(u)
    c = Vector(centre)
    rings = []
    for along, radius in profile:
        if radius == 0:
            rings.append([tuple(c + ax * along)])
            continue
        angles = [2 * math.pi * k / segments for k in range(segments)]
        rx, ry = radius * scale[0], radius * scale[1]
        rings.append([tuple(c + ax * along + u * (rx * math.cos(t)) + v * (ry * math.sin(t))) for t in angles])
    obj = skin(name, rings, cells[0], cap_start=cap_start)
    bands = list(zip(profile, profile[1:]))

    def rule(centre_pt, _normal):
        """Cell of the band nearest the face centre, by its distance along and from the axis."""
        d = Vector(centre_pt) - c
        along = d.dot(ax)
        radial = (d - ax * along).length
        best, cell = None, cells[0]
        for k, ((a0, r0), (a1, r1)) in enumerate(bands):
            mid = Vector(((a0 + a1) / 2, (r0 + r1) / 2))
            dist = (Vector((along, radial / max(scale))) - mid).length
            if best is None or dist < best:
                best, cell = dist, cells[k]
        return cell
    paint_by(obj, rule)
    return obj


# Rear body over the engine and the rear wheel, back to front: (z, top, bottom, half width). The
# sections are round all the way from the crowned top to the underside, painted all over, so no
# colour edge draws a band along the side covers. The side covers sweep down under the seat in a
# concave curve that flattens out along the floorboard tunnel. From the seat forward the underside
# sits inside the floorboard, and the front end narrows into a low tip that sinks under the floor's
# top, so the cover meets the floor along a clean line with no front face, corner or gap.
REAR = [(-0.935, 0.69, 0.61, 0.06), (-0.91, 0.722, 0.57, 0.125), (-0.80, 0.735, 0.55, 0.17),
        (-0.55, 0.725, 0.548, 0.19), (-0.32, 0.714, 0.44, 0.182), (-0.16, 0.694, 0.345, 0.163),
        (-0.01, 0.635, 0.305, 0.14), (0.04, 0.56, 0.295, 0.112), (0.07, 0.46, 0.288, 0.086),
        (0.088, 0.40, 0.285, 0.058), (0.12, 0.338, 0.285, 0.034), (0.16, 0.303, 0.285, 0.01)]
# The span where the side covers sweep down is cut once more, so they turn evenly into the underside.
rear = soft(shell('rear-body', REAR, lambda z, t, b, w: even_half(t, b, w, segs(7, 4), mid=0.34, crown=0.004),
                  [1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 1], far_skip=(1, 7, 9, 10), cap_front=False))

# Seat: the rider's part, a step, then the passenger's part: (z, top, base, half width), with a
# low row at each end so the cushion domes over its ends. The anchors are measured on this table.
SEAT = [(-0.895, 0.77, 0.70, 0.065), (-0.88, 0.80, 0.70, 0.10), (-0.84, 0.825, 0.70, 0.135),
        (-0.58, 0.83, 0.70, 0.15), (-0.47, 0.805, 0.69, 0.15), (-0.18, 0.79, 0.68, 0.145),
        (-0.07, 0.765, 0.665, 0.11), (-0.052, 0.735, 0.665, 0.07), (-0.043, 0.708, 0.665, 0.035)]
# The last row closes the front of the cushion in a small round nose instead of a flat end.
seat = soft(shell('seat', SEAT, lambda z, t, b, w: cushion_half(t, b, w, n=4), 1, 'seat-black',
                  far_skip=(0, 1, 7, 8)))

# Front apron and leg shield, back (the inner shield) to the nose: (z, top, bottom, half width, top
# corner radius). The first rows roll the apron's back edge in towards the leg shield; below, the
# back edge rounds into a short flat bottom above the floor, which turns up in a fillet into the
# lower edge curving round the front wheel, so the side outline has no corner; the nose closes in a
# small rounded tip.
APRON = [(0.2812, 0.9768, 0.302, 0.2018, 0.10), (0.2885, 0.9864, 0.280, 0.2114, 0.108),
         (0.30, 0.99, 0.268, 0.215, 0.11), (0.325, 0.996, 0.262, 0.218, 0.114), (0.365, 1.005, 0.28, 0.22, 0.12),
         (0.383, 1.008, 0.315, 0.22, 0.12), (0.40, 1.01, 0.358, 0.22, 0.12), (0.45, 1.0, 0.465, 0.21, 0.12),
         (0.52, 0.985, 0.55, 0.195, 0.12),
         (0.63, 0.945, 0.575, 0.155, 0.10), (0.70, 0.90, 0.60, 0.12, 0.08), (0.735, 0.865, 0.625, 0.085, 0.06),
         (0.752, 0.84, 0.65, 0.045, 0.035)]
APRON_FAR_SKIP = (0, 1, 3, 4, 5, 7, 11)


def apron_half(z, t, b, w, rt):
    return rounded_half(t, b, w, rt, 0.05, crown=0.006, n_top=4, n_bot=2)


apron = shell('apron', APRON, apron_half, 1, far_skip=APRON_FAR_SKIP, cap_back=False)
# The rider's side of the apron is the inner leg shield: a dish from the apron's back rim in to a
# centre set forward, steep near the rim and shallow in the middle, so it curves like the front
# shield. It is mid-grey.
SHIELD_ROW = next(row for i, row in enumerate(APRON) if NEAR or i not in APRON_FAR_SKIP)
SHIELD_Z, SHIELD_DEPTH, SHIELD_Y = SHIELD_ROW[0], 0.065, 0.62
# Rings of the dish from the rim in: (fraction of the way out from the centre to the rim, depth as
# a fraction of SHIELD_DEPTH). The depth rises fast near the rim and levels off towards the centre.
SHIELD_RINGS = [(1.0, 0.0), (0.74, 0.62)] if NEAR else [(1.0, 0.0), (0.55, 0.78)]


def shield_dish():
    rim = mirror_ring(apron_half(*SHIELD_ROW))
    bm = new_bmesh()
    loops = [[bm.verts.new(V(f * x, SHIELD_Y + f * (y - SHIELD_Y), SHIELD_Z + SHIELD_DEPTH * d)) for x, y in rim]
             for f, d in SHIELD_RINGS]
    apex = bm.verts.new(V(0.0, SHIELD_Y, SHIELD_Z + SHIELD_DEPTH))
    n = len(rim)
    faces = []
    for a, b in zip(loops, loops[1:]):
        faces += [bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i])) for i in range(n)]
    faces += [bm.faces.new((loops[-1][i], loops[-1][(i + 1) % n], apex)) for i in range(n)]
    for face in faces:
        face.normal_update()
        if face.normal.dot(V(0, 0, -1)) < 0:
            face.normal_flip()
    fill_cell(bm, bm.faces, 'mid-grey')
    return new_object('leg-shield', bm)


def shield_z(x, y):
    """Depth of the leg shield dish at (x, y), from its rounded-box rim to its centre."""
    _, t, b, w, _ = SHIELD_ROW
    s = max(abs(x) / w, (y - SHIELD_Y) / (t - SHIELD_Y) if y > SHIELD_Y else (SHIELD_Y - y) / (SHIELD_Y - b))
    rings = SHIELD_RINGS + [(0.0, 1.0)]
    for (f0, d0), (f1, d1) in zip(rings, rings[1:]):
        if s >= f1:
            return SHIELD_Z + SHIELD_DEPTH * (d1 + (d0 - d1) * (min(s, 1.0) - f1) / (f0 - f1))
    return SHIELD_Z + SHIELD_DEPTH


leg_shield = shield_dish()


def rounded_rect(cx, cy, hw, hh, r, n=2):
    """Rounded rectangle about (cx, cy), anticlockwise from the top right corner."""
    pts = []
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        ox, oy = cx + sx * (hw - r), cy + sy * (hh - r)
        for i in range(n + 1):
            a = 0.5 * math.pi * (k + i / n)
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    return pts


def pocket_lid():
    """Storage pocket on the left of the leg shield: a low lid that follows the curve of the dish,
    its rim rolling down into the dish, and its dark opening under the top edge. Each corner is a
    quarter circle cut into three faces, so the outline turns by 30 degrees at a time and reads
    round rather than chamfered."""
    cx, cy, hw, hh, r = 0.085, 0.79, 0.065, 0.06, 0.026
    bm = new_bmesh()
    # (inset, height off the dish towards the rider)
    loops = [[bm.verts.new(V(x, y, shield_z(x, y) - lift)) for x, y in rounded_rect(cx, cy, hw - inset, hh - inset,
                                                                                     r - inset, n=3)]
             for inset, lift in ((0.016, 0.009), (0.0, -0.004))]
    centre = bm.verts.new(V(cx, cy, shield_z(cx, cy) - 0.009))
    n = len(loops[0])
    faces = [bm.faces.new((centre, loops[0][(i + 1) % n], loops[0][i])) for i in range(n)]
    faces += [bm.faces.new((loops[0][i], loops[0][(i + 1) % n], loops[1][(i + 1) % n], loops[1][i]))
              for i in range(n)]
    for face in faces:
        face.normal_update()
        if face.normal.dot(V(0, 0, -1)) < 0:
            face.normal_flip()
    fill_cell(bm, bm.faces, 'dark-grey')
    lid = new_object('pocket-lid', bm)
    slot = [(cx + 0.038, cy + 0.014), (cx - 0.038, cy + 0.014), (cx - 0.038, cy + 0.034), (cx + 0.038, cy + 0.034)]
    mouth = panel('pocket-mouth', [(x, y, shield_z(x, y) - 0.0115) for x, y in slot], 'trim-black')
    return join('pocket', [lid, mouth])


pocket = detail(pocket_lid)

# Handlebar cowl with the instrument panel on its back: (z, top, bottom, half width).
BAR_Y = 1.0
COWL = [(0.33, 1.035, 0.965, 0.11), (0.37, 1.085, 0.958, 0.17), (0.45, 1.10, 0.955, 0.18), (0.53, 1.095, 0.96, 0.16),
        (0.585, 1.06, 0.97, 0.10), (0.60, 1.035, 0.975, 0.05)]
cowl = shell('cowl', COWL, lambda z, t, b, w: rounded_half(t, b, w, 0.045, 0.02, crown=0.004, n_top=2),
             1, far_skip=(1, 4))
paint_by(cowl, lambda c, n: 'trim-black' if n[1] < -0.5 else ('glass-light' if n[1] > 0.55 and n[2] < -0.2
                                                                and c[2] < 0.42 else None))

# Floorboard: a flat deck with rolled edges and a rounded lower edge, sweeping up in a fillet into
# the leg shield, its underside rising into the leg shield so its open front end stays inside the
# apron; its back end narrows over two rows into a rounded tip under the rear body, behind the drive
# case on the left. A black frame with a dark mat on top: (z, top, bottom, half width).
FLOOR = [(-0.285, 0.33, 0.232, 0.055), (-0.255, 0.348, 0.196, 0.12), (-0.20, 0.355, 0.18, 0.15),
         (0.08, 0.31, 0.18, 0.15), (0.20, 0.312, 0.19, 0.15), (0.25, 0.33, 0.205, 0.15),
         (0.285, 0.385, 0.235, 0.15), (0.33, 0.47, 0.29, 0.15)]


def floor_half(z, t, b, w):
    return rounded_half(t, b, w, 0.045, 0.035, n_top=2, n_bot=1)


def floor_row(z):
    """FLOOR row at z, between two authored rows that both models keep and loft straight."""
    for (z0, *a), (z1, *b) in zip(FLOOR, FLOOR[1:]):
        if z0 <= z <= z1:
            f = (z - z0) / (z1 - z0)
            return (z, *(p + f * (q - p) for p, q in zip(a, b)))
    raise ValueError(f'no floor at z = {z}')


floor = soft(shell('floor', FLOOR, floor_half, 1, 'trim-black', far_skip=(0, 5), cap_front=False))
paint_by(floor, lambda c, n: 'dark-grey' if n[1] > 0.8 else None)

# Front fork.
fork = [
    soft(cylinder(f'fork-{s}', (s * 0.07, R, FRONT_AXLE), (s * 0.06, 0.66, 0.50), 0.02, 'chrome',
                  segments=segs(8, 6), caps=False))
    for s in (1, -1)
]


def fender():
    """Front fender following the tyre: a crowned strip whose edges roll under towards the tyre,
    swept round the axle in steps of about 25 degrees. In the near model the leading end thins
    and narrows over three rings into a rolled lip, and the trailing end, inside the apron,
    tapers to a point; the lip stays behind the front of the tyre."""
    if NEAR:
        half = [(0.0, 0.057), (0.04, 0.052), (0.062, 0.038), (0.057, 0.021), (0.0, 0.03)]
    else:
        half = [(0.0, 0.058), (0.06, 0.045), (0.062, 0.027), (0.0, 0.036)]
    section = half + [(-x, d) for x, d in reversed(half[1:-1])]
    a0, sweep = 0.62, 1.9

    def ring(a, f):
        return [(f * x, R + (R + 0.043 + f * (d - 0.043)) * math.sin(a),
                 FRONT_AXLE + (R + 0.043 + f * (d - 0.043)) * math.cos(a)) for x, d in section]
    if FAR:
        return paint_under(skin('fender', [ring(a0 + k * sweep / 4, 1.0) for k in range(5)], PAINT))
    # (angle, scale of the section): the leading lip, then the sweep, then the trailing point.
    lip = [(a0 - 0.035, 0.22), (a0 - 0.012, 0.55), (a0 + 0.03, 0.84)]
    main = [(a0 + 0.1 + k * (sweep - 0.1) / 4, 1.0) for k in range(5)]
    rings = [ring(a, f) for a, f in lip + main[:-1] + [(a0 + sweep, 0.6)]]
    tip = R + 0.045
    rings.append([(0.0, R + tip * math.sin(a0 + sweep + 0.04), FRONT_AXLE + tip * math.cos(a0 + sweep + 0.04))])
    return paint_under(skin('fender', rings, PAINT))


def paint_under(obj):
    """Paints the fender's underside facing the tyre dark."""
    paint_by(obj, lambda c, n: 'trim-black'
             if (c[2] - FRONT_AXLE) * n[2] + (c[1] - R) * n[1] < -0.3 * math.hypot(c[2] - FRONT_AXLE, c[1] - R)
             else None)
    return obj


mudguard = fender()

# Grips, and mirrors on stalks.
grips = pair(soft(cylinder('grip', (0.17, BAR_Y, 0.40), (0.33, BAR_Y, 0.40), 0.02, 'rubber', segments=6,
                           caps=False)))


def mirror_head():
    """Oval mirror head: a domed back, a rim and the glass towards the rider."""
    return revolve('mirror-head', (0.305, 1.13, 0.375), (0, 0, 1),
                   [(-0.007, 0), (-0.01, 0.046), (0.026, 0)], ['glass-light', 'trim-black'], segs(8, 6),
                   scale=(1.2, 0.85))


mirrors = join('mirrors', [
    pair(soft(cylinder('mirror-stalk', (0.21, 1.05, 0.41), (0.295, 1.12, 0.385), 0.009, 'trim-black',
                       segments=6, caps=False))),
    pair(mirror_head()),
])

# Round headlamp on the apron nose, tipped a little up: a chrome bezel standing proud of the nose and
# a domed lens.
HEAD_AXIS = (0, 0.3, 1)
headlamp = revolve('headlamp', (0, 0.762, 0.715), HEAD_AXIS,
                   [(0.0, 0.062), (0.046, 0.053), (0.068, 0)],
                   ['chrome', 'headlamp'], segs(12, 8), cap_start=False)
# Front indicators laid onto the apron's upper corners.
indicator = pair(decal('indicator-front', apron, [
    [((0.12, y, 0.66), (0.85, 0.15, 0.8)), ((0.16, y, 0.61), (0.85, 0.15, 0.8))] for y in (0.875, 0.915)
], 'indicator', offset=0.008, skirt=None))
lamps = [
    headlamp,
    indicator,
    lens('tail-lamp', (0, 0.665, -0.925), (0.16, 0.055), 'tail-lamp', facing='rear', depth=0.04, bevel=0.0),
    pair(panel('indicator-rear', [(0.135, 0.625, -0.927), (0.085, 0.625, -0.927), (0.085, 0.655, -0.927),
                                  (0.135, 0.655, -0.927)], 'indicator')),
]

# Rear hugger with the number plate.
hugger = extrude('hugger', [(-0.86, 0.6), (-0.86, 0.38), (-0.83, 0.38), (-0.80, 0.56), (-0.70, 0.56)], 0.08,
                 'trim-black')
rear_plate = lens('plate-rear', (0, 0.47, -0.868), (0.19, 0.14), 'plate-white', facing='rear', depth=0.012, bevel=0.0)


def floor_sleeve(z, grow, inner):
    """Ring of the drive case round the floorboard's full section at z (the section where the
    floor's rear tip has reached its full width, behind that), grown outwards by `grow` (less
    than 0 to lie inside the floor), with the inner wall at `inner`: vehicle-frame points in the
    order of `even_half`, which has as many points."""
    _, t, b, w = floor_row(max(z, FLOOR[2][0]))
    return [(max(inner, x), y, z)
            for x, y in rounded_half(t + grow, b - grow, w + grow, 0.045 + grow, 0.035 + grow, n_top=2, n_bot=1)]


def drive_case():
    """Engine and drive case on the left of the rear wheel: a domed cover, oval from the side,
    round over the rear pulley, mid-grey with a dark inner wall. Its sections are rounded
    superellipses cut into faces of equal length (`even_half`), so the top and bottom edges roll
    round, and the back end closes in a point, so the cover domes over the pulley with no flat
    end. Its top follows the rear body's underside down towards the floorboard. At the front the
    sections ease into a sleeve a few millimetres proud of the floorboard's own rounded section,
    point for point, over rows spaced so the cover leaves its own shape and meets the floor's
    tangentially; one more ring inside the floor closes it. The cover's front is a smooth shoulder
    that runs into the floorboard along a clean seam round its section, with no point and no
    crossing of the two surfaces. The near model resamples the rows on a spline, cutting the rear
    dome finer."""
    # (z, top, bottom, inner wall x, outer x), back to front, up to where the sleeve starts.
    table = [(-0.738, 0.31, 0.245, 0.055, 0.082), (-0.715, 0.375, 0.19, 0.055, 0.13),
             (-0.66, 0.41, 0.172, 0.055, 0.155), (-0.47, 0.448, 0.168, 0.055, 0.167),
             (-0.32, 0.432, 0.172, 0.055, 0.167)]
    back_tip = (-0.748, 0.278, 0.06)
    seam_z = -0.12
    n = segs(6, 4)
    rows = spline_rows(table, [2, 2, 1, 1], far_skip=(1, 3))
    rings = [[(back_tip[2], back_tip[1], back_tip[0])]]
    for z, top, bot, inner, outer in rows:
        rings.append([(inner + x, y, z) for x, y in even_half(top, bot, outer - inner, n, 2.2, 2.2, mid=0.5)])
    # Ease from the last row into the sleeve: (z, share of the sleeve). In the near model the
    # share follows half a cosine, so the cover leaves its own shape and arrives at the sleeve with
    # no turn. A ring sits where the floor's tip reaches its full width, so the cover stays outside
    # the floor between the rings; the far model's one ring there takes most of the sleeve, so the
    # floor's square lower corner stays inside.
    start = rings[-1]
    stations = segs(((-0.27, 0.25), (FLOOR[2][0], 0.75), (seam_z, 1.0)), ((FLOOR[2][0], 0.85), (seam_z, 1.0)))
    for z, f in stations:
        goal = floor_sleeve(z, 0.006, rows[-1][3])
        rings.append([(p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1]), z) for p, q in zip(start, goal)])
    rings.append(floor_sleeve(seam_z + 0.012, -0.006, rows[-1][3]))
    case = skin('drive-case', rings, 'mid-grey')
    # The cover is one mid-grey shell, so no colour edge draws a polygon outline round its domes;
    # the inner wall against the wheel and the floorboard is dark.
    paint_by(case, lambda c, nrm: 'metal-dark' if nrm[0] < -0.5 else None)
    return soft(case)


engine = drive_case()
exhaust = revolve('muffler', (-0.125, 0.25, -0.33), (-0.012, 0.13, -0.56),
                  [(0.0, 0.03), (0.05, 0.047), (0.50, 0.052), (0.58, 0)],
                  ['dark-grey', 'dark-grey', 'chrome'], segs(8, 6))
shock = [
    soft(cylinder('shock-rod', (0.10, 0.34, -0.66), (0.10, 0.58, -0.56), 0.02, 'chrome', segments=segs(6, 4),
                  caps=False)),
    *detail([cylinder('shock-spring', (0.10, 0.39, -0.64), (0.10, 0.53, -0.58), 0.03, 'accent-yellow', segments=6,
                      caps=False)]),
]
RAIL_SEGMENTS = 4
rail = [
    cylinder('rail-side', (0.16, 0.73, -0.55), (0.14, 0.76, -0.86), 0.014, 'chrome', segments=RAIL_SEGMENTS, caps=False),
    cylinder('rail-side-r', (-0.16, 0.73, -0.55), (-0.14, 0.76, -0.86), 0.014, 'chrome', segments=RAIL_SEGMENTS,
             caps=False),
    cylinder('rail-back', (0.145, 0.76, -0.86), (-0.145, 0.76, -0.86), 0.014, 'chrome', segments=RAIL_SEGMENTS,
             caps=False),
]

# Triangles per part, printed so the budget can be steered towards the painted shells.
PARTS = {'rear': rear, 'seat': seat, 'apron': apron, 'leg-shield': leg_shield, 'pocket': pocket, 'cowl': cowl,
         'floor': floor, 'fork': fork, 'fender': mudguard, 'grips': grips, 'mirrors': mirrors, 'lamps': lamps,
         'hugger': hugger, 'plate': rear_plate, 'engine': engine, 'exhaust': exhaust, 'shock': shock, 'rail': rail}


def tris(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


for label, part in PARTS.items():
    objs = [o for o in (part if isinstance(part, list) else [part]) if o is not None]
    print(f'{KEY} part {label}: {sum(tris(o) for o in objs)} triangles')

body = finish_body([rear, seat, apron, leg_shield, pocket, cowl, floor, *fork, mudguard, grips, mirrors, *lamps,
                    hugger, rear_plate, engine, exhaust, *shock, *rail],
                   curved=[rear, seat, apron, leg_shield, cowl, floor, mudguard, engine])
wheels = {
    'wheel-front': soften_tyre(wheel('wf', 'bike-small', (0, R, FRONT_AXLE))),
    'wheel-back': soften_tyre(wheel('wb', 'bike-small', (0, R, REAR_AXLE))),
}


def seat_height(z):
    """Top of the seat on the centre line at z, from the authored seat table, so the near and far
    models put the anchors at the same height."""
    for (z0, t0, _, _), (z1, t1, _, _) in zip(SEAT, SEAT[1:]):
        if z0 <= z <= z1:
            return t0 + (t1 - t0) * (z - z0) / (z1 - z0)
    raise ValueError(f'no seat at z = {z}')


# The hip joint sits 1 cm above the seat surface, as on the procedural scooter.
seat_y = round(seat_height(RIDER_Z) + 0.01, 3)
pillion_y = round(seat_height(PILLION_Z) + 0.01, 3)
anchors = {'seat': anchor('seat', (0, seat_y, RIDER_Z)), 'pillion': anchor('pillion', (0, pillion_y, PILLION_Z))}
dx, dz = recentre([body, *wheels.values(), *anchors.values()])
print(f'{KEY}: seat [{RIDER_Z + dz:.3f}, {seat_y}], pillion [{PILLION_Z + dz:.3f}, {pillion_y}], shift z {dz:.4f}')
export_model(KEY, body, wheels, anchors)
