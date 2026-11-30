# SPDX-License-Identifier: GPL-2.0-or-later
"""Scooter (xe tay ga): a step-through automatic scooter of the kind that fills Vietnamese streets.

Lofted shapes: the rear body over the engine, the long two-level seat, the front apron and leg
shield with the headlamp laid onto its nose, and the handlebar cover. A flat floorboard joins them; the
engine and drive case sit on the left of the rear wheel and the exhaust on the right. The rider's
`seat` and the passenger's `pillion` anchors are measured off the built seat surface.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import V, VF, model_spec, paint_by, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    anchor, box, cylinder, decal, door_mirror, extrude, finish, join, lens, loft, mirror_ring, pair, panel, recentre,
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


def ring(half):
    return mirror_ring(half)


def rear_ring(top, bot, w):
    """Rear body section: a rounded box with a crease along the side."""
    return ring([(0.0, top), (0.6 * w, top - 0.006), (w, top - 0.05), (1.03 * w, (top + bot) / 2),
                 (0.82 * w, bot + 0.025), (0.0, bot)])


# Rear body over the engine and the rear wheel, back to front: (z, top, bottom, half width). Its
# front slopes forward and down into the floorboard tunnel.
REAR = [(-0.93, 0.70, 0.60, 0.07), (-0.905, 0.725, 0.565, 0.13), (-0.80, 0.735, 0.55, 0.17),
        (-0.55, 0.725, 0.55, 0.19), (-0.30, 0.71, 0.42, 0.18),
        (-0.07, 0.68, 0.30, 0.14), (0.0, 0.56, 0.31, 0.12), (0.05, 0.40, 0.31, 0.10)]


def rear_cell(i, j):
    # Ring edges 4 and 5 run under the side crease: a dark lower panel.
    return 'trim-black' if j in (4, 5) else PAINT


rear = loft('rear-body', [(z, rear_ring(t, b, w)) for z, t, b, w in REAR], rear_cell, cap_cell=PAINT)


def seat_ring(top, base, w):
    return ring([(0.0, top), (0.55 * w, top - 0.008), (w, top - 0.045), (0.92 * w, base), (0.0, base)])


# Seat: the rider's part, a step, then the passenger's part.
SEAT = [(-0.88, 0.80, 0.70, 0.10), (-0.84, 0.825, 0.70, 0.135), (-0.58, 0.83, 0.70, 0.15),
        (-0.47, 0.805, 0.69, 0.15), (-0.18, 0.79, 0.68, 0.145), (-0.07, 0.765, 0.665, 0.11)]
seat = loft('seat', [(z, seat_ring(t, b, w)) for z, t, b, w in SEAT], 'seat-black')


def apron_ring(top, bot, w, mid_w):
    return ring([(0.0, top), (0.55 * w, top - 0.006), (w, top - 0.05), (mid_w, (top + bot) / 2 + 0.06),
                 (0.75 * mid_w, bot + 0.03), (0.0, bot)])


# Front apron and leg shield, back (inner shield) to the nose: (z, top, bottom, top width, side width).
APRON = [(0.30, 0.99, 0.26, 0.19, 0.215), (0.40, 1.01, 0.30, 0.2, 0.22), (0.52, 0.98, 0.55, 0.17, 0.19),
         (0.63, 0.94, 0.575, 0.13, 0.15), (0.71, 0.89, 0.60, 0.10, 0.115), (0.745, 0.85, 0.635, 0.07, 0.08)]
apron = loft('apron', [(z, apron_ring(t, b, w, m)) for z, t, b, w, m in APRON],
             lambda i, j: 'trim-black' if j in (4, 5) and i < 2 else PAINT,
             cap_cell=lambda end: 'mid-grey' if end == 'back' else PAINT)
# Inner leg shield: a mid-grey panel broken by a storage pocket on the left, its dark opening
# under a lip, and the key switch on the right.
pocket = join('pocket', [
    lens('pocket-lid', (0.085, 0.79, 0.293), (0.13, 0.12), 'dark-grey', facing='rear', depth=0.016, bevel=0.0),
    panel('pocket-mouth', [(0.14, 0.8, 0.281), (0.03, 0.8, 0.281), (0.03, 0.835, 0.281), (0.14, 0.835, 0.281)], 'trim-black'),
    panel('key-switch', [(-0.065, 0.84, 0.296), (-0.115, 0.84, 0.296), (-0.115, 0.885, 0.296), (-0.065, 0.885, 0.296)], 'chrome'),
])

# Handlebar cover with the instrument panel on its back.
BAR_Y = 1.0
COVER = [(0.34, 1.05, 0.96, 0.15), (0.40, 1.095, 0.955, 0.18), (0.52, 1.10, 0.96, 0.165), (0.58, 1.06, 0.97, 0.1)]
cover = loft('cover', [(z, ring([(0.0, t), (0.6 * w, t - 0.005), (w, t - 0.035), (0.8 * w, b), (0.0, b)]))
                       for z, t, b, w in COVER], PAINT)
paint_by(cover, lambda c, n: 'trim-black' if n[2] < -0.5 else ('glass-light' if n[1] > 0.6 and c[2] < 0.42 else None))

# Floorboard with its painted side skirts and a dark mat on top.
floor = box('floor', (0.30, 0.13, 0.62), (0, 0.245, 0.07), PAINT)
paint_by(floor, lambda c, n: 'dark-grey' if n[1] > 0.7 else ('trim-black' if n[1] < -0.5 else None))

# Front fork, mudguard and the front hub cover.
fork = [
    cylinder(f'fork-{s}', (s * 0.07, R, FRONT_AXLE), (s * 0.06, 0.66, 0.50), 0.02, 'chrome', segments=6, caps=False)
    for s in (1, -1)
]
guard_out, guard_in = R + 0.045, R + 0.022
guard_profile = []
for k in range(5):
    a = 0.6 + k * (1.95 / 4)
    guard_profile.append((FRONT_AXLE + guard_out * math.cos(a), R + guard_out * math.sin(a)))
for k in reversed(range(5)):
    a = 0.6 + k * (1.95 / 4)
    guard_profile.append((FRONT_AXLE + guard_in * math.cos(a), R + guard_in * math.sin(a)))
mudguard = extrude('mudguard', list(reversed(guard_profile)), 0.12, PAINT)
# Dark underside facing the tyre.
paint_by(mudguard, lambda c, n: 'trim-black'
         if abs(n[0]) < 0.5 and (c[2] - FRONT_AXLE) * n[2] + (c[1] - R) * n[1] < 0 else None)

# Grips, mirrors on stalks.
grips = pair(cylinder('grip', (0.17, BAR_Y, 0.40), (0.33, BAR_Y, 0.40), 0.02, 'rubber', segments=6, caps=False))
# Mirror heads: small, with chamfered corners and the glass towards the rider.
mirrors = join('mirrors', [
    pair(cylinder('mirror-stalk', (0.21, 1.05, 0.41), (0.30, 1.12, 0.38), 0.01, 'trim-black', segments=4, caps=False)),
    door_mirror('mirror-head', (0.31, 1.14, 0.375), size=(0.10, 0.055, 0.025), stalk=False),
])



def nose_point(x, y, z):
    """Decal point on the apron nose, cast inwards along the outward normal of a rounded nose."""
    return ((x, y, z), (x / 0.1, 0.1, 1))


# Lamps: the headlamp laid onto the apron nose and wrapping round it, a lit lens tapering
# towards its foot inside a dark rim; the front indicators laid onto the apron's upper corners;
# tail lamp and rear indicators.
HEAD_ROWS = ((0.735, 0.8), (0.752, 0.84), (0.828, 1.0), (0.845, 1.0))   # (height, width scale)
headlamp = decal('headlamp', apron, [
    [nose_point(k * x, y, 0.8) for x in (-0.13, -0.105, 0.0, 0.105, 0.13)] for y, k in HEAD_ROWS
], lambda r, c: 'headlamp' if r == 1 and c in (1, 2) else 'trim-black', offset=0.006, skirt=None)
indicator = pair(decal('indicator-front', apron, [
    [((0.12, y, 0.66), (0.85, 0.15, 0.8)), ((0.16, y, 0.61), (0.85, 0.15, 0.8))] for y in (0.875, 0.915)
], 'indicator', offset=0.012, skirt=None))
lamps = [
    headlamp,
    indicator,
    lens('tail-lamp', (0, 0.665, -0.925), (0.16, 0.055), 'tail-lamp', facing='rear', depth=0.04, bevel=0.0),
    pair(lens('indicator-rear', (0.11, 0.64, -0.905), (0.05, 0.03), 'indicator', facing='rear', depth=0.04, bevel=0.0)),
]

# Rear hugger with the number plate, engine and drive case (left), exhaust (right), shock, grab rail.
hugger = extrude('hugger', [(-0.86, 0.6), (-0.86, 0.38), (-0.83, 0.38), (-0.80, 0.56), (-0.70, 0.56)], 0.08, 'trim-black')
rear_plate = lens('plate-rear', (0, 0.47, -0.868), (0.19, 0.14), 'plate-white', facing='rear', depth=0.012, bevel=0.0)
engine = extrude('engine', [(-0.70, 0.36), (-0.73, 0.22), (-0.62, 0.17), (-0.22, 0.17), (-0.11, 0.25),
                            (-0.15, 0.40), (-0.45, 0.47)], 0.11, 'metal-dark', x=0.11)
paint_by(engine, lambda c, n: 'mid-grey' if n[0] > 0.7 else None)
exhaust = cylinder('exhaust', (-0.12, 0.24, -0.32), (-0.135, 0.37, -0.86), 0.045, 'dark-grey', segments=6, radius_b=0.05)
exhaust_tip = cylinder('exhaust-tip', (-0.135, 0.37, -0.86), (-0.137, 0.375, -0.89), 0.034, 'chrome', segments=6)
shock = cylinder('shock', (0.10, 0.34, -0.66), (0.10, 0.58, -0.56), 0.02, 'chrome', segments=4, caps=False)
rail = [
    cylinder('rail-side', (0.16, 0.73, -0.55), (0.14, 0.76, -0.86), 0.014, 'chrome', segments=4, caps=False),
    cylinder('rail-side-r', (-0.16, 0.73, -0.55), (-0.14, 0.76, -0.86), 0.014, 'chrome', segments=4, caps=False),
    cylinder('rail-back', (0.145, 0.76, -0.86), (-0.145, 0.76, -0.86), 0.014, 'chrome', segments=4, caps=False),
]

body = finish(join('body', [rear, seat, apron, pocket, cover, floor, *fork, mudguard, grips, mirrors, *lamps,
                            hugger, rear_plate, engine, exhaust, exhaust_tip, shock, *rail]))
wheels = {
    'wheel-front': wheel('wf', 'bike-small', (0, R, FRONT_AXLE)),
    'wheel-back': wheel('wb', 'bike-small', (0, R, REAR_AXLE)),
}


def seat_height(obj, z):
    """Top of the seat surface on the centre line at z (vehicle frame), by a ray cast downwards."""
    bpy.context.view_layer.update()
    inv = obj.matrix_world.inverted()
    origin = inv @ V(0, 2.0, z)
    direction = (inv.to_3x3() @ Vector((0, 0, -1))).normalized()
    hit, loc, _, _ = obj.ray_cast(origin, direction)
    if not hit:
        raise ValueError(f'no seat surface at z = {z}')
    return VF(obj.matrix_world @ loc)[1]


# The hip joint sits 1 cm above the seat surface, as on the procedural scooter.
seat_y = round(seat_height(body, RIDER_Z) + 0.01, 3)
pillion_y = round(seat_height(body, PILLION_Z) + 0.01, 3)
anchors = {'seat': anchor('seat', (0, seat_y, RIDER_Z)), 'pillion': anchor('pillion', (0, pillion_y, PILLION_Z))}
dx, dz = recentre([body, *wheels.values(), *anchors.values()])
print(f'{KEY}: seat [{RIDER_Z + dz:.3f}, {seat_y}], pillion [{PILLION_Z + dz:.3f}, {pillion_y}], shift z {dz:.4f}')
export_model(KEY, body, wheels, anchors)
