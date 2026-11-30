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
the crankcase a slab with a rounded side outline and rounded edges, the front mudguard a crowned
strip with rolled edges swept round the tyre, thinning at its leading end into a rolled lip, and
the headlamps are laid onto the nose. The screen is a bowed shell with rolled side edges and a
rounded top lip. Tubes and stalks shade round, and the curved shells take plain smooth normals
while small flat parts keep face-weighted ones (`finish_body`). The rider's `seat` and the
passenger's `pillion` anchors sit on the authored seat profiles, so both detail levels put them at
the same height.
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
    _catmull_rom, anchor, box, cylinder, decal, extrude, finish, join, lens, loft, mirror_ring, pair, recentre,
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
    its girth whatever the count of its faces, a bevelled block round its edges. Returns it."""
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


def tube(name, a, b, radius, cell, near=8, far=6, caps=False, radius_b=None):
    """A round bar from `a` to `b`, lighter in the far model, shading round (see `soft`)."""
    return soft(cylinder(name, a, b, radius, cell, segments=segs(near, far), caps=caps, radius_b=radius_b))


# Nose fairing, back to front: (z, top, bottom, half width, top corner radius). It points forward
# and down; the tight corners keep its crisp look.
NOSE = [(0.41, 1.01, 0.80, 0.145, 0.04), (0.50, 1.0, 0.78, 0.158, 0.045), (0.58, 0.98, 0.77, 0.155, 0.045),
        (0.65, 0.94, 0.772, 0.13, 0.04), (0.70, 0.90, 0.778, 0.10, 0.035), (0.735, 0.866, 0.786, 0.068, 0.025),
        (0.755, 0.845, 0.79, 0.035, 0.015)]
nose = shell('nose', NOSE, lambda z, t, b, w, rt: rounded_half(t, b, w, rt, 0.02, crown=0.004, n_top=3), 1,
             far_skip=(1, 5))
paint_by(nose, lambda c, n: 'trim-black' if n[1] < -0.5 else None)


def screen():
    """Short tinted screen over the nose: a shell curved round its centre line and bowed forward a
    little in side view, rising back from the nose to its top edge. In the near model it is about
    8 mm thick with rolled side edges, and its top edge thins into a rounded lip."""
    if FAR:
        k, rows = 3, 2
    else:
        k, rows = 5, 3
    # (fraction of the way up, thickness, how far the lip runs on past the top edge)
    stations = [(i / (rows - 1), 0.008, 0.0) for i in range(rows)]
    if NEAR:
        stations.append((1.0, 0.004, 0.006))
    rings = []
    for t, thick, past in stations:
        z0, y0 = 0.585 + (0.485 - 0.585) * t, 0.972 + (1.10 - 0.972) * t
        if NEAR:
            # Bowed forward, along the normal of the line from the bottom to the top edge.
            bow = 0.012 * math.sin(math.pi * t)
            z0, y0 = z0 + 0.788 * bow - 0.616 * past, y0 + 0.616 * bow + 0.788 * past
        w = 0.105 - 0.03 * t
        outer = []
        for j in range(k):
            phi = -0.5 * math.pi + math.pi * j / (k - 1)
            outer.append((w * math.sin(phi), y0, z0 + 0.045 * math.cos(phi) - 0.01))
        if FAR:
            inner = [(x, y - 0.004, z - 0.008) for x, y, z in reversed(outer)]
            rings.append(outer + inner)
            continue
        # The inner face sits `thick` behind the outer one, towards the rider; a point at each side
        # rolls the edge round.
        inner = [(x, y - 0.6 * thick, z - 0.8 * thick) for x, y, z in reversed(outer)]
        roll = 0.5 * thick

        def rim(o, i, side):
            return ((o[0] + i[0]) / 2 + side * roll, (o[1] + i[1]) / 2, (o[2] + i[2]) / 2)
        rings.append(outer + [rim(outer[-1], inner[0], 1)] + inner + [rim(inner[-1], outer[0], -1)])
    obj = skin('screen', rings, 'glass')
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
rear = shell('rear-body', REAR, lambda z, t, b, w, _rt: even_half(t, b, w, segs(6, 4), p_top=3.6, p_bot=2.6,
                                                                crown=0.003), 1,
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
    towards the tyre, swept round the axle in steps of about 20 degrees. In the near model the
    leading end thins and narrows over three rings into a rolled lip and the trailing end tapers
    to a point."""
    if NEAR:
        half = [(0.0, 0.046), (0.032, 0.042), (0.05, 0.03), (0.046, 0.017), (0.0, 0.025)]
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
        main = [(a0 + 0.1 + k * (sweep - 0.1) / 4, 1.0) for k in range(5)]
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
# Front disc brake on the left and its caliper.
brake = [
    cylinder('brake-disc', (0.052, R, FRONT_AXLE), (0.058, R, FRONT_AXLE), 0.12, 'light-grey', segments=segs(10, 8)),
    *detail([box('brake-caliper', (0.025, 0.07, 0.05), (0.066, R + 0.075, FRONT_AXLE - 0.075), 'dark-grey')]),
]

# Engine: a rounded crankcase under the tunnel, the barrel pointing forward with square cooling
# fins and its head, the domed clutch cover on the right.
# The crankcase is a slab with a rounded side outline and rounded edges: the bevel shades round
# with the flat sides (see `soft`).
CRANKCASE = segs([(0.02, 0.442), (-0.12, 0.44), (-0.225, 0.427), (-0.272, 0.38), (-0.29, 0.30), (-0.262, 0.225),
                  (-0.205, 0.186), (-0.08, 0.168), (0.03, 0.166), (0.105, 0.178), (0.128, 0.215), (0.132, 0.295),
                  (0.125, 0.37), (0.088, 0.425)],
                 [(-0.25, 0.43), (-0.29, 0.30), (-0.22, 0.19), (0.02, 0.165), (0.13, 0.20), (0.13, 0.37),
                  (0.02, 0.44)])
crankcase = soft(extrude('crankcase', CRANKCASE, 0.21, 'metal-dark', bevel=segs(0.024, 0), segments=1, smooth=True,
                         max_steps=1))
BARREL_A, BARREL_B = Vector((0, 0.32, 0.08)), Vector((0, 0.35, 0.27))
BARREL_LEN = (BARREL_B - BARREL_A).length
barrel = revolve('engine-barrel', tuple(BARREL_A), tuple(BARREL_B - BARREL_A),
                 segs([(0.0, 0.062), (0.12, 0.07), (BARREL_LEN, 0.07)], [(0.0, 0.07), (BARREL_LEN, 0.07)]),
                 ['mid-grey', 'mid-grey'][:segs(2, 1)], segs(10, 6), cap_start=False)
# Square cooling fins round the barrel.
fins = detail([box(f'fin-{k}', (0.175, 0.17, 0.012), tuple(BARREL_A + (BARREL_B - BARREL_A) * t), 'mid-grey')
               for k, t in enumerate((0.5, 0.8))])
head = soft(box('engine-head', (0.155, 0.145, 0.06), (0, 0.355, 0.30), 'metal-dark', bevel=segs(0.02, 0),
                segments=1))
# A short rim rolling over into a shallow dome.
clutch = revolve('clutch-cover', (-0.105, 0.28, -0.04), (-1, 0, 0),
                 segs([(0.0, 0.095), (0.012, 0.09), (0.024, 0.066), (0.03, 0)],
                      [(0.0, 0.095), (0.025, 0.07), (0.03, 0)]),
                 segs(['light-grey'] * 3, ['light-grey'] * 2), segs(12, 6), cap_start=False)
gear = detail(lambda: tube('gear-lever', (0.11, 0.26, -0.02), (0.17, 0.28, 0.08), 0.01, 'trim-black', near=3))

# Rider foot peg bar.
pegs = tube('pegs', (0.21, 0.29, 0.0), (-0.21, 0.29, 0.0), 0.017, 'rubber', near=6, far=4)

# Box-section swing arms and a yellow mono shock under the seat.
swingarm = pair(extrude('swingarm', [(-0.06, 0.335), (-0.64, 0.325), (-0.64, 0.275), (-0.06, 0.265)], 0.025,
                        'metal-dark', x=0.085))
shock = [
    tube('shock-rod', (0, 0.36, -0.20), (0, 0.60, -0.30), 0.014, 'chrome', near=6),
    *detail([tube('shock-spring', (0, 0.40, -0.217), (0, 0.56, -0.283), 0.03, 'accent-yellow', near=6)]),
]

# Upswept exhaust on the right: down pipe under the engine, a tapered muffler rising to the tail
# with a chrome heat shield laid onto it.
header = tube('exhaust-header', (-0.03, 0.27, 0.30), (-0.13, 0.22, -0.22), 0.022, 'dark-grey', near=6)
MUFFLER_A, MUFFLER_B = Vector((-0.13, 0.25, -0.22)), Vector((-0.165, 0.47, -0.74))
MUFFLER_LEN = (MUFFLER_B - MUFFLER_A).length
muffler = revolve('muffler', tuple(MUFFLER_A), tuple(MUFFLER_B - MUFFLER_A),
                  segs([(0.0, 0.028), (0.07, 0.048), (0.53, 0.046), (MUFFLER_LEN, 0.022)],
                       [(0.0, 0.03), (0.08, 0.048), (0.52, 0.044), (MUFFLER_LEN, 0.024)]),
                  ['dark-grey', 'dark-grey', 'trim-black'],
                  segs(8, 6))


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
levers = detail(lambda: pair(tube('lever', (0.19, BAR_Y + 0.012, BAR_Z + 0.04), (0.31, BAR_Y + 0.008, BAR_Z + 0.035),
                                  0.007, 'mid-grey', near=3)))


def mirror_head():
    """Oval mirror head: a domed back, a rim and the glass towards the rider."""
    return revolve('mirror-head', (0.29, 1.076, 0.455), (0, 0, 1),
                   [(-0.008, 0), (-0.01, 0.046), (0.024, 0)], ['glass-light', 'trim-black'], segs(12, 6),
                   scale=(1.2, 0.85))


mirrors = join('mirrors', [
    pair(tube('mirror-stalk', (0.24, 0.995, 0.425), (0.28, 1.06, 0.45), 0.009, 'trim-black', near=3, far=4)),
    pair(mirror_head()),
])
pod = detail(lambda: revolve('instrument-pod', (0, 0.985, 0.47), (0, 0.6, -0.8),
                             [(-0.02, 0.045), (0.012, 0.04), (0.02, 0)], ['trim-black', 'glass-light'], 5))


def bulb(name, at, facing, size, cell, segments=10):
    """Small round lamp, a domed lens facing (0, 0, +-1)."""
    return revolve(name, at, (0, 0, facing),
                   segs([(-0.01, size), (0.01, size * 0.8), (0.02, 0)], [(-0.01, size), (0.02, 0)]),
                   segs([cell, cell], [cell]), segs(segments, 5), scale=(1.25, 0.8), cap_start=False)


def headlamp():
    """One of the twin headlamps, laid onto the nose's front slope with a dark rim."""
    n = segs(3, 2)
    grid = []
    for r in range(n):
        y = 0.832 + 0.04 * r / (n - 1)
        grid.append([((0.022 + 0.068 * c / (n - 1), y, 0.72), (0.35, 0.15, 1)) for c in range(n)])
    return decal('headlamp', nose, grid, 'headlamp', offset=0.006, skirt='trim-black')


# Lamps: twin headlamps in the nose, indicators on its flanks, a slim tail lamp in the tail tip
# and rear indicators on the number plate hanger.
lamps = [
    pair(headlamp()),
    pair(bulb('indicator-front', (0.165, 0.895, 0.60), 1, 0.022, 'indicator')),
    revolve('tail-lamp', (0, 0.838, -0.968), (0, 0, -1),
            segs([(0.0, 0.025), (0.01, 0.023), (0.02, 0)], [(0.0, 0.025), (0.02, 0)]),
            ['tail-lamp', 'tail-lamp'], segs(10, 6), scale=(2.0, 1.0), cap_start=False),
    pair(bulb('indicator-rear', (0.10, 0.62, -0.95), -1, 0.02, 'indicator')),
]

# Number plate hanger under the tail.
hugger = extrude('hugger', [(-0.80, 0.72), (-0.95, 0.63), (-0.985, 0.46), (-0.955, 0.455), (-0.92, 0.59),
                            (-0.78, 0.67)], 0.07, 'trim-black')
rear_plate = lens('plate-rear', (0, 0.53, -0.978), (0.19, 0.13), 'plate-white', facing='rear', depth=0.012,
                  bevel=0.0)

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
                           muffler])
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
