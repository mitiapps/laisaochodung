# SPDX-License-Identifier: GPL-2.0-or-later
"""Scene setup, the vehicle frame, the manifest and palette cells.

Model scripts work in the vehicle frame, the frame the glTF file ends up in: x left, y up, z
front, metres, ground at y = 0. `V` turns a vehicle-frame point into Blender's Z-up frame
(front -Y, left +X, up +Z); the Y-up glTF export turns it back.
"""

import json
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
MANIFEST = json.loads((HERE / 'manifest.json').read_text())
PALETTE = MANIFEST['palette']
CELLS = PALETTE['cells']
# Face attribute that holds the palette cell of each face, as index + 1 (0 means unset).
CELL_ATTR = 'cell'
CELL_NAMES = sorted(CELLS)
MATERIAL_NAME = 'palette'


def V(x, y, z):
    """Vehicle frame (x left, y up, z front) to Blender coordinates."""
    return Vector((x, -z, y))


def VF(co):
    """Blender coordinates to the vehicle frame, as (x, y, z)."""
    return (co.x, co.z, -co.y)


def args():
    """Script arguments after `--`."""
    argv = sys.argv
    return argv[argv.index('--') + 1:] if '--' in argv else []


# Detail level of this build. A model script builds its near model (`<key>.glb`) by default and
# its far model (`<key>.far.glb`) with a `--far` script argument. In far mode the builders keep
# the lighter recipe of the far model: no curve resampling, one bevel segment, 12- and 10-segment
# wheels, and parts wrapped in `detail(...)` left out.
FAR = '--far' in args()


def detail(part):
    """A part that only the near model carries. `part` is a mesh object, a list of them, or a
    function that builds one or a list (called in near mode only). Returns it unchanged in near
    mode. In far mode it removes what was built and returns None for an object or function (which
    `join` skips) and an empty list for a list, so `[*detail([...])]` works in both modes. A part
    that sets the model's extreme in x or z belongs in both models, not in `detail`."""
    if FAR:
        if callable(part):
            return None
        is_list = isinstance(part, (list, tuple))
        for obj in part if is_list else [part]:
            if obj is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
        return [] if is_list else None
    return part() if callable(part) else part


def model_spec(key):
    """Manifest entry of a model key, with `key`, `glb` (the file of this build's detail level),
    `cap` (its body triangle cap), `wheelCap` and its family merged in."""
    models = MANIFEST['models']
    if key not in models:
        raise KeyError(f'{key} is not in manifest.json')
    spec = dict(models[key])
    spec['key'] = key
    if FAR and 'farTriCap' not in spec:
        raise ValueError(f'{key} has no far model (no farTriCap in manifest.json)')
    spec['glb'] = f"{MANIFEST['dir']}/{key}{'.far' if FAR else ''}.glb"
    spec['cap'] = spec['farTriCap'] if FAR else spec['triCap']
    spec['wheelCap'] = MANIFEST['wheelFarTriCap'] if FAR else MANIFEST['wheelTriCap']
    spec['familySpec'] = MANIFEST['families'][spec['family']]
    return spec


def wheel_spec(name):
    """Canonical wheel by name (`car`, `truck`, `bus`, `bike-small`, `bike-large`)."""
    return MANIFEST['wheels'][name]


def reset_scene():
    """Empty factory scene in metres with the one shared palette material."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    material()
    return scene


def material():
    """The shared placeholder material. The game swaps in its own palette material."""
    mat = bpy.data.materials.get(MATERIAL_NAME)
    if mat is None:
        mat = bpy.data.materials.new(MATERIAL_NAME)
        mat.use_backface_culling = True
        mat.roughness = 0.6
        mat.metallic = 0.0
    return mat


def cell_index(name):
    """Stored attribute value of a cell name."""
    if name not in CELLS:
        raise KeyError(f'unknown palette cell {name!r}; see manifest.json')
    return CELL_NAMES.index(name) + 1


def cell_of_index(value):
    """Cell name of a stored attribute value, or None when unset."""
    return CELL_NAMES[value - 1] if value > 0 else None


def cell_uv(name):
    """Blender UV of a cell centre. glTF counts rows from the top; the exporter flips v."""
    col, row = CELLS[name]['cell']
    u = (col + 0.5) / PALETTE['columns']
    v_gltf = (row + 0.5) / PALETTE['rows']
    return (u, 1.0 - v_gltf)


def new_object(name, bm):
    """Links a mesh object built from a bmesh that carries the cell face layer."""
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material())
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def new_bmesh():
    """Empty bmesh with the cell face layer."""
    bm = bmesh.new()
    bm.faces.layers.int.new(CELL_ATTR)
    return bm


def fill_cell(bm, faces, name):
    """Sets the cell of the given bmesh faces."""
    layer = bm.faces.layers.int.get(CELL_ATTR) or bm.faces.layers.int.new(CELL_ATTR)
    value = cell_index(name)
    for f in faces:
        f[layer] = value


def set_cell(obj, name):
    """Gives every face of an object one cell."""
    paint_by(obj, lambda centre, normal: name)


def paint_by(obj, rule):
    """Sets cells face by face: `rule((x, y, z), (nx, ny, nz))` gets the face centre and normal in
    the vehicle frame (object transform applied) and returns a cell name, or None to keep it."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    layer = bm.faces.layers.int.get(CELL_ATTR) or bm.faces.layers.int.new(CELL_ATTR)
    mw = obj.matrix_world
    rot = mw.to_3x3()
    for f in bm.faces:
        c = VF(mw @ f.calc_center_median())
        n = VF((rot @ f.normal).normalized())
        name = rule(c, n)
        if name is not None:
            f[layer] = cell_index(name)
    bm.to_mesh(obj.data)
    bm.free()


def apply_cells_to_uv(obj):
    """Writes the cell of every face into its UVs (all loops at the cell centre). Fails on a face
    without a cell."""
    mesh = obj.data
    attr = mesh.attributes.get(CELL_ATTR)
    if attr is None or attr.domain != 'FACE':
        raise ValueError(f'{obj.name} has no cell attribute')
    uv = mesh.uv_layers.get('UVMap') or mesh.uv_layers.new(name='UVMap')
    for poly in mesh.polygons:
        name = cell_of_index(attr.data[poly.index].value)
        if name is None:
            raise ValueError(f'{obj.name}: face {poly.index} has no palette cell')
        u, v = cell_uv(name)
        for li in poly.loop_indices:
            uv.data[li].uv = (u, v)
