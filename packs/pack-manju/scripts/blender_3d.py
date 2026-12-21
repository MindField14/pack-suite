#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
blender_3d.py —— 纯 3D 程序化角色/场景渲染器（pack-manju 视频路线 C）

用程序化几何搭角色和场景（胶囊身体+球头+四肢、地面、背景），扁平卡通材质，
相机与角色关键帧做动作和运镜，Cycles CPU 逐帧渲染，ffmpeg 合成 mp4。
适合系列化、角色长期复用、有动作戏或大运镜的漫剧——模型建一次能演很多镜，
零角色漂移。不做精细表情/口型（那是纯 3D 最费工的活，本脚本只给基础表情块）。

用法（Blender 后台，无 GUI 可跑）：
  blender -b --factory-startup --python blender_3d.py -- --self-test
  blender -b --factory-startup --python blender_3d.py -- --spec shot.json

依赖：Blender 5.x（自带 Cycles）、ffmpeg。零付费、零 key、零云端。
spec 字段说明见 references/blender-routes.md。
"""
import sys
import os
import json
import math
import argparse
import subprocess

import bpy
from mathutils import Vector

RIG_PREFIX = 'CH_'


def _log(msg):
    print("[3D] " + str(msg), flush=True)


def _ensure_dir(p):
    os.makedirs(p, exist_ok=True)
    return p


def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for item in list(block):
            if item.users == 0:
                block.remove(item)


def flat_material(name, rgb, roughness=0.85):
    """扁平卡通材质：高粗糙度 + 纯色，接近赛璐璐观感。"""
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (rgb[0], rgb[1], rgb[2], 1)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (rgb[0], rgb[1], rgb[2], 1)
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = 0.0
    return mat


def build_character(cfg):
    """程序化角色：头(球)+身体(胶囊)+双臂双腿(圆柱)，可整体关键帧位移。"""
    root = cfg.get('root', [0, 0, 0])
    color = cfg.get('color', [0.9, 0.6, 0.3])
    scale = float(cfg.get('scale', 1.0))
    name = cfg.get('name', 'Hero')
    mat = flat_material('M_' + name, color)
    parts = []

    def add(obj, part):
        obj.name = RIG_PREFIX + name + '_' + part
        obj.data.materials.append(mat)
        parts.append(obj)
        return obj

    # 身体（球体纵向拉伸模拟胶囊，5.x 无 primitive_capsule_add）
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=0.35*scale,
                                         location=(root[0], root[1], root[2]+0.9*scale))
    body = add(bpy.context.object, 'Body')
    body.scale = (1, 0.8, 1.6)
    # 头（球）
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.42*scale,
                                         location=(root[0], root[1], root[2]+1.75*scale))
    add(bpy.context.object, 'Head')
    # 四肢（圆柱）
    for side, sx in (('L', -1), ('R', 1)):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.09*scale, depth=0.8*scale,
                                            location=(root[0]+sx*0.45*scale, root[1], root[2]+1.0*scale))
        add(bpy.context.object, 'Arm'+side)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.12*scale, depth=0.8*scale,
                                            location=(root[0]+sx*0.18*scale, root[1], root[2]+0.25*scale))
        add(bpy.context.object, 'Leg'+side)
    # 眼睛（两个小球，白底黑点简化：直接用深色球）
    eye_mat = flat_material('M_'+name+'_eye', [0.05, 0.05, 0.05])
    for side, sx in (('L', -1), ('R', 1)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.06*scale,
                                             location=(root[0]+sx*0.15*scale, root[1]-0.38*scale, root[2]+1.8*scale))
        e = bpy.context.object
        e.name = RIG_PREFIX + name + '_Eye' + side
        e.data.materials.append(eye_mat)
        parts.append(e)
    return parts


def animate_character(parts, cfg, frames):
    """整体位移/旋转关键帧（走动、转身、跳）。parts 一起动，像简单绑定。"""
    moves = cfg.get('moves', [])
    if not moves:
        return
    # moves: [{frame, delta:[x,y,z], rot_z: rad}]
    start = (tuple(cfg.get('root', [0, 0, 0])), 0.0)
    base_positions = {p: p.location.copy() for p in parts}
    base_rots = {p: p.rotation_euler.copy() for p in parts}
    for mv in moves:
        fr = int(mv['frame'])
        d = Vector(mv.get('delta', [0, 0, 0]))
        rz = float(mv.get('rot_z', 0))
        for p in parts:
            p.location = base_positions[p] + d
            p.rotation_euler = base_rots[p].copy()
            p.rotation_euler.z += rz
            p.keyframe_insert('location', frame=fr)
            p.keyframe_insert('rotation_euler', frame=fr)


def build_scene(spec):
    _ensure_dir(spec['workdir'])
    clear_scene()

    # 背景色（世界）
    bg = spec.get('background', [0.12, 0.14, 0.2])
    world = bpy.data.worlds.new('W') if not bpy.data.worlds else bpy.data.worlds[0]
    bpy.context.scene.world = world
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (*bg, 1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.8

    # 地面
    if spec.get('ground', True):
        gmat = flat_material('M_Ground', spec.get('ground_color', [0.3, 0.32, 0.38]))
        bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
        bpy.context.object.name = 'GROUND'
        bpy.context.object.data.materials.append(gmat)

    # 角色
    for cfg in spec.get('characters', []):
        parts = build_character(cfg)
        animate_character(parts, cfg, spec_frames(spec))

    # 灯光（三点简化：一盏主光 + 环境）
    bpy.ops.object.light_add(type='AREA', location=spec.get('key_light', [4, -4, 8]))
    key = bpy.context.object
    key.name = 'KEY_LIGHT'
    key.data.energy = float(spec.get('key_energy', 1000))
    key.data.shape = 'DISK'
    key.data.size = 6

    # 相机
    cam_cfg = spec['camera']
    cam_data = bpy.data.cameras.new('CAM_3D')
    cam_data.type = cam_cfg.get('type', 'PERSP')
    cam = bpy.data.objects.new('CAM_3D', cam_data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    frames = spec_frames(spec)
    loc0 = tuple(cam_cfg['loc_start']); loc1 = tuple(cam_cfg['loc_end'])
    target = tuple(cam_cfg.get('target', (0, 0, 1)))
    for fr, loc in ((1, loc0), (frames, loc1)):
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        cam.keyframe_insert('location', frame=fr)
        cam.keyframe_insert('rotation_euler', frame=fr)
    if cam_data.type == 'ORTHO':
        o0 = float(cam_cfg.get('ortho_scale_start', 8))
        o1 = float(cam_cfg.get('ortho_scale_end', 8))
        cam_data.ortho_scale = o0; cam_data.keyframe_insert('ortho_scale', frame=1)
        cam_data.ortho_scale = o1; cam_data.keyframe_insert('ortho_scale', frame=frames)

    # 渲染设置
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = int(spec.get('samples', 12))
    sc.render.resolution_x = int(spec.get('width', 1080))
    sc.render.resolution_y = int(spec.get('height', 1920))
    sc.render.resolution_percentage = int(spec.get('resolution_percentage', 100))
    sc.render.image_settings.file_format = 'PNG'
    sc.frame_start = 1; sc.frame_end = frames
    sc.render.fps = int(spec.get('fps', 12))
    seq_dir = _ensure_dir(os.path.join(spec['workdir'], 'frames'))
    sc.render.filepath = os.path.join(seq_dir, 'f_')
    _log('场景就绪: %d 角色 / %d 帧 / %s' % (len(spec.get('characters', [])), frames, sc.render.engine))
    bpy.ops.render.render(animation=True)

    mp4 = os.path.join(spec['workdir'], spec.get('out_mp4', 'render_3d.mp4'))
    pattern = os.path.join(seq_dir, 'f_%04d.png')
    cmd = [spec.get('ffmpeg', 'ffmpeg'), '-y', '-framerate', str(sc.render.fps),
           '-i', pattern, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', mp4]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    _log('mp4 完成: %s (%d bytes)' % (mp4, os.path.getsize(mp4)))
    return mp4


def spec_frames(spec):
    return max(1, int(round(int(spec.get('fps', 12)) * float(spec.get('seconds', 3)))))


def self_test():
    import tempfile
    workdir = os.path.join(tempfile.gettempdir(), 'packmanju_3d_selftest')
    _ensure_dir(workdir)
    spec = {
        'workdir': workdir, 'out_mp4': 'selftest_3d.mp4',
        'fps': 12, 'seconds': 1, 'samples': 4,
        'width': 240, 'height': 426, 'resolution_percentage': 100,
        'background': [0.2, 0.25, 0.35], 'ground': True,
        'characters': [{
            'name': 'Hero', 'root': [0, 0, 0], 'color': [0.9, 0.6, 0.3],
            'moves': [{'frame': 1, 'delta': [0, 0, 0]},
                      {'frame': 12, 'delta': [0.6, 0, 0], 'rot_z': 0.5}],
        }],
        'camera': {'type': 'PERSP', 'loc_start': [0, -7, 2.5], 'loc_end': [0.5, -5.5, 2.5],
                   'target': [0, 0, 1.2]},
        'key_light': [4, -4, 8], 'key_energy': 1200,
    }
    spec_path = os.path.join(workdir, 'spec.json')
    with open(spec_path, 'w', encoding='utf-8') as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    _log('自测 spec: ' + spec_path)
    mp4 = build_scene(spec)
    assert os.path.getsize(mp4) > 0
    _log('SELFTEST_OK ' + mp4)
    return mp4


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser(description='纯 3D 程序化角色渲染器')
    ap.add_argument('--spec', help='shot spec.json 路径')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args(argv)
    if a.self_test:
        self_test()
    elif a.spec:
        with open(a.spec, encoding='utf-8') as f:
            build_scene(json.load(f))
    else:
        ap.error('需要 --spec 或 --self-test')


if __name__ == '__main__':
    main()
