# SPDX-License-Identifier: GPL-2.0-or-later
"""Debris tyre: a car wheel torn off in a crash, lying on its side on the road, rim face up.

It is the canonical car wheel of the manifest (`wheel_mesh(..., 'car')`), turned so its axle
stands vertical with the outer face up, and lifted to rest on the road. Fixed tyre and rim
colours; not paintable.
"""

import math
import sys
from pathlib import Path

from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import model_spec, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import finish, recentre, wheel_mesh  # noqa: E402

KEY = 'debris-tire'
reset_scene()
spec = model_spec(KEY)
kind = wheel_spec(spec['wheel'])

tyre = wheel_mesh('tyre', spec['wheel'])
# The wheel's axle runs along x with the outer face towards +x. Turning it a quarter round about
# Blender's y axis (the vehicle's z) brings +x to up; then it is lifted by half its width.
tyre.data.transform(Matrix.Translation((0, 0, kind['width'] / 2)) @ Matrix.Rotation(-math.pi / 2, 4, 'Y'))
body = finish(tyre, angle=40, weighted=False)
recentre([body])
export_model(KEY, body)
