# SPDX-License-Identifier: GPL-2.0-or-later
"""Checks a built model against its manifest entry and writes its GLB.

The GLB carries one placeholder material and no image, texture or glTF extension; every node
has a translation only. Two runs of the same script write the same bytes.
"""

from pathlib import Path

import bpy
from mathutils import Matrix

from .core import MANIFEST, REPO, apply_cells_to_uv, args, model_spec


def _triangles(obj):
    """Triangles of the evaluated mesh (modifiers applied)."""
    deps = bpy.context.evaluated_depsgraph_get()
    mesh = obj.evaluated_get(deps).to_mesh()
    try:
        mesh.calc_loop_triangles()
        return len(mesh.loop_triangles)
    finally:
        obj.evaluated_get(deps).to_mesh_clear()


def _bake_transform(obj, keep_location):
    """Bakes rotation and scale (and the location unless kept) into the mesh data."""
    loc, rot, scale = obj.matrix_world.decompose()
    baked = Matrix.LocRotScale(None if keep_location else loc, rot, scale)
    obj.data.transform(baked)
    obj.matrix_world = Matrix.Translation(loc) if keep_location else Matrix.Identity(4)


def export_model(key, body, wheels=None, anchors=None):
    """Validates and exports a model. `body` is the one body mesh object, `wheels` the wheel node
    objects by name and `anchors` the empties by name, as the family in manifest.json lists them.
    Writes `public/<glb>`, or into the folder after a `--out` script argument; `--preview DIR`
    also renders the view sheet there. Returns the triangle counts."""
    spec = model_spec(key)
    family = spec['familySpec']
    wheels = wheels or {}
    anchors = anchors or {}
    if sorted(wheels) != sorted(family['wheelNodes']):
        raise ValueError(f"{key}: wheel nodes {sorted(wheels)} must be {sorted(family['wheelNodes'])}")
    if sorted(anchors) != sorted(family['anchors']):
        raise ValueError(f"{key}: anchors {sorted(anchors)} must be {sorted(family['anchors'])}")
    bpy.context.view_layer.update()
    keep = {body, *wheels.values(), *anchors.values()}
    for obj in list(bpy.context.scene.objects):
        if obj not in keep:
            bpy.data.objects.remove(obj, do_unlink=True)
    for name, obj in {'body': body, **wheels, **anchors}.items():
        obj.name = name
        if obj.name != name:
            raise ValueError(f'{key}: could not name {obj.name} {name!r}; another object holds the name')
        if obj.parent is not None:
            raise ValueError(f'{key}: {name} must not have a parent')
        if obj.data is not None:
            obj.data.name = name
    for obj in [body, *wheels.values()]:
        if obj.type != 'MESH':
            raise ValueError(f'{key}: {obj.name} is not a mesh')
        if len(obj.data.materials) != 1:
            raise ValueError(f'{key}: {obj.name} must have exactly the palette material')
        _bake_transform(obj, keep_location=obj is not body)
        apply_cells_to_uv(obj)
    bpy.context.view_layer.update()
    for obj in anchors.values():
        obj.rotation_euler = (0, 0, 0)
        obj.scale = (1, 1, 1)

    counts = {'body': _triangles(body)}
    if counts['body'] > spec['triCap']:
        raise ValueError(f"{key}: body has {counts['body']} triangles, cap {spec['triCap']}")
    for name, obj in wheels.items():
        counts[name] = _triangles(obj)
        if counts[name] > MANIFEST['wheelTriCap']:
            raise ValueError(f"{key}: {name} has {counts[name]} triangles, cap {MANIFEST['wheelTriCap']}")

    out = REPO / 'public' / spec['glb']
    argv = args()
    if '--out' in argv:
        # A trial build goes to another folder, e.g. .tmp/<topic>/, and leaves public/ alone.
        out = Path(argv[argv.index('--out') + 1]).resolve() / out.name
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format='GLB',
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_attributes=False,
        export_materials='EXPORT',
        export_image_format='NONE',
        export_vertex_color='NONE',
        export_cameras=False,
        export_lights=False,
        export_extras=False,
        export_animations=False,
        export_skins=False,
        export_morph=False,
        use_selection=False,
        use_visible=False,
    )
    shown = out.relative_to(REPO) if out.is_relative_to(REPO) else out
    print(f'{key}: wrote {shown} {counts}')
    if '--preview' in argv:
        from .preview import render_sheet

        render_sheet(key, Path(argv[argv.index('--preview') + 1]).resolve() / f'{key}.png')
    return counts
