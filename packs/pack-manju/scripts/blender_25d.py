#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
blender_25d.py —— 2.5D 分层运镜渲染器（pack-manju 视频路线 B）

把已有的 AI 静帧（主角定妆 / 关键帧）当作分层 PNG 贴到 3D 空间的平面上，
用相机关键帧做推拉摇移、用层间位移做视差，Cycles CPU 逐帧渲染，ffmpeg 合成 mp4。
人物不重新建模、不漂移——"动起来"完全由确定性的相机和分层位移负责。

解决什么：AI 图生视频的失败几乎都在"运动"上（角色漂移、手部崩坏、镜头乱动），
静帧没问题。本路线保留已验证的 AI 出图，只把运动换成 Blender 可控运镜。

用法（在 Blender 里，无 GUI / 沙箱可跑）：
  blender -b --factory-startup --python blender_25d.py -- --self-test
  blender -b --factory-startup --python blender_25d.py -- --spec shot.json

依赖：Blender 5.x（自带 Cycles）、ffmpeg（合成 mp4）；自测造图用 Blender 原生 API，零外部依赖
零付费：不调用任何云端、不需要任何 key。

spec.json 结构见 --self-test 生成的样例，字段说明见 references/blender-routes.md。
"""
import sys
import os
import json
import math
import argparse
import subprocess

import bpy
from mathutils import Vector

# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------

def _log(msg):
    print("[25D] " + str(msg), flush=True)


def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.cameras):
        for item in list(block):
            if item.users == 0:
                block.remove(item)


def image_material(name, img_path, emission_strength=1.0):
    """把一张透明底 PNG 贴成层：alpha=0 处走 Transparent BSDF 透出下层。

    这是 2.5D 分层的命门：只接 Emission 会让透明区域变成黑色不透明平面，
    把背景层整块挡住。必须用 Mix Shader + 贴图 alpha 做混合因子。
    """
    img = bpy.data.images.load(img_path, check_existing=False)
    img.alpha_mode = 'STRAIGHT'
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    emit = nt.nodes.new('ShaderNodeEmission')
    emit.inputs['Strength'].default_value = emission_strength
    transparent = nt.nodes.new('ShaderNodeBsdfTransparent')
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = img
    tex.interpolation = 'Linear'
    mix = nt.nodes.new('ShaderNodeMixShader')
    # alpha 做混合因子：0=透明，1=贴图颜色
    nt.links.new(tex.outputs['Alpha'], mix.inputs[0])
    nt.links.new(transparent.outputs['BSDF'], mix.inputs[1])
    nt.links.new(emit.outputs['Emission'], mix.inputs[2])
    nt.links.new(tex.outputs['Color'], emit.inputs['Color'])
    nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    return mat, img


def add_layer_plane(name, img_path, z, scale, loc_xy=(0, 0)):
    """按 z 深度放一张分层图，scale 是平面【高度】（世界单位，=相机视野高度）。"""
    mat, img = image_material('M_' + name, img_path)
    aspect = img.size[0] / img.size[1] if img.size[1] else 1.0  # 宽/高
    bpy.ops.mesh.primitive_plane_add(size=1, location=(loc_xy[0], loc_xy[1], z))
    obj = bpy.context.object
    obj.name = name
    obj.scale = (scale * aspect, scale, 1)
    obj.data.materials.append(mat)
    return obj


def set_camera(cam, loc, target, frame, ortho_scale=None):
    cam.location = loc
    direction = Vector(target) - Vector(loc)
    # 俯视（几乎正 -Z）时 to_track_quat 会退化导致画面倾斜；2.5D 本就该正对平面，固定旋转即可
    if abs(direction.x) < 0.5 and abs(direction.y) < 0.5 and direction.z < 0:
        cam.rotation_euler = (0.0, 0.0, 0.0)
    else:
        cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    cam.keyframe_insert('location', frame=frame)
    cam.keyframe_insert('rotation_euler', frame=frame)
    if ortho_scale is not None and cam.data.type == 'ORTHO':
        cam.data.ortho_scale = ortho_scale
        cam.data.keyframe_insert('ortho_scale', frame=frame)


def build_from_spec(spec):
    """主流程：按 spec 搭分层场景 + 相机动画 + 渲染设置。"""
    _ensure_dir(spec['workdir'])
    clear_scene()

    layers = spec['layers']            # [{name, file, z, scale}]
    camera = spec['camera']            # {type, loc_start, loc_end, target, ortho_scale_start/end}
    anim = spec.get('animation', {})   # {parallax: {layer_name: {dx,dy}}, ...}
    fps = int(spec.get('fps', 12))
    seconds = float(spec.get('seconds', 3))
    frames = max(1, int(round(fps * seconds)))

    # 分层平面
    objs = {}
    for layer in layers:
        path = layer['file']
        if not os.path.isfile(path):
            raise FileNotFoundError('分层图不存在: ' + path)
        objs[layer['name']] = add_layer_plane(
            layer['name'], path, float(layer.get('z', 0)),
            float(layer.get('scale', 5.0)),
            tuple(layer.get('loc', (0, 0))))

    # 相机
    cam_data = bpy.data.cameras.new('CAM_25D')
    cam_data.type = camera.get('type', 'ORTHO')
    if cam_data.type == 'ORTHO':
        cam_data.ortho_scale = float(camera.get('ortho_scale_start', 5))
    cam = bpy.data.objects.new('CAM_25D', cam_data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam

    loc0 = tuple(camera['loc_start']); loc1 = tuple(camera['loc_end'])
    target = tuple(camera.get('target', (0, 0, 0)))
    o0 = camera.get('ortho_scale_start'); o1 = camera.get('ortho_scale_end')
    set_camera(cam, loc0, target, 1, o0)
    set_camera(cam, loc1, target, frames, o1)

    # 层间视差：各层在起止帧给不同位移（近层动得多，远层动得少）
    parallax = anim.get('parallax', {})
    for name, delta in parallax.items():
        if name not in objs:
            _log('WARN 视差层不存在: ' + name)
            continue
        obj = objs[name]
        d = (float(delta.get('dx', 0)), float(delta.get('dy', 0)))
        base = obj.location.copy()
        obj.location = base
        obj.keyframe_insert('location', frame=1)
        obj.location = base + Vector((d[0], d[1], 0))
        obj.keyframe_insert('location', frame=frames)

    # 渲染设置：Cycles CPU，无 GPU 也能跑
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = int(spec.get('samples', 8))
    sc.render.resolution_x = int(spec.get('width', 1080))
    sc.render.resolution_y = int(spec.get('height', 1920))
    sc.render.resolution_percentage = int(spec.get('resolution_percentage', 100))
    sc.render.film_transparent = bool(spec.get('transparent', False))
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA' if sc.render.film_transparent else 'RGB'
    sc.frame_start = 1
    sc.frame_end = frames
    sc.render.fps = fps
    seq_dir = _ensure_dir(os.path.join(spec['workdir'], 'frames'))
    sc.render.filepath = os.path.join(seq_dir, 'f_')

    _log('场景就绪: %d 层 / %d 帧 / %dx%d / %s' %
         (len(layers), frames, sc.render.resolution_x, sc.render.resolution_y, sc.render.engine))
    bpy.ops.render.render(animation=True)

    # ffmpeg 合成
    mp4 = os.path.join(spec['workdir'], spec.get('out_mp4', 'render_25d.mp4'))
    compose_mp4(seq_dir, mp4, fps, spec.get('ffmpeg', 'ffmpeg'))
    return mp4


def compose_mp4(seq_dir, out_mp4, fps, ffmpeg='ffmpeg'):
    pattern = os.path.join(seq_dir, 'f_%04d.png')
    cmd = [ffmpeg, '-y', '-framerate', str(fps), '-i', pattern,
           '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', out_mp4]
    _log('合成 mp4: ' + ' '.join(cmd))
    subprocess.run(cmd, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if not os.path.isfile(out_mp4):
        raise RuntimeError('ffmpeg 未产出 mp4: ' + out_mp4)
    _log('mp4 完成: %s (%d bytes)' % (out_mp4, os.path.getsize(out_mp4)))
    return out_mp4


# ---------------------------------------------------------------------------
# 自测：无素材也能跑，造三张色块分层图 → 出一段样片
# ---------------------------------------------------------------------------

def make_test_images(workdir):
    """用 Blender 原生 API 造三张测试分层图（零外部依赖，不依赖 PIL）。"""
    w, h = 240, 426
    paths = []

    def make(name, shade):
        img = bpy.data.images.new(name, width=w, height=h, alpha=True)
        buf = [0.0] * (w * h * 4)
        for y in range(h):
            for x in range(w):
                r, g, b, a = shade(x, y, w, h)
                i = (y * w + x) * 4
                buf[i], buf[i+1], buf[i+2], buf[i+3] = r, g, b, a
        img.pixels.foreach_set(buf)
        p = os.path.join(workdir, name + '.png')
        img.filepath_raw = p
        img.file_format = 'PNG'
        img.save()
        bpy.data.images.remove(img)
        paths.append(p)

    # 背景：全屏渐变蓝
    make('bg', lambda x, y, w, h: (0.15 + 0.3*y/h, 0.25 + 0.25*y/h, 0.55, 1.0))
    # 中景：下半椭圆绿（透明底）
    def mid(x, y, w, h):
        cx, cy = w/2, h*0.32
        inside = ((x-cx)/(w*0.42))**2 + ((y-cy)/(h*0.28))**2 <= 1
        return (0.2, 0.7, 0.45, 1.0) if inside else (0, 0, 0, 0)
    make('mid', mid)
    # 主角：头(圆)+身(矩形) 红色（透明底）
    def hero(x, y, w, h):
        head = ((x-w/2)/(w*0.14))**2 + ((y-h*0.62)/(h*0.12))**2 <= 1
        body = (abs(x-w/2) < w*0.12) and (h*0.32 < y < h*0.53)
        return (0.9, 0.35, 0.25, 1.0) if (head or body) else (0, 0, 0, 0)
    make('hero', hero)
    return paths


def self_test():
    import tempfile
    workdir = os.path.join(tempfile.gettempdir(), 'packmanju_25d_selftest')
    _ensure_dir(workdir)
    bg, mid, hero = make_test_images(workdir)
    spec = {
        'workdir': workdir,
        'out_mp4': 'selftest_25d.mp4',
        'fps': 12, 'seconds': 1, 'samples': 4,
        'width': 240, 'height': 426, 'resolution_percentage': 100,
        'layers': [
            {'name': 'BG', 'file': bg, 'z': 0, 'scale': 6.5},   # 覆盖整个视野
            {'name': 'MID', 'file': mid, 'z': 1, 'scale': 5.5},
            {'name': 'HERO', 'file': hero, 'z': 2, 'scale': 5},
        ],
        'camera': {
            # 俯视相机：平面躺在 XY 平面，层差用 Z；从 +Z 往下看画面才正
            'type': 'ORTHO',
            'loc_start': (0, 0, 8), 'loc_end': (0.15, 0, 8),
            'target': (0, 0, 0),
            'ortho_scale_start': 5, 'ortho_scale_end': 4.2,
        },
        'animation': {
            'parallax': {
                'BG': {'dx': 0, 'dy': 0},
                'MID': {'dx': 0.15, 'dy': 0},
                'HERO': {'dx': 0.35, 'dy': 0.05},
            }
        },
    }
    spec_path = os.path.join(workdir, 'spec.json')
    with open(spec_path, 'w', encoding='utf-8') as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    _log('自测 spec: ' + spec_path)
    mp4 = build_from_spec(spec)
    assert os.path.getsize(mp4) > 0
    _log('SELFTEST_OK ' + mp4)
    return mp4


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser(description='2.5D 分层运镜渲染器')
    ap.add_argument('--spec', help='shot spec.json 路径')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args(argv)
    if a.self_test:
        self_test()
    elif a.spec:
        with open(a.spec, encoding='utf-8') as f:
            spec = json.load(f)
        build_from_spec(spec)
    else:
        ap.error('需要 --spec 或 --self-test')


if __name__ == '__main__':
    main()
