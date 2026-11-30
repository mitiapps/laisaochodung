# SPDX-License-Identifier: GPL-2.0-or-later
"""Truck-flat: a small cab-over drop-side truck (xe tải thùng lửng), 6.0 m long and 2.1 m wide.

It shares the cab, the ladder frame, the rear lamp bar and the wheels of the box truck
(`truck.py`, imported as `models.truck`). Behind the cab sits an open bed: a plank floor on cross
bearers, painted steel drop sides in two panels a side with a pressed rib, steel stakes, a low
headboard with a cab-guard rack, and a tailgate with latches. Every panel is a closed block, so
it shows from inside the bed as well as from outside.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True   # importing models.truck must leave no cache folder in models/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import model_spec, reset_scene  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import box, finish, join, pair, recentre  # noqa: E402
from models.truck import (  # noqa: E402
    BODY_FRONT, REAR_FACE, cab, chassis, rear_lamps, truck_wheels, under_body,
)

KEY = 'truck-flat'
PAINT = 'paint-blue'

BASE_Y = 1.02            # underside of the bed frame
FLOOR_Y = 1.15           # top of the plank floor
SIDE_H = 0.45            # drop-side height
HALF = 1.01              # outer face of the drop sides
SIDE_T = 0.035           # drop-side thickness
STAKE_Z = -0.76          # middle stake, where the two side panels meet


def bed(paint):
    """The open bed behind the cab, as a list of parts."""
    length = BODY_FRONT - REAR_FACE
    zc = (BODY_FRONT + REAR_FACE) / 2
    side_y = FLOOR_Y + SIDE_H / 2
    side_x = HALF - SIDE_T / 2
    head_z = BODY_FRONT - 0.025
    rack_top = FLOOR_Y + SIDE_H + 0.47
    parts = [
        *under_body(BASE_Y, REAR_FACE + 0.05, BODY_FRONT - 0.05),
        box('bed-frame', (2 * HALF, FLOOR_Y - 0.03 - BASE_Y, length), (0, (BASE_Y + FLOOR_Y - 0.03) / 2, zc), 'dark-grey'),
        box('floor', (2 * HALF - 2 * SIDE_T, 0.03, length - 0.08), (0, FLOOR_Y - 0.015, zc - 0.005), 'wood'),
    ]
    # Gaps between the floor planks.
    for k in range(5):
        x = -0.72 + k * 0.36
        parts.append(box(f'plank-gap-{k}', (0.014, 0.004, length - 0.1), (x, FLOOR_Y + 0.001, zc - 0.005), 'seat-brown'))
    # Drop sides: a front and a rear panel a side, each with one pressed rib along it.
    for name, z0, z1 in (('front', STAKE_Z + 0.02, head_z - 0.025), ('rear', REAR_FACE + 0.035, STAKE_Z - 0.02)):
        span = z1 - z0
        mid = (z0 + z1) / 2
        parts.append(pair(box(f'side-{name}', (SIDE_T, SIDE_H, span), (side_x, side_y, mid), paint)))
        parts.append(pair(box(f'side-rib-{name}', (0.008, 0.025, span - 0.12), (HALF + 0.003, side_y, mid), 'dark-grey')))
    # Stakes at the middle and the rear corner; the front corner stakes carry the rack.
    for k, z in enumerate((STAKE_Z, REAR_FACE + 0.03)):
        parts.append(pair(box(f'stake-{k}', (0.045, SIDE_H + 0.04, 0.06), (HALF - 0.005, side_y, z), 'mid-grey')))
    parts.append(pair(box('front-stake', (0.05, rack_top - FLOOR_Y, 0.06), (HALF - 0.02, (rack_top + FLOOR_Y) / 2, head_z),
                          'mid-grey')))
    # Headboard with the cab-guard rack above it.
    parts.append(box('headboard', (2 * HALF - 0.04, SIDE_H, 0.05), (0, side_y, head_z), paint))
    parts.append(box('rack-top', (2 * HALF - 0.04, 0.05, 0.05), (0, rack_top - 0.025, head_z), 'mid-grey'))
    for x in (0.25, 0.70):
        parts.append(pair(box(f'rack-bar-{x}', (0.035, rack_top - FLOOR_Y - SIDE_H, 0.035),
                              (x, (rack_top + FLOOR_Y + SIDE_H) / 2, head_z), 'mid-grey')))
    # Tailgate with its rib and two latches.
    tail_z = REAR_FACE + 0.0175
    parts += [
        box('tailgate', (2 * HALF - 0.1, SIDE_H, 0.035), (0, side_y, tail_z), paint),
        box('tailgate-rib', (2 * HALF - 0.3, 0.025, 0.008), (0, side_y, REAR_FACE - 0.003), 'dark-grey'),
        pair(box('tailgate-latch', (0.07, 0.05, 0.02), (0.82, FLOOR_Y + SIDE_H - 0.05, REAR_FACE - 0.01), 'chrome')),
    ]
    return parts


def main():
    reset_scene()
    model_spec(KEY)
    body = finish(join('body', [*cab(PAINT), *chassis(), *rear_lamps(), *bed(PAINT)]))
    wheels = truck_wheels()
    recentre([body, *wheels.values()])
    export_model(KEY, body, wheels)


if __name__ == '__main__':
    main()
