# SPDX-License-Identifier: GPL-2.0-or-later
"""Render sheet of an exported model: front, left side, rear, front three-quarter and top views in
one orthographic Workbench image, textured with the palette, and optionally a close perspective
three-quarter view about 1,000 px wide. Run after `export_model`, which leaves only the model in
the scene; the sheet changes the scene, so it never runs before the export.

`render_wheel_sheet` renders every canonical wheel alone, near model above and far model below:

    blender --background --factory-startup --python-expr "import sys; sys.path.insert(0, 'tools/blender'); \
      from lib.preview import render_wheel_sheet; render_wheel_sheet('.tmp/<topic>/wheels.png')"
"""

import math

import bpy

from .core import MANIFEST, PALETTE, REPO, apply_cells_to_uv, model_spec, new_bmesh, new_object, reset_scene

# (label, turn about the vertical in degrees, seen from above). The top view has the front to the right.
VIEWS = (('front', 0, False), ('left side', -90, False), ('rear', 180, False), ('three-quarter', -40, False), ('top', 90, True))


def _palette_material():
    mat = bpy.data.materials['palette']
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(str(REPO / 'public' / PALETTE['file']))
    tex.interpolation = 'Closest'
    mat.node_tree.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    nodes.active = tex


def _workbench(scene, width, height, out_png):
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'TEXTURE'
    scene.display.shading.show_cavity = True
    scene.display.shading.show_object_outline = False
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.film_transparent = False
    world = bpy.data.worlds.get('sheet') or bpy.data.worlds.new('sheet')
    world.color = (0.82, 0.84, 0.86)
    scene.world = world
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)


def render_sheet(key, out_png, close=None):
    """Renders the sheet of `key` to `out_png`, and the close three-quarter view to `close`
    when given."""
    spec = model_spec(key)
    scene = bpy.context.scene
    _palette_material()
    source = bpy.data.collections.new('model')
    scene.collection.children.link(source)
    for obj in list(scene.collection.objects):
        scene.collection.objects.unlink(obj)
        source.objects.link(obj)
    bpy.context.view_layer.layer_collection.children['model'].exclude = True

    w, h, l = spec['size']
    step = max(w, l) * 1.15
    for i, (label, yaw, top) in enumerate(VIEWS):
        inst = bpy.data.objects.new(f'view-{label}', None)
        inst.instance_type = 'COLLECTION'
        inst.instance_collection = source
        inst.location = (i * step, 0, h / 2 if top else 0)
        # Turn about the vertical first, then tip the top towards the camera for the top view.
        inst.rotation_mode = 'ZYX'
        inst.rotation_euler = (math.radians(90 - 12) if top else 0, 0, math.radians(yaw))
        scene.collection.objects.link(inst)

    cam_data = bpy.data.cameras.new('sheet')
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = step * len(VIEWS)
    cam = bpy.data.objects.new('sheet', cam_data)
    tilt = math.radians(12)
    cam.location = (step * (len(VIEWS) - 1) / 2, -50 * math.cos(tilt), h / 2 + 50 * math.sin(tilt))
    cam.rotation_euler = (math.pi / 2 - tilt, 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam

    _workbench(scene, 2000, int(2000 * max(h * 1.6, w) / (step * len(VIEWS)) + 80), out_png)
    print(f'{key}: sheet {out_png}')
    if close is None:
        return

    # Close view: only the three-quarter instance, a perspective camera a little above it.
    index = next(i for i, view in enumerate(VIEWS) if view[0] == 'three-quarter')
    for i, (label, _, _) in enumerate(VIEWS):
        bpy.data.objects[f'view-{label}'].hide_render = i != index
    persp = bpy.data.cameras.new('close')
    persp.lens = 50
    span = max(w, l, h) * 1.15
    dist = span / (2 * math.tan(persp.angle / 2))
    lift = math.radians(14)
    cam = bpy.data.objects.new('close', persp)
    cam.location = (index * step, -dist * math.cos(lift), h / 2 + dist * math.sin(lift))
    cam.rotation_euler = (math.pi / 2 - lift, 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam
    _workbench(scene, 1000, 700, close)
    print(f'{key}: close view {close}')


def render_wheel_sheet(out_png):
    """Renders every canonical wheel alone, seen three-quarter from its outer face: near models
    in the top row, far models below."""
    from . import shapes

    reset_scene()
    scene = bpy.context.scene
    kinds = list(MANIFEST['wheels'])
    step = 0.9
    for row, build in enumerate((shapes._wheel_near, shapes._wheel_far)):
        for i, kind in enumerate(kinds):
            bm = new_bmesh()
            build(bm, kind, MANIFEST['wheels'][kind])
            obj = new_object(f'{kind}-{row}', bm)
            shapes.finish(obj, angle=40, weighted=False)
            apply_cells_to_uv(obj)
            obj.location = (i * step, 0, -row * step)
            obj.rotation_euler = (0, 0, math.radians(-60))
    _palette_material()
    cam_data = bpy.data.cameras.new('wheels')
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = step * len(kinds)
    cam = bpy.data.objects.new('wheels', cam_data)
    cam.location = (step * (len(kinds) - 1) / 2, -20, -step / 2)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam
    _workbench(scene, 1500, int(1500 * 2 / len(kinds)) + 40, out_png)
    print(f'wheels: sheet {out_png}')
