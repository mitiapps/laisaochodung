# SPDX-License-Identifier: GPL-2.0-or-later
"""Bus: a 10.5 m low-entry city bus in the green and white livery of Ho Chi Minh City's buses
(a design choice, not one fleet's exact livery). Fixed colours, not paintable.

The body is one loft from the rear face to the front face. Each cross section is a rounded box
(a crowned roof, a large roof-edge radius, straight sides and a rolled skirt) whose side points
sit on the livery lines, so the green lower body, the white bands, the black window band and the
green cant rail band under the roof edge are bands of the surface in their own cells. The ends
fall away in plan and over the roof in quarter curves, so the corners are round seen from any
side; the wheel arches are cut by raising the bottom of the sections over each axle. The flat
front and rear faces are the loft's caps. The windscreen, the headlamp clusters and the rear lamp
columns are decals laid onto the shell, so they wrap round the corners; side windows with rounded
corners, the two passenger doors on the right (kerb) side, the destination sign, the grilles and
the plates are panels set just proud of the surface. The green cant stripe ends just short of
each end corner in a round end, and at the rear the black window band ends behind the last pane
in round corners, so neither stops in a square edge. At the front the black surround of the
windscreen follows the corner round to the side, where it meets the window band. Wrap-around
bumpers are a rounded profile swept round each end that eases into the sides past the corners,
the mirrors are rounded heads on curved arms, and a rounded air-conditioning unit tops the roof.
"""

import math
import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.core import (  # noqa: E402
    FAR, V, VF, detail, fill_cell, model_spec, new_bmesh, new_object, paint_by, reset_scene, wheel_spec,
)
from lib.export import export_model  # noqa: E402
from lib.shapes import (  # noqa: E402
    arch, cylinder, decal, finish, join, loft, mirror_ring, pair, panel, plate, recentre, wheel,
)

KEY = 'bus'
reset_scene()
spec = model_spec(KEY)
R = wheel_spec(spec['wheel'])['radius']
WHEEL_W = wheel_spec(spec['wheel'])['width']
NEAR = not FAR


def segs(near, far):
    """A count (or list) for the near model and a lighter one for the far model."""
    return near if NEAR else far


HALF_W = 1.2              # body half width; the mirrors reach out to the declared 2.5 m
FRONT, REAR = 5.22, -5.22  # body ends; bumpers and plates stand a few centimetres proud
FRONT_AXLE = 3.0
REAR_AXLE = -2.4
ARCH = 0.64               # wheel-arch radius over the axle
FLOOR = 0.36              # bottom of the body side (low floor)
ROOF = 3.05
CROWN = 0.012             # the roof's middle stands this much above its edges
ROOF_R = 0.22             # roof-edge radius of the cross section
SKIRT_R = 0.07            # rolled lower edge of the side
TRACK = HALF_W - WHEEL_W / 2 - 0.03   # wheel centre from the middle, tyre face just inboard
# Corners of the ends: plan radius (the side falls away towards the face) and the radius of the
# roof's fall to the face. Both run on one quarter turn, so they meet in one rounded corner.
FRONT_PLAN_R, FRONT_ROOF_R = 0.25, 0.2
REAR_PLAN_R, REAR_ROOF_R = 0.22, 0.25

# Livery lines (heights of ring points on the side).
GREEN_TOP = 1.26          # green lower body up to here, clear of the arch tops
WINDOW_BAND = (1.40, 2.60)
CANT_LOW = 2.72           # green band from here up to where the roof edge starts to curve
EPS = 0.006               # how far panels stand off the surface
# Faces round a wheel arch: the near model's loft halves each one again, to 11.25 degrees a face.
ARCH_SEGS = segs(8, 6)


def end_stations(face, plan_r, roof_r, sign):
    """(z, half width, roof height) of the stations round one end, from the start of the corner
    on the side to the face; `sign` is 1 at the front, -1 at the rear."""
    angles = segs([0, 22.5, 45, 67.5, 90], [0, 45, 90])
    out = []
    for a in angles:
        t = math.radians(a)
        z = face - sign * plan_r * (1 - math.sin(t))
        out.append((z, HALF_W - plan_r * (1 - math.cos(t)), ROOF - roof_r * (1 - math.cos(t))))
    return out if sign > 0 else list(reversed(out))


def bottom(z):
    """Bottom of the section, raised in a half circle over each axle."""
    for zc in (FRONT_AXLE, REAR_AXLE):
        d = z - zc
        if abs(d) <= ARCH + 1e-9:
            return R + math.sqrt(max(0.0, ARCH * ARCH - d * d))
    return FLOOR


def arch_stations(zc):
    """Stations over a wheel arch: the floor line just outside it, then the arch points."""
    zs = [z for z, _ in arch(zc, ARCH, R, segments=ARCH_SEGS)]
    return [zc + ARCH + 0.03, *zs, zc - ARCH - 0.03]


rear_end = end_stations(REAR, REAR_PLAN_R, REAR_ROOF_R, -1)
front_end = end_stations(FRONT, FRONT_PLAN_R, FRONT_ROOF_R, 1)
# Flat stations just inside each end corner keep the spline of the roof and side straight along
# the long middle of the body.
STATIONS = [*rear_end, (rear_end[-1][0] + 0.15, HALF_W, ROOF)]
STATIONS += [(z, HALF_W, ROOF) for z in sorted(arch_stations(REAR_AXLE))]
STATIONS += [(z, HALF_W, ROOF) for z in sorted(arch_stations(FRONT_AXLE))]
STATIONS += [(front_end[0][0] - 0.15, HALF_W, ROOF), *front_end]
STATIONS.sort()

# Bands of a half ring, top centre down to bottom centre: the cell of the span after each point.
ROOF_BAND, CANT, WHITE, WINDOW, GREEN, SKIRT, UNDER = 'roof', 'cant', 'white', 'window', 'green', 'skirt', 'under'


def half_section(hw, top, bot):
    """Left half of the cross section, top centre to bottom centre, with the band of each span."""
    rr = min(ROOF_R, top - CANT_LOW - 0.03)
    cx, cy = hw - rr, top - rr
    pts = [((0.0, top + CROWN), ROOF_BAND), ((0.5 * cx, top + 0.6 * CROWN), ROOF_BAND)]
    for a in segs([90, 60, 30], [90, 45]):
        t = math.radians(a)
        pts.append(((cx + rr * math.cos(t), cy + rr * math.sin(t)), ROOF_BAND))
    pts += [((hw, cy), CANT), ((hw, CANT_LOW), WHITE), ((hw, WINDOW_BAND[1]), WINDOW),
            ((hw, WINDOW_BAND[0]), WHITE), ((hw, GREEN_TOP), GREEN), ((hw, bot + SKIRT_R), SKIRT)]
    if NEAR:
        k = 1 - math.sqrt(0.5)
        pts.append(((hw - SKIRT_R * k, bot + SKIRT_R * k), SKIRT))
    pts += [((hw - SKIRT_R, bot), UNDER), ((0.0, bot), None)]
    return pts


HALF_BANDS = [band for _, band in half_section(HALF_W, ROOF, FLOOR)]
HALF = len(HALF_BANDS)
RING = 2 * HALF - 2
SECTIONS = [(z, mirror_ring([p for p, _ in half_section(hw, top, bottom(z))])) for z, hw, top in STATIONS]
ZS = [z for z, _, _ in STATIONS]


def in_arch(z):
    return any(abs(z - zc) < ARCH + 0.02 for zc in (FRONT_AXLE, REAR_AXLE))


BAND_CELLS = {ROOF_BAND: 'white', CANT: 'bus-green', WHITE: 'white', WINDOW: 'trim-black', GREEN: 'bus-green',
              SKIRT: 'bus-green', UNDER: 'trim-black'}


def body_cell(i, j):
    """Cell of the loft quad between stations i and i + 1, ring edge j."""
    band = HALF_BANDS[j if j < HALF - 1 else RING - 1 - j]
    z = (ZS[i] + ZS[i + 1]) / 2
    if band == SKIRT and in_arch(z):
        return 'trim-black'                  # rolled lip into the wheel arch
    # The cant stripe narrows as the roof falls round the end corners, so the shell's stripe
    # stops at the flat stations just inside them and a round-ended panel (`stripe_end`)
    # finishes it; the window band stops there at the rear too and `band_end` finishes it behind
    # the last pane. At the front the band goes round the corner as the pillar of the windscreen.
    front_end_zone, rear_end_zone = z > FRONT - FRONT_PLAN_R - 0.15, z < REAR + REAR_PLAN_R + 0.15
    if band == CANT and (front_end_zone or rear_end_zone):
        return 'white'
    if band == WINDOW and rear_end_zone:
        return 'white'
    return BAND_CELLS[band]


shell = loft('shell', SECTIONS, body_cell, cap_cell='white', smooth=True, max_steps=2)


def split_caps(obj):
    """Cuts the end faces along the top of the green, so the faces carry the livery line."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=V(0, GREEN_TOP, 0), plane_no=V(0, 1, 0))
    bm.to_mesh(obj.data)
    bm.free()


split_caps(shell)
paint_by(shell, lambda c, n: ('bus-green' if c[1] < GREEN_TOP else 'white')
         if abs(n[2]) > 0.999 and abs(c[2]) > FRONT - 1e-3 else None)


def facing(obj, axis, sign):
    """Flips a flat panel so its face points along `sign` on vehicle axis `axis` (0 x, 2 z)."""
    if VF(obj.data.polygons[0].normal)[axis] * sign < 0:
        obj.data.flip_normals()
    return obj


def rounded_rect(x0, x1, y0, y1, r):
    """Outline of a rectangle with rounded corners in (u, y), anticlockwise from bottom left: a
    quarter circle of three faces a corner in the near model, square corners in the far one."""
    if FAR:
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    out = []
    for cx, cy, a0 in ((x1 - r, y0 + r, 270), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(4):
            t = math.radians(a0 + 30 * k)
            out.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return out


def side_panel(name, z0, z1, y0, y1, cell, side=1, depth=1, r=0.0):
    """Flat panel on a body side between z0 and z1 and heights y0 to y1; `side` 1 is the left
    (+x), -1 the right. `depth` steps it further out for layered panels; `r` rounds the corners."""
    x = side * (HALF_W + EPS * depth)
    pts = [(x, y, z) for z, y in rounded_rect(z0, z1, y0, y1, r)] if r else \
        [(x, y0, z0), (x, y0, z1), (x, y1, z1), (x, y1, z0)]
    return facing(panel(name, pts, cell), 0, side)


def face_panel(name, x0, x1, y0, y1, cell, rear=False, depth=1, r=0.0):
    """Flat panel on the front or the rear face."""
    z = REAR - EPS * depth if rear else FRONT + EPS * depth
    pts = [(x, y, z) for x, y in rounded_rect(x0, x1, y0, y1, r)] if r else \
        [(x1, y0, z), (x0, y0, z), (x0, y1, z), (x1, y1, z)]
    return facing(panel(name, pts, cell), 2, -1 if rear else 1)


# Points round the end corners for decals: the corner is a quarter circle in plan.
def corner_point(face, plan_r, sign, phi, y, side=1):
    """Point on the plan corner at `phi` degrees from straight ahead (0 on the face, 90 on the
    side), with the outward direction, for one end (`sign` 1 front, -1 rear) and side."""
    t = math.radians(phi)
    cx, cz = HALF_W - plan_r, face - sign * plan_r
    out = (side * math.sin(t), 0.0, sign * math.cos(t))
    return (side * cx + plan_r * out[0], y, cz + plan_r * out[2]), out


def end_columns(face, plan_r, sign, xs, phis, ys, both=True):
    """Decal columns across an end: flat columns at `xs` (left side, inner to outer), then
    corner columns at `phis`; with `both`, mirrored to the right side so the decal spans the
    face. Returns the grid rows."""
    left = [[((x, y, face), (0, 0, sign)) for y in ys] for x in xs]
    left += [[corner_point(face, plan_r, sign, phi, y) for y in ys] for phi in phis]
    cols = left
    if both:
        right = [[((-p[0], p[1], p[2]), (-o[0], o[1], o[2])) for p, o in col] for col in reversed(left)
                 if col[0][0][0] > 1e-9]
        cols = right + left
    return [list(r) for r in zip(*cols)]


def round_columns(rows, pulls):
    """Rounds the corners of a decal grid from `end_columns` in the near model: `pulls` maps a
    column index (negative from the far end) to how far its bottom and top points move in, as
    (bottom, top)."""
    return rows if FAR else pull_columns(rows, pulls)


def pull_columns(rows, pulls):
    """Moves the bottom and top points of decal grid columns in, in both models: `pulls` maps a
    column index (negative from the far end) to (bottom, top) distances."""
    count = len(rows[0])
    for c, (low, high) in pulls.items():
        for r, dy in ((0, low), (len(rows) - 1, -high)):
            (x, y, z), out = rows[r][c % count]
            rows[r][c % count] = ((x, y + dy, z), out)
    return rows


parts = [shell]

# Window band on both sides, with rounded glass panes on it (the black between them reads as
# pillars). The right side leaves room for the front door (ahead of the front axle) and the middle
# door (between the axles).
FRONT_DOOR = (3.72, 4.82)
MID_DOOR = (-0.55, 0.65)
LEFT_PANES = [(4.0, 4.93), (2.55, 3.85), (1.2, 2.42), (-0.15, 1.07), (-1.5, -0.28), (-2.85, -1.63),
              (-4.2, -2.98), (-4.88, -4.33)]
RIGHT_PANES = [(2.55, 3.6), (0.78, 2.42), (-1.5, -0.68), (-2.85, -1.63), (-4.2, -2.98), (-4.88, -4.33)]
G0, G1 = WINDOW_BAND[0] + 0.07, WINDOW_BAND[1] - 0.06
for side, panes in ((1, LEFT_PANES), (-1, RIGHT_PANES)):
    for i, (z0, z1) in enumerate(panes):
        parts.append(side_panel(f'pane-{side}-{i}', z0, z1, G0, G1, 'glass-light', side=side, depth=2, r=0.05))
        # A thin rail across each pane where its top-hinged hopper opens.
        parts += detail([side_panel(f'rail-{side}-{i}', z0 + 0.02, z1 - 0.02, 2.2, 2.225, 'trim-black', side=side,
                                    depth=3)])
    # The window band's rear end, round-cornered behind the last pane and clear of the corner.
    parts.append(side_panel(f'band-end-{side}', REAR + REAR_PLAN_R + 0.07, REAR + REAR_PLAN_R + 0.3,
                            WINDOW_BAND[0], WINDOW_BAND[1], 'trim-black', side=side, r=0.08))
    # The cant stripe's ends, round, overlapping the shell's stripe on the flat side.
    cant_top = ROOF - ROOF_R
    for end, (z0, z1) in (('front', (FRONT - FRONT_PLAN_R - 0.4, FRONT - FRONT_PLAN_R - 0.04)),
                          ('rear', (REAR + REAR_PLAN_R + 0.04, REAR + REAR_PLAN_R + 0.4))):
        parts.append(side_panel(f'stripe-end-{end}-{side}', z0, z1, CANT_LOW, cant_top, 'bus-green', side=side,
                                r=(cant_top - CANT_LOW) / 2 - 0.002))


def door(name, z0, z1):
    """Two-leaf glazed passenger door on the right side: black frame, a tall pane and a low pane
    per leaf, a seam between the leaves, a step and a rubber seal round the opening."""
    mid = (z0 + z1) / 2
    out = [side_panel(f'{name}-frame', z0, z1, FLOOR + 0.05, WINDOW_BAND[1], 'trim-black', side=-1, r=0.04)]
    for k, (a, b) in enumerate([(z0 + 0.06, mid - 0.025), (mid + 0.025, z1 - 0.06)]):
        out.append(side_panel(f'{name}-high-{k}', a, b, 1.05, WINDOW_BAND[1] - 0.08, 'glass-light', side=-1, depth=2,
                              r=0.04))
        out.append(side_panel(f'{name}-low-{k}', a, b, FLOOR + 0.14, 0.95, 'glass-light', side=-1, depth=2, r=0.03))
    out += detail([
        side_panel(f'{name}-seam', mid - 0.01, mid + 0.01, FLOOR + 0.08, WINDOW_BAND[1] - 0.03, 'dark-grey',
                   side=-1, depth=3),
        # Rubber seal standing round the door opening, so the door reads set into the side.
        side_panel(f'{name}-seal-top', z0 - 0.02, z1 + 0.02, WINDOW_BAND[1], WINDOW_BAND[1] + 0.025, 'rubber',
                   side=-1, depth=3),
        side_panel(f'{name}-seal-front', z1, z1 + 0.025, FLOOR + 0.05, WINDOW_BAND[1], 'rubber', side=-1, depth=3),
        side_panel(f'{name}-seal-back', z0 - 0.025, z0, FLOOR + 0.05, WINDOW_BAND[1], 'rubber', side=-1, depth=3),
        side_panel(f'{name}-step', z0 + 0.02, z1 - 0.02, FLOOR + 0.05, FLOOR + 0.1, 'mid-grey', side=-1, depth=2),
    ])
    return out


parts += door('door-front', *FRONT_DOOR)
parts += door('door-middle', *MID_DOOR)

# Front: the windscreen wraps round the corners inside a black surround, under the destination
# sign; headlamp clusters with the indicators round the corners, a lower grille, bumper and plate.
FRONT_FLAT = HALF_W - FRONT_PLAN_R
# The glass wraps most of the way round the corner; the surround goes on to the side, so the
# pillar beside the windscreen is a narrow black strip that turns with the corner, and its foot
# rises to the bottom of the window band there.
GLASS_PHIS = segs([18, 36, 54, 72], [35, 70])
SURROUND_PHIS = GLASS_PHIS + segs([82, 90], [90])
# The outer columns are pulled in at the top and bottom, so the corners of the glass read round.
SCREEN_ROUND = {0: (0.04, 0.07), 1: (0.008, 0.015), -2: (0.008, 0.015), -1: (0.04, 0.07)}
SURROUND_FOOT = segs({0: (0.08, 0), 1: (0.055, 0), 2: (0.025, 0), -3: (0.025, 0), -2: (0.055, 0), -1: (0.08, 0)},
                     {0: (0.08, 0), 1: (0.03, 0), -2: (0.03, 0), -1: (0.08, 0)})
parts.append(decal('screen-surround', shell, pull_columns(end_columns(
    FRONT, FRONT_PLAN_R, 1, [0.0, FRONT_FLAT], SURROUND_PHIS, (1.32, 2.6)), SURROUND_FOOT), 'trim-black',
    offset=0.006, skirt=None))
parts.append(decal('windscreen', shell, round_columns(end_columns(
    FRONT, FRONT_PLAN_R, 1, [0.0, FRONT_FLAT], GLASS_PHIS, (1.38, 2.54)), SCREEN_ROUND), 'glass-light',
    offset=0.012))
# The windscreen is split down the middle, the near model only.
parts += detail([face_panel('screen-split', -0.015, 0.015, 1.36, 2.56, 'trim-black', depth=3)])
parts += [
    face_panel('sign-surround', -0.82, 0.82, 2.63, 2.81, 'trim-black', r=0.03),
    face_panel('sign', -0.74, 0.74, 2.66, 2.78, 'accent-yellow', depth=2, r=0.02),
    face_panel('grille', -0.56, 0.56, 0.62, 0.98, 'trim-black', r=0.04),
]
parts += [face_panel(f'grille-slat-{k}', -0.5, 0.5, 0.68 + 0.08 * k, 0.715 + 0.08 * k, 'dark-grey', depth=2)
          for k in range(segs(4, 2))]


def head_cell(r, c):
    """Headlamp cluster: lamps on the face, a projector at the inner end, the indicator round the
    corner (where the game draws its glow, near x 1.12 at 0.78 m)."""
    if c >= len(HEAD_XS):
        return 'indicator'
    return 'glass-light' if c < len(HEAD_XS) - 2 and r == 1 else 'headlamp'


# Two columns at each end are pulled in, so the cluster's corners read round.
HEAD_XS = segs([0.64, 0.665, 0.8, FRONT_FLAT], [0.64, 0.8, FRONT_FLAT])
head_rows = round_columns(end_columns(FRONT, FRONT_PLAN_R, 1, HEAD_XS, segs([24, 40, 52], [24, 48]),
                                      segs((0.71, 0.77, 0.84, 0.9), (0.71, 0.9)), both=False),
                          {0: (0.025, 0.025), 1: (0.007, 0.007), -2: (0.006, 0.006), -1: (0.022, 0.022)})
parts.append(pair(decal('headlamp', shell, head_rows, head_cell, offset=0.014)))


def bumper_profile(y0, y1, out):
    """Bumper section from `y0` to `y1`, standing `out` proud of the face: in the near model its
    outer edges are rounded in three faces each, so it shades round."""
    h = y1 - y0
    if FAR:
        return [(-0.01, y0), (out - 0.015, y0), (out, y0 + 0.5 * h), (out - 0.015, y1), (-0.01, y1)]
    rc = 0.03
    pts = [(-0.01, y0)]
    for cy, a0 in ((y0 + rc, 270), (y1 - rc, 0)):
        for k in range(4):
            t = math.radians(a0 + 30 * k)
            pts.append((out - rc + rc * math.cos(t), cy + rc * math.sin(t)))
    return pts + [(-0.01, y1)]


# Each bumper wraps round its end and closes in a round nose that eases into the side: the share
# of the stand-off (and, with it, of the height) left at each corner point, from straight ahead to
# the side, then at points on the side as (distance past the corner, share), falling in a quarter
# ellipse to nothing inside the body. The front one ends short of the front door.
FRONT_FADE = segs(([1.0, 0.97, 0.88, 0.7, 0.45], [(0.05, 0.25), (0.09, 0.0)]),
                  ([1.0, 0.85, 0.45], [(0.09, 0.0)]))
REAR_FADE = segs(([1.0, 1.0, 0.98, 0.94, 0.86], [(0.1, 0.7), (0.18, 0.48), (0.24, 0.22), (0.27, 0.0)]),
                 ([1.0, 0.97, 0.86], [(0.15, 0.55), (0.27, 0.0)]))


def bumper(name, face, plan_r, sign, profile, fade):
    """Wrap-around bumper: `profile` swept round one end from side to side at the body surface.
    Round the corners its stand-off and height shrink until it sinks into the sides, so it has no stub
    at the corners, and it closes into a slim nose inside the side, where its caps are hidden."""
    left = []
    corner, run_out = fade
    for k, g in enumerate(corner):
        p, o = corner_point(face, plan_r, sign, 90 * k / (len(corner) - 1), 0)
        left.append(((p[0], p[2]), (o[0], o[2]), g))
    left += [((HALF_W, face - sign * (plan_r + d)), (1.0, 0.0), g) for d, g in run_out]
    path = [((-x, z), (-nx, nz), g) for (x, z), (nx, nz), g in reversed(left[1:])] + left
    yc = sum(y for _, y in profile) / len(profile)
    bm = new_bmesh()
    loops = []
    for (x, z), (nx, nz), g in path:
        f = 0.2 + 0.8 * g            # the section also loses height as it sinks, clear of the skirt
        loops.append([bm.verts.new(V(x + (-0.01 + g * (o + 0.01)) * nx, yc + f * (y - yc),
                                     z + (-0.01 + g * (o + 0.01)) * nz)) for o, y in profile])
    n = len(profile)
    for a, b in zip(loops, loops[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(loops[0])
    bm.faces.new(list(reversed(loops[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, 'dark-grey')
    return new_object(name, bm)


parts.append(bumper('bumper-front', FRONT, FRONT_PLAN_R, 1, bumper_profile(FLOOR, FLOOR + 0.24, 0.07), FRONT_FADE))
parts.append(plate('plate-front', (0, FLOOR + 0.12, FRONT + 0.076), cell='plate-yellow'))

# Rear: rear window, lamp columns round the corners (reversing lamp, brake lamp, indicator from
# the bottom), engine grille with slats, bumper and plate.
REAR_FLAT = HALF_W - REAR_PLAN_R
parts += [
    face_panel('rear-surround', -0.8, 0.8, 1.85, 2.62, 'trim-black', rear=True, r=0.05),
    face_panel('rear-window', -0.73, 0.73, 1.92, 2.55, 'glass', rear=True, depth=2, r=0.04),
    face_panel('engine-grille', -0.66, 0.66, 0.62, 1.08, 'trim-black', rear=True, r=0.04),
]
parts += [face_panel(f'engine-slat-{k}', -0.6, 0.6, 0.68 + 0.1 * k, 0.72 + 0.1 * k, 'dark-grey', rear=True, depth=2)
          for k in range(segs(4, 2))]
TAIL_CELLS = ['lamp-clear', 'tail-lamp', 'tail-lamp', 'indicator']
TAIL_YS = segs((0.92, 1.08, 1.25, 1.42, 1.62), (0.92, 1.08, 1.42, 1.62))
tail_rows = round_columns(end_columns(REAR, REAR_PLAN_R, -1, segs([0.86, 0.89, REAR_FLAT], [0.86, REAR_FLAT]),
                                     segs([20, 32, 44], [35]), TAIL_YS, both=False),
                          {0: (0.03, 0.03), 1: (0.008, 0.008), -2: (0.008, 0.008), -1: (0.03, 0.03)})


def tail_cell(r, c):
    return TAIL_CELLS[r] if NEAR else ['lamp-clear', 'tail-lamp', 'indicator'][r]


parts.append(pair(decal('tail-lamp', shell, tail_rows, tail_cell, offset=0.012)))
parts.append(bumper('bumper-rear', REAR, REAR_PLAN_R, -1, bumper_profile(FLOOR, FLOOR + 0.24, 0.07), REAR_FADE))
parts.append(plate('plate-rear', (0, 0.86, REAR - 0.014), facing='rear', cell='plate-yellow'))

# Sides: repeaters behind the front wheels, a rubbing strip along the lower side between the
# arches and the doors.
parts.append(pair(side_panel('repeater', 2.04, 2.16, 0.93, 0.98, 'indicator', depth=2, r=0.015)))


def rub_strips(side):
    spans = [(REAR + 0.3, REAR_AXLE - ARCH - 0.1), (REAR_AXLE + ARCH + 0.1, FRONT_AXLE - ARCH - 0.1),
             (FRONT_AXLE + ARCH + 0.1, FRONT - 0.3)]
    if side < 0:
        # Cut out each door with a margin, wherever it overlaps a span.
        for d0, d1 in (MID_DOOR, FRONT_DOOR):
            cut = []
            for a, b in spans:
                if b <= d0 - 0.05 or a >= d1 + 0.05:
                    cut.append((a, b))
                    continue
                cut += [(a, d0 - 0.05), (d1 + 0.05, b)]
            spans = [(a, b) for a, b in cut if b - a > 0.2]
    return [side_panel(f'rub-{side}-{k}', a, b, 0.72, 0.78, 'dark-grey', side=side, depth=2) for k, (a, b) in
            enumerate(spans)]


parts += detail([*rub_strips(1), *rub_strips(-1)])

# Mirrors: a tall head on a curved arm from above the windscreen corner. The heads set the width.
MIRROR = (1.235, 2.16, 5.06)
ARM = [(1.1, 2.78, 4.98), (1.215, 2.74, 5.07), (MIRROR[0], MIRROR[1] + 0.17, MIRROR[2])]


def mirror_head():
    """Rounded head 8 cm across, 36 cm tall and 10 cm deep, its glass towards the rear. In the
    near model its corners turn in three faces and its front domes over in three sections, so
    it shades round instead of reading as a slab."""
    x, y, z = MIRROR
    w, h, d = 0.08, 0.36, 0.1
    r = 0.03
    ring = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180),
                       (w / 2 - r, -h / 2 + r, 270)):
        for k in range(segs(4, 2)):
            t = math.radians(a0 + 90 * k / (segs(4, 2) - 1))
            ring.append((x + cx + r * math.cos(t), y + cy + r * math.sin(t)))

    def shrink(f):
        return [(x + (px - x) * f, y + (py - y) * (1 - (1 - f) * 0.3)) for px, py in ring]

    if NEAR:
        sections = [(z - d / 2, shrink(0.92)), (z - d / 2 + 0.015, ring), (z + d / 2 - 0.045, ring),
                    (z + d / 2 - 0.015, shrink(0.84)), (z + d / 2, shrink(0.5))]
    else:
        sections = [(z - d / 2, shrink(0.92)), (z + d / 2 - 0.03, ring), (z + d / 2, shrink(0.7))]
    return loft('mirror-head', sections, lambda i, j: 'trim-black',
                cap_cell=lambda end: 'glass-light' if end == 'back' else 'trim-black')


def mirror_arm():
    return join('mirror-arm', [cylinder(f'arm-{k}', a, b, 0.018, 'trim-black', segments=segs(8, 6))
                               for k, (a, b) in enumerate(zip(ARM, ARM[1:]))])


parts.append(pair(join('mirror', [mirror_head(), mirror_arm()])))


def ac_unit():
    """Roof air-conditioning unit: a rounded box whose ends fall away like the body's."""
    hw, h, z0, z1, r = 0.85, 0.25, -2.2, 1.0, 0.08
    base = ROOF - 0.005

    def ring(f):
        w = hw - r * (1 - f)
        top = base + h - r * (1 - f)
        rr = min(r, top - base - 0.02)
        half = [(0.0, top), (w - rr, top)]
        for a in segs([67.5, 45, 22.5], [45]):
            t = math.radians(a)
            half.append((w - rr + rr * math.cos(t), top - rr + rr * math.sin(t)))
        half += [(w, top - rr), (w, base), (0.0, base)]
        return mirror_ring(half)

    angles = segs([90, 67.5, 45, 22.5, 0], [90, 0])
    rows = [(z0 + r * (1 - math.sin(math.radians(a))), math.cos(math.radians(a))) for a in angles]
    rows += [(z1 - r * (1 - math.sin(math.radians(a))), math.cos(math.radians(a))) for a in reversed(angles)]
    sections = [(z, ring(f)) for z, f in rows]
    unit = loft('roof-ac', sections, 'light-grey', cap_cell='light-grey')
    paint_by(unit, lambda c, n: 'mid-grey' if n[1] < 0.3 else None)
    return unit


parts.append(ac_unit())


def ac_grille(k, zc):
    """Grille panel on the unit's top, with rounded corners."""
    pts = [(x, ROOF + 0.248, z) for x, z in rounded_rect(-0.5, 0.5, zc - 0.35, zc + 0.35, 0.04)]
    return facing(panel(f'ac-grille-{k}', pts, 'mid-grey'), 1, 1)


# Grilles on the unit's top, the near model only.
parts += detail([ac_grille(k, zc) for k, zc in enumerate((-1.45, -0.6, 0.25))])


# Faces round the arch of the liner, as many as the near shell has there, and of the lip, 15
# degrees a face in the near model.
WELL_SEGS = segs(16, 6)
LIP_SEGS = segs(12, 6)


def well(zc):
    """Dark liner behind the tyre that closes the arch, so it reads deep and not see-through."""
    x = TRACK - WHEEL_W / 2 - 0.02
    curve = [(x, y, z) for z, y in arch(zc, ARCH, R, segments=WELL_SEGS)]
    pts = [(x, FLOOR, zc + ARCH), *curve, (x, FLOOR, zc - ARCH)]
    return facing(panel(f'well-{zc}', pts, 'trim-black'), 0, 1)


parts += [pair(well(zc)) for zc in (FRONT_AXLE, REAR_AXLE)]


# Section of the arch lip as (out from the arch radius, out from the side), round, closed.
LIP_PROFILE = [(-0.012, -0.012), (-0.006, 0.01), (0.012, 0.022), (0.04, 0.02), (0.062, 0.006), (0.066, -0.012)]


def arch_lip(zc):
    """Black rubber lip round a wheel arch: a rounded section swept round the arch on the left
    side, with short legs down to the foot of the side, so it reads as a rolled edge."""
    x0 = HALF_W
    path = [(math.pi * k / LIP_SEGS, (math.cos(math.pi * k / LIP_SEGS), math.sin(math.pi * k / LIP_SEGS)))
            for k in range(LIP_SEGS + 1)]
    bm = new_bmesh()
    n = len(LIP_PROFILE)

    def loop(z, y, dz, dy):
        return [bm.verts.new(V(x0 + o, y + r * dy, z + r * dz)) for r, o in LIP_PROFILE]

    legs = 0.1                                       # leg length below the axle height
    loops = [loop(zc + ARCH, R - legs, 1.0, 0.0)]
    loops += [loop(zc + ARCH * dz, R + ARCH * dy, dz, dy) for _, (dz, dy) in path]
    loops.append(loop(zc - ARCH, R - legs, -1.0, 0.0))
    for a, b in zip(loops, loops[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(loops[0])
    bm.faces.new(list(reversed(loops[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fill_cell(bm, bm.faces, 'trim-black')
    return new_object(f'arch-lip-{zc}', bm)


parts += detail([pair(arch_lip(zc)) for zc in (FRONT_AXLE, REAR_AXLE)])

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
