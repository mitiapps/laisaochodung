# SPDX-License-Identifier: GPL-2.0-or-later
"""Bus: a 10.5 m low-entry city bus in the green and white livery of Ho Chi Minh City's buses
(a design choice, not one fleet's exact livery). Fixed colours, not paintable.

The body is the side profile extruded across the width (low floor, near-vertical windscreen,
wheel arches over two axles), with every edge rounded by a two-step bevel. Horizontal cuts at the
livery lines split it into the green lower body, a white band with the black window band laid on
it, a green cant rail band and the white roof. Windows, the two passenger doors on the right
(kerb) side, the windscreen, the destination sign, lamps, plates and mirrors on arms are panels
and lenses set just proud of the surface. A roof air-conditioning unit tops it.
"""

import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import V, VF, model_spec, paint_by, reset_scene, wheel_spec  # noqa: E402
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    arch, box, cylinder, door_mirror, extrude, finish, join, lens, pair, panel, plate, recentre, wheel,
)

KEY = 'bus'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']
WHEEL_W = wheel_spec(spec['wheel'])['width']

HALF_W = 1.2              # body half width; the mirrors reach out to the declared 2.5 m
FRONT, REAR = 5.22, -5.22  # body ends; bumpers and plates stand a few centimetres proud
FRONT_AXLE = 3.0
REAR_AXLE = -2.4
ARCH = 0.64               # wheel-arch radius over the axle
FLOOR = 0.36              # bottom of the body side (low floor)
ROOF = 3.05
TRACK = HALF_W - WHEEL_W / 2 - 0.03   # wheel centre from the middle, tyre face just inboard
SCREEN_BASE = 1.2         # windscreen foot on the front face; it rakes back to the roof
SCREEN_TOP = 2.95
RAKE = 0.12               # how far the windscreen top sits behind its foot

# Livery lines (heights of the horizontal cuts).
GREEN_TOP = 1.26          # green lower body up to here, clear of the arch tops
WINDOW_BAND = (1.40, 2.60)
CANT_BAND = (2.72, 2.92)  # green band under the roof edge
EPS = 0.006               # how far panels stand off the surface


def front_z(y):
    """z of the front face at height y (vertical below the windscreen foot, raked above)."""
    if y <= SCREEN_BASE:
        return FRONT
    t = min(1.0, (y - SCREEN_BASE) / (SCREEN_TOP - SCREEN_BASE))
    return FRONT - RAKE * t


def wheel_cutout(zc):
    """Arch over an axle, front to back, with short vertical sides down to the floor line."""
    return [(zc + ARCH, FLOOR), *arch(zc, ARCH, R, segments=6), (zc - ARCH, FLOOR)]


# Side profile (z, y), drawn from the front bottom corner backwards along the floor line, up the
# rear face, forward along the roof and down the windscreen.
PROFILE = [
    (FRONT - 0.03, FLOOR), *wheel_cutout(FRONT_AXLE), *wheel_cutout(REAR_AXLE), (REAR + 0.03, FLOOR),
    (REAR, FLOOR + 0.1), (REAR, 2.9), (REAR + 0.05, 3.0), (REAR + 0.16, ROOF),
    (front_z(SCREEN_TOP) - 0.14, ROOF), (front_z(SCREEN_TOP) - 0.03, 3.0), (front_z(SCREEN_TOP), SCREEN_TOP),
    (FRONT, SCREEN_BASE), (FRONT, FLOOR + 0.1),
]
shell = extrude('shell', list(reversed(PROFILE)), 2 * HALF_W, 'bus-green')


def round_edges(obj, offset, segments=2):
    """Bevels every edge of an object's mesh in place (a rounded box look), before cells are set."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=offset, segments=segments, affect='EDGES',
                    profile=0.5, clamp_overlap=True)
    bm.to_mesh(obj.data)
    bm.free()


def cut_at_heights(obj, heights):
    """Splits the mesh along horizontal planes, so a livery line runs on a real edge."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for y in heights:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=V(0, y, 0), plane_no=V(0, 1, 0))
    bm.to_mesh(obj.data)
    bm.free()


round_edges(shell, 0.06)
cut_at_heights(shell, [GREEN_TOP, *CANT_BAND])


def in_arch(z):
    return any(abs(z - zc) < ARCH + 0.05 for zc in (FRONT_AXLE, REAR_AXLE))


def shell_cell(c, n):
    x, y, z = c
    if n[1] < -0.6:
        return 'trim-black'                       # underside and arch ceilings
    if abs(n[0]) < 0.5 and y < 1.2 and in_arch(z):
        return 'trim-black'                       # inside the wheel arches
    if y < GREEN_TOP:
        return 'bus-green'
    if CANT_BAND[0] <= y < CANT_BAND[1]:
        return 'bus-green'
    return 'white'


paint_by(shell, shell_cell)


def facing(obj, axis, sign):
    """Flips a flat panel so its face points along `sign` on vehicle axis `axis` (0 x, 2 z)."""
    if VF(obj.data.polygons[0].normal)[axis] * sign < 0:
        obj.data.flip_normals()
    return obj


def side_panel(name, z0, z1, y0, y1, cell, side=1, depth=1):
    """Flat panel on a body side between z0 and z1 and heights y0 to y1; `side` 1 is the left
    (+x), -1 the right. `depth` steps it further out for layered panels."""
    x = side * (HALF_W + EPS * depth)
    return facing(panel(name, [(x, y0, z0), (x, y0, z1), (x, y1, z1), (x, y1, z0)], cell), 0, side)


def face_panel(name, x0, x1, y0, y1, cell, rear=False, depth=1):
    """Flat panel on the front face (following the windscreen rake) or the rear face."""
    def z(y):
        return REAR - EPS * depth if rear else front_z(y) + EPS * depth
    pts = [(x1, y0, z(y0)), (x0, y0, z(y0)), (x0, y1, z(y1)), (x1, y1, z(y1))]
    return facing(panel(name, pts, cell), 2, -1 if rear else 1)


parts = [shell]

# Window band on both sides, with the glass panes laid on it (the black between them reads as
# pillars). The right side leaves room for the front door (ahead of the front axle) and the middle
# door (between the axles).
FRONT_DOOR = (3.72, 4.82)
MID_DOOR = (-0.55, 0.65)
LEFT_PANES = [(4.0, 4.98), (2.55, 3.85), (1.2, 2.42), (-0.15, 1.07), (-1.5, -0.28), (-2.85, -1.63),
              (-4.2, -2.98), (-5.04, -4.33)]
RIGHT_PANES = [(2.55, 3.6), (0.78, 2.42), (-1.5, -0.68), (-2.85, -1.63), (-4.2, -2.98), (-5.04, -4.33)]
G0, G1 = WINDOW_BAND[0] + 0.07, WINDOW_BAND[1] - 0.06
parts.append(side_panel('band-left', REAR + 0.1, FRONT - 0.12, *WINDOW_BAND, 'trim-black'))
parts += [side_panel(f'pane-left-{i}', z0, z1, G0, G1, 'glass', depth=2) for i, (z0, z1) in enumerate(LEFT_PANES)]
for i, (z0, z1) in enumerate([(REAR + 0.1, MID_DOOR[0] - 0.08), (MID_DOOR[1] + 0.08, FRONT_DOOR[0] - 0.08),
                              (FRONT_DOOR[1] + 0.08, FRONT - 0.12)]):
    parts.append(side_panel(f'band-right-{i}', z0, z1, *WINDOW_BAND, 'trim-black', side=-1))
parts += [side_panel(f'pane-right-{i}', z0, z1, G0, G1, 'glass', side=-1, depth=2)
          for i, (z0, z1) in enumerate(RIGHT_PANES)]
# Small fixed pane ahead of the front door, beside the driver's dashboard.
parts.append(side_panel('pane-right-front', FRONT_DOOR[1] + 0.16, FRONT - 0.2, G0, G1, 'glass', side=-1, depth=2))


def door(name, z0, z1):
    """Two-leaf glazed passenger door on the right side: black frame, a tall pane and a low pane
    per leaf."""
    mid = (z0 + z1) / 2
    out = [side_panel(f'{name}-frame', z0, z1, FLOOR + 0.05, WINDOW_BAND[1], 'trim-black', side=-1)]
    for k, (a, b) in enumerate([(z0 + 0.06, mid - 0.025), (mid + 0.025, z1 - 0.06)]):
        out.append(side_panel(f'{name}-high-{k}', a, b, 1.05, WINDOW_BAND[1] - 0.08, 'glass', side=-1, depth=2))
        out.append(side_panel(f'{name}-low-{k}', a, b, FLOOR + 0.14, 0.95, 'glass', side=-1, depth=2))
    return out


parts += door('door-front', *FRONT_DOOR)
parts += door('door-middle', *MID_DOOR)

# Front: black surround with the windscreen and the destination sign, wipers, headlamps and
# indicators beside a grille, bumper and plate.
parts += [
    face_panel('screen-surround', -1.13, 1.13, SCREEN_BASE + 0.04, SCREEN_TOP - 0.03, 'trim-black'),
    face_panel('windscreen', -1.07, 1.07, SCREEN_BASE + 0.1, 2.56, 'glass', depth=2),
    face_panel('sign', -0.72, 0.72, 2.65, 2.85, 'accent-yellow', depth=2),
    face_panel('grille', -0.56, 0.56, 0.66, 0.96, 'dark-grey'),
]
for s in (1, -1):
    parts += [
        box(f'wiper-{s}', (0.6, 0.025, 0.02), (s * 0.45 - 0.1, SCREEN_BASE + 0.16, front_z(SCREEN_BASE + 0.16) + 0.02),
            'trim-black'),
    ]
parts += [
    pair(lens('headlamp', (0.84, 0.80, FRONT + 0.012), (0.34, 0.16), 'headlamp', depth=0.03)),
    pair(lens('indicator-front', (1.1, 0.80, FRONT + 0.012), (0.1, 0.14), 'indicator', depth=0.03)),
    box('bumper-front', (2.42, 0.22, 0.08), (0, FLOOR + 0.11, FRONT + 0.03), 'dark-grey', bevel=0.02),
    plate('plate-front', (0, FLOOR + 0.11, FRONT + 0.076), cell='plate-yellow'),
]

# Rear: rear window, lamp clusters at the corners (indicator, brake, reversing lamp), engine
# grille with slats, bumper and plate.
parts += [
    face_panel('rear-surround', -0.95, 0.95, 1.85, 2.62, 'trim-black', rear=True),
    face_panel('rear-window', -0.88, 0.88, 1.92, 2.55, 'glass', rear=True, depth=2),
    face_panel('engine-grille', -0.66, 0.66, 0.62, 1.08, 'dark-grey', rear=True),
]
parts += [box(f'slat-{k}', (1.24, 0.03, 0.02), (0, 0.70 + 0.12 * k, REAR - 0.016), 'trim-black') for k in range(4)]
parts += [
    pair(lens('tail-lamp', (1.0, 1.25, REAR - 0.012), (0.22, 0.34), 'tail-lamp', facing='rear', depth=0.03)),
    pair(lens('indicator-rear', (1.0, 1.55, REAR - 0.012), (0.22, 0.16), 'indicator', facing='rear', depth=0.03)),
    pair(lens('reverse-lamp', (1.0, 1.0, REAR - 0.012), (0.22, 0.1), 'lamp-clear', facing='rear', depth=0.03)),
    box('bumper-rear', (2.42, 0.22, 0.08), (0, FLOOR + 0.11, REAR - 0.03), 'dark-grey', bevel=0.02),
    plate('plate-rear', (0, 0.86, REAR - 0.014), facing='rear', cell='plate-yellow'),
]

# Side repeaters behind the front wheels, mirrors on arms ahead of the windscreen pillars.
parts.append(pair(lens('repeater', (HALF_W + 0.01, 0.95, 2.1), (0.12, 0.05), 'indicator', facing='left', depth=0.02)))
parts.append(pair(cylinder('mirror-arm', (HALF_W - 0.03, 2.62, 4.95), (1.235, 2.34, 5.06), 0.018, 'trim-black',
                           segments=4, caps=False)))
parts.append(door_mirror('mirror', (1.235, 2.16, 5.06), size=(0.06, 0.36, 0.1), stalk=False))

# Roof air-conditioning unit.
ac = box('roof-ac', (1.7, 0.25, 3.2), (0, ROOF + 0.125 - 0.005, -0.6), 'light-grey', bevel=0.06, segments=2)
paint_by(ac, lambda c, n: 'mid-grey' if n[1] < 0.5 and abs(n[2]) > 0.5 else None)
parts.append(ac)


def well(zc):
    """Dark liner behind the tyre that closes the arch, so it reads deep and not see-through."""
    x = TRACK - WHEEL_W / 2 - 0.02
    pts = [(x, FLOOR, zc + ARCH)] + [(x, y, z) for z, y in arch(zc, ARCH, R, segments=6)] + [(x, FLOOR, zc - ARCH)]
    return facing(panel(f'well-{zc}', pts, 'trim-black'), 0, 1)


parts += [pair(well(zc)) for zc in (FRONT_AXLE, REAR_AXLE)]

body = finish(join('body', parts))
wheels = {
    'wheel-front-left': wheel('wfl', 'bus', (TRACK, R, FRONT_AXLE)),
    'wheel-front-right': wheel('wfr', 'bus', (-TRACK, R, FRONT_AXLE), right=True),
    'wheel-back-left': wheel('wbl', 'bus', (TRACK, R, REAR_AXLE)),
    'wheel-back-right': wheel('wbr', 'bus', (-TRACK, R, REAR_AXLE), right=True),
}
dx, dz = recentre([body, *wheels.values()])
print(f'{KEY}: axles z {FRONT_AXLE + dz:.3f} / {REAR_AXLE + dz:.3f}, track {TRACK:.3f}, shift z {dz:.4f}')
export_model(KEY, body, wheels)
