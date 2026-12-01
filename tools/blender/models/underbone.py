# SPDX-License-Identifier: GPL-2.0-or-later
"""Underbone (xe số): the four-speed step-through moped of Vietnamese streets, with an exposed
engine slung under a low backbone, a small leg shield, a long flat seat and large spoked wheels.

Every painted panel is a loft of rounded cross sections: the front cover (head tube shroud and leg
shield, running down into the low backbone tunnel), the handlebar cowl with the headlamp in its
nose, the rear body (side covers and tail under the seat) and the long seat. Each section is a
rounded box from a few numbers, so the near model resamples the same cage into a smooth surface
and the far model keeps the cage. The front cover has wide top corners and a bottom corner of
three faces, so it reads round from every side, and the cowl's back closes in a dome. The
horizontal engine hangs under the tunnel: a crankcase with a rounded side outline and edges rolled
round, a barrel with square cooling fins with cut corners, and side covers whose rim rolls over
into a shallow dome. The rear hugger and the number plate have rolled rims, and faces hidden by
other parts (the cushion's base, undersides over the crankcase) are left out of the near model.
Round parts (headlamp, lamps, mirror heads, muffler) are surfaces of revolution, the muffler's heat
shield a curved shell wrapped round it, and the front
mudguard a crowned strip with rolled edges swept round the tyre, thinning at its leading end into
a rolled lip. Tubes and stalks shade round, and the curved shells take plain smooth normals while
small flat parts keep face-weighted ones (`finish_body`).
The rider's `seat` and the passenger's `pillion` anchors sit on the authored seat profile, so both
detail levels put them at the same height.
"""

import math
import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mathutils import Vector  # noqa: E402

from lib.core import (  # noqa: E402
    CELL_ATTR, FAR, V, VF, cell_index, detail, fill_cell, model_spec, new_bmesh, new_object, paint_by, reset_scene,
    wheel_spec,
)
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    _catmull_rom, anchor, box, cylinder, extrude, finish, join, loft, mirror_ring, pair, recentre,
    wheel,
)

KEY = 'underbone'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']

FRONT_AXLE = 0.63
REAR_AXLE = -0.60
PAINT = 'paint-blue'
# Hip points of the rider and the passenger along the seat (z); heights come from the seat table.
RIDER_Z = -0.31
PILLION_Z = -0.74
# Top of the fork, under the handlebar cowl.
HEAD = (0.47, 0.90)
NEAR = not FAR


def segs(near, far):
    """A count for the near model and a lighter one for the far model."""
    return near if NEAR else far


def rounded_half(top, bot, w, rt, rb, crown=0.0, n_top=6, n_bot=1):
    """Left half of a rounded-box cross section, top centre to bottom centre: a crowned top, a top
    corner of radius `rt` cut into `n_top` faces, a straight side and a bottom corner of radius
    `rb` cut into `n_bot` faces (one face is a chamfer; 0 for a square corner where it is hidden).
    The far model cuts the top corner once and leaves the bottom corner square."""
    n_top = segs(n_top, 1)
    h = top - bot
    rt = min(rt, 0.9 * w, 0.6 * h)
    rb = min(rb, 0.9 * w, 0.35 * h)
    cxt, cyt = w - rt, top - rt
    pts = [(0.0, top + crown)]
    for k in range(n_top + 1):
        a = 0.5 * math.pi * k / n_top
        pts.append((cxt + rt * math.sin(a), cyt + rt * math.cos(a)))
    if FAR or rb <= 0:
        return pts + [(w, bot), (0.0, bot)]
    for k in range(n_bot + 1):
        a = 0.5 * math.pi * k / n_bot
        pts.append((w - rb + rb * math.cos(a), bot + rb - rb * math.sin(a)))
    return pts + [(0.0, bot)]


def cushion_half(top, base, w, n=4):
    """Left half of a seat cushion section, top centre to bottom centre: a domed top that rolls
    over into a full side (a superellipse quarter from the top centre down to the widest point,
    a third of the way up), then tucks in to the base. The far model cuts the roll twice."""
    n = segs(n, 2)
    mid = base + 0.33 * (top - base)
    pts = []
    for k in range(n + 1):
        a = 0.5 * math.pi * k / n
        pts.append((w * math.sin(a) ** 0.62, mid + (top - mid) * math.cos(a) ** 0.75))
    return pts + [(0.93 * w, base), (0.0, base)]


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
ROUND_ATTR = 'round'


def soft(obj, faces=None):
    """Marks a part to shade round after `finish` (see `soften`): a thin tube, stalk or grip round
    its girth whatever the count of its faces, a bevelled block round its edges. `faces(polygon)`
    picks the faces to mark (default all). Returns it."""
    attr = obj.data.attributes.get(SOFT_ATTR) or obj.data.attributes.new(SOFT_ATTR, 'BOOLEAN', 'FACE')
    for poly, item in zip(obj.data.polygons, attr.data):
        item.value = item.value or faces is None or faces(poly)
    return obj


def rounded(obj, faces=None):
    """Marks a thin round part to shade round across every edge between its marked faces, at any
    angle (see `soften`): a bar of four or five faces round its girth turns more than the `soft`
    limit at each edge. `faces(polygon)` picks the faces (default all); a flat end left unmarked
    keeps its rim. Returns it."""
    attr = obj.data.attributes.new(ROUND_ATTR, 'BOOLEAN', 'FACE')
    for poly, item in zip(obj.data.polygons, attr.data):
        item.value = faces is None or faces(poly)
    return obj


def soften(body):
    """After `finish`: clears the sharp mark on edges between two faces of a part marked `soft`
    that turn by less than 65 degrees, so a tube shades round while its ends stay hard, and on
    every edge between two faces marked `rounded`. Removes the marks."""
    mesh = body.data
    sharp = mesh.attributes.get('sharp_edge')
    for name, limit in ((SOFT_ATTR, math.radians(65)), (ROUND_ATTR, math.pi)):
        marks = mesh.attributes.get(name)
        if marks is None:
            continue
        if sharp is not None:
            faces_of = {}
            for poly in mesh.polygons:
                if marks.data[poly.index].value:
                    for key in poly.edge_keys:
                        faces_of.setdefault(key, []).append(poly.normal)
            for edge in mesh.edges:
                around = faces_of.get(edge.key, [])
                if len(around) == 2 and around[0].angle(around[1], 0.0) <= limit:
                    sharp.data[edge.index].value = False
        mesh.attributes.remove(mesh.attributes[name])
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


def tube(name, a, b, radius, cell, near=8, far=6, caps=False, radius_b=None):
    """A round bar from `a` to `b`, lighter in the far model, shading round round its girth
    whatever the count of its faces, its capped ends kept flat (see `rounded`)."""
    obj = cylinder(name, a, b, radius, cell, segments=segs(near, far), caps=caps, radius_b=radius_b)
    axis = (V(*b) - V(*a)).normalized()
    return rounded(obj, lambda poly: abs(poly.normal.dot(axis)) < 0.7)


def rod(name, a, b, radius, cell, segments, start_cap=True, dome=True):
    """Thin round bar from `a` to `b` that rounds off into a domed tip at `b` (a short blunt cone
    on a bar too thin for the dome to show, without `dome`); its start is capped flat, or left open
    where it is buried in another part. It shades round all over, its flat start cap kept (see
    `rounded`)."""
    a, b = Vector(a), Vector(b)
    length, r = (b - a).length, radius
    tip = [(length - 1.3 * r, r), (length - 0.4 * r, 0.72 * r)] if dome else [(length - r, r)]
    profile = [(0.0, r), *tip, (length, 0)]
    obj = revolve(name, tuple(a), tuple(b - a), profile, [cell] * (len(profile) - 1), segments,
                  cap_start=start_cap)
    return rounded(obj, lambda poly: len(poly.vertices) <= 4)


def bent_tube(name, points, radius, cell, segments):
    """Round bar along a path of vehicle-frame points, a ring at each point square to the path,
    widened at a bend so the bar keeps its girth; the ends are capped. It shades round all over,
    its end caps kept flat (see `rounded`)."""
    pts = [Vector(p) for p in points]
    dirs = [(q - p).normalized() for p, q in zip(pts, pts[1:])]
    tangents = [dirs[0]] + [(d0 + d1).normalized() for d0, d1 in zip(dirs, dirs[1:])] + [dirs[-1]]
    up = Vector((0, 1, 0))
    u = (up - tangents[0] * up.dot(tangents[0])).normalized()
    rings = []
    for k, (p, t) in enumerate(zip(pts, tangents)):
        if k:
            u = tangents[k - 1].rotation_difference(t) @ u
        v = t.cross(u)
        widen = 1.0 if k in (0, len(pts) - 1) else 1 / max(0.5, dirs[k - 1].dot(t))
        rings.append([tuple(p + (u * math.cos(2 * math.pi * i / segments)
                                 + v * math.sin(2 * math.pi * i / segments)) * radius * widen)
                      for i in range(segments)])
    obj = skin(name, rings, cell)
    return rounded(obj, lambda poly: len(poly.vertices) == 4)


def drop_inside(obj, other):
    """Deletes the faces of a part that lie wholly inside the closed part `other`: every corner of
    the face is at least 1 mm inside, seen along all six axis directions. Returns the part."""
    dirs = [Vector(d) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]

    def inside(co):
        for d in dirs:
            hit, loc, normal, _ = other.ray_cast(co, d)
            if not hit or normal.dot(d) <= 0 or (loc - co).length < 0.001:
                return False
        return True
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    gone = [f for f in bm.faces if all(inside(v.co) for v in f.verts)]
    bmesh.ops.delete(bm, geom=gone, context='FACES')
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def drop_faces(obj, rule):
    """Deletes the faces of a part hidden inside another one: `rule((x, y, z), (nx, ny, nz))` gets
    the face centre and normal in the vehicle frame and returns True for a face to delete."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    gone = [f for f in bm.faces if rule(VF(f.calc_center_median()), VF(f.normal))]
    bmesh.ops.delete(bm, geom=gone, context='FACES')
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def rounded_plate(name, outline, x0, x1, cell, edge, steps=1):
    """Flat part across x from `x0` to `x1` whose side outline `outline` ((z, y) points, closed) has
    every rim edge rolled round in a quarter circle of radius `edge` cut into `steps` faces: the
    outline drawn in on each face, then widening out to the full outline round the rim. It shades
    round (see `soft`), and its extremes are those of the outline."""
    cz = sum(z for z, _ in outline) / len(outline)
    cy = sum(y for _, y in outline) / len(outline)
    n = len(outline)

    def inset(i, d):
        """Outline point i moved `d` inwards, so each edge of the outline moves in by `d`."""
        (za, ya), (zb, yb), (zc, yc) = outline[i - 1], outline[i], outline[(i + 1) % n]
        e1 = Vector((zb - za, yb - ya)).normalized()
        e2 = Vector((zc - zb, yc - yb)).normalized()
        n1, n2 = Vector((-e1.y, e1.x)), Vector((-e2.y, e2.x))
        bis = (n1 + n2).normalized()
        if bis.dot(Vector((cz - zb, cy - yb))) < 0:
            bis = -bis
        scale = d / max(0.35, abs(bis.dot(n1)))
        return (zb + bis.x * scale, yb + bis.y * scale)
    roll = []
    for k in range(steps + 1):
        a = 0.5 * math.pi * k / steps
        roll.append((edge * (1 - math.sin(a)), edge * (1 - math.cos(a))))
    rings = []
    for x, toward, order in ((x0, math.copysign(1, x1 - x0), roll), (x1, math.copysign(1, x0 - x1), roll[::-1])):
        for d, off in order:
            rings.append([(x + toward * off, y, z) for z, y in (inset(i, d) if d > 1e-9 else outline[i]
                                                                  for i in range(n))])
    return soft(skin(name, rings, cell))


def rear_plate_part(name, at, size, depth, cell='plate-white', edge=0.004):
    """Blank number plate facing the rear, centred on `at`, `size` (width, height): its rear face
    is drawn in by `edge` and rolls out to the full outline, so its rim reads round (see `soft`)."""
    x, y, z = at
    w, h = size[0] / 2, size[1] / 2
    back = z - depth / 2
    rings = []
    for dz, d in ((0.0, edge), (edge, 0.0), (depth, 0.0)):
        rings.append([(x + sx * (w - d), y + sy * (h - d), back + dz)
                      for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
    return soft(skin(name, rings, cell))


def fin(name, at, w, h, corner, cell):
    """Thin square cooling fin across the barrel, `w` by `h` with its corners cut off by `corner`;
    it shades round its rim (see `soft`), so the cut corners read round."""
    x0, y0, z0 = at
    hw, hh = w / 2, h / 2
    pts = []
    for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        # Each corner, anticlockwise: the end of the side edge, then the start of the top or bottom.
        corner_pts = [(x0 + sx * hw, y0 + sy * (hh - corner)), (x0 + sx * (hw - corner), y0 + sy * hh)]
        pts.extend(corner_pts if sx * sy > 0 else corner_pts[::-1])
    rings = [[(x, y, z0 + dz) for x, y in pts] for dz in (-0.006, 0.006)]
    return soft(skin(name, rings, cell))


# Front cover, back (the backbone tunnel) to the nose: (z, top, bottom, half width, top corner
# radius). Its back rises into the leg shield, slanted so the rider's knees clear it; its front
# wraps the head tube under the cowl. Wide top corners and a bottom corner cut into three faces
# keep every edge of it round.
FRONT = [(-0.02, 0.47, 0.41, 0.075, 0.035), (0.14, 0.565, 0.40, 0.10, 0.055),
         (0.22, 0.665, 0.408, 0.128, 0.07), (0.30, 0.78, 0.435, 0.15, 0.085), (0.37, 0.89, 0.483, 0.165, 0.09),
         (0.42, 0.955, 0.54, 0.17, 0.09), (0.50, 0.95, 0.66, 0.14, 0.08), (0.555, 0.90, 0.79, 0.07, 0.04)]
FRONT_HALF = len(rounded_half(1.0, 0.0, 0.5, 0.1, 0.035, n_top=4, n_bot=2))


def front_cell(_i, j):
    """The faces each side of the bottom centre line (two in the near model, one in the far one)
    are black, so the underside ends on a line along the cover instead of following the
    shading."""
    return 'trim-black' if abs(j - (FRONT_HALF - 1) + 0.5) < segs(2, 1) else PAINT


front = shell('front-cover', FRONT,
              lambda z, t, b, w, rt: rounded_half(t, b, w, rt, 0.035, crown=0.004, n_top=4, n_bot=2),
              1, cell=front_cell, cap_cell=PAINT, far_skip=(2, 4), cap_back=False)
# Its bottom corner has two faces; it shades round there (see `soft`), its nose cap stays an edge.
soft(front)


def front_width(z):
    """Half width of the front cover at z, from its table."""
    for (z0, *_, w0, _), (z1, *_, w1, _) in zip(FRONT, FRONT[1:]):
        if z0 <= z <= z1:
            return w0 + (w1 - w0) * (z - z0) / (z1 - z0)
    return FRONT[0][3] if z < FRONT[0][0] else FRONT[-1][3]


# The inner face of the leg shield (towards the rider) is a dark panel inside a band of paint
# round its edge, the underside black.
paint_by(front, lambda c, n: 'dark-grey' if n[2] < -0.3 and n[1] > 0.1 and c[1] > 0.55
         and abs(c[0]) < 0.62 * front_width(c[2]) else None)

# Handlebar cowl with the headlamp in its nose and the speedometer on its back: (z, top, bottom,
# half width). Its back closes in a rounded dome, not a flat face.
COWL = [(0.335, 0.99, 0.962, 0.035), (0.37, 1.02, 0.94, 0.10),
        (0.45, 1.067, 0.925, 0.15), (0.55, 1.06, 0.925, 0.148), (0.675, 1.025, 0.94, 0.11),
        (0.69, 1.005, 0.95, 0.075)]
cowl = shell('cowl', COWL, lambda z, t, b, w: rounded_half(t, b, w, 0.04, 0.018, crown=0.004, n_top=3),
             1, far_skip=(0,))
paint_by(cowl, lambda c, n: 'trim-black' if n[1] < -0.5 else ('glass-light' if n[1] > 0.6 and n[2] < -0.15
                                                                and c[2] < 0.43 else None))

# Rear body: side covers and the tail under the seat, back to front.
REAR = [(-0.965, 0.745, 0.665, 0.05, 0.025), (-0.945, 0.77, 0.632, 0.088, 0.04), (-0.90, 0.782, 0.60, 0.112, 0.05),
        (-0.80, 0.785, 0.585, 0.125, 0.055), (-0.30, 0.755, 0.47, 0.13, 0.055), (-0.10, 0.735, 0.42, 0.115, 0.05),
        (0.03, 0.63, 0.40, 0.08, 0.035), (0.07, 0.55, 0.405, 0.05, 0.025)]
rear = shell('rear-body', REAR, lambda z, t, b, w, rt: rounded_half(t, b, w, rt, 0, crown=0.003, n_top=4),
             1, far_skip=(1, 7))
paint_by(rear, lambda c, n: 'trim-black' if n[1] < -0.45 else None)

# Long flat seat with a slight rise for the passenger: (z, top, base, half width), with a low row
# at each end so the cushion domes over its ends. The anchors are measured on this table.
SEAT = [(-0.912, 0.775, 0.745, 0.045), (-0.90, 0.80, 0.745, 0.08), (-0.865, 0.835, 0.745, 0.12),
        (-0.50, 0.85, 0.74, 0.138), (-0.30, 0.833, 0.725, 0.133),
        (-0.10, 0.815, 0.715, 0.125), (-0.03, 0.775, 0.70, 0.075), (-0.015, 0.745, 0.70, 0.04)]
seat = shell('seat', SEAT, lambda z, t, b, w: cushion_half(t, b, w, n=3), 1, 'seat-black', far_skip=(0, 4, 7))
# The cushion sits down inside the rear body, so the near model leaves out its hidden flat base, the
# rear body's crown inside the cushion, and the undersides of the rear body and the front cover
# where they lie on or just over the wider crankcase, which hides them from below.
if NEAR:
    drop_faces(seat, lambda c, n: n[1] < -0.9)
    drop_faces(rear, lambda c, n: n[1] < -0.8 and -0.27 < c[2] < 0.07)
    drop_faces(front, lambda c, n: n[1] < -0.8 and c[2] < 0.12)
    # The front cover's top inside the cowl, and the cowl's underside inside the front cover.
    drop_faces(front, lambda c, n: n[1] > 0.5 and c[1] > 0.935 and abs(c[0]) < 0.10 and 0.44 < c[2] < 0.53)
    drop_faces(cowl, lambda c, n: n[1] < -0.5 and abs(c[0]) < 0.10 and 0.44 < c[2] < 0.52)
    drop_faces(rear, lambda c, n: n[1] > 0.6 and abs(c[0]) < 0.105 and -0.87 < c[2] < -0.11)
# A piping line round the cushion's edge.
paint_by(seat, lambda c, n: 'dark-grey' if abs(n[1]) < 0.25 and c[1] < 0.75 else None)

# Front fork: chrome stanchions into dark sleeves under the cowl.
fork = [
    join(f'fork-{s}', [
        tube(f'fork-leg-{s}', (s * 0.066, R - 0.03, FRONT_AXLE), (s * 0.06, 0.62, 0.545), 0.021, 'chrome', far=4),
        tube(f'fork-sleeve-{s}', (s * 0.06, 0.62, 0.545), (s * 0.055, HEAD[1], HEAD[0]), 0.027, 'trim-black',
             far=4),
    ])
    for s in (1, -1)
]


def fender():
    """Front mudguard following the tyre: a crowned strip whose edges roll under towards the tyre,
    swept round the axle from ahead of the fork to behind it in steps of about 25 degrees. In the
    near model the leading end thins and narrows over three rings into a rolled lip and the
    trailing end tapers to a point; the lip stays behind the front of the tyre at both detail
    levels."""
    if NEAR:
        # The underside facing the tyre is one face across, from rolled edge to rolled edge.
        half = [(0.0, 0.052), (0.034, 0.047), (0.054, 0.033), (0.05, 0.019)]
        section = half + [(-x, d) for x, d in reversed(half[1:])]
    else:
        half = [(0.0, 0.052), (0.052, 0.04), (0.054, 0.024), (0.0, 0.032)]
        section = half + [(-x, d) for x, d in reversed(half[1:-1])]
    a0, sweep = 0.6, 1.85

    def ring(a, f):
        return [(f * x, R + (R + 0.04 + f * (d - 0.04)) * math.sin(a),
                 FRONT_AXLE + (R + 0.04 + f * (d - 0.04)) * math.cos(a)) for x, d in section]
    if FAR:
        rings = [ring(a0 + k * sweep / 4, 1.0) for k in range(5)]
    else:
        # (angle, scale of the section): the leading lip, then the sweep, then the trailing point.
        lip = [(a0 - 0.035, 0.22), (a0 - 0.012, 0.55), (a0 + 0.03, 0.84)]
        main = [(a0 + 0.1 + k * (sweep - 0.1) / 4, 1.0) for k in range(5)]
        rings = [ring(a, f) for a, f in lip + main[:-1] + [(a0 + sweep, 0.6)]]
        tip = R + 0.042
        rings.append([(0.0, R + tip * math.sin(a0 + sweep + 0.04), FRONT_AXLE + tip * math.cos(a0 + sweep + 0.04))])
    obj = skin('mudguard', rings, PAINT)
    # Dark underside facing the tyre.
    paint_by(obj, lambda c, n: 'trim-black'
             if (c[2] - FRONT_AXLE) * n[2] + (c[1] - R) * n[1] < -0.3 * math.hypot(c[2] - FRONT_AXLE, c[1] - R)
             else None)
    return obj


mudguard = fender()
if NEAR:
    # Its trailing point runs up inside the front cover.
    drop_inside(mudguard, front)

# Engine: a rounded crankcase under the tunnel, the barrel pointing forward with square cooling
# fins and its head, domed covers on both sides (magneto on the left, clutch on the right), the
# kick and gear levers.
# The crankcase is a slab with a rounded side outline and edges rolled round in two bevel segments,
# which shade round with the flat sides (see `soft`).
CRANKCASE = segs([(0.02, 0.432), (-0.225, 0.417), (-0.272, 0.375), (-0.29, 0.30), (-0.262, 0.225),
                  (-0.205, 0.186), (0.03, 0.166), (0.095, 0.178), (0.118, 0.215), (0.122, 0.29),
                  (0.115, 0.36), (0.08, 0.415)],
                 [(-0.25, 0.42), (-0.29, 0.30), (-0.22, 0.19), (0.02, 0.165), (0.12, 0.20), (0.12, 0.36),
                  (0.02, 0.43)])
crankcase = (rounded_plate('crankcase', CRANKCASE, 0.10, -0.10, 'metal-dark', 0.026, steps=2) if NEAR
             else soft(extrude('crankcase', CRANKCASE, 0.20, 'metal-dark')))
BARREL_A, BARREL_B = Vector((0, 0.31, 0.08)), Vector((0, 0.335, 0.27))
BARREL_LEN = (BARREL_B - BARREL_A).length
barrel = revolve('engine-barrel', tuple(BARREL_A), tuple(BARREL_B - BARREL_A),
                 [(0.0, 0.068), (BARREL_LEN, 0.068)], ['mid-grey'], segs(8, 6), cap_start=False)
if NEAR:
    # Its end lies against the head's back face.
    drop_faces(barrel, lambda c, n: n[2] > 0.9)
# Square cooling fins round the barrel, as on the real air-cooled engine, with rounded corners.
fins = detail([fin(f'fin-{k}', tuple(BARREL_A + (BARREL_B - BARREL_A) * t), 0.17, 0.165, 0.03, 'mid-grey')
               for k, t in enumerate((0.48, 0.78))])
head = soft(box('engine-head', (0.15, 0.14, 0.06), (0, 0.338, 0.30), 'metal-dark', bevel=segs(0.02, 0), segments=1))


def side_cover(name, centre, direction, radius, cell, segments):
    """Domed engine side cover facing `direction` along x: a short rim rolling over into a shallow
    dome, with no turn sharp enough to shade as an edge, and enough segments round it that its
    outline reads as a circle up close."""
    profile = segs([(0.0, radius), (0.016, radius * 0.86), (0.031, 0)],
                   [(0.0, radius), (0.025, radius * 0.75), (0.03, 0)])
    return soft(revolve(name, centre, (direction, 0, 0), profile, [cell] * (len(profile) - 1),
                        segs(segments, 6), cap_start=False))


# The clutch cover sits high enough on the crankcase for the exhaust to pass under it.
magneto = side_cover('magneto-cover', (0.10, 0.28, -0.13), 1, 0.10, 'mid-grey', 24)
clutch = side_cover('clutch-cover', (-0.10, 0.325, -0.03), -1, 0.08, 'light-grey', 28)
# The levers rise out of the crankcase's side, their buried ends open, and round off into domed
# tips; the gear lever passes over the foot peg.
levers = detail(lambda: join('engine-levers', [
    rod('kick-lever', (-0.095, 0.36, -0.18), (-0.15, 0.48, -0.30), 0.012, 'trim-black', 5, start_cap=False, dome=False),
    rod('gear-lever', (0.095, 0.30, -0.02), (0.16, 0.31, 0.12), 0.01, 'trim-black', 5, start_cap=False, dome=False),
]))

# Rider foot peg bar and the passenger's pegs. In the near model the bar is a peg each side out of
# the crankcase, and every peg rounds off into a blunt tip.
pegs = [
    *([rod(f'peg-front-{s}', (s * 0.09, 0.27, 0.05), (s * 0.21, 0.27, 0.05), 0.017, 'rubber', 5, start_cap=False,
           dome=False) for s in (1, -1)] if NEAR
      else [tube('peg-front', (0.21, 0.27, 0.05), (-0.21, 0.27, 0.05), 0.017, 'rubber', near=5, far=4)]),
    pair(rod('peg-rear', (0.13, 0.33, -0.42), (0.22, 0.33, -0.43), 0.015, 'rubber', 4, dome=False) if NEAR
         else tube('peg-rear', (0.13, 0.33, -0.42), (0.22, 0.33, -0.43), 0.015, 'rubber', near=4, far=4)),
]

# Swing arm on the right; the chain guard covers the left one, its front end tucked under the
# magneto cover. Twin tapered rear shocks.
swingarm = tube('swingarm', (-0.085, 0.29, -0.08), (-0.075, R, REAR_AXLE), 0.022, 'dark-grey', near=6)
chain_guard = extrude('chain-guard', [(-0.12, 0.36), (-0.62, 0.36), (-0.68, 0.32), (-0.62, 0.26), (-0.12, 0.26)],
                      0.025, 'trim-black', x=0.095)
shocks = pair(tube('shock', (0.10, 0.32, -0.57), (0.115, 0.62, -0.49), 0.024, 'chrome', near=6, radius_b=0.018))

# Exhaust on the right: down pipe from under the head, passing below the clutch cover, and a long
# tapered chrome muffler with a black heat shield wrapped round its outer side.
header = tube('exhaust-header', (-0.03, 0.25, 0.30), (-0.13, 0.20, -0.25), 0.022, 'dark-grey', near=6)
MUFFLER_A, MUFFLER_B = Vector((-0.13, 0.22, -0.24)), Vector((-0.15, 0.36, -0.86))
MUFFLER_LEN = (MUFFLER_B - MUFFLER_A).length
# The near muffler's black tail rolls round a shoulder into a broad, slightly domed end that shades
# round with it (see `soft`), not a cone.
MUFFLER = segs([(0.0, 0.028), (0.07, 0.044), (0.57, 0.052), (0.603, 0.049), (MUFFLER_LEN, 0.034),
                (MUFFLER_LEN + 0.005, 0)],
               [(0.0, 0.03), (0.08, 0.046), (0.59, 0.05), (MUFFLER_LEN, 0.024)])
muffler = revolve('muffler', tuple(MUFFLER_A), tuple(MUFFLER_B - MUFFLER_A), MUFFLER,
                  segs(['chrome', 'chrome'] + ['trim-black'] * 3, ['chrome', 'chrome', 'trim-black']),
                  segs(12, 6))
if NEAR:
    soft(muffler)


def wrap(name, a, b, profile, toward, spread, stations, cell, n=7):
    """Curved shell wrapped round the outer side of a round part about the axis from `a` to `b`
    (its radius along the axis from `profile`, as given to `revolve`), centred on the direction
    `toward` and `spread` radians either way. `stations` lists (distance along the axis, lift off
    the surface); the side edges sit 3 mm off the surface, as low as the end stations, so the
    shell rolls down onto the part with no raised edge and never touches it. One-sided, facing
    out."""
    a, b = Vector(a), Vector(b)
    edge = 0.003
    ax = (b - a).normalized()
    u = Vector((1, 0, 0)) if abs(ax.x) < 0.9 else Vector((0, 1, 0))
    u = (u - ax * u.dot(ax)).normalized()
    v = ax.cross(u)
    t = Vector(toward)
    centre = math.atan2(t.dot(v), t.dot(u))

    def radius(along):
        for (a0, r0), (a1, r1) in zip(profile, profile[1:]):
            if a0 <= along <= a1:
                return r0 + (r1 - r0) * (along - a0) / (a1 - a0)
        raise ValueError(f'{name}: {along} is off the part')
    bm = new_bmesh()
    rows = []
    for along, lift in stations:
        row = []
        for k in range(n):
            f = 2 * k / (n - 1) - 1
            ang = centre + spread * f
            rr = radius(along) + edge + (lift - edge) * (1 - f ** 4)
            row.append(bm.verts.new(V(*(a + ax * along + (u * math.cos(ang) + v * math.sin(ang)) * rr))))
        rows.append(row)
    for r0, r1 in zip(rows, rows[1:]):
        for k in range(n - 1):
            face = bm.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
            face.normal_update()
            mid = face.calc_center_median()
            out = VF(mid)
            along = (Vector(out) - a).dot(ax)
            radial = Vector(out) - a - ax * along
            if Vector(VF(face.normal)).dot(radial) < 0:
                face.normal_flip()
    fill_cell(bm, bm.faces, cell)
    return soft(new_object(name, bm))


shield = detail(lambda: wrap('heat-shield', MUFFLER_A, MUFFLER_B, MUFFLER, (-1, 0.15, 0), 1.2,
                             [(0.08, 0.003), (0.13, 0.008), (0.40, 0.008), (0.45, 0.003)], 'trim-black'))

# Handlebar: grips out of the cowl, the brake and clutch levers ahead of them, mirrors on stalks.
BAR_Y, BAR_Z = 1.0, 0.47
grips = pair(tube('grip', (0.17, BAR_Y, BAR_Z), (0.315, BAR_Y, BAR_Z - 0.02), 0.02, 'rubber', near=6, far=4))
bar_levers = detail(lambda: pair(rod('bar-lever', (0.17, BAR_Y + 0.012, BAR_Z + 0.04),
                                     (0.30, BAR_Y + 0.008, BAR_Z + 0.03), 0.007, 'mid-grey', 5, dome=False)))


def mirror_head():
    """Oval mirror head: a domed back, a rim and the glass towards the rider. It shades with plain
    smooth normals (see `finish_body`), so the back reads as a dome."""
    return revolve('mirror-head', (0.295, 1.063, 0.44), (0, 0, 1),
                   [(-0.008, 0), (-0.01, 0.046), (0.024, 0)], ['glass-light', 'trim-black'], segs(10, 6),
                   scale=(1.2, 0.85))


mirrors = join('mirrors', [
    pair(tube('mirror-stalk', (0.20, 1.04, 0.47), (0.282, 1.06, 0.445), 0.009, 'chrome', near=5, far=4)),
    pair(mirror_head()),
])


def bulb(name, at, facing, size, cell, segments=8):
    """Small round lamp, a domed lens facing (0, 0, +-1). It shades round across the dome (see
    `soft` and `finish_body`)."""
    return soft(revolve(name, at, (0, 0, facing),
                        segs([(-0.01, size), (0.006, size * 0.86), (0.02, 0)], [(-0.01, size), (0.02, 0)]),
                        segs([cell, cell], [cell]), segs(segments, 5), scale=(1.25, 0.8), cap_start=False))


# Lamps: a wide oval headlamp in the cowl nose, indicators on the cowl corners, the tail lamp in
# the tail tip and rear indicators on short stalks beside it.
indicators = [pair(bulb('indicator-front', (0.15, 0.985, 0.612), 1, 0.024, 'indicator')),
              pair(bulb('indicator-rear', (0.125, 0.70, -0.935), -1, 0.022, 'indicator', segments=7))]
lamps = [
    *indicators,
    revolve('headlamp', (0, 0.985, 0.685), (0, 0, 1),
            segs([(0.0, 0.06), (0.01, 0.055), (0.024, 0)], [(0.0, 0.06), (0.024, 0)]),
            segs(['chrome', 'headlamp'], ['headlamp']), segs(12, 8), scale=(1.15, 0.55), cap_start=False),
    revolve('tail-lamp', (0, 0.712, -0.958), (0, 0, -1),
            segs([(0.0, 0.03), (0.012, 0.027), (0.024, 0)], [(0.0, 0.03), (0.024, 0)]),
            ['tail-lamp', 'tail-lamp'], segs(10, 6), scale=(2.2, 1.0), cap_start=False),
    pair(tube('indicator-stalk', (0.06, 0.70, -0.925), (0.12, 0.70, -0.932), 0.008, 'trim-black', near=3,
              far=4)),
]

# Rear hugger with rolled edges and the number plate under the tail, and a chrome grab rail round the
# pillion, one round bar whose back corners bend round in the near model.
HUGGER = [(-0.93, 0.66), (-0.93, 0.46), (-0.90, 0.46), (-0.86, 0.6), (-0.76, 0.6)]
hugger = (rounded_plate('hugger', HUGGER, 0.0375, -0.0375, 'trim-black', 0.008) if NEAR
          else extrude('hugger', HUGGER, 0.075, 'trim-black'))
rear_plate = rear_plate_part('plate-rear', (0, 0.53, -0.938), (0.19, 0.13), 0.012)
RAIL = [(0.14, 0.77, -0.52), (0.13, 0.80, -0.82), (0.10, 0.80, -0.85)]
rail = ([bent_tube('rail', RAIL + [(-x, y, z) for x, y, z in reversed(RAIL)], 0.013, 'chrome', 5)] if NEAR else [
    tube('rail-side', (0.14, 0.77, -0.52), (0.13, 0.80, -0.85), 0.013, 'chrome', near=4, far=4),
    tube('rail-side-r', (-0.14, 0.77, -0.52), (-0.13, 0.80, -0.85), 0.013, 'chrome', near=4, far=4),
])

# Triangles per part, printed so the budget can be steered towards the painted shells.
PARTS = {'front': front, 'cowl': cowl, 'rear': rear, 'seat': seat, 'fork': fork, 'mudguard': mudguard,
         'crankcase': crankcase, 'barrel': barrel, 'fins': fins, 'head': head, 'covers': [magneto, clutch],
         'levers': levers, 'pegs': pegs, 'swingarm': swingarm, 'chain-guard': chain_guard, 'shocks': shocks,
         'header': header, 'muffler': muffler, 'shield': shield, 'grips': grips, 'bar-levers': bar_levers,
         'mirrors': mirrors, 'lamps': lamps, 'hugger': hugger, 'plate': rear_plate, 'rail': rail}


def tris(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


for label, part in PARTS.items():
    objs = [o for o in (part if isinstance(part, list) else [part]) if o is not None]
    print(f'{KEY} part {label}: {sum(tris(o) for o in objs)} triangles')

body = finish_body([front, cowl, rear, seat, *fork, mudguard, crankcase, barrel, *fins, head, magneto, clutch, levers,
                    *pegs, swingarm, chain_guard, shocks, header, muffler, shield, grips, bar_levers, mirrors, *lamps,
                    hugger, rear_plate, *rail],
                   curved=[front, cowl, rear, seat, mudguard, barrel, magneto, clutch, muffler, shield, mirrors,
                           *indicators])
wheels = {
    'wheel-front': soften_tyre(wheel('wf', 'bike-large', (0, R, FRONT_AXLE))),
    'wheel-back': soften_tyre(wheel('wb', 'bike-large', (0, R, REAR_AXLE))),
}


def seat_height(z):
    """Top of the seat on the centre line at z, from the authored seat table, so the near and far
    models put the anchors at the same height."""
    for (z0, t0, _, _), (z1, t1, _, _) in zip(SEAT, SEAT[1:]):
        if z0 <= z <= z1:
            return t0 + (t1 - t0) * (z - z0) / (z1 - z0)
    raise ValueError(f'no seat at z = {z}')


# The hip joint sits 1 cm above the seat surface, as on the procedural underbone.
seat_y = round(seat_height(RIDER_Z) + 0.01, 3)
pillion_y = round(seat_height(PILLION_Z) + 0.01, 3)
anchors = {'seat': anchor('seat', (0, seat_y, RIDER_Z)), 'pillion': anchor('pillion', (0, pillion_y, PILLION_Z))}
dx, dz = recentre([body, *wheels.values(), *anchors.values()])
print(f'{KEY}: seat [{RIDER_Z + dz:.3f}, {seat_y}], pillion [{PILLION_Z + dz:.3f}, {pillion_y}], shift z {dz:.4f}')
export_model(KEY, body, wheels, anchors)
