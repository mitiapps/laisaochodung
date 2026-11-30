# SPDX-License-Identifier: GPL-2.0-or-later
"""Checks a built model against its manifest entry and writes its GLB.

The GLB carries one placeholder material and no image, texture or glTF extension; every node
has a translation only. Two runs of the same script write the same bytes.
"""

import json
import struct
from pathlib import Path

import bpy
from mathutils import Matrix

from .core import FAR, REPO, apply_cells_to_uv, args, model_spec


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


def mesh_stats(path):
    """Triangles, vertices and vertices per triangle of each mesh node of a written GLB, read
    from its accessors: the vertex count the game uploads, after the exporter split vertices at
    sharp edges and cell borders."""
    data = Path(path).read_bytes()
    length = struct.unpack_from('<I', data, 12)[0]
    gltf = json.loads(data[20:20 + length])
    stats = {}
    for node in gltf['nodes']:
        if 'mesh' not in node:
            continue
        tris = verts = 0
        for prim in gltf['meshes'][node['mesh']]['primitives']:
            count = gltf['accessors'][prim['attributes']['POSITION']]['count']
            verts += count
            tris += (gltf['accessors'][prim['indices']]['count'] if 'indices' in prim else count) // 3
        stats[node['name']] = (tris, verts, round(verts / tris, 2) if tris else 0)
    return stats


def export_model(key, body, wheels=None, anchors=None):
    """Validates and exports a model. `body` is the one body mesh object, `wheels` the wheel node
    objects by name and `anchors` the empties by name, as the family in manifest.json lists them.
    Writes `public/<glb>` (`<key>.glb`, or `<key>.far.glb` with `--far`), or into the folder after
    a `--out` script argument; `--preview DIR` also renders the view sheet and a close
    three-quarter view there. Prints triangles, vertices and vertices per triangle of each mesh.
    Returns the triangle counts."""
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
    level = 'far' if FAR else 'near'
    if counts['body'] > spec['cap']:
        raise ValueError(f"{key} ({level}): body has {counts['body']} triangles, cap {spec['cap']}")
    for name, obj in wheels.items():
        counts[name] = _triangles(obj)
        if counts[name] > spec['wheelCap']:
            raise ValueError(f"{key} ({level}): {name} has {counts[name]} triangles, cap {spec['wheelCap']}")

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
    print(f'{key}: wrote {shown}')
    for name, (tris, verts, per) in mesh_stats(out).items():
        print(f'  {name}: {tris} triangles, {verts} vertices, {per} vertices per triangle')
    if '--preview' in argv:
        from .preview import render_sheet

        folder = Path(argv[argv.index('--preview') + 1]).resolve()
        render_sheet(key, folder / f'{out.stem}.png', close=folder / f'{out.stem}.close.png')
    return counts
