# SPDX-License-Identifier: GPL-2.0-or-later
"""Underbone (xe số): the four-speed step-through moped of Vietnamese streets, with an exposed
engine slung under a low backbone, a small leg shield, a long flat seat and large spoked wheels.

Lofted shapes: the front cover (head tube shroud and leg shield, running down into the low
backbone tunnel), the handlebar cowl with the headlamp in its nose, the rear body (side covers and
tail under the seat) and the long seat. The horizontal engine with its round side covers hangs
under the tunnel; the chain guard runs along the left of the rear wheel and the exhaust along the
right. The rider's `seat` and the passenger's `pillion` anchors are measured off the built seat
surface.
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
    anchor, box, cylinder, door_mirror, extrude, finish, join, lens, loft, mirror_ring, pair, recentre, wheel,
)

KEY = 'underbone'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']

FRONT_AXLE = 0.63
REAR_AXLE = -0.60
PAINT = 'paint-blue'
# Hip points of the rider and the passenger along the seat (z); heights are measured.
RIDER_Z = -0.31
PILLION_Z = -0.74
# Top of the fork, under the handlebar cowl.
HEAD = (0.47, 0.90)


def ring(top, bot, w, shoulder=0.3, foot=0.85):
    """Rounded cross section: flat crown, full width a little below the top, tucked in at the foot."""
    return mirror_ring([(0.0, top), (0.6 * w, top - 0.008), (w, top - shoulder * (top - bot)),
                        (foot * w, bot + 0.02), (0.0, bot)])


# Front cover, back to front: (z, top, bottom, half width). Its back rises from the backbone
# tunnel into the leg shield, slanted so the rider's knees clear it; its front wraps the head tube.
FRONT = [(-0.02, 0.47, 0.41, 0.075), (0.14, 0.565, 0.385, 0.10), (0.30, 0.78, 0.42, 0.15),
         (0.42, 0.955, 0.54, 0.17), (0.50, 0.95, 0.66, 0.14), (0.555, 0.90, 0.79, 0.07)]
front = loft('front-cover', [(z, ring(t, b, w)) for z, t, b, w in FRONT],
             lambda i, j: 'trim-black' if j in (3, 4) and i < 2 else PAINT,
             cap_back=False, cap_cell=PAINT)
# The inner face of the leg shield (towards the rider) is a dark panel.
paint_by(front, lambda c, n: 'dark-grey' if n[2] < -0.55 and n[1] > 0.2 and c[1] > 0.55 else None)

# Handlebar cowl with the headlamp in its nose and the speedometer on its back.
COWL = [(0.37, 1.02, 0.94, 0.10), (0.43, 1.065, 0.925, 0.15), (0.62, 1.045, 0.93, 0.135),
        (0.69, 1.0, 0.945, 0.08)]
cowl = loft('cowl', [(z, ring(t, b, w, shoulder=0.35, foot=0.8)) for z, t, b, w in COWL], PAINT)
paint_by(cowl, lambda c, n: 'trim-black' if n[1] < -0.5 else ('glass-light' if n[1] > 0.6 and c[2] < 0.41 else None))

# Rear body: side covers and the tail under the seat, back to front.
REAR = [(-0.965, 0.745, 0.665, 0.05), (-0.93, 0.775, 0.62, 0.10), (-0.80, 0.785, 0.585, 0.125),
        (-0.30, 0.755, 0.47, 0.13), (-0.10, 0.735, 0.42, 0.115),
        (0.03, 0.63, 0.40, 0.08)]
rear = loft('rear-body', [(z, ring(t, b, w)) for z, t, b, w in REAR],
            lambda i, j: 'trim-black' if j in (3, 4) and i < 2 else PAINT, cap_cell=PAINT)

# Long flat seat with a slight rise for the passenger.
SEAT = [(-0.90, 0.80, 0.745, 0.08), (-0.865, 0.835, 0.745, 0.12), (-0.50, 0.85, 0.74, 0.138),
        (-0.10, 0.815, 0.715, 0.125), (-0.03, 0.775, 0.70, 0.075)]
seat = loft('seat', [(z, mirror_ring([(0.0, t), (0.55 * w, t - 0.008), (w, t - 0.04), (0.92 * w, b), (0.0, b)]))
                     for z, t, b, w in SEAT], 'seat-black')

# Front fork and mudguard.
fork = [
    cylinder(f'fork-{s}', (s * 0.065, R, FRONT_AXLE), (s * 0.055, HEAD[1], HEAD[0]), 0.019, 'chrome',
             segments=6, caps=False)
    for s in (1, -1)
]
guard_out, guard_in = R + 0.04, R + 0.02
guard_profile = []
for k in range(5):
    a = 0.55 + k * (1.75 / 4)
    guard_profile.append((FRONT_AXLE + guard_out * math.cos(a), R + guard_out * math.sin(a)))
for k in reversed(range(5)):
    a = 0.55 + k * (1.75 / 4)
    guard_profile.append((FRONT_AXLE + guard_in * math.cos(a), R + guard_in * math.sin(a)))
mudguard = extrude('mudguard', list(reversed(guard_profile)), 0.105, PAINT)
paint_by(mudguard, lambda c, n: 'trim-black'
         if abs(n[0]) < 0.5 and (c[2] - FRONT_AXLE) * n[2] + (c[1] - R) * n[1] < 0 else None)

# Engine: crankcase under the tunnel, a near-horizontal cylinder pointing forward, round
# covers on both sides (magneto on the left, clutch on the right) and the kick lever.
crankcase = extrude('crankcase', [(-0.25, 0.42), (-0.29, 0.30), (-0.22, 0.19), (0.02, 0.165), (0.12, 0.20),
                                  (0.12, 0.36), (0.02, 0.43)], 0.20, 'metal-dark')
cylinder_block = cylinder('engine-cylinder', (0, 0.31, 0.08), (0, 0.33, 0.27), 0.068, 'mid-grey', segments=6)
head = box('engine-head', (0.14, 0.13, 0.06), (0, 0.335, 0.30), 'metal-dark')
magneto = cylinder('magneto-cover', (0.10, 0.28, -0.13), (0.125, 0.28, -0.13), 0.10, 'mid-grey', segments=6)
clutch = cylinder('clutch-cover', (-0.10, 0.27, -0.03), (-0.128, 0.27, -0.03), 0.09, 'light-grey', segments=6)
kick = cylinder('kick-lever', (-0.13, 0.36, -0.18), (-0.15, 0.48, -0.30), 0.012, 'trim-black', segments=4, caps=False)

# Rider foot peg bar and the passenger's pegs.
pegs = [
    cylinder('peg-front', (0.21, 0.27, 0.05), (-0.21, 0.27, 0.05), 0.016, 'rubber', segments=4, caps=False),
    pair(cylinder('peg-rear', (0.13, 0.33, -0.42), (0.22, 0.33, -0.43), 0.014, 'rubber', segments=4, caps=False)),
]

# Swing arm on the right; the chain guard covers the left one. Twin rear shocks.
swingarm = cylinder('swingarm', (-0.085, 0.29, -0.08), (-0.075, R, REAR_AXLE), 0.022, 'dark-grey',
                    segments=4, caps=False)
chain_guard = extrude('chain-guard', [(-0.05, 0.36), (-0.62, 0.36), (-0.68, 0.32), (-0.62, 0.26), (-0.05, 0.26)],
                      0.025, 'trim-black', x=0.095)
shocks = pair(cylinder('shock', (0.10, 0.32, -0.57), (0.115, 0.62, -0.49), 0.018, 'chrome', segments=4, caps=False))

# Exhaust on the right: down pipe under the engine, a long chromed muffler and its heat shield.
header = cylinder('exhaust-header', (-0.03, 0.26, 0.30), (-0.13, 0.20, -0.25), 0.022, 'dark-grey', segments=4,
                  caps=False)
muffler = cylinder('muffler', (-0.13, 0.22, -0.24), (-0.15, 0.36, -0.86), 0.045, 'chrome', segments=6,
                   radius_b=0.052)
shield = extrude('heat-shield', [(-0.30, 0.31), (-0.62, 0.36), (-0.60, 0.30), (-0.31, 0.25)], 0.012, 'trim-black',
                 x=-0.192)

# Handlebar: grips out of the cowl, mirrors on stalks.
BAR_Y, BAR_Z = 1.0, 0.47
grips = pair(cylinder('grip', (0.17, BAR_Y, BAR_Z), (0.315, BAR_Y, BAR_Z - 0.02), 0.019, 'rubber',
                      segments=4, caps=False))
mirrors = join('mirrors', [
    pair(cylinder('mirror-stalk', (0.20, 1.05, 0.47), (0.27, 1.07, 0.445), 0.009, 'chrome', segments=4, caps=False)),
    door_mirror('mirror-head', (0.295, 1.075, 0.44), size=(0.10, 0.055, 0.022), stalk=False),
])

# Lamps: headlamp in the cowl nose, indicators on the cowl corners, tail lamp in the tail tip and
# rear indicators on short stalks beside it.
lamps = [
    lens('headlamp', (0, 0.98, 0.69), (0.13, 0.065), 'headlamp', depth=0.04, bevel=0.0),
    pair(lens('indicator-front', (0.15, 0.98, 0.61), (0.05, 0.035), 'indicator', depth=0.05, bevel=0.0)),
    lens('tail-lamp', (0, 0.715, -0.965), (0.14, 0.06), 'tail-lamp', facing='rear', depth=0.03, bevel=0.0),
    pair(lens('indicator-rear', (0.125, 0.70, -0.935), (0.045, 0.03), 'indicator', facing='rear', depth=0.05,
              bevel=0.0)),
]

# Rear hugger with the number plate under the tail, and a chrome grab rail round the pillion.
hugger = extrude('hugger', [(-0.93, 0.66), (-0.93, 0.46), (-0.90, 0.46), (-0.86, 0.6), (-0.76, 0.6)], 0.075,
                 'trim-black')
rear_plate = lens('plate-rear', (0, 0.53, -0.938), (0.19, 0.13), 'plate-white', facing='rear', depth=0.012,
                  bevel=0.0)
rail = [
    cylinder('rail-side', (0.14, 0.77, -0.52), (0.13, 0.80, -0.85), 0.013, 'chrome', segments=4, caps=False),
    cylinder('rail-side-r', (-0.14, 0.77, -0.52), (-0.13, 0.80, -0.85), 0.013, 'chrome', segments=4, caps=False),
]

body = finish(join('body', [front, cowl, rear, seat, *fork, mudguard, crankcase, cylinder_block, head, magneto,
                            clutch, kick, *pegs, swingarm, chain_guard, shocks, header, muffler, shield, grips,
                            mirrors, *lamps, hugger, rear_plate, *rail]))
wheels = {
    'wheel-front': wheel('wf', 'bike-large', (0, R, FRONT_AXLE)),
    'wheel-back': wheel('wb', 'bike-large', (0, R, REAR_AXLE)),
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


# The hip joint sits 1 cm above the seat surface, as on the procedural underbone.
seat_y = round(seat_height(body, RIDER_Z) + 0.01, 3)
pillion_y = round(seat_height(body, PILLION_Z) + 0.01, 3)
anchors = {'seat': anchor('seat', (0, seat_y, RIDER_Z)), 'pillion': anchor('pillion', (0, pillion_y, PILLION_Z))}
dx, dz = recentre([body, *wheels.values(), *anchors.values()])
print(f'{KEY}: seat [{RIDER_Z + dz:.3f}, {seat_y}], pillion [{PILLION_Z + dz:.3f}, {pillion_y}], shift z {dz:.4f}')
export_model(KEY, body, wheels, anchors)
