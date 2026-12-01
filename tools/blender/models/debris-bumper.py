# SPDX-License-Identifier: GPL-2.0-or-later
"""Debris bumper: a car's front bumper cover torn off in a crash, lying on the road the right way up.

The cover is the sedan's front bumper. Up its face, from the road: the black lower lip, a rounded
splitter narrower than the cover, the lower intake (black slats on a dark ground) with the blank
plate on its middle, then the paint of the upper roll, which runs back over the top to the cut
upper lip at the back. An indicator sits at each end of the intake, level with it, as on the
sedan. The intake and the plate are raised panels laid onto the face, the plate on the intake,
each with round corners and an edge that slopes down gently enough to shade round, and the
indicators are flat lenses with round corners just off the face, as the sedan's.

The cover is one loft across the car (x) of a solid cross section: the outer face from its foot
behind the lower lip up over the roll and down to the upper lip; the underside on the road is
left out, since debris only turns about the vertical and is never seen from below. The face
points are placed so the section turns by under 40 degrees at each, so it shades smooth. The
cover is straight across the middle, under the whole intake; from there to each end its outline
is one quarter ellipse about as long as the cover is tall: each station shrinks the section
towards the middle of its foot on the road by the ellipse's height there, and sweeps it back a
little, so the top runs in one curve down into a round nose, the bottom stays on the road and the
cap left at the tip is tiny. The stations stand where the outline has turned by even steps of
9 degrees, so they crowd towards the tip. The lip is a loft of its own along the face's foot, its
bottom and back left out; its ends round off towards the road on a quarter ellipse, inside the
cover's outline.
"""


import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import V, fill_cell, model_spec, new_bmesh, new_object, reset_scene  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import finish, join, loft, recentre  # noqa: E402

KEY = 'debris-bumper'
PAINT = 'paint-silver'
reset_scene()
spec = model_spec(KEY)
HALF = spec['size'][0] / 2

# Cross section as (w, y): w towards the front of the cover, y up. From the foot of the face on
# the road (behind the lower lip) up the near-vertical face, over the roll, down the back to the
# cut upper lip, and back to the road; the last span is the underside.
PROFILE = [(0.176, 0.0), (0.178, 0.06), (0.156, 0.138), (0.12, 0.218), (0.085, 0.262),
           (0.035, 0.300), (-0.02, 0.315), (-0.075, 0.305), (-0.12, 0.272), (-0.158, 0.212),
           (-0.176, 0.0)]
TOP = max(y for _, y in PROFILE)
UNDERSIDE = len(PROFILE) - 1
# Lower lip section about the face's foot, as (w from the foot, y): a rounded splitter on the road
# jutting 1.5 cm, as the sedan's, its back inside the cover.
LIP_RING = [(-0.012, 0.0), (0.008, 0.0), (0.015, 0.022), (0.008, 0.046), (-0.012, 0.056)]

STRAIGHT = 0.55          # half width of the straight middle; the quarter ellipse runs from here
INTAKE_HALF = 0.53
LIP_HALF = 0.6           # the lip's ends round off from here
LIP_END = 0.07           # over this much more, a little more than the lip is tall
SWEEP = 0.04             # how far the section has swept back where it has shrunk to nothing
ELLIPSE = HALF - STRAIGHT


def angle_at(x):
    """Angle round the quarter ellipse at x (0 up to the end of the straight middle)."""
    return math.degrees(math.asin(min(1.0, max(0.0, (abs(x) - STRAIGHT) / ELLIPSE))))


# Stations of the right half as angles round the quarter ellipse: its start, and from there to the
# tip nine stations at even steps of the outline's own direction, so the top turns by the same
# small angle, 9 degrees, at every station and at the cap. The ellipse turns fastest near the tip,
# so the stations crowd there.
TIP_STATIONS = 9


def even_turns(start, count, aspect):
    """`count` angles round a quarter ellipse of height / length `aspect` after angle `start`
    (degrees), at which its tangent turns by equal steps from there to the tip, one step being
    left for the cap."""
    turned = math.degrees(math.atan(aspect * math.tan(math.radians(start))))
    step = (90 - turned) / (count + 1)
    return [math.degrees(math.atan(math.tan(math.radians(turned + step * k)) / aspect))
            for k in range(1, count + 1)]


ANGLES = [0] + even_turns(0, TIP_STATIONS, TOP / ELLIPSE)
HALF_STATIONS = [STRAIGHT + ELLIPSE * math.sin(math.radians(a)) for a in ANGLES]


def section(x, ring=PROFILE, foot=None):
    """Closed cross section at x as (w, y), shrunk towards the middle of its foot by the
    ellipse's height there and swept back. With `foot`, `ring` is laid about the face's foot
    instead, keeping its own size: the lip follows the face without shrinking."""
    scale = math.cos(math.radians(angle_at(x)))
    mid = (PROFILE[0][0] + PROFILE[-1][0]) / 2
    back = SWEEP * (1 - scale)
    if foot is None:
        return [(mid + scale * (w - mid) - back, scale * y) for w, y in ring]
    face = mid + scale * (PROFILE[0][0] - mid) - back
    return [(face + w * foot, y * foot) for w, y in ring]


def lofted(name, stations, ring_of, cell, cap_cell):
    """Loft across the car through the rings `ring_of(x)` at `stations`, in the vehicle frame."""
    # The loft runs along its own z: the ring's first coordinate is -w, so a quarter turn about the
    # vertical afterwards brings the loft's z onto x and the section's w onto the front (+z).
    obj = loft(name, [(x, [(-w, y) for w, y in ring_of(x)]) for x in stations], cell, cap_cell=cap_cell)
    obj.data.transform(Matrix.Rotation(math.pi / 2, 4, 'Z'))
    return obj


xs = sorted({-x for x in HALF_STATIONS} | set(HALF_STATIONS))


def cell(i, j):
    """Cell of the quad between stations i and i + 1, ring span j: paint, but for the bare
    plastic of the underside on the road."""
    return 'dark-grey' if j == UNDERSIDE else PAINT


def drop_hidden(obj, hidden):
    """Removes the faces of `obj` whose Blender-frame normal passes `hidden`: faces on the road or
    inside the cover, never seen, since debris only turns about the vertical."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if hidden(f.normal)], context='FACES_ONLY')
    bm.to_mesh(obj.data)
    bm.free()


shell = lofted('shell', xs, section, cell, PAINT)
drop_hidden(shell, lambda n: n.z < -0.9)          # the underside on the road

# The lip's ends round off in front view: a quarter ellipse a little longer than the lip is
# tall, its height shrinking towards its foot, with stations at even turns of its outline. It
# also takes the cover's first station, where the face starts to curve back.
LIP_ANGLES = [0] + even_turns(0, 4, LIP_RING[-1][1] / LIP_END)
LIP_TIPS = [(LIP_HALF + LIP_END * math.sin(math.radians(a)), math.cos(math.radians(a))) for a in LIP_ANGLES]
lip_half = [(STRAIGHT, 1.0)] + LIP_TIPS
lip_size = dict([(-x, f) for x, f in lip_half] + lip_half)
lip = lofted('lip', sorted(lip_size), lambda x: section(x, LIP_RING, lip_size[x]), 'trim-black', 'trim-black')
# Its bottom lies on the road and its back inside the cover.
drop_hidden(lip, lambda n: n.z < -0.9 or n.y > 0.7)
ground = Matrix.Translation((0, 0, -min(v.co.z for v in shell.data.vertices)))
for obj in (shell, lip):
    obj.data.transform(ground)


def panel(name, x0, x1, y0, y1, corner, bands, rim_cell, rise, spread, base=0.0, steps=3):
    """Raised panel laid onto the face, seen from the front from x0 to x1 and y0 to y1: an
    outline with its corners rounded by `corner` in `steps` spans each, a top `rise` off the face,
    and an edge that slopes down onto it `spread` outside the outline, gently enough to shade
    round. The top is a strip of rows across the panel, split at the heights in `bands`, a list of
    (top height, cell) from the bottom up. `base` lifts the whole panel, so one panel can lie on
    another."""
    bpy.context.view_layer.update()
    inv = shell.matrix_world.inverted()
    down = (inv.to_3x3() @ Vector(V(0, 0, -1))).normalized()
    cx, half = (x0 + x1) / 2, (x1 - x0) / 2

    def on_face(x, y, lift):
        hit, loc, normal, _ = shell.ray_cast(inv @ V(x, y, 0.6), down)
        if not hit:
            raise ValueError(f'{name}: no face under ({x}, {y})')
        return loc + normal.normalized() * lift

    # Rows (height, half width) from the bottom up: round the lower corners, the band splits, and
    # round the upper corners.
    rows = [(y0 + corner * (1 - math.cos(math.radians(90 * k / steps))),
             half - corner * (1 - math.sin(math.radians(90 * k / steps)))) for k in range(steps + 1)]
    rows += [(y, half) for y, _ in bands[:-1] if y0 + corner < y < y1 - corner]
    rows += [(y1 - (y - y0), e) for y, e in reversed(rows[:steps + 1])]
    rows.sort()

    def band_cell(y_mid):
        return next(c for top, c in bands if y_mid < top)

    bm = new_bmesh()
    normal = on_face(cx, (y0 + y1) / 2, 1.0) - on_face(cx, (y0 + y1) / 2, 0.0)

    def add(verts, toward, cell_name):
        face = bm.faces.new(verts)
        face.normal_update()
        if face.normal.dot(toward) < 0:
            face.normal_flip()
        fill_cell(bm, [face], cell_name)

    left = [bm.verts.new(on_face(cx - e, y, base + rise)) for y, e in rows]
    right = [bm.verts.new(on_face(cx + e, y, base + rise)) for y, e in rows]
    for i in range(len(rows) - 1):
        add((left[i], right[i], right[i + 1], left[i + 1]), normal, band_cell((rows[i][0] + rows[i + 1][0]) / 2))
    # The outline round from the bottom right, and the foot of the edge outside each point, along
    # the outward bisector of its two outline spans.
    outline2d = [(cx + e, y) for y, e in rows] + [(cx - e, y) for y, e in reversed(rows)]
    top = right + left[::-1]
    n = len(outline2d)
    foot = []
    for i, (x, y) in enumerate(outline2d):
        (xp, yp), (xn, yn) = outline2d[i - 1], outline2d[(i + 1) % n]
        out = []
        for (ax, ay), (bx, by) in (((xp, yp), (x, y)), ((x, y), (xn, yn))):
            length = math.hypot(bx - ax, by - ay)
            out.append(((by - ay) / length, -(bx - ax) / length))
        ox, oy = out[0][0] + out[1][0], out[0][1] + out[1][1]
        length = math.hypot(ox, oy)
        foot.append(bm.verts.new(on_face(x + spread * ox / length, y + spread * oy / length, base - 0.002)))
    centre = sum((v.co for v in top), Vector()) / n
    for i in range(n):
        k = (i + 1) % n
        mid = (top[i].co + top[k].co) / 2
        add((top[i], top[k], foot[k], foot[i]), (mid - centre).normalized() + normal.normalized(), rim_cell)
    return new_object(name, bm)


def lens(name, x0, x1, y0, y1, cell_name, corner, lift=0.004, steps=3):
    """Flat lens laid onto the face, as the sedan's indicators: seen from the front, a rectangle
    from x0 to x1 and y0 to y1 with corners rounded by `corner` in `steps` spans each, every
    point `lift` off the face along its normal, with no rim down to the face."""
    bpy.context.view_layer.update()
    inv = shell.matrix_world.inverted()
    down = (inv.to_3x3() @ Vector(V(0, 0, -1))).normalized()
    centres = ((x1 - corner, y0 + corner, -90), (x1 - corner, y1 - corner, 0),
               (x0 + corner, y1 - corner, 90), (x0 + corner, y0 + corner, 180))
    bm = new_bmesh()
    verts = []
    for cx, cy, start in centres:
        for k in range(steps + 1):
            a = math.radians(start + 90 * k / steps)
            hit, loc, normal, _ = shell.ray_cast(inv @ V(cx + corner * math.cos(a), cy + corner * math.sin(a), 0.6), down)
            if not hit:
                raise ValueError(f'{name}: no face under the lens')
            verts.append(bm.verts.new(loc + normal.normalized() * lift))
    face = bm.faces.new(verts)
    face.normal_update()
    if face.normal.dot(Vector(V(0, 0, 1))) < 0:
        face.normal_flip()
    fill_cell(bm, [face], cell_name)
    return new_object(name, bm)


# The intake: four slats, dark and black in turn, on a panel as wide as the straight middle. The
# blank plate lies on its middle; an indicator sits at each end of the intake, level with it.
INTAKE_RISE = 0.004
SLATS = [(0.106, 'dark-grey'), (0.142, 'trim-black'), (0.178, 'dark-grey'), (0.214, 'trim-black')]
intake = panel('intake', -INTAKE_HALF, INTAKE_HALF, 0.07, 0.214, 0.036, SLATS, 'trim-black',
               rise=INTAKE_RISE, spread=0.008)
plate = panel('plate', -0.25, 0.25, 0.086, 0.198, 0.026, [(0.198, 'plate-white')], 'plate-white',
              rise=0.008, spread=0.01, base=INTAKE_RISE)
indicators = [lens(f'indicator-{k}', x0, x0 + 0.085, 0.115, 0.16, 'indicator', 0.016)
              for k, x0 in ((0, 0.58), (1, -0.665))]

# The panels' edges slope by under 40 degrees and the lip's section turns by up to 50, so the
# smoothing angle sits above that: every edge of the cover shades round.
body = finish(join('body', [shell, lip, intake, plate, *indicators]), angle=55, weighted=False)
recentre([body])
export_model(KEY, body)
