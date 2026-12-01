# SPDX-License-Identifier: GPL-2.0-or-later
"""Debris tyre: a car wheel torn off in a crash, lying on its side on the road, rim face up.

It is the car wheel of the manifest, built from the canonical wheel's own builders (`_revolve`,
`_band`) on the car kind's radius, width and rim, but lying large in view on the road, so it gets
more faces round: every loop of the tyre has the same 34 segments, so the outline seen from any
side runs through one column of points and stays one round curve, against the 24 of a wheel on a
car. The rim lip has 28 segments and the hub cap 12; bands between loops of different counts are
zipped by angle. The profile is the canonical one from the tread up, with both shoulders rounded
and no joint turning by more than 22.5 degrees: from its edge on the road the tyre rolls onto
the tread in two spans, then the flat tread, the upper shoulder in three bands onto the flat
sidewall, the chrome rim lip, the dished `rim-dark` face with five raised round `chrome` spokes,
and a low hub cap shaded round. The spokes run from inside the hub cap into the rim lip, so
neither cut end shows. The face that rests on the road is left out, since debris only turns about
the vertical and is never seen from below. Fixed tyre and rim colours; not paintable.
"""

import math
import sys
from pathlib import Path

from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import V, fill_cell, model_spec, new_bmesh, new_object, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import _band, _finish_bmesh, _revolve, finish, recentre  # noqa: E402

KEY = 'debris-tire'
TYRE_SEGMENTS = 34   # round every loop of the tyre
RIM_SEGMENTS = 28    # round the rim lip and the dish's outer edge
HUB_SEGMENTS = 12    # round the hub cap
SPOKES = 5
reset_scene()
spec = model_spec(KEY)
kind = wheel_spec(spec['wheel'])
r, w = kind['radius'], kind['width']
ri = kind['rim'] * r
h = w / 2
t = r - ri

# Every joint of the profile turns the outline by no more than 22.5 degrees, so its side outline
# reads as one round curve. From the edge on the road the tyre rolls onto the tread in two equal
# spans, 36 and 18 degrees off the tread, over 39 mm along the axle, turning by 18 between them
# and onto the tread; the upper shoulder rolls over a 40 mm radius onto the flat sidewall in three
# equal spans, turning by 22.5 at the tread's edge, between the spans and onto the sidewall.
TURN = math.radians(22.5)
FOOT_TURN = math.radians(18)
FOOT = 0.039
FOOT_SPAN = FOOT / (math.cos(FOOT_TURN) + math.cos(2 * FOOT_TURN))
SHOULDER_R = 0.04
SHOULDER_SPAN = SHOULDER_R / sum(math.cos(k * TURN) for k in (1, 2, 3))


def profile():
    """(axial x, radius) of the tyre's loops, from its edge on the road to the sidewall."""
    rise = (FOOT_SPAN * math.sin(2 * FOOT_TURN), FOOT_SPAN * math.sin(FOOT_TURN))
    points = [(-h, r - sum(rise)),
              (-h + FOOT_SPAN * math.cos(2 * FOOT_TURN), r - rise[1]),
              (-h + FOOT, r),
              (h - SHOULDER_R, r)]
    for k in (1, 2, 3):
        x, rad = points[-1]
        points.append((x + SHOULDER_SPAN * math.cos(k * TURN), rad - SHOULDER_SPAN * math.sin(k * TURN)))
    return points


# (axial x, radius): the tyre from its edge on the road, along the tread and over the shoulder to
# the sidewall, on TYRE_SEGMENTS; the sidewall's inner edge (the rim lip's top) and the lip's foot
# on the dish, on RIM_SEGMENTS. Axial -h rests on the road; +h is the outer face, up.
TYRE = profile()
RIM = [(h, ri + 0.04 * t), (h - 0.06 * w, ri)]
# The dish is a shallow cone from the lip's foot down to the hub; it is fanned to the point where
# its line meets the axle, which the hub cap hides. The hub cap is a low, flat cone over a ring
# sunk a little into the dish, shaded round so it reads as a dome.
HUB_BASE = (h - 0.24 * w, 0.32 * ri)
HUB_RISE = 0.09 * w
DISH = (HUB_BASE, RIM[-1])
DISH_SLOPE = (DISH[1][0] - DISH[0][0]) / (DISH[1][1] - DISH[0][1])
DISH_CENTRE = DISH[0][0] - DISH_SLOPE * DISH[0][1]
HUB = [(HUB_BASE[0] - 0.003, HUB_BASE[1]), (HUB_BASE[0] + HUB_RISE, 0)]


def zip_band(bm, a, b):
    """Triangles between two loops of different counts, both starting at angle 0 and running the
    same way round: each step joins the next point of whichever loop comes first by angle."""
    faces = []
    i = j = 0
    while i < len(a) or j < len(b):
        next_a, next_b = (i + 1) / len(a), (j + 1) / len(b)
        if j == len(b) or (i < len(a) and next_a <= next_b):
            faces.append(bm.faces.new((a[i], a[(i + 1) % len(a)], b[j % len(b)])))
            i += 1
        else:
            faces.append(bm.faces.new((a[i % len(a)], b[(j + 1) % len(b)], b[j])))
            j += 1
    return faces


def rounded_spokes(bm):
    """Five spokes raised out of the dish, from inside the hub cap into the rim lip. Across a
    spoke the section is three faces round half an ellipse about as tall as it is half wide,
    standing on the dish with its feet sunk a little below it; `smooth_spokes` shades it as one
    round bar. The hub end starts
    inside the cap and the rim end runs into the lip and stops below it, which hide both."""
    (a_hub, r_hub), (a_rim, r_rim) = DISH
    sink = 0.004
    # (fraction of the way from the hub ring to the lip's foot, half width, height above the dish)
    sections = ((-0.21, 0.014, 0.013), (1 + 0.0045 / (r_rim - r_hub), 0.017, 0.0095))
    for k in range(SPOKES):
        centre = math.pi / 2 + 2 * math.pi * k / SPOKES
        ends = []
        for f, half_width, thick in sections:
            rho = r_hub + (r_rim - r_hub) * f
            ax = a_hub + (a_rim - a_hub) * f
            base = ax - sink
            rise = min(h - 0.003, ax + thick) - base
            row = []
            for deg in (180, 120, 60, 0):
                a = math.radians(deg)
                angle = centre + half_width * math.cos(a) / rho
                row.append(bm.verts.new(V(base + rise * math.sin(a), rho * math.cos(angle), rho * math.sin(angle))))
            ends.append(row)
        hub_end, rim_end = ends
        for i in range(len(hub_end) - 1):
            face = bm.faces.new((hub_end[i], hub_end[i + 1], rim_end[i + 1], rim_end[i]))
            face.normal_update()
            # Each face looks away from the spoke's axis line on the dish.
            mid = (hub_end[i].co + hub_end[i + 1].co + rim_end[i].co + rim_end[i + 1].co) / 4
            axis = (hub_end[0].co + hub_end[-1].co + rim_end[0].co + rim_end[-1].co) / 4
            if face.normal.dot(mid - axis) < 0:
                face.normal_flip()
            fill_cell(bm, [face], 'chrome')


def smooth_spokes(obj, first):
    """Clears the sharp edges between a spoke's faces (vertices from index `first` on), whose
    sections turn by about 60 degrees, so each spoke shades as one round bar."""
    sharp = obj.data.attributes.get('sharp_edge')
    if sharp is None:
        return
    for edge in obj.data.edges:
        if min(edge.vertices) >= first:
            sharp.data[edge.index].value = False


bm = new_bmesh()
tyre_loops = [_revolve(bm, [ring], TYRE_SEGMENTS)[0] for ring in TYRE]
rim_loops = _revolve(bm, RIM, RIM_SEGMENTS)
dish_centre = bm.verts.new(V(DISH_CENTRE, 0, 0))
hub_loops = _revolve(bm, HUB, HUB_SEGMENTS)
for a, b in zip(tyre_loops, tyre_loops[1:]):
    fill_cell(bm, _band(bm, a, b, TYRE_SEGMENTS), 'rubber')
fill_cell(bm, zip_band(bm, tyre_loops[-1], rim_loops[0]), 'rubber')
fill_cell(bm, _band(bm, rim_loops[0], rim_loops[1], RIM_SEGMENTS), 'chrome')
fill_cell(bm, _band(bm, rim_loops[1], dish_centre, RIM_SEGMENTS), 'rim-dark')
fill_cell(bm, _band(bm, hub_loops[0], hub_loops[1], HUB_SEGMENTS), 'chrome')
_finish_bmesh(bm)
spokes_from = len(bm.verts)
rounded_spokes(bm)
tyre = new_object('tyre', bm)
# The wheel's axle runs along x with the outer face towards +x. Turning it a quarter round about
# Blender's y axis (the vehicle's z) brings +x to up; then it is lifted by half its width.
tyre.data.transform(Matrix.Translation((0, 0, h)) @ Matrix.Rotation(-math.pi / 2, 4, 'Y'))
# The tyre's profile turns by up to 22.5 degrees between bands and the hub cap's faces by under 30 round
# its tip, so the smoothing angle sits above that: the tyre and the hub cap shade round, while the
# rim lip and the dish keep their edges.
body = finish(tyre, angle=50, weighted=False)
smooth_spokes(body, spokes_from)
recentre([body])
export_model(KEY, body)
