# SPDX-License-Identifier: GPL-2.0-or-later
"""Primitive builders in the vehicle frame (x left, y up, z front, metres).

Every builder returns a linked mesh object with the palette material and the cell face attribute
set on every face. Geometry is written in place (object at the origin), except wheels, whose
object sits on the axle. Combine parts with `join`, then `finish` for shading.
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from .core import V, VF, fill_cell, new_bmesh, new_object, wheel_spec


def _finish_bmesh(bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)


def box(name, size, at, cell, bevel=0.0, segments=1):
    """Box of `size` (width x, height y, length z) centred on `at`, with optional edge bevel."""
    w, h, l = size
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


def loft(name, sections, cell, cap_back=True, cap_front=True, cap_cell=None):
    """Skin through cross sections. `sections` is a list of (z, ring) from the back to the front,
    each ring a closed list of (x, y) points with the same count. Ends are capped as n-gons.

    `cell` is one cell name for every face, or a function `cell(i, j)` giving the cell of the
    quad between sections `i` and `i + 1` and ring points `j` and `j + 1`; then the caps take
    `cap_cell` (a name, or a function of 'back' or 'front')."""
    if len(sections) < 2:
        raise ValueError('a loft needs two sections')
    per_face = callable(cell)
    if per_face and cap_cell is None and (cap_back or cap_front):
        raise ValueError(f'{name}: a cell function needs a cap_cell for the caps')
    cap_of = cap_cell if callable(cap_cell) else (lambda end: cap_cell or cell)
    count = len(sections[0][1])
    bm = new_bmesh()
    rings = []
    for z, ring in sections:
        if len(ring) != count:
            raise ValueError(f'{name}: every section needs {count} points')
        rings.append([bm.verts.new(V(x, y, z)) for x, y in ring])
    for s, (a, b) in enumerate(zip(rings, rings[1:])):
        for i in range(count):
            j = (i + 1) % count
            face = bm.faces.new((a[i], a[j], b[j], b[i]))
            if per_face:
                fill_cell(bm, [face], cell(s, i))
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


def extrude(name, profile, width, cell, x=0.0, bevel=0.0):
    """Side profile extruded across x. `profile` is a closed outline of (z, y) points; the solid
    spans `width` centred on `x`."""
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
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, affect='EDGES', profile=0.5)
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


def wheel_mesh(name, kind):
    """Canonical wheel of a kind from manifest.json, built around its own axle at the origin:
    axle along x, outer face towards +x, a tyre and a rim with alternating spokes so a spin
    shows. Car, truck and bus wheels show one face (12 segments); bike wheels show both
    (10 segments). Both come to 120 triangles."""
    spec = wheel_spec(kind)
    segments = 10 if kind.startswith('bike') else 12
    r, w, rim = spec['radius'], spec['width'], spec['rim'] * spec['radius']
    h = w / 2
    bm = new_bmesh()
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
    return new_object(name, bm)


def wheel(name, kind, at, right=False):
    """Wheel node on its axle at `at` (vehicle frame; y must equal the tyre radius). A right-hand
    wheel is the left one turned half round about the vertical, baked into the mesh, so the node
    keeps a translation only."""
    spec = wheel_spec(kind)
    if abs(at[1] - spec['radius']) > 1e-4:
        raise ValueError(f"{name}: axle height {at[1]} must equal the {kind} tyre radius {spec['radius']}")
    obj = wheel_mesh(name, kind)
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


def arch(z, radius, y, segments=6, front_to_back=True):
    """Points of a wheel-arch cut-out for a side profile of (z, y) points: a half circle over
    the axle at `z`, from bumper line height `y`. Splice it into an `extrude` outline that runs
    along the sill; `front_to_back` gives the point order of an outline drawn from front to back."""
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
    z = 0 (vehicle frame); heights stay. Returns the shift (x, z) applied."""
    bpy.context.view_layer.update()
    xs, zs = [], []
    for obj in objs:
        if obj.type != 'MESH':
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


def finish(obj, angle=35, weighted=True):
    """Smooth shading with sharp edges above `angle` degrees, plus face-weighted normals so flat
    panels stay flat. The modifier is applied on export."""
    mesh = obj.data
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(angle))
    if weighted and not any(m.type == 'WEIGHTED_NORMAL' for m in obj.modifiers):
        mod = obj.modifiers.new('weighted-normals', 'WEIGHTED_NORMAL')
        mod.keep_sharp = True
        mod.mode = 'FACE_AREA'
    return obj
