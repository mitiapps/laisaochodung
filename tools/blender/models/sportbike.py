# SPDX-License-Identifier: GPL-2.0-or-later
"""Sport bike: a hand-clutch sport underbone of the kind young Vietnamese riders favour, not a big
sport bike. It keeps the underbone layout (engine slung under a backbone, step-through frame,
pegs, chain drive) with flowing bodywork: a pointed nose fairing with twin headlamps under a curved
screen, broad shrouds beside the head tube, a stepped seat, an upswept tail and an upswept
exhaust. A front disc brake and the clutch lever on the left grip finish the look.

Every painted panel is a loft of rounded cross sections, so the near model resamples the same
cage into a smooth surface and the far model keeps the cage: the nose fairing, the shrouds running
down into the centre tunnel, the rear body with its upswept tail, the rider's seat and the raised
pillion. The shrouds and the rear body have round superellipse sections with no flat side, and the
shrouds sink into the rear body instead of ending in an edge; both seat cushions dome down over
their ends. Round parts (lamps, mirror heads, muffler, clutch cover) are surfaces of revolution,
the crankcase a slab with a rounded side outline and rolled edges, the cooling fins and the head
blocks with cut corners, the front mudguard a crowned strip with rolled edges swept round the
tyre, thinning at its leading end into a rolled lip, and
the headlamps are oval lenses set into the nose, following its surface. The screen is a bowed
shell curved round its centre line, with rolled side edges and an arched top edge that thins into
a rounded lip. The brake disc is round, with a domed hub carrier; the number plate hanger and the
plate have rolled rims. Faces hidden by other parts (the cushions' bases, undersides over the
crankcase) are left out of the near model. Tubes and stalks shade round, and the curved shells
take plain smooth normals while small flat parts keep face-weighted ones (`finish_body`). The rider's `seat` and the
passenger's `pillion` anchors sit on the authored seat profiles, so both detail levels put them at
the same height.
"""

import math
import sys
from pathlib import Path

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mathutils import Vector  # noqa: E402

from lib.core import (  # noqa: E402
    CELL_ATTR, FAR, V, VF, cell_index, detail, fill_cell, model_spec, new_bmesh, new_object, paint_by, reset_scene,
    wheel_spec,
)
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    _catmull_rom, anchor, box, cylinder, decal, extrude, finish, join, loft, mirror_ring, pair, recentre,
    wheel,
)

KEY = 'sportbike'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']

FRONT_AXLE = 0.64
REAR_AXLE = -0.60
PAINT = 'paint-red'
# Hip points of the rider and the passenger along the seats (z); heights come from the seat tables.
RIDER_Z = -0.33
PILLION_Z = -0.75
# Top of the fork, under the nose fairing.
HEAD = (0.45, 0.92)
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


def even_half(top, bot, w, n, p_top=3.2, p_bot=2.4, mid=0.45, crown=0.0, turn=0.0):
    """Left half of a rounded cross section with no flat side and no corner, top centre to bottom
    centre: a superellipse of exponent `p_top` above the widest point (`mid` of the way up from
    the bottom) and `p_bot` below it, cut into `n` faces of equal length. Even faces keep the
    face-weighted normals from bunching into a lit crease where a flat side meets a corner. With
    `turn` (0 to 1) the cuts move that far towards equal turns, so a shell with plain smooth
    normals puts more faces where its section bends hardest and none turns much more than the
    others."""
    yc = bot + mid * (top - bot)
    dense = []
    for k in range(241):
        t = math.pi * k / 240
        c, s = math.cos(t), math.sin(t)
        p = p_top if c >= 0 else p_bot
        x = w * abs(s) ** (2 / p)
        y = yc + (top - yc if c >= 0 else yc - bot) * math.copysign(abs(c) ** (2 / p), c)
        dense.append((x, y + crown * max(0.0, 1 - (x / w) ** 2) * (c > 0)))
    run, bend = [0.0], [0.0]
    for k, (a, b) in enumerate(zip(dense, dense[1:])):
        run.append(run[-1] + math.dist(a, b))
        # The turn at b, towards the next point (none at the last point).
        c = dense[min(k + 2, len(dense) - 1)]
        d0, d1 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        bend.append(bend[-1] + (abs(math.atan2(d0[0] * d1[1] - d0[1] * d1[0], d0[0] * d1[0] + d0[1] * d1[1]))
                                if c != b else 0.0))
    if turn:
        run = [(1 - turn) * r / run[-1] + turn * t / bend[-1] for r, t in zip(run, bend)]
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


def on_surface(target, point, outward):
    """Point where a ray from outside along -`outward` meets `target` near `point`, and the outward
    surface normal there, both in the vehicle frame."""
    bpy.context.view_layer.update()
    out = V(*outward).normalized()
    hit, loc, normal, _ = target.ray_cast(V(*point) + out * 0.5, -out)
    if not hit:
        raise ValueError(f'no surface of {target.name} under {point}')
    return Vector(VF(loc)), Vector(VF(normal)).normalized()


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


def head_block(name, at, size, corner, edge, cell):
    """Cylinder head facing forward: a block `size` (x, y, z) centred on `at` whose four long edges
    are cut off by `corner` and whose front rim rolls in by `edge`, so it reads round from the
    front and the sides. It shades round (see `soft`)."""
    x0, y0, z0 = at
    hw, hh, hd = size[0] / 2, size[1] / 2, size[2] / 2

    def ring(d, z):
        pts = []
        for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
            c = [(x0 + sx * (hw - d), y0 + sy * (hh - d - corner)), (x0 + sx * (hw - d - corner), y0 + sy * (hh - d))]
            pts.extend(c if sx * sy > 0 else c[::-1])
        return [(x, y, z) for x, y in pts]
    rings = [ring(0.0, z0 - hd), ring(0.0, z0 + hd - edge), ring(edge, z0 + hd)]
    return soft(skin(name, rings, cell))


# Nose fairing, back to front: (z, top, bottom, half width, top corner radius). It points forward
# and down; the tight corners keep its crisp look.
NOSE = [(0.41, 1.01, 0.80, 0.145, 0.04), (0.50, 1.0, 0.78, 0.158, 0.045), (0.58, 0.98, 0.77, 0.155, 0.045),
        (0.65, 0.94, 0.772, 0.13, 0.04), (0.70, 0.90, 0.778, 0.10, 0.035), (0.735, 0.866, 0.786, 0.068, 0.025),
        (0.755, 0.845, 0.79, 0.035, 0.015)]
nose = shell('nose', NOSE, lambda z, t, b, w, rt: rounded_half(t, b, w, rt, 0.02, crown=0.004, n_top=3), 1,
             far_skip=(1, 5))
paint_by(nose, lambda c, n: 'trim-black' if n[1] < -0.5 else None)


def screen():
    """Short tinted screen over the nose: a shell curved round its centre line and bowed forward in
    side view, rising back from the nose to an arched top edge whose ends round off into the
    sides, so it has no corner. In the near model it is about 8 mm thick with rolled side edges,
    and its top edge thins into a rounded lip. Its foot sits inside the nose and is left open."""
    k = segs(7, 3)
    # (fraction of the way up, thickness, how far the lip runs on past the top edge)
    if NEAR:
        stations = [(0.0, 0.008, 0.0), (0.7, 0.008, 0.0), (1.0, 0.004, 0.006)]
    else:
        stations = [(0.0, 0.008, 0.0), (1.0, 0.008, 0.0)]
    rings = []
    for t, thick, past in stations:
        outer = []
        for j in range(k):
            phi = -0.5 * math.pi + math.pi * j / (k - 1)
            side = math.sin(phi)
            # The top edge arches down to the sides, and the sides draw in towards the top.
            h = t - 0.16 * t ** 3 * side ** 4
            z0, y0 = 0.60 + (0.485 - 0.60) * h, 0.945 + (1.10 - 0.945) * h
            # Bowed forward, along the normal of the line from the bottom to the top edge.
            bow = 0.02 * math.sin(math.pi * h)
            z0, y0 = z0 + 0.788 * bow - 0.616 * past, y0 + 0.616 * bow + 0.788 * past
            w = (0.105 - 0.03 * h) * (1 - 0.1 * t ** 4)
            outer.append((w * side, y0, z0 + 0.05 * math.cos(phi) - 0.012))
        # The inner face sits `thick` behind the outer one, towards the rider; a point at each side
        # rolls the edge round.
        inner = [(x, y - 0.6 * thick, z - 0.8 * thick) for x, y, z in reversed(outer)]
        if FAR:
            rings.append(outer + inner)
            continue
        roll = 0.5 * thick

        def rim(o, i, side):
            return ((o[0] + i[0]) / 2 + side * roll, (o[1] + i[1]) / 2, (o[2] + i[2]) / 2)
        rings.append(outer + [rim(outer[-1], inner[0], 1)] + inner + [rim(inner[-1], outer[0], -1)])
    obj = skin('screen', rings, 'glass', cap_start=False)
    return soft(obj) if NEAR else obj


wind_screen = screen()

# Shrouds beside the head tube, running back and down into the centre tunnel over the backbone:
# (z, top, bottom, half width). Their sections are round from the crowned top to the underside;
# behind the tunnel they shrink and sink inside the rear body, so they end in a soft blend, not
# a vertical edge, and the front tapers into the nose over several rows.
SHROUD = [(-0.12, 0.70, 0.465, 0.10), (-0.02, 0.69, 0.42, 0.115), (0.10, 0.73, 0.39, 0.14),
          (0.22, 0.80, 0.385, 0.158), (0.33, 0.885, 0.42, 0.17), (0.42, 0.93, 0.50, 0.163),
          (0.475, 0.925, 0.61, 0.125), (0.51, 0.905, 0.71, 0.07)]
shroud = shell('shroud', SHROUD, lambda z, t, b, w: even_half(t, b, w, segs(6, 4), p_top=3.0, p_bot=2.6), 1,
               far_skip=(1, 3, 6), cap_back=False)
# The inner face towards the rider is a dark panel, the underside black. Only faces turned well
# towards each are painted, so the round edges between them stay in the body colour.
paint_by(shroud, lambda c, n: 'trim-black' if n[1] < -0.8 else ('dark-grey' if n[2] < -0.7 and n[1] > 0.3 else None))

# Rear body: centre tunnel, side covers and the upswept tail, back to front. It stays low under
# the rider's seat, so the seat's domed back end stands clear of it, and rises under the pillion.
REAR = [(-0.97, 0.87, 0.80, 0.05, 0.02), (-0.945, 0.89, 0.76, 0.07, 0.03), (-0.90, 0.895, 0.72, 0.09, 0.035),
        (-0.78, 0.875, 0.65, 0.115, 0.04), (-0.62, 0.832, 0.605, 0.125, 0.045), (-0.50, 0.772, 0.565, 0.13, 0.045),
        (-0.22, 0.75, 0.46, 0.125, 0.045), (0.05, 0.665, 0.40, 0.085, 0.035),
        (0.09, 0.59, 0.405, 0.05, 0.025)]
rear = shell('rear-body', REAR, lambda z, t, b, w, _rt: even_half(t, b, w, segs(7, 4), p_top=3.6, p_bot=2.6,
                                                                crown=0.003, turn=segs(0.85, 0)), 1,
             far_skip=(1, 4), cap_front=False)
paint_by(rear, lambda c, n: 'trim-black' if n[1] < -0.8 else None)


def seat_ring(_z, top, base, w):
    """Seat cushion: a domed top rolling over into full sides (see `cushion_half`)."""
    return cushion_half(top, base, w, n=3)


# Stepped seat: the rider's part low and forward, the passenger's part raised over the tail:
# (z, top, base, half width), each cushion domed down over both ends. The anchors are measured on
# these tables.
RIDER_SEAT = [(-0.497, 0.775, 0.73, 0.065), (-0.477, 0.797, 0.725, 0.115), (-0.42, 0.80, 0.72, 0.135),
              (-0.27, 0.795, 0.71, 0.133), (-0.12, 0.79, 0.70, 0.13), (-0.02, 0.755, 0.68, 0.075),
              (-0.005, 0.725, 0.68, 0.04)]
rider_seat = shell('rider-seat', RIDER_SEAT, seat_ring, 1, 'seat-black', far_skip=(1, 3, 6))
PILLION_SEAT = [(-0.862, 0.875, 0.835, 0.035), (-0.85, 0.895, 0.83, 0.065), (-0.80, 0.905, 0.80, 0.10),
                (-0.66, 0.90, 0.79, 0.11), (-0.54, 0.892, 0.775, 0.115), (-0.522, 0.878, 0.772, 0.098),
                (-0.51, 0.852, 0.775, 0.062)]
pillion_seat = shell('pillion-seat', PILLION_SEAT, lambda _z, t, b, w: cushion_half(t, b, w, n=3), 1, 'seat-black',
                     far_skip=(0, 3, 5, 6))
# Both cushions sit down inside the rear body, so their flat bases are hidden; the near model
# leaves them out, other faces hidden inside a neighbouring part, and the undersides of the rear
# body and the shrouds where they lie on or just over the wider crankcase, which hides them from
# below.
if NEAR:
    for cushion in (rider_seat, pillion_seat):
        drop_faces(cushion, lambda c, n: n[1] < -0.9)
    # The back end of the rider's cushion tucks under the pillion inside the rear body.
    drop_faces(rider_seat, lambda c, n: n[2] < -0.9 and c[2] < -0.49)
    drop_faces(rear, lambda c, n: n[1] < -0.8 and -0.27 < c[2] < 0.09)
    drop_faces(shroud, lambda c, n: n[1] < -0.8 and c[2] < 0.13)
    # The rear body's crown inside the cushions and its front end inside the shrouds, the shrouds'
    # top inside the nose and the nose's underside inside the shrouds.
    drop_faces(rear, lambda c, n: c[2] > 0.06)
    drop_faces(rear, lambda c, n: n[1] > 0.5 and abs(c[0]) < 0.095 and (-0.48 < c[2] < -0.04 or -0.84 < c[2] < -0.54))
    drop_faces(shroud, lambda c, n: n[1] > 0.5 and c[1] > 0.86 and abs(c[0]) < 0.11 and c[2] > 0.43)
    drop_faces(nose, lambda c, n: n[1] < -0.5 and abs(c[0]) < 0.1 and c[2] < 0.5)

# Front fork: chrome stanchions out of dark sliders at the axle.
fork = [
    join(f'fork-{s}', [
        tube(f'fork-slider-{s}', (s * 0.07, R - 0.03, FRONT_AXLE), (s * 0.066, 0.58, 0.565), 0.027, 'dark-grey',
             far=4),
        tube(f'fork-leg-{s}', (s * 0.066, 0.58, 0.565), (s * 0.06, HEAD[1], HEAD[0]), 0.021, 'chrome', far=4),
    ])
    for s in (1, -1)
]


def fender():
    """Short sporty front mudguard following the tyre: a crowned strip whose edges roll under
    towards the tyre, swept round the axle in steps of about 25 degrees. In the near model the
    leading end thins and narrows over three rings into a rolled lip and the trailing end tapers
    to a point."""
    if NEAR:
        # The underside facing the tyre is one face across, from rolled edge to rolled edge.
        half = [(0.0, 0.046), (0.032, 0.042), (0.05, 0.03), (0.046, 0.017)]
        section = half + [(-x, d) for x, d in reversed(half[1:])]
    else:
        half = [(0.0, 0.046), (0.05, 0.034), (0.05, 0.02), (0.0, 0.028)]
        section = half + [(-x, d) for x, d in reversed(half[1:-1])]
    a0, sweep = 0.75, 1.45

    def ring(a, f):
        return [(f * x, R + (R + 0.036 + f * (d - 0.036)) * math.sin(a),
                 FRONT_AXLE + (R + 0.036 + f * (d - 0.036)) * math.cos(a)) for x, d in section]
    if FAR:
        rings = [ring(a0 + k * sweep / 3, 1.0) for k in range(4)]
    else:
        # (angle, scale of the section): the leading lip, then the sweep, then the trailing point.
        lip = [(a0 - 0.035, 0.22), (a0 - 0.012, 0.55), (a0 + 0.03, 0.84)]
        main = [(a0 + 0.1 + k * (sweep - 0.1) / 3, 1.0) for k in range(4)]
        rings = [ring(a, f) for a, f in lip + main[:-1] + [(a0 + sweep, 0.6)]]
        tip = R + 0.038
        rings.append([(0.0, R + tip * math.sin(a0 + sweep + 0.04), FRONT_AXLE + tip * math.cos(a0 + sweep + 0.04))])
    obj = skin('mudguard', rings, PAINT)
    # Dark underside facing the tyre.
    paint_by(obj, lambda c, n: 'trim-black'
             if (c[2] - FRONT_AXLE) * n[2] + (c[1] - R) * n[1] < -0.3 * math.hypot(c[2] - FRONT_AXLE, c[1] - R)
             else None)
    return obj


mudguard = fender()
# Front disc brake on the left, its domed hub carrier and the caliper. The disc is its outer face
# alone, its back towards the wheel left open, with enough segments round it to read as a circle
# up close.
brake = [
    revolve('brake-disc', (0.058, R, FRONT_AXLE), (1, 0, 0), [(0.0, 0.12), (0.0, 0)],
            ['light-grey'], segs(24, 8), cap_start=False),
    *detail([
        soft(revolve('brake-hub', (0.058, R, FRONT_AXLE), (1, 0, 0), [(-0.002, 0.045), (0.005, 0.04), (0.01, 0)],
                     ['mid-grey', 'mid-grey'], 6, cap_start=False)),
        box('brake-caliper', (0.025, 0.07, 0.05), (0.066, R + 0.075, FRONT_AXLE - 0.075), 'dark-grey'),
    ]),
]

# Engine: a rounded crankcase under the tunnel, the barrel pointing forward with square cooling
# fins and its head, the domed clutch cover on the right.
# The crankcase is a slab with a rounded side outline and every rim edge rolled round in two faces,
# which shade round with the flat sides (see `soft`), so it reads round from the front too.
CRANKCASE = segs([(0.02, 0.442), (-0.225, 0.427), (-0.272, 0.38), (-0.29, 0.30), (-0.262, 0.225),
                  (-0.205, 0.186), (0.03, 0.166), (0.105, 0.178), (0.128, 0.215), (0.132, 0.295),
                  (0.125, 0.37), (0.088, 0.425)],
                 [(-0.25, 0.43), (-0.29, 0.30), (-0.22, 0.19), (0.02, 0.165), (0.13, 0.20), (0.13, 0.37),
                  (0.02, 0.44)])
crankcase = (rounded_plate('crankcase', CRANKCASE, 0.105, -0.105, 'metal-dark', 0.026, steps=2) if NEAR
             else soft(extrude('crankcase', CRANKCASE, 0.21, 'metal-dark')))
BARREL_A, BARREL_B = Vector((0, 0.32, 0.08)), Vector((0, 0.35, 0.27))
BARREL_LEN = (BARREL_B - BARREL_A).length
barrel = revolve('engine-barrel', tuple(BARREL_A), tuple(BARREL_B - BARREL_A),
                 [(0.0, 0.07), (BARREL_LEN, 0.07)], ['mid-grey'], segs(10, 6), cap_start=False)
if NEAR:
    # Its end lies against the head's back face, and the crankcase's flat top is hidden inside the
    # shrouds and the rear body.
    drop_faces(barrel, lambda c, n: n[2] > 0.9)
    drop_faces(crankcase, lambda c, n: n[1] > 0.9 and c[1] > 0.42)
# Square cooling fins round the barrel with cut corners, and the head with cut long edges and a
# rolled front rim.
fins = detail([fin(f'fin-{k}', tuple(BARREL_A + (BARREL_B - BARREL_A) * t), 0.175, 0.17, 0.03, 'mid-grey')
               for k, t in enumerate((0.5, 0.8))])
head = (head_block('engine-head', (0, 0.355, 0.30), (0.155, 0.145, 0.06), 0.03, 0.01, 'metal-dark') if NEAR
        else soft(box('engine-head', (0.155, 0.145, 0.06), (0, 0.355, 0.30), 'metal-dark')))
# A short rim rolling over into a shallow dome, high enough on the crankcase for the exhaust to
# pass under it, with enough segments round it that its outline reads as a circle up close.
clutch = soft(revolve('clutch-cover', (-0.105, 0.337, -0.04), (-1, 0, 0),
                      segs([(0.0, 0.078), (0.014, 0.068), (0.028, 0)], [(0.0, 0.078), (0.025, 0.057), (0.03, 0)]),
                      segs(['light-grey'] * 2, ['light-grey'] * 2), segs(24, 6), cap_start=False))
# The gear lever rises out of the crankcase's side, its buried end open, passes over the foot peg
# and rounds off into a blunt tip.
gear = detail(lambda: rod('gear-lever', (0.10, 0.32, -0.04), (0.165, 0.33, 0.09), 0.01, 'trim-black', 5,
                          start_cap=False, dome=False))

# Rider foot peg bar, its ends capped in the near model.
pegs = tube('pegs', (0.21, 0.29, 0.0), (-0.21, 0.29, 0.0), 0.017, 'rubber', near=6, far=4, caps=NEAR)



def swing_arm():
    """Left swing arm: a round arm tapering from inside the crankcase back past the axle, where it
    ends in a blunt cap. It shades round all over (see `rounded`)."""
    a, b = Vector((0.08, 0.30, -0.06)), Vector((0.08, R, -0.62))
    length = (b - a).length
    obj = revolve('swingarm', tuple(a), tuple(b - a), [(0.0, 0.022), (length, 0.017), (length + 0.006, 0)],
                  ['metal-dark'] * 2, segs(6, 4), cap_start=False)
    return rounded(obj)


# Round swing arms and a yellow mono shock under the seat.
swingarm = pair(swing_arm())
shock = [
    tube('shock-rod', (0, 0.36, -0.20), (0, 0.60, -0.30), 0.014, 'chrome', near=4),
    *detail([tube('shock-spring', (0, 0.40, -0.217), (0, 0.56, -0.283), 0.03, 'accent-yellow', near=6)]),
]

# Upswept exhaust on the right: down pipe under the engine, a tapered muffler rising to the tail
# with a chrome heat shield laid onto it.
# The near muffler's front swells out of a neck round the header's end, which runs on inside it, so
# its front is left open; its back narrows into a slightly domed end that shades round with it (see
# `soft`).
MUFFLER_A, MUFFLER_B = Vector((-0.13, 0.215, -0.215)), Vector((-0.165, 0.47, -0.74))
MUFFLER_LEN = (MUFFLER_B - MUFFLER_A).length
MUFFLER_DIR = (MUFFLER_B - MUFFLER_A).normalized()
header = tube('exhaust-header', (-0.03, 0.26, 0.30), tuple(MUFFLER_A + MUFFLER_DIR * segs(0.015, 0.0)), 0.022,
              'dark-grey', near=6)
muffler = revolve('muffler', tuple(MUFFLER_A), tuple(MUFFLER_B - MUFFLER_A),
                  segs([(0.0, 0.023), (0.03, 0.036), (0.075, 0.047), (0.53, 0.046), (MUFFLER_LEN, 0.03),
                        (MUFFLER_LEN + 0.009, 0)],
                       [(0.0, 0.03), (0.08, 0.048), (0.52, 0.044), (MUFFLER_LEN, 0.024)]),
                  segs(['dark-grey'] * 3 + ['trim-black'] * 2, ['dark-grey', 'dark-grey', 'trim-black']),
                  segs(12, 6), cap_start=FAR)
if NEAR:
    soft(muffler)


def muffler_point(t):
    """Point on the muffler's axis a fraction t along it."""
    return MUFFLER_A + (MUFFLER_B - MUFFLER_A) * t


shield = detail(lambda: decal('heat-shield', muffler, [
    [((-0.16, muffler_point(t).y + dy, muffler_point(t).z), (-1, 0.1, 0)) for t in (0.2, 0.46, 0.72)]
    for dy in (-0.022, 0.0, 0.026)
], 'chrome', offset=0.006, skirt='chrome'))

# Exposed handlebar with the clutch lever on the left grip and the brake lever on the right,
# mirrors on stalks, the instrument pod under the screen.
BAR_Y, BAR_Z = 0.985, 0.42
bar = tube('bar', (0.23, BAR_Y, BAR_Z), (-0.23, BAR_Y, BAR_Z), 0.012, 'trim-black', near=6, far=4)
grips = pair(tube('grip', (0.22, BAR_Y, BAR_Z), (0.335, BAR_Y, BAR_Z - 0.02), 0.02, 'rubber', near=6, far=4))
if NEAR:
    # The bar's ends run on inside the grips.
    drop_inside(bar, grips)
levers = detail(lambda: pair(rod('lever', (0.19, BAR_Y + 0.012, BAR_Z + 0.04), (0.31, BAR_Y + 0.008, BAR_Z + 0.035),
                                 0.007, 'mid-grey', 5, dome=False)))


def mirror_head():
    """Oval mirror head: a domed back, a rim and the glass towards the rider. It shades with plain
    smooth normals (see `finish_body`), so the back reads as a dome."""
    return revolve('mirror-head', (0.29, 1.076, 0.455), (0, 0, 1),
                   [(-0.008, 0), (-0.01, 0.046), (0.024, 0)], ['glass-light', 'trim-black'], segs(10, 6),
                   scale=(1.2, 0.85))


mirrors = join('mirrors', [
    pair(tube('mirror-stalk', (0.24, 0.995, 0.425), (0.28, 1.06, 0.45), 0.009, 'trim-black', near=3, far=4)),
    pair(mirror_head()),
])
pod = detail(lambda: revolve('instrument-pod', (0, 0.985, 0.47), (0, 0.6, -0.8),
                             [(-0.02, 0.045), (0.012, 0.04), (0.02, 0)], ['trim-black', 'glass-light'], 5))


def bulb(name, at, facing, size, cell, segments=8):
    """Small round lamp, a domed lens facing (0, 0, +-1). It shades round across the dome (see
    `soft` and `finish_body`)."""
    return soft(revolve(name, at, (0, 0, facing),
                        segs([(-0.01, size), (0.006, size * 0.86), (0.02, 0)], [(-0.01, size), (0.02, 0)]),
                        segs([cell, cell], [cell]), segs(segments, 5), scale=(1.25, 0.8), cap_start=False))


def headlamp():
    """One of the twin headlamps: an oval lens set into the nose's front slope. Each ring of the lens
    is laid onto the nose along its axis, so the lens follows the curved surface: a thin dark
    bezel rises out of the paint and the lens domes a few millimetres proud of it."""
    centre, axis = on_surface(nose, (0.046, 0.85, 0.72), (0.3, 0.1, 1))
    u = Vector((1, 0, 0))
    u = (u - axis * u.dot(axis)).normalized()
    v = axis.cross(u)
    n = segs(12, 6)
    # (radius as a fraction of the oval, height above the paint): the bezel's foot under the
    # paint, its top edge, then the dome's crown (one point).
    rings_spec = segs([(1.0, -0.003), (0.82, 0.003), (0.0, 0.006)], [(1.0, -0.002), (0.0, 0.005)])
    rings = []
    for f, lift in rings_spec:
        ring = []
        for k in range(n if f > 0 else 1):
            t = 2 * math.pi * k / n
            p = centre + u * (0.033 * f * math.cos(t)) + v * (0.02 * f * math.sin(t))
            at, normal = on_surface(nose, tuple(p), tuple(axis))
            ring.append(tuple(at + normal * lift))
        rings.append(ring)
    obj = skin('headlamp', rings, 'headlamp', cap_start=False)
    if NEAR:
        # The first band, from the foot to the top edge, is the bezel.
        cells = obj.data.attributes[CELL_ATTR].data
        for i in range(n):
            cells[i].value = cell_index('trim-black')
    return soft(obj)


# Lamps: twin headlamps in the nose, indicators on its flanks, a slim tail lamp in the tail tip
# and rear indicators on the number plate hanger.
# The tail lamp domes round over the tail's tip.
round_lamps = [
    pair(bulb('indicator-front', (0.165, 0.895, 0.60), 1, 0.022, 'indicator')),
    soft(revolve('tail-lamp', (0, 0.838, -0.968), (0, 0, -1),
                 segs([(0.0, 0.025), (0.01, 0.023), (0.02, 0)], [(0.0, 0.025), (0.02, 0)]),
                 ['tail-lamp', 'tail-lamp'], segs(10, 6), scale=(2.0, 1.0), cap_start=False)),
    pair(bulb('indicator-rear', (0.10, 0.62, -0.95), -1, 0.02, 'indicator')),
]
lamps = [pair(headlamp()), *round_lamps]

# Number plate hanger under the tail, with rolled edges, and the plate.
HUGGER = [(-0.80, 0.72), (-0.95, 0.63), (-0.985, 0.46), (-0.955, 0.455), (-0.92, 0.59), (-0.78, 0.67)]
hugger = (rounded_plate('hugger', HUGGER, 0.035, -0.035, 'trim-black', 0.008) if NEAR
          else extrude('hugger', HUGGER, 0.07, 'trim-black'))
rear_plate = rear_plate_part('plate-rear', (0, 0.53, -0.978), (0.19, 0.13), 0.012)

# Triangles per part, printed so the budget can be steered towards the painted shells.
PARTS = {'nose': nose, 'screen': wind_screen, 'shroud': shroud, 'rear': rear, 'rider-seat': rider_seat,
         'pillion-seat': pillion_seat, 'fork': fork, 'mudguard': mudguard, 'brake': brake, 'crankcase': crankcase,
         'barrel': barrel, 'fins': fins, 'head': head, 'clutch': clutch, 'gear': gear, 'pegs': pegs, 'swingarm': swingarm,
         'shock': shock, 'header': header, 'muffler': muffler, 'shield': shield, 'bar': bar, 'grips': grips,
         'levers': levers, 'mirrors': mirrors, 'pod': pod, 'lamps': lamps, 'hugger': hugger, 'plate': rear_plate}


def tris(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


for label, part in PARTS.items():
    objs = [o for o in (part if isinstance(part, list) else [part]) if o is not None]
    print(f'{KEY} part {label}: {sum(tris(o) for o in objs)} triangles')

body = finish_body([nose, wind_screen, shroud, rear, rider_seat, pillion_seat, *fork, mudguard, *brake, crankcase,
                    barrel, *fins, head, clutch, gear, pegs, swingarm, *shock, header, muffler, shield, bar, grips,
                    levers, mirrors, pod, *lamps, hugger, rear_plate],
                   curved=[nose, wind_screen, shroud, rear, rider_seat, pillion_seat, mudguard, barrel, clutch,
                           muffler, mirrors, *round_lamps])
wheels = {
    'wheel-front': soften_tyre(wheel('wf', 'bike-large', (0, R, FRONT_AXLE))),
    'wheel-back': soften_tyre(wheel('wb', 'bike-large', (0, R, REAR_AXLE))),
}


def seat_height(table, z):
    """Top of a seat on the centre line at z, from its authored table, so the near and far models
    put the anchors at the same height."""
    for (z0, t0, _, _), (z1, t1, _, _) in zip(table, table[1:]):
        if z0 <= z <= z1:
            return t0 + (t1 - t0) * (z - z0) / (z1 - z0)
    raise ValueError(f'no seat at z = {z}')


# The hip joint sits 1 cm above the seat surface, as on the procedural underbone.
seat_y = round(seat_height(RIDER_SEAT, RIDER_Z) + 0.01, 3)
pillion_y = round(seat_height(PILLION_SEAT, PILLION_Z) + 0.01, 3)
anchors = {'seat': anchor('seat', (0, seat_y, RIDER_Z)), 'pillion': anchor('pillion', (0, pillion_y, PILLION_Z))}
dx, dz = recentre([body, *wheels.values(), *anchors.values()])
print(f'{KEY}: seat [{RIDER_Z + dz:.3f}, {seat_y}], pillion [{PILLION_Z + dz:.3f}, {pillion_y}], shift z {dz:.4f}')
export_model(KEY, body, wheels, anchors)
