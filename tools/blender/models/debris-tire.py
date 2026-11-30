# SPDX-License-Identifier: GPL-2.0-or-later
"""Debris tyre: a car wheel torn off in a crash, lying on its side on the road, rim face up.

It is the car wheel of the manifest, built from the canonical wheel's own builders (`_revolve`,
`_band`, `_spokes` in `lib.shapes`) on the car kind's radius, width and rim, but lying large in
view on the road, so it gets more faces round: 36 segments round the tyre and the rim lip, 12 round
the hub, against the 24 of a wheel on a car. The profile is the canonical one from the tread up:
a flat tread, a shoulder rounded in three bands, the sidewall, the chrome rim lip, the dished
`rim-dark` face with five raised `chrome` spokes and a domed hub cap. At the foot the tread rolls
in to the road in one band; the face that rests on the road is left out, since debris only turns
about the vertical and is never seen from below. Fixed tyre and rim colours; not paintable.
"""

import math
import sys
from pathlib import Path

from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import fill_cell, model_spec, new_bmesh, new_object, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import _band, _finish_bmesh, _revolve, _spokes, finish, recentre  # noqa: E402

KEY = 'debris-tire'
TYRE_SEGMENTS = 36   # round the tyre, the rim lip and the dish's outer edge
HUB_SEGMENTS = 12    # round the dish's inner edge and the hub cap
reset_scene()
spec = model_spec(KEY)
kind = wheel_spec(spec['wheel'])
r, w = kind['radius'], kind['width']
ri = kind['rim'] * r
h = w / 2
t = r - ri

# (axial x, radius) from the foot on the road to the hub, with the cell of the band to the next
# ring. Axial -h rests on the road; +h is the outer face, up.
TYRE = [(-h, 0.95 * r), (-h + 0.15 * w, r), (h - 0.2 * w, r), (h - 0.1 * w, 0.99 * r), (h - 0.035 * w, 0.955 * r),
        (h, 0.89 * r), (h, ri + 0.04 * t), (h - 0.06 * w, ri)]
TYRE_CELLS = ['rubber'] * 6 + ['chrome', 'rim-dark']
HUB = [(h - 0.24 * w, 0.32 * ri), (h - 0.1 * w, 0)]
DISH = (1, HUB[0], TYRE[-1])


def band_to_fewer(bm, a, b):
    """Faces between a loop `a` and a loop `b` with fewer points (a whole fraction of them):
    each span of `b` takes the spans of `a` it covers, half of them fanned from each end."""
    ratio = len(a) // len(b)
    faces = []
    for k in range(len(b)):
        b0, b1 = b[k], b[(k + 1) % len(b)]
        base = ratio * k
        for i in range(ratio):
            a0, a1 = a[base + i], a[(base + i + 1) % len(a)]
            faces.append(bm.faces.new((a0, a1, b0 if i < ratio / 2 else b1)))
        faces.append(bm.faces.new((a[base + math.ceil(ratio / 2)], b1, b0)))
    return faces


bm = new_bmesh()
outer = _revolve(bm, TYRE, TYRE_SEGMENTS)
inner = _revolve(bm, HUB, HUB_SEGMENTS)
for (a, b), cell in zip(zip(outer, outer[1:]), TYRE_CELLS):
    fill_cell(bm, _band(bm, a, b, TYRE_SEGMENTS), cell)
fill_cell(bm, band_to_fewer(bm, outer[-1], inner[0]), 'rim-dark')
fill_cell(bm, _band(bm, inner[0], inner[1], HUB_SEGMENTS), 'chrome')
_finish_bmesh(bm)
_spokes(bm, DISH, h, TYRE_SEGMENTS)
tyre = new_object('tyre', bm)
# The wheel's axle runs along x with the outer face towards +x. Turning it a quarter round about
# Blender's y axis (the vehicle's z) brings +x to up; then it is lifted by half its width.
tyre.data.transform(Matrix.Translation((0, 0, h)) @ Matrix.Rotation(-math.pi / 2, 4, 'Y'))
body = finish(tyre, angle=40, weighted=False)
recentre([body])
export_model(KEY, body)
