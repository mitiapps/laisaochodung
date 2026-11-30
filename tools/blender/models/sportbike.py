# SPDX-License-Identifier: GPL-2.0-or-later
"""Sport bike: a hand-clutch sport underbone of the kind young Vietnamese riders favour, not a big
sport bike. It keeps the underbone layout (engine slung under a backbone, step-through frame,
pegs, chain drive) with sharp bodywork: a pointed nose fairing with twin headlamps and a short
screen, angular shrouds beside the head tube, a stepped seat, an upswept tail and an upswept
exhaust. A front disc brake and the clutch lever on the left grip finish the look.

Lofted shapes: the nose fairing, the shrouds running down into the centre tunnel, the rear body
with its upswept tail, the rider's seat and the raised pillion. The rider's `seat` and the
passenger's `pillion` anchors are measured off the built seat surfaces.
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

KEY = 'sportbike'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']

FRONT_AXLE = 0.64
REAR_AXLE = -0.60
PAINT = 'paint-red'
# Hip points of the rider and the passenger along the seats (z); heights are measured.
RIDER_Z = -0.33
PILLION_Z = -0.75
# Top of the fork, under the nose fairing.
HEAD = (0.45, 0.92)


def sharp_ring(top, bot, w, crease=0.4, foot=0.7):
    """Angular cross section: a narrow crown, a hard crease at full width, a tucked-in foot."""
    return mirror_ring([(0.0, top), (0.45 * w, top - 0.006), (w, top - crease * (top - bot)),
                        (foot * w, bot + 0.01), (0.0, bot)])


# Nose fairing, back to front: (z, top, bottom, half width). It points forward and down.
NOSE = [(0.41, 1.01, 0.80, 0.145), (0.56, 0.985, 0.77, 0.16), (0.69, 0.905, 0.775, 0.115),
        (0.755, 0.845, 0.79, 0.05)]
nose = loft('nose', [(z, sharp_ring(t, b, w)) for z, t, b, w in NOSE],
            lambda i, j: 'trim-black' if j in (3, 4) else PAINT, cap_cell='trim-black')

# Short tinted screen over the nose.
screen = extrude('screen', [(0.43, 1.0), (0.47, 1.095), (0.505, 1.10), (0.585, 0.975)], 0.20, 'glass')

# Shrouds beside the head tube, running back and down into the centre tunnel over the backbone.
SHROUD = [(0.0, 0.64, 0.40, 0.085), (0.20, 0.79, 0.38, 0.15), (0.38, 0.93, 0.45, 0.175),
          (0.50, 0.915, 0.70, 0.08)]
shroud = loft('shroud', [(z, sharp_ring(t, b, w, crease=0.3, foot=0.85)) for z, t, b, w in SHROUD],
              lambda i, j: 'trim-black' if j in (3, 4) and i == 1 else PAINT, cap_back=False, cap_cell=PAINT)
# The face towards the front wheel is the black radiator grille; the inner face towards the
# rider is a dark panel.
paint_by(shroud, lambda c, n: 'trim-black' if n[2] > 0.55 and c[1] < 0.8
         else ('dark-grey' if n[2] < -0.55 and n[1] > 0.2 else None))

# Rear body: centre tunnel, side covers and the upswept tail, back to front.
REAR = [(-0.97, 0.87, 0.80, 0.05), (-0.93, 0.895, 0.74, 0.08), (-0.78, 0.875, 0.65, 0.115),
        (-0.50, 0.82, 0.56, 0.13), (-0.22, 0.75, 0.46, 0.125), (0.05, 0.665, 0.40, 0.085)]
rear = loft('rear-body', [(z, sharp_ring(t, b, w, crease=0.35, foot=0.8)) for z, t, b, w in REAR],
            lambda i, j: 'trim-black' if j in (3, 4) and i < 3 else PAINT, cap_cell=PAINT)


def seat_ring(top, base, w):
    return mirror_ring([(0.0, top), (0.55 * w, top - 0.006), (w, top - 0.035), (0.9 * w, base), (0.0, base)])


# Stepped seat: the rider's part low and forward, the passenger's part raised over the tail.
RIDER_SEAT = [(-0.50, 0.81, 0.72, 0.11), (-0.42, 0.80, 0.72, 0.135), (-0.12, 0.79, 0.70, 0.13),
              (-0.02, 0.755, 0.68, 0.075)]
rider_seat = loft('rider-seat', [(z, seat_ring(t, b, w)) for z, t, b, w in RIDER_SEAT], 'seat-black')
PILLION_SEAT = [(-0.85, 0.895, 0.83, 0.065), (-0.80, 0.905, 0.80, 0.10), (-0.52, 0.89, 0.78, 0.115)]
pillion_seat = loft('pillion-seat', [(z, seat_ring(t, b, w)) for z, t, b, w in PILLION_SEAT], 'seat-black')

# Front fork, sporty short mudguard, disc brake on the left.
fork = [
    cylinder(f'fork-{s}', (s * 0.07, R, FRONT_AXLE), (s * 0.06, HEAD[1], HEAD[0]), 0.023, 'dark-grey',
             segments=6, caps=False)
    for s in (1, -1)
]
guard_out, guard_in = R + 0.035, R + 0.018
guard_profile = []
for k in range(5):
    a = 0.75 + k * (1.45 / 4)
    guard_profile.append((FRONT_AXLE + guard_out * math.cos(a), R + guard_out * math.sin(a)))
for k in reversed(range(5)):
    a = 0.75 + k * (1.45 / 4)
    guard_profile.append((FRONT_AXLE + guard_in * math.cos(a), R + guard_in * math.sin(a)))
mudguard = extrude('mudguard', list(reversed(guard_profile)), 0.10, PAINT)
paint_by(mudguard, lambda c, n: 'trim-black'
         if abs(n[0]) < 0.5 and (c[2] - FRONT_AXLE) * n[2] + (c[1] - R) * n[1] < 0 else None)
disc = cylinder('brake-disc', (0.052, R, FRONT_AXLE), (0.058, R, FRONT_AXLE), 0.12, 'light-grey', segments=6)

# Engine: crankcase under the tunnel, the cylinder pointing forward, the clutch cover on the right.
crankcase = extrude('crankcase', [(-0.25, 0.43), (-0.29, 0.30), (-0.22, 0.19), (0.02, 0.165), (0.13, 0.20),
                                  (0.13, 0.37), (0.02, 0.44)], 0.21, 'metal-dark')
cylinder_block = cylinder('engine-cylinder', (0, 0.32, 0.08), (0, 0.35, 0.27), 0.07, 'mid-grey', segments=6)
head = box('engine-head', (0.15, 0.14, 0.06), (0, 0.355, 0.30), 'metal-dark')
clutch = cylinder('clutch-cover', (-0.105, 0.28, -0.04), (-0.13, 0.28, -0.04), 0.095, 'light-grey', segments=6)

# Rider foot peg bar.
pegs = cylinder('pegs', (0.21, 0.29, 0.0), (-0.21, 0.29, 0.0), 0.016, 'rubber', segments=4, caps=False)

# Box-section swing arms, a mono shock under the seat.
swingarm = pair(extrude('swingarm', [(-0.06, 0.335), (-0.64, 0.325), (-0.64, 0.275), (-0.06, 0.265)], 0.02,
                        'metal-dark', x=0.085))
shock = cylinder('mono-shock', (0, 0.36, -0.20), (0, 0.60, -0.30), 0.028, 'accent-yellow', segments=4, caps=False)

# Upswept exhaust on the right: down pipe under the engine, a short muffler rising to the tail.
header = cylinder('exhaust-header', (-0.03, 0.27, 0.30), (-0.13, 0.22, -0.22), 0.022, 'dark-grey', segments=4,
                  caps=False)
muffler = cylinder('muffler', (-0.13, 0.25, -0.22), (-0.165, 0.47, -0.74), 0.05, 'dark-grey', segments=6,
                   radius_b=0.04)
shield = extrude('heat-shield', [(-0.30, 0.33), (-0.58, 0.45), (-0.60, 0.39), (-0.32, 0.27)], 0.012, 'chrome',
                 x=-0.20)

# Exposed handlebar with the clutch lever on the left grip and the brake lever on the right,
# mirrors on stalks, the instrument pod under the screen.
BAR_Y, BAR_Z = 0.985, 0.42
bar = cylinder('bar', (0.23, BAR_Y, BAR_Z), (-0.23, BAR_Y, BAR_Z), 0.012, 'trim-black', segments=4, caps=False)
grips = pair(cylinder('grip', (0.22, BAR_Y, BAR_Z), (0.335, BAR_Y, BAR_Z - 0.02), 0.019, 'rubber',
                      segments=4, caps=False))
levers = pair(cylinder('lever', (0.19, BAR_Y + 0.01, BAR_Z + 0.04), (0.31, BAR_Y + 0.005, BAR_Z + 0.035), 0.007,
                       'mid-grey', segments=4, caps=False))
mirrors = join('mirrors', [
    pair(cylinder('mirror-stalk', (0.24, 0.995, 0.425), (0.285, 1.075, 0.45), 0.009, 'trim-black', segments=4,
                  caps=False)),
    door_mirror('mirror-head', (0.30, 1.09, 0.455), size=(0.095, 0.05, 0.022), stalk=False),
])

# Lamps: twin headlamps in the nose, indicators on its flanks, a slim tail lamp in the tail tip
# and rear indicators on the number plate hanger.
lamps = [
    pair(lens('headlamp', (0.055, 0.855, 0.725), (0.075, 0.045), 'headlamp', depth=0.05, bevel=0.0)),
    pair(lens('indicator-front', (0.14, 0.90, 0.60), (0.05, 0.03), 'indicator', depth=0.05, bevel=0.0)),
    lens('tail-lamp', (0, 0.835, -0.97), (0.09, 0.05), 'tail-lamp', facing='rear', depth=0.03, bevel=0.0),
    pair(lens('indicator-rear', (0.10, 0.62, -0.935), (0.04, 0.028), 'indicator', facing='rear', depth=0.05,
              bevel=0.0)),
]

# Number plate hanger under the tail.
hugger = extrude('hugger', [(-0.80, 0.72), (-0.95, 0.63), (-0.985, 0.46), (-0.955, 0.455), (-0.92, 0.59),
                            (-0.78, 0.67)], 0.07, 'trim-black')
rear_plate = lens('plate-rear', (0, 0.53, -0.978), (0.19, 0.13), 'plate-white', facing='rear', depth=0.012,
                  bevel=0.0)

body = finish(join('body', [nose, screen, shroud, rear, rider_seat, pillion_seat, *fork, mudguard, disc, crankcase,
                            cylinder_block, head, clutch, pegs, swingarm, shock, header, muffler, shield, bar, grips,
                            levers, mirrors, *lamps, hugger, rear_plate]))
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
