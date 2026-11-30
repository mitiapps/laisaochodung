# SPDX-License-Identifier: GPL-2.0-or-later
"""Truck: a small cab-over box truck (xe tải thùng kín) of the 2-3.5 t class common on
Vietnamese streets, 6.0 m long and 2.1 m wide.

The cab is one loft from its back wall to its flat front face: cross sections worked out from
side-profile tables give the roof, the raked windscreen, the side windows and the doors from one
surface, with the front wheel arch cut by raising the sill over the axle. Lamps, grille, bumper
and plate sit on the flat front as thin blocks. Behind the cab, the ladder frame carries the
painted cargo box with aluminium corner posts and rails, rear doors with lock bars, and the
rear lamp bar below the box.

`truck-flat.py` builds its drop-side truck on the same cab and chassis: it imports `cab`, `under_body`,
`chassis`, `rear_lamps`, `truck_wheels` and the layout constants from here, so this module
builds nothing at import time; the box truck is built only when the script runs.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import wheel_spec  # noqa: E402
from lib.shapes import (  # noqa: E402
    box, door_mirror, join, lens, loft, mirror_ring, pair, panel, wheel,
)

WHEEL = 'truck'
R = wheel_spec(WHEEL)['radius']
WIDTH = wheel_spec(WHEEL)['width']

FRONT_AXLE = 2.0
REAR_AXLE = -1.40
FRONT_TRACK = 0.80        # wheel centre from the middle line
REAR_TRACK = 0.82
ARCH = 0.47               # front wheel-arch radius in the cab

# Cab, back to front (z), and the flat front face.
CAB_BACK = 1.38
CAB_FRONT = 3.0
SCREEN_TOP = 2.80         # roof meets the windscreen
SCREEN_BASE = 2.955       # windscreen meets the front face
COWL = 2.985
SHUT = 0.012
DOOR_BACK = (1.50, 1.50 + SHUT)
DOOR_FRONT = (2.70, 2.70 + SHUT)
DOOR_GAPS = [DOOR_BACK, DOOR_FRONT]
WINDOW_BACK = DOOR_BACK[1]   # the door window starts at the rear shut line

# Cargo body (box or bed), back face and front face, and the rear lamp bar under it.
BODY_FRONT = 1.30
REAR_FACE = -2.81
LAMP_Y = 0.98             # centre of the rear lamp bar; the game's brake glow is at 1.0 m
LAMP_Z = REAR_FACE - 0.05

# Centre-line top: rounded back roof edge, roof, raked windscreen, cowl, front face.
TOP = [(CAB_BACK, 2.15), (1.43, 2.23), (1.55, 2.25), (2.70, 2.25), (SCREEN_TOP, 2.215),
       (SCREEN_BASE, 1.44), (COWL, 1.41), (CAB_FRONT, 1.37)]
# Belt line (bottom of the side windows); on the front face, the top of the panel.
BELT = [(CAB_BACK, 1.36), (SCREEN_TOP, 1.36), (SCREEN_BASE, 1.40), (COWL, 1.39), (CAB_FRONT, 1.36)]
# Half width of the cab sides; the front corners round in.
HALF = [(CAB_BACK, 0.95), (1.43, 0.96), (SCREEN_TOP, 0.96), (SCREEN_BASE, 0.94), (COWL, 0.925), (CAB_FRONT, 0.90)]
# Bottom edge of the cab, without the wheel arch.
BOTTOM = [(CAB_BACK, 0.62), (2.75, 0.58), (2.93, 0.50), (CAB_FRONT, 0.50)]


def table(z, points):
    """Piecewise-linear value of a (z, value) table at z (ends held)."""
    if z <= points[0][0]:
        return points[0][1]
    for (z0, v0), (z1, v1) in zip(points, points[1:]):
        if z <= z1:
            return v0 + (v1 - v0) * (z - z0) / (z1 - z0)
    return points[-1][1]


def bottom(z):
    """Cab bottom, raised in a half circle over the front axle."""
    d = z - FRONT_AXLE
    y = table(z, BOTTOM)
    if abs(d) <= ARCH:
        y = max(y, R + math.sqrt(ARCH * ARCH - d * d))
    return y


def in_arch(z):
    return abs(z - FRONT_AXLE) < ARCH - 1e-6


def section(z):
    """Left half of the cab section at z, top centre to bottom centre. Offsets scale with the
    glasshouse height, so the points stay apart where it closes at the windscreen base."""
    top, belt, half, bot = table(z, TOP), table(z, BELT), table(z, HALF), bottom(z)
    g = top - belt
    rh = half - 0.10
    return [
        (0.0, top),
        (0.5 * rh, top - min(0.006, 0.1 * g)),
        (rh, top - min(0.02, 0.3 * g)),
        (half - 0.012, top - min(0.075, 0.45 * g)),   # rounded roof edge
        (half - 0.004, top - min(0.15, 0.6 * g)),     # top of the side window
        (half, belt),
        (half, bot + 0.10),
        (half - 0.025, bot + 0.02),
        (half - 0.07, bot),
        (0.0, bot),
    ]


# Bands of the half ring (band k runs from point k to point k + 1).
B_CENTRE = (0, 1)     # roof middle, windscreen
B_EDGE = 2            # roof edge, A pillar
B_FRAME = 3           # window frame
B_WINDOW = 4          # side window
B_DOOR = 5            # door panel
B_ROCKER = 6          # lower door; the arch lip over the wheel
B_SILL = 7            # black sill and step
B_UNDER = 8           # underside and wheel well

ARCH_STEPS = [round(FRONT_AXLE + ARCH * math.cos(math.pi * i / 4), 4) for i in range(5)]
CAB_ZS = sorted({CAB_BACK, 1.43, *DOOR_BACK, *ARCH_STEPS, *DOOR_FRONT, SCREEN_TOP, SCREEN_BASE, COWL, CAB_FRONT})
HALF_POINTS = len(section(2.0))
RING = 2 * HALF_POINTS - 2


def band(j):
    return j if j < HALF_POINTS - 1 else RING - 1 - j


def cab_shell(paint):
    def cell(i, j):
        z0, z1 = CAB_ZS[i], CAB_ZS[i + 1]
        zm = (z0 + z1) / 2
        b = band(j)
        if b == B_UNDER:
            return 'trim-black'
        if b in (B_ROCKER, B_SILL) and in_arch(zm):
            return 'trim-black'                   # arch lip
        if b == B_SILL:
            return 'trim-black'
        if (z0, z1) in DOOR_GAPS and B_FRAME <= b <= B_ROCKER:
            return 'dark-grey'                    # door shut lines
        if SCREEN_TOP < zm < SCREEN_BASE:
            return 'glass' if b in (*B_CENTRE, B_WINDOW) else paint
        if SCREEN_BASE < zm < COWL and b in B_CENTRE:
            return 'trim-black'                   # cowl under the windscreen
        if WINDOW_BACK < zm < SCREEN_TOP and b == B_WINDOW:
            return 'glass'
        return paint

    sections = [(z, mirror_ring(section(z))) for z in CAB_ZS]
    return loft('cab-shell', sections, cell, cap_cell=paint)


def wheel_well():
    """Dark liner behind the front tyre, so the arch reads deep."""
    x = FRONT_TRACK - WIDTH / 2 - 0.03
    z = FRONT_AXLE
    pts = [(x, R, z + ARCH)] + [(x, R + ARCH * math.sin(math.pi * k / 6), z + ARCH * math.cos(math.pi * k / 6))
                                for k in range(1, 6)] + [(x, R, z - ARCH)]
    obj = panel('well', pts, 'trim-black')
    if obj.data.polygons[0].normal.x < 0:
        obj.data.flip_normals()
    return pair(obj)


def cab(paint):
    """Cab shell with its front face, lamps, mirrors and handles, as a list of parts."""
    f = CAB_FRONT + 0.012
    parts = [
        cab_shell(paint),
        wheel_well(),
        # Grille between the headlamps, with two bright bars.
        lens('grille', (0, 1.02, f), (1.10, 0.28), 'trim-black', depth=0.024, bevel=0.0),
        lens('grille-bar-1', (0, 0.97, f + 0.014), (1.04, 0.025), 'chrome', depth=0.008, bevel=0.0),
        lens('grille-bar-2', (0, 1.07, f + 0.014), (1.04, 0.025), 'chrome', depth=0.008, bevel=0.0),
        # Headlamps, with indicators at the corners and repeaters on the sides.
        pair(lens('headlamp', (0.62, 0.76, f), (0.34, 0.17), 'headlamp')),
        pair(lens('indicator', (0.855, 0.76, f), (0.07, 0.17), 'indicator', bevel=0.0)),
        pair(lens('side-repeater', (0.952, 0.76, 2.90), (0.10, 0.05), 'indicator', facing='left', depth=0.02, bevel=0.0)),
        # Bumper with the front plate (yellow: commercial vehicle).
        box('bumper', (1.86, 0.24, 0.10), (0, 0.46, CAB_FRONT + 0.04), 'dark-grey', bevel=0.02),
        lens('air-dam', (0, 0.335, CAB_FRONT + 0.02), (1.6, 0.04), 'trim-black', depth=0.06, bevel=0.0),
        flat_plate('plate-front', (0, 0.45, CAB_FRONT + 0.095), (0.52, 0.11)),
        # Wiper arms resting at the windscreen base.
        pair(box('wiper', (0.55, 0.018, 0.018), (0.33, 1.48, 2.958), 'trim-black')),
        # Tall mirrors on short arms ahead of the doors, door handles and grab handles.
        door_mirror('mirror', (1.01, 1.72, 2.93), size=(0.08, 0.30, 0.06)),
        pair(lens('handle', (0.965, 1.22, 1.62), (0.13, 0.035), 'chrome', facing='left', depth=0.02, bevel=0.0)),
        pair(box('grab', (0.022, 0.55, 0.022), (0.972, 1.275, 1.44), 'chrome')),
    ]
    return parts


def chassis():
    """Ladder frame, side guards, fuel tank, battery box, rear mudguards and mud flaps."""
    rail_len = FRONT_AXLE + 0.3 - (REAR_FACE + 0.05)
    rail_z = (FRONT_AXLE + 0.3 + REAR_FACE + 0.05) / 2
    guard_back, guard_front = REAR_AXLE + 0.52, CAB_BACK - 0.08
    guard_len = guard_front - guard_back
    guard_z = (guard_front + guard_back) / 2

    return [
        pair(box('rail', (0.09, 0.22, rail_len), (0.45, 0.74, rail_z), 'metal-dark')),
        pair(box('guard-low', (0.03, 0.07, guard_len), (0.975, 0.56, guard_z), 'light-grey')),
        pair(box('guard-high', (0.03, 0.07, guard_len), (0.975, 0.80, guard_z), 'light-grey')),
        pair(box('guard-arm-1', (0.47, 0.04, 0.05), (0.725, 0.80, guard_back + 0.25), 'metal-dark')),
        box('fuel-tank', (0.36, 0.36, 0.70), (0.70, 0.62, 0.45), 'mid-grey'),
        box('battery-box', (0.30, 0.30, 0.45), (-0.70, 0.66, 0.55), 'trim-black'),
        # Flat mudguards over the rear wheels, under the cargo floor.
        pair(box('mudguard', (0.30, 0.03, 1.0), (REAR_TRACK, 0.90, REAR_AXLE), 'trim-black')),
        pair(box('mudguard-lip', (0.30, 0.16, 0.03), (REAR_TRACK, 0.83, REAR_AXLE - 0.50), 'trim-black')),
        pair(box('mud-flap', (0.28, 0.30, 0.012), (REAR_TRACK, 0.31, REAR_AXLE - 0.50), 'rubber')),
        # Rear underrun bar on two struts.
        box('underrun', (1.70, 0.10, 0.08), (0, 0.50, REAR_FACE + 0.03), 'mid-grey'),
        pair(box('underrun-strut', (0.06, 0.36, 0.06), (0.55, 0.73, REAR_FACE + 0.06), 'metal-dark')),
    ]


def rear_lamps():
    """Rear lamp bar under the cargo body: brake lamps where the game draws the brake glow
    (0.22 m in from the sides at 1.0 m), indicators outboard, reversing lamps inboard, and the
    two-line rear plate below."""
    z = LAMP_Z - 0.025
    return [
        box('lamp-bar', (2.0, 0.16, 0.08), (0, LAMP_Y, LAMP_Z + 0.03), 'trim-black'),
        pair(lens('tail-lamp', (0.80, LAMP_Y, z), (0.26, 0.12), 'tail-lamp', facing='rear', bevel=0.0)),
        pair(lens('rear-indicator', (0.965, LAMP_Y, z), (0.06, 0.12), 'indicator', facing='rear', bevel=0.0)),
        pair(lens('reverse-lamp', (0.62, LAMP_Y, z), (0.08, 0.10), 'lamp-clear', facing='rear', depth=0.02, bevel=0.0)),
        box('plate-bracket', (0.36, 0.20, 0.02), (0, 0.80, LAMP_Z + 0.02), 'trim-black'),
        flat_plate('plate-rear', (0, 0.80, LAMP_Z + 0.004), (0.33, 0.165), facing='rear'),
    ]


def flat_plate(name, at, size, facing='front'):
    """Blank yellow (commercial) number plate as a plain block: the lib `plate` bevels its
    edges, which costs 32 more triangles than this budget can spare."""
    return lens(name, at, size, 'plate-yellow', facing=facing, depth=0.012, bevel=0.0)


def truck_wheels():
    return {
        'wheel-front-left': wheel('wfl', WHEEL, (FRONT_TRACK, R, FRONT_AXLE)),
        'wheel-front-right': wheel('wfr', WHEEL, (-FRONT_TRACK, R, FRONT_AXLE), right=True),
        'wheel-back-left': wheel('wbl', WHEEL, (REAR_TRACK, R, REAR_AXLE)),
        'wheel-back-right': wheel('wbr', WHEEL, (-REAR_TRACK, R, REAR_AXLE), right=True),
    }


def under_body(floor_y, z_back, z_front):
    """Sub-frame on the rails and cross bearers under a cargo floor at `floor_y`."""
    length = z_front - z_back
    zc = (z_front + z_back) / 2
    parts = [pair(box('sub-rail', (0.09, floor_y - 0.85, length), (0.45, (floor_y + 0.85) / 2, zc), 'metal-dark'))]
    for k in range(4):
        z = z_back + 0.2 + k * (length - 0.4) / 3
        parts.append(box(f'bearer-{k}', (2.0, 0.06, 0.06), (0, floor_y - 0.03, z), 'metal-dark'))
    return parts


def cargo_box(paint):
    """Closed cargo box in the paint cells, framed in aluminium."""
    floor_y, top_y, half = 1.08, 2.90, 1.01
    length = BODY_FRONT - REAR_FACE
    zc = (BODY_FRONT + REAR_FACE) / 2
    height = top_y - floor_y
    yc = (top_y + floor_y) / 2
    rx = half + 0.005
    parts = [
        box('box', (2 * half, height, length), (0, yc, zc), paint, bevel=0.025),
        *under_body(floor_y, REAR_FACE + 0.05, BODY_FRONT - 0.05),
        pair(box('top-rail', (0.05, 0.05, length + 0.02), (rx, top_y - 0.025, zc), 'light-grey')),
        pair(box('bottom-rail', (0.05, 0.10, length + 0.02), (rx, floor_y + 0.05, zc), 'light-grey')),
        box('rear-header', (2 * half + 0.02, 0.08, 0.04), (0, top_y - 0.06, REAR_FACE - 0.01), 'light-grey'),
        box('rear-sill', (2 * half + 0.02, 0.10, 0.04), (0, floor_y + 0.05, REAR_FACE - 0.01), 'light-grey'),
        box('door-shut', (0.012, height - 0.2, 0.01), (0, yc, REAR_FACE - 0.008), 'dark-grey'),
    ]
    for z in (BODY_FRONT + 0.01, REAR_FACE - 0.01):
        parts.append(pair(box(f'post-{z}', (0.05, height, 0.05), (rx, yc, z), 'light-grey')))
    for k, z in enumerate((-1.45, -0.05)):
        parts.append(pair(box(f'rib-{k}', (0.016, height - 0.16, 0.04), (half + 0.004, yc, z), 'light-grey')))
    for x in (0.18, 0.78):
        parts.append(pair(box(f'lock-bar-{x}', (0.026, height - 0.28, 0.026), (x, yc, REAR_FACE - 0.02), 'chrome')))
    parts.append(pair(box('door-handle', (0.10, 0.03, 0.03), (0.28, 1.75, REAR_FACE - 0.03), 'chrome')))
    for k, y in enumerate((1.40, 2.55)):
        parts.append(pair(box(f'hinge-{k}', (0.05, 0.08, 0.02), (half - 0.04, y, REAR_FACE - 0.012), 'dark-grey')))
    # Red markers at the top rear corners and amber side markers on the bottom rail.
    parts.append(pair(lens('top-marker', (0.90, top_y - 0.12, REAR_FACE - 0.012), (0.08, 0.05), 'tail-lamp',
                           facing='rear', depth=0.015, bevel=0.0)))
    for k, z in enumerate((REAR_FACE + 0.25, BODY_FRONT - 0.25)):
        parts.append(pair(lens(f'side-marker-{k}', (rx + 0.024, floor_y + 0.05, z), (0.07, 0.04), 'indicator',
                               facing='left', depth=0.012, bevel=0.0)))
    return parts


def main():
    from lib.core import model_spec, reset_scene
    from lib.export import export_model
    from lib.shapes import finish, recentre

    key = 'truck'
    paint = 'paint-white'
    reset_scene()
    model_spec(key)
    body = finish(join('body', [*cab(paint), *chassis(), *rear_lamps(), *cargo_box(paint)]))
    wheels = truck_wheels()
    recentre([body, *wheels.values()])
    export_model(key, body, wheels)


if __name__ == '__main__':
    main()
