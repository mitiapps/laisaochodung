# SPDX-License-Identifier: GPL-2.0-or-later
"""Primitive builders in the vehicle frame (x left, y up, z front, metres).

Every builder returns a linked mesh object with the palette material and the cell face attribute
set on every face. Geometry is written in place (object at the origin), except wheels, whose
object sits on the axle. Combine parts with `join`, then `finish` for shading.

Curved shells come from a few authored points made smooth by resampling: `loft(smooth=True)` and
`extrude(smooth=True)` insert points on an interpolating spline (centripetal Catmull-Rom) that
passes through every authored point, so sizes, arch positions and wheel fits hold. Neighbouring
faces then turn by at most 15 degrees on a curve of radius above 5 cm and 30 degrees on a smaller
one. Points listed as corners, and any point that turns by more than `corner_angle`, stay hard.
Bevels default to two segments in the near model and one in the far model (see `core.FAR`).
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from .core import FAR, V, VF, fill_cell, new_bmesh, new_object, wheel_spec

# Edge layer of edges that stay hard whatever their angle; `finish` adds them to the sharp edges.
HARD_ATTR = 'hard'
# Object property naming the canonical wheel kind of a wheel node (not exported).
WHEEL_PROP = 'wheel'
# Largest turn between neighbouring faces of a resampled curve, by curve radius.
SMOOTH_TURN = math.radians(15)
SMALL_TURN = math.radians(30)
SMALL_RADIUS = 0.05


def _finish_bmesh(bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)


def bevel_segments(segments, size=None):
    """Bevel segments of a part: `segments` when given; otherwise one in the far model or on a
    part thinner than 3 cm, and two in the near model."""
    if segments is not None:
        return segments
    if FAR or (size is not None and min(size) < 0.03):
        return 1
    return 2


def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _turn(a, b, c):
    """Angle between the directions a to b and b to c (0 when a span is degenerate)."""
    u, v = _sub(b, a), _sub(c, b)
    lu, lv = math.sqrt(sum(x * x for x in u)), math.sqrt(sum(x * x for x in v))
    if lu < 1e-9 or lv < 1e-9:
        return 0.0
    cos = sum(x * y for x, y in zip(u, v)) / (lu * lv)
    return math.acos(max(-1.0, min(1.0, cos)))


def _corners_of(points, closed, corners, corner_angle):
    """Indices of hard points: the listed ones, the ends of an open curve, and sharp turns."""
    n = len(points)
    hard = set(i % n for i in corners)
    if not closed:
        hard.update((0, n - 1))
    for i in range(n):
        if i in hard:
            continue
        hard_turn = _turn(points[i - 1], points[i], points[(i + 1) % n]) > corner_angle
        if hard_turn:
            hard.add(i)
    return hard


def _span_steps(points, closed, hard, max_steps):
    """Pieces each span of a curve is cut into, by the density rule."""
    n = len(points)
    steps = []
    for k in range(n if closed else n - 1):
        a, b = k, (k + 1) % n
        length = _dist(points[a], points[b])
        turn = 0.0
        for i in (a, b):
            if i not in hard:
                turn = max(turn, _turn(points[i - 1], points[i], points[(i + 1) % n]))
        if length < 1e-6 or turn <= 0:
            steps.append(1)
            continue
        limit = SMOOTH_TURN if length / turn > SMALL_RADIUS else SMALL_TURN
        steps.append(max(1, min(max_steps, math.ceil(turn / limit))))
    return steps


def _grid_steps(curves, closed, hard_sets, max_steps):
    """Pieces per span shared by parallel curves (the rings of a loft, or its lines along the
    stations), so the grid stays regular. A span takes the most pieces any curve asks for, among
    the curves where that span is at least half its longest length: a span that shrinks to
    nothing, as at a tapered end, shows no facets and does not set the count."""
    asked = [_span_steps(c, closed, h, max_steps) for c, h in zip(curves, hard_sets)]
    n = len(curves[0])
    steps = []
    for k in range(len(asked[0])):
        lengths = [_dist(c[k], c[(k + 1) % n]) for c in curves]
        longest = max(lengths)
        steps.append(max(a[k] for a, length in zip(asked, lengths) if length >= 0.5 * longest))
    return steps


def _catmull_rom(p0, p1, p2, p3, t):
    """Centripetal Catmull-Rom point at t in [0, 1] between p1 and p2."""
    def knot(ti, a, b):
        return ti + max(_dist(a, b), 1e-9) ** 0.5

    t0 = 0.0
    t1 = knot(t0, p0, p1)
    t2 = knot(t1, p1, p2)
    t3 = knot(t2, p2, p3)
    u = t1 + (t2 - t1) * t

    def lerp(a, b, ta, tb):
        w = (u - ta) / (tb - ta)
        return [x + (y - x) * w for x, y in zip(a, b)]

    a1, a2, a3 = lerp(p0, p1, t0, t1), lerp(p1, p2, t1, t2), lerp(p2, p3, t2, t3)
    b1, b2 = lerp(a1, a2, t0, t2), lerp(a2, a3, t1, t3)
    return lerp(b1, b2, t1, t2)


def _resample(points, closed, steps, hard):
    """Curve through `points` with `steps[k] - 1` points inserted in span k. Returns the new
    points and, for each new span, the index of the authored span it lies on."""
    n = len(points)
    out, source = [], []
    for k, count in enumerate(steps):
        a, b = k, (k + 1) % n
        p1, p2 = list(points[a]), list(points[b])
        out.append(p1)
        source.append(k)
        if count <= 1:
            continue
        if _dist(p1, p2) < 1e-9:
            p0 = p3 = p1
        else:
            prev, nxt = points[(a - 1) % n], points[(b + 1) % n]
            p0 = list(prev) if a not in hard and _dist(prev, p1) > 1e-9 else [2 * x - y for x, y in zip(p1, p2)]
            p3 = list(nxt) if b not in hard and _dist(nxt, p2) > 1e-9 else [2 * x - y for x, y in zip(p2, p1)]
        for i in range(1, count):
            out.append(p1 if _dist(p1, p2) < 1e-9 else _catmull_rom(p0, p1, p2, p3, i / count))
            source.append(k)
    if not closed:
        out.append(list(points[-1]))
    return out, source


def _mark_hard(bm, pairs):
    """Marks the edges between the given vertex pairs hard. The layer is added first: adding a
    layer invalidates edge references taken before it."""
    layer = bm.edges.layers.int.get(HARD_ATTR) or bm.edges.layers.int.new(HARD_ATTR)
    for a, b in pairs:
        edge = bm.edges.get((a, b))
        if edge is not None:
            edge[layer] = 1


def box(name, size, at, cell, bevel=0.0, segments=None):
    """Box of `size` (width x, height y, length z) centred on `at`, with optional edge bevel
    (segments by `bevel_segments`)."""
    w, h, l = size
    segments = bevel_segments(segments, size)
    bm = new_bmesh()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((w, l, h)), verts=bm.verts)
    bmesh.ops.translate(bm, vec=V(*at), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segments, affect='EDGES', profile=0.5)
    _finish_bmesh(bm)
    fill_cell(bm, bm.faces, cell)
    return new_object(name, bm)


def mirror_ring(half):
    """Closed cross-section ring from its left half: points (x >= 0, y) from the top centre down
    to the bottom centre. The right half is mirrored; points on x = 0 are not doubled."""
    if half[0][0] != 0 or half[-1][0] != 0:
        raise ValueError('a half ring starts and ends on x = 0')
    right = [(-x, y) for x, y in reversed(half[1:-1])]
    return list(half) + right


def loft(name, sections, cell, cap_back=True, cap_front=True, cap_cell=None, smooth=False,
         corners=(), station_corners=(), corner_angle=55, max_steps=2):
    """Skin through cross sections. `sections` is a list of (z, ring) from the back to the front,
    each ring a closed list of (x, y) points with the same count. Ends are capped as n-gons.

    `cell` is one cell name for every face, or a function `cell(i, j)` giving the cell of the
    quad between sections `i` and `i + 1` and ring points `j` and `j + 1`; then the caps take
    `cap_cell` (a name, or a function of 'back' or 'front').

    With `smooth` (near model only), the rings and the stations are control points: points are
    inserted round each ring and new sections between the stations, on splines through the
    authored points, by the density rule (at most `max_steps` pieces per span). Ring points in
    `corners` and sections in `station_corners` stay hard edges, as does any point that turns by
    more than `corner_angle` degrees. `cell(i, j)` still gets authored indices: an inserted face
    takes the cell of the authored quad it lies on."""
    if len(sections) < 2:
        raise ValueError('a loft needs two sections')
    per_face = callable(cell)
    if per_face and cap_cell is None and (cap_back or cap_front):
        raise ValueError(f'{name}: a cell function needs a cap_cell for the caps')
    cap_of = cap_cell if callable(cap_cell) else (lambda end: cap_cell or cell)
    count = len(sections[0][1])
    for _, ring in sections:
        if len(ring) != count:
            raise ValueError(f'{name}: every section needs {count} points')
    # Grid of vehicle-frame points: grid[s][j] is ring point j of section s.
    grid = [[(x, y, z) for x, y in ring] for z, ring in sections]
    ring_src = list(range(count))
    station_src = list(range(len(sections) - 1))
    hard_ring, hard_station = set(), set()
    if smooth and not FAR:
        limit = math.radians(corner_angle)
        rings2d = [[(x, y) for x, y, _ in row] for row in grid]
        hard_sets = [_corners_of(r, True, corners, limit) for r in rings2d]
        steps = _grid_steps(rings2d, True, hard_sets, max_steps)
        new_rows = []
        for row, r2, hard in zip(grid, rings2d, hard_sets):
            pts, ring_src = _resample(r2, True, steps, hard)
            new_rows.append([(x, y, row[0][2]) for x, y in pts])
        grid = new_rows
        hard_ring = {i for i, k in enumerate(ring_src) if (i == 0 or ring_src[i - 1] != k) and k in set(c % count for c in corners)}
        lines = [[row[j] for row in grid] for j in range(len(grid[0]))]
        line_hard = [_corners_of(line, False, station_corners, limit) for line in lines]
        steps = _grid_steps(lines, False, line_hard, max_steps)
        new_lines = []
        for line, hard in zip(lines, line_hard):
            pts, station_src = _resample(line, False, steps, hard)
            new_lines.append(pts)
        grid = [[tuple(new_lines[j][s]) for j in range(len(new_lines))] for s in range(len(new_lines[0]))]
        first = [s for s in range(len(station_src)) if s == 0 or station_src[s - 1] != station_src[s]]
        hard_station = {s for s in first if station_src[s] in set(station_corners)}
    count = len(grid[0])
    bm = new_bmesh()
    rings = [[bm.verts.new(V(*p)) for p in row] for row in grid]
    hard_edges = []
    for s, (a, b) in enumerate(zip(rings, rings[1:])):
        for i in range(count):
            j = (i + 1) % count
            face = bm.faces.new((a[i], a[j], b[j], b[i]))
            if per_face:
                fill_cell(bm, [face], cell(station_src[s], ring_src[i]))
            if i in hard_ring:
                hard_edges.append((a[i], b[i]))
    for s in hard_station:
        ring = rings[s]
        hard_edges.extend((ring[i], ring[(i + 1) % count]) for i in range(count))
    if hard_edges:
        _mark_hard(bm, hard_edges)
    if cap_back:
        face = bm.faces.new(list(reversed(rings[0])))
        if per_face:
            fill_cell(bm, [face], cap_of('back'))
    if cap_front:
        face = bm.faces.new(rings[-1])
        if per_face:
            fill_cell(bm, [face], cap_of('front'))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    _finish_bmesh(bm)
    if not per_face:
        fill_cell(bm, bm.faces, cell)
    return new_object(name, bm)


def extrude(name, profile, width, cell, x=0.0, bevel=0.0, segments=None, smooth=False, corners=(),
            corner_angle=55, max_steps=2):
    """Side profile extruded across x. `profile` is a closed outline of (z, y) points; the solid
    spans `width` centred on `x`. `bevel` rounds the edges with `segments` (by `bevel_segments`).

    With `smooth` (near model only), the outline is resampled on a spline through its points by
    the density rule; points in `corners`, and turns above `corner_angle` degrees, stay hard.
    A smooth extrusion bevels only its hard edges, not the edges along the curve."""
    segments = bevel_segments(segments, (width,))
    resampled = smooth and not FAR
    if resampled:
        limit = math.radians(corner_angle)
        hard = _corners_of(profile, True, corners, limit)
        profile, _ = _resample(profile, True, _span_steps(profile, True, hard, max_steps), hard)
    bm = new_bmesh()
    # Faces are made one by one, not by an extrude operator, so their order (and the exported
    # bytes) is the same on every run.
    left = [bm.verts.new(V(x + width / 2, y, z)) for z, y in profile]
    right = [bm.verts.new(V(x - width / 2, y, z)) for z, y in profile]
    bm.faces.new(left)
    bm.faces.new(list(reversed(right)))
    count = len(profile)
    for i in range(count):
        j = (i + 1) % count
        bm.faces.new((left[j], left[i], right[i], right[j]))
    if bevel > 0:
        edges = list(bm.edges)
        if resampled:
            _finish_bmesh(bm)
            bm.normal_update()
            edges = [e for e in edges if len(e.link_faces) == 2
                     and e.link_faces[0].normal.angle(e.link_faces[1].normal, 0.0) > math.radians(30)]
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=segments, affect='EDGES', profile=0.5)
    _finish_bmesh(bm)
    fill_cell(bm, bm.faces, cell)
    return new_object(name, bm)


def cylinder(name, a, b, radius, cell, segments=8, radius_b=None, caps=True):
    """Cylinder (or cone with `radius_b`) whose axis runs from `a` to `b`."""
    pa, pb = V(*a), V(*b)
    axis = pb - pa
    if axis.length <= 0:
        raise ValueError(f'{name}: the ends must differ')
    bm = new_bmesh()
    bmesh.ops.create_cone(
        bm, cap_ends=caps, cap_tris=False, segments=segments, radius1=radius,
        radius2=radius if radius_b is None else radius_b, depth=axis.length,
    )
    rot = Vector((0, 0, 1)).rotation_difference(axis.normalized()).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation((pa + pb) / 2) @ rot, verts=bm.verts)
    _finish_bmesh(bm)
    fill_cell(bm, bm.faces, cell)
    return new_object(name, bm)


def _revolve(bm, rings, segments):
    """Rings of (axial x, radius) around the x axis; returns the vertex loops (None for a hub)."""
    loops = []
    for ax, r in rings:
        if r == 0:
            loops.append(bm.verts.new(V(ax, 0, 0)))
            continue
        loop = []
        for i in range(segments):
            t = 2 * math.pi * i / segments
            loop.append(bm.verts.new(V(ax, r * math.cos(t), r * math.sin(t))))
        loops.append(loop)
    return loops


def _band(bm, a, b, segments):
    """Faces between two loops, or a fan when one is a hub vertex."""
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        if isinstance(a, list) and isinstance(b, list):
            faces.append(bm.faces.new((a[i], a[j], b[j], b[i])))
        elif isinstance(a, list):
            faces.append(bm.faces.new((a[i], a[j], b)))
        else:
            faces.append(bm.faces.new((a, b[j], b[i])))
    return faces


def _wheel_far(bm, kind, spec):
    """Far wheel: 12 segments for one face (car, truck, bus), 10 for both faces (bikes), with
    alternating spoke faces so a spin shows. 120 triangles."""
    segments = 10 if kind.startswith('bike') else 12
    r, w, rim = spec['radius'], spec['width'], spec['rim'] * spec['radius']
    h = w / 2
    if kind.startswith('bike'):
        rings = [(-(h - 0.1 * w), 0), (-(h - 0.22 * w), rim), (-h, rim), (-h, r), (h, r), (h, rim), (h - 0.22 * w, rim), (h - 0.1 * w, 0)]
        cells = ['spokes', 'chrome', 'rubber', 'rubber', 'rubber', 'chrome', 'spokes']
    else:
        rings = [(-h, 0), (-h, r), (h - 0.18 * w, r), (h, 0.9 * r), (h, rim), (h - 0.22 * w, rim), (h - 0.12 * w, 0)]
        cells = ['rubber', 'rubber', 'rubber', 'rubber', 'chrome', 'spokes']
    loops = _revolve(bm, rings, segments)
    for (a, b), cell in zip(zip(loops, loops[1:]), cells):
        faces = _band(bm, a, b, segments)
        if cell == 'spokes':
            fill_cell(bm, faces[0::2], 'chrome')
            fill_cell(bm, faces[1::2], 'rim-dark')
        else:
            fill_cell(bm, faces, cell)
    _finish_bmesh(bm)


# Near wheel profiles as (axial x, radius) in units of the half width h, the tyre radius r, the
# rim radius ri and the tyre height t = r - ri, from the inner face to the outer one.
SPOKES = 5


def _near_profile(kind, spec):
    r, w = spec['radius'], spec['width']
    ri = spec['rim'] * r
    h = w / 2
    t = r - ri
    if kind.startswith('bike'):
        # Both faces show: hub cap, dished rim, rim lip, a round-crowned tyre, and back again.
        # Half profile from the hub out to the crown, with the cell of the band to the next point.
        half = [(0.75, 0), (0.55, 0.3 * ri), (0.7, ri), (1.0, ri + 0.06 * t), (0.97, ri + 0.58 * t), (0.42, r)]
        bands = ['chrome', 'rim-dark', 'chrome', 'rubber', 'rubber']
        rings = [(-ax * h, rad) for ax, rad in half] + [(ax * h, rad) for ax, rad in reversed(half)]
        cells = bands + ['rubber'] + list(reversed(bands))
        dishes = [(-1, (-0.55 * h, 0.3 * ri), (-0.7 * h, ri)), (1, (0.55 * h, 0.3 * ri), (0.7 * h, ri))]
        return rings, cells, dishes
    # One face shows: a plain inner face, a rounded shoulder (three bands) and sidewall outside,
    # the rim lip, a dished rim face and a domed hub cap.
    rings = [(-h, 0), (-h, 0.88 * r), (-h + 0.15 * w, r), (h - 0.2 * w, r), (h - 0.1 * w, 0.99 * r),
             (h - 0.035 * w, 0.955 * r), (h, 0.89 * r), (h, ri + 0.04 * t), (h - 0.06 * w, ri),
             (h - 0.24 * w, 0.32 * ri), (h - 0.1 * w, 0)]
    cells = ['rubber', 'rubber', 'rubber', 'rubber', 'rubber', 'rubber', 'rubber', 'chrome', 'rim-dark', 'chrome']
    dishes = [(1, (h - 0.24 * w, 0.32 * ri), (h - 0.06 * w, ri))]
    return rings, cells, dishes


def _spokes(bm, dish, h, segments):
    """Five raised spokes on a dished rim face. `dish` is (side, hub end, rim end) of the dish
    line in (axial, radius); the spokes stand out towards `side` and stay inside the width."""
    side, (a_hub, r_hub), (a_rim, r_rim) = dish
    thick, sink = 0.012, 0.004
    out = Vector(V(side, 0, 0))
    for k in range(SPOKES):
        centre = math.pi / 2 + 2 * math.pi * k / SPOKES
        ends = []
        for f, half_width in ((0.0, 0.02), (0.94, 0.028)):
            rho = r_hub + (r_rim - r_hub) * f
            ax = a_hub + (a_rim - a_hub) * f
            top = ax + side * thick
            top = max(-h + 0.003, min(h - 0.003, top))
            base = ax - side * sink
            da = half_width / rho
            row = []
            for t in (centre - da, centre + da):
                c, s_ = math.cos(t), math.sin(t)
                row.append((bm.verts.new(V(base, rho * c, rho * s_)), bm.verts.new(V(top, rho * c, rho * s_))))
            ends.append(row)
        (h0b, h0t), (h1b, h1t) = ends[0]
        (r0b, r0t), (r1b, r1t) = ends[1]
        tangent = Vector(V(0, -math.sin(centre), math.cos(centre)))
        for verts, toward in (((h0t, h1t, r1t, r0t), out), ((h0b, h0t, r0t, r0b), -tangent),
                              ((h1t, h1b, r1b, r1t), tangent)):
            face = bm.faces.new(verts)
            face.normal_update()
            if face.normal.dot(toward) < 0:
                face.normal_flip()
            fill_cell(bm, [face], 'chrome')


def _wheel_near(bm, kind, spec):
    """Near wheel: 24 segments for car, truck and bus (one face shown), 20 for bikes (both
    faces), a tyre with a rounded shoulder, a rim lip, a dished face with five raised spokes
    and a hub cap. About 460 triangles."""
    segments = 20 if kind.startswith('bike') else 24
    rings, cells, dishes = _near_profile(kind, spec)
    loops = _revolve(bm, rings, segments)
    for (a, b), cell in zip(zip(loops, loops[1:]), cells):
        fill_cell(bm, _band(bm, a, b, segments), cell)
    _finish_bmesh(bm)
    for dish in dishes:
        _spokes(bm, dish, spec['width'] / 2, segments)


def wheel_mesh(name, kind):
    """Canonical wheel of a kind from manifest.json, built around its own axle at the origin:
    axle along x, outer face towards +x. The near model's wheel is round with spokes (see
    `_wheel_near`); the far model's is the light 120-triangle wheel (`_wheel_far`). Bike wheels
    show both faces and are centred on x = 0."""
    spec = wheel_spec(kind)
    bm = new_bmesh()
    (_wheel_far if FAR else _wheel_near)(bm, kind, spec)
    return new_object(name, bm)


def wheel(name, kind, at, right=False):
    """Wheel node on its axle at `at` (vehicle frame; y must equal the tyre radius). A right-hand
    wheel is the left one turned half round about the vertical, baked into the mesh, so the node
    keeps a translation only."""
    spec = wheel_spec(kind)
    if abs(at[1] - spec['radius']) > 1e-4:
        raise ValueError(f"{name}: axle height {at[1]} must equal the {kind} tyre radius {spec['radius']}")
    obj = wheel_mesh(name, kind)
    obj[WHEEL_PROP] = kind
    if right:
        obj.data.transform(Matrix.Rotation(math.pi, 4, 'Z'))
    obj.location = V(*at)
    finish(obj, angle=40, weighted=False)
    return obj


def anchor(name, at):
    """Empty node at a vehicle-frame point (rider `seat`, passenger `pillion`)."""
    obj = bpy.data.objects.new(name, None)
    obj.location = V(*at)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def mirrored(obj, name=None):
    """Copy of a part mirrored across x = 0 (left to right), normals kept outward."""
    copy = obj.copy()
    copy.data = obj.data.copy()
    copy.name = name or f'{obj.name}-mirror'
    copy.data.transform(Matrix.Scale(-1, 4, (1, 0, 0)))
    copy.data.flip_normals()
    bpy.context.scene.collection.objects.link(copy)
    return copy


def pair(obj):
    """A left-side part joined with its mirror on the right side."""
    return join(obj.name, [obj, mirrored(obj)])


_FACING = {'front': (0, 0, 1), 'rear': (0, 0, -1), 'left': (1, 0, 0), 'right': (-1, 0, 0), 'up': (0, 1, 0)}


def lens(name, at, size, cell, facing='front', depth=0.03, bevel=0.006):
    """Lamp lens, plate or badge-free panel: a thin bevelled block of `size` (width, height)
    centred on `at`, its face towards `facing` (front, rear, left, right, up)."""
    w, h = size
    nx, ny, nz = _FACING[facing]
    if nz:
        dims = (w, h, depth)
    elif nx:
        dims = (depth, h, w)
    else:
        dims = (w, depth, h)
    return box(name, dims, at, cell, bevel=min(bevel, depth / 2.5, w / 3, h / 3))


def plate(name, at, facing='front', cell='plate-white', size=(0.52, 0.12)):
    """Blank number plate (no text). Cars carry a long plate front and rear; motorbikes a
    smaller rear plate (pass `size=(0.19, 0.14)`). Commercial vehicles use `plate-yellow`."""
    return lens(name, at, size, cell, facing=facing, depth=0.012, bevel=0.003)


def panel(name, corners, cell):
    """Single-sided flat panel (window, grille insert) through vehicle-frame corners, listed
    anticlockwise as seen from the side it faces. Set it 5-10 mm proud of the surface."""
    bm = new_bmesh()
    face = bm.faces.new([bm.verts.new(V(*c)) for c in corners])
    fill_cell(bm, [face], cell)
    return new_object(name, bm)


def side_mirror(name, at, housing=(0.08, 0.1, 0.16), cell='trim-black'):
    """Pair of door mirrors: housing centred on the left one at `at`, a short stalk back to
    the door, and a `glass` face towards the rear. Mirrors count in the declared width."""
    hw, hh, hl = housing
    x, y, z = at
    parts = [
        box(f'{name}-housing', (hl, hh, hw), at, cell, bevel=0.015),
        box(f'{name}-stalk', (hl * 0.5, 0.03, 0.05), (x - hl * 0.55, y - hh * 0.2, z + hw * 0.1), cell),
        lens(f'{name}-glass', (x, y, z - hw / 2 - 0.004), (hl * 0.85, hh * 0.8), 'glass-light', facing='rear', depth=0.006),
    ]
    return pair(join(name, parts))


def door_mirror(name, at, size=(0.16, 0.1, 0.08), cell='trim-black', stalk=True):
    """Light pair of door mirrors (about 40 triangles each): a housing with chamfered corners
    (an eight-sided outline seen from behind) centred on the left one at `at`, a stalk back
    towards the door and a `glass-light` face towards the rear. `size` is (out along x, height,
    depth along z). Leave out the stalk when the housing already meets the body. Mirrors count
    in the declared width."""
    sx, sy, sz = size
    x, y, z = at
    cx, cy = 0.3 * sx, 0.3 * sy
    outline = [(x - sx / 2 + cx, y - sy / 2), (x + sx / 2 - cx, y - sy / 2), (x + sx / 2, y - sy / 2 + cy),
               (x + sx / 2, y + sy / 2 - cy), (x + sx / 2 - cx, y + sy / 2), (x - sx / 2 + cx, y + sy / 2),
               (x - sx / 2, y + sy / 2 - cy), (x - sx / 2, y - sy / 2 + cy)]
    bm = new_bmesh()
    back = [bm.verts.new(V(px, py, z - sz / 2)) for px, py in outline]
    front = [bm.verts.new(V(px, py, z + sz / 2)) for px, py in outline]
    glass = bm.faces.new(back)
    bm.faces.new(list(reversed(front)))
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        bm.faces.new((back[i], back[j], front[j], front[i]))
    _finish_bmesh(bm)
    fill_cell(bm, bm.faces, cell)
    fill_cell(bm, [glass], 'glass-light')
    housing = new_object(f'{name}-housing', bm)
    parts = [housing]
    if stalk:
        parts.append(box(f'{name}-stalk', (sx * 0.45, 0.03, 0.04), (x - sx * 0.62, y - sy * 0.25, z + sz * 0.15), cell))
    return pair(join(name, parts))


def decal(name, target, grid, cell, offset=0.01, skirt='trim-black'):
    """Thin shell laid onto a curved `target` surface (lamp lens, grille, door handle), so it
    follows the body and can wrap round a corner. `grid` is a list of rows, each a list of
    (point, outward) vehicle-frame pairs; every point is moved onto the target by a ray from
    outside along -outward, then `offset` out along the surface normal. `cell` is one name or a
    function `cell(row, column)` of each quad. `skirt` closes the rim down to the surface in that
    cell (None for no rim). Build decals before joining the target."""
    bpy.context.view_layer.update()
    inv = target.matrix_world.inverted()
    rot = inv.to_3x3()
    mw = target.matrix_world

    def project(point, outward):
        out = Vector(V(*outward)).normalized()
        origin = V(*point) + out * 0.5
        hit, loc, normal, _ = target.ray_cast(inv @ origin, (rot @ -out).normalized())
        if not hit:
            raise ValueError(f'{name}: no surface under {point}')
        loc = mw @ loc
        n = (mw.to_3x3() @ normal).normalized()
        return loc + n * offset, loc - n * 0.003

    bm = new_bmesh()
    tops, bases = [], []
    for row in grid:
        t_row, b_row = [], []
        for point, outward in row:
            top, base = project(point, outward)
            t_row.append(bm.verts.new(top))
            b_row.append(bm.verts.new(base))
        tops.append(t_row)
        bases.append(b_row)
    rows, cols = len(grid), len(grid[0])
    centre = sum((v.co for r in tops for v in r), Vector()) / (rows * cols)

    def outward_face(verts, cell_name, toward):
        face = bm.faces.new(verts)
        face.normal_update()
        if face.normal.dot(toward) < 0:
            face.normal_flip()
        fill_cell(bm, [face], cell_name)
        return face

    for r in range(rows - 1):
        for c in range(cols - 1):
            quad = (tops[r][c], tops[r][c + 1], tops[r + 1][c + 1], tops[r + 1][c])
            out = sum((Vector(V(*grid[r + a][c + b][1])) for a in (0, 1) for b in (0, 1)), Vector())
            outward_face(quad, cell(r, c) if callable(cell) else cell, out)
    if skirt:
        rim = ([(0, c) for c in range(cols)] + [(r, cols - 1) for r in range(1, rows)]
               + [(rows - 1, c) for c in range(cols - 2, -1, -1)] + [(r, 0) for r in range(rows - 2, 0, -1)])
        for (r0, c0), (r1, c1) in zip(rim, rim[1:] + rim[:1]):
            a, b = tops[r0][c0], tops[r1][c1]
            mid = (a.co + b.co) / 2
            outward_face((a, b, bases[r1][c1], bases[r0][c0]), skirt, mid - centre)
    return new_object(name, bm)


def arch(z, radius, y, segments=None, front_to_back=True):
    """Points of a wheel-arch cut-out for a side profile of (z, y) points: a half circle over
    the axle at `z`, from bumper line height `y`. Splice it into an `extrude` outline that runs
    along the sill; `front_to_back` gives the point order of an outline drawn from front to back.
    `segments` defaults to 12 in the near model (15 degrees a face) and 6 in the far model."""
    if segments is None:
        segments = 6 if FAR else 12
    pts = []
    for i in range(segments + 1):
        t = math.pi * i / segments
        pts.append((z + radius * math.cos(t), y + radius * math.sin(t)))
    return pts if front_to_back else list(reversed(pts))


def join(name, objs):
    """Joins parts into one mesh object named `name` (transforms applied)."""
    objs = [o for o in objs if o is not None]
    if not objs:
        raise ValueError(f'{name}: nothing to join')
    target = objs[0]
    with bpy.context.temp_override(active_object=target, selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    target.name = name
    target.data.name = name
    return target


def recentre(objs):
    """Moves the objects together so the bounding box of their meshes is centred on x = 0 and
    z = 0 (vehicle frame); heights stay. A wheel node counts as its round tyre (manifest radius
    and width), not its polygon, so the near and far models of a key shift alike. Returns the
    shift (x, z) applied."""
    bpy.context.view_layer.update()
    xs, zs = [], []
    for obj in objs:
        if obj.type != 'MESH':
            continue
        if WHEEL_PROP in obj:
            spec = wheel_spec(obj[WHEEL_PROP])
            x, _, z = VF(obj.matrix_world.translation)
            xs += [x - spec['width'] / 2, x + spec['width'] / 2]
            zs += [z - spec['radius'], z + spec['radius']]
            continue
        for corner in obj.bound_box:
            x, _, z = VF(obj.matrix_world @ Vector(corner))
            xs.append(x)
            zs.append(z)
    dx = -(min(xs) + max(xs)) / 2
    dz = -(min(zs) + max(zs)) / 2
    for obj in objs:
        obj.location += V(dx, 0, dz)
    bpy.context.view_layer.update()
    return dx, dz


def finish(obj, angle=None, weighted=True):
    """Smooth shading with sharp edges above `angle` degrees (default 40 in the near model, 35 in
    the far model) and on edges a builder marked hard, plus face-weighted normals so flat panels
    stay flat. The modifier is applied on export."""
    if angle is None:
        angle = 35 if FAR else 40
    mesh = obj.data
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(angle))
    if mesh.attributes.get(HARD_ATTR) is not None:
        # Get or create the sharp layer first: adding an attribute can invalidate one already held.
        sharp = mesh.attributes.get('sharp_edge') or mesh.attributes.new('sharp_edge', 'BOOLEAN', 'EDGE')
        hard = mesh.attributes[HARD_ATTR]
        for i, item in enumerate(hard.data):
            if item.value:
                sharp.data[i].value = True
        mesh.attributes.remove(mesh.attributes[HARD_ATTR])
    if weighted and not any(m.type == 'WEIGHTED_NORMAL' for m in obj.modifiers):
        mod = obj.modifiers.new('weighted-normals', 'WEIGHTED_NORMAL')
        mod.keep_sharp = True
        mod.mode = 'FACE_AREA'
    return obj
