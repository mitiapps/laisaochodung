# SPDX-License-Identifier: GPL-2.0-or-later
"""Render sheet of an exported model: front, left side, rear, front three-quarter and top views in
one orthographic Workbench image, textured with the palette. Run after `export_model`, which leaves
only the model in the scene; the sheet changes the scene, so it never runs before the export."""

import math

import bpy

from .core import PALETTE, REPO, model_spec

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


def render_sheet(key, out_png):
    """Renders the sheet of `key` to `out_png`."""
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

    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'TEXTURE'
    scene.display.shading.show_cavity = True
    scene.display.shading.show_object_outline = False
    scene.render.resolution_x = 2000
    scene.render.resolution_y = int(2000 * max(h * 1.6, w) / (step * len(VIEWS)) + 80)
    scene.render.film_transparent = False
    world = bpy.data.worlds.new('sheet')
    world.color = (0.82, 0.84, 0.86)
    scene.world = world
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    print(f'{key}: sheet {out_png}')
