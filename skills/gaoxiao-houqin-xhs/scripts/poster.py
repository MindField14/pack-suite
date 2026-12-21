# -*- coding: utf-8 -*-
"""海报级构图原语（产线 A+）：像素全部来自真照片，变化来自版面与色彩。

和 fx 的几何拼贴不一样，这里每一套都是「一整张海报的语法」：
主体被放进形状、纯色块、网点、套色、色阶、马赛克、平涂描边里——
画面仍然是零文字、照片上不压标题，但已经不是"裁一块出来"。

约定：
  · 输入一律是照片路径或 PIL 图，输出 1242×1656 RGB；
  · 参数写进 spec 就能回放，随机全部走 seed；
  · 会"跑成功但结果很糟"的原语（cutout / auto_focus）往 stats 写 ok/reason，出包时会打出来；
  · 所有配色都可以显式给（hex 或名字），没给就从照片自己的色调里取——保证一组里色是同源不同档。

用法：
    import poster
    poster.compose(src, 'shape_window', {'shape':'arch'}, out_path)
"""
import colorsys
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx  # noqa: E402
from fx import W, H, PAPER, INK  # noqa: E402

# ---------- 配色 ----------
COLORS = {
    '纸白': (247, 243, 236), '暖白': (252, 248, 240), '米': (236, 226, 208),
    '墨': (26, 26, 32), '靛': (24, 42, 74), '深蓝': (14, 30, 52),
    '橘': (232, 120, 48), '砖': (176, 74, 52), '陶': (196, 120, 84),
    '松绿': (36, 84, 68), '苔': (96, 122, 84), '橄榄': (108, 116, 60),
    '雾蓝': (122, 152, 176), '灰蓝': (86, 104, 124), '姜黄': (226, 172, 60),
    '品红': (198, 46, 96), '青': (26, 158, 172), '紫': (76, 52, 108),
}


def _c(v, default=None):
    """接受 '靛' / '#182A4A' / (24,42,74) 三种写法。"""
    if v is None:
        return default
    if isinstance(v, (tuple, list)):
        return tuple(int(x) for x in v[:3])
    s = str(v)
    if s in COLORS:
        return COLORS[s]
    if s.startswith('#'):
        h = s[1:]
        if len(h) == 3:
            h = ''.join(ch * 2 for ch in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    raise ValueError(f'颜色看不懂：{v!r}（可用名字 {"/".join(list(COLORS)[:8])}…、#rrggbb、或三元组）')


# ---------- 取色与测光 ----------
def _arr(im):
    return np.asarray(im.convert('RGB'), dtype=np.float32)


def _lum(a):
    return a @ np.array([0.299, 0.587, 0.114], np.float32)


def lum_of(im):
    return _lum(_arr(im))


def lum01(im):
    """0..1 的亮度。别和 lum_of 混用——之前两处各错一次，整张海报直接黑掉。"""
    return _lum(_arr(im)) / 255.0


def dominant_hsv(im, n=8):
    """面积加权里最"跳"的一支的 H/S/V（0..1）。用 palette_of，它已经先抢饱和色。"""
    pal = fx.palette_of(im, n)
    best = None
    for rgb in pal:
        h, s, v = colorsys.rgb_to_hsv(*[x / 255 for x in rgb])
        score = (s ** 1.3) * (v ** 0.6)
        if best is None or score > best[0]:
            best = (score, (h, s, v))
    return best[1]


def hsv_rgb(h, s, v):
    return tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h % 1.0,
                                                                  min(1.0, max(0.0, s)),
                                                                  min(1.0, max(0.0, v))))


def field_color(im, want='auto', seed=7):
    """底色。海报的地不能是随机色，得从这张照片里长出来。

    auto      主色相，压饱和提明度（纸感）
    dark      主色相，深到底（主体是浅色时用）
    light     主色相，浅到纸白
    complement 主色相的对面，中明度（撞色，慎用在一组只撞一张）
    sky       照片顶部 12% 的均色（天空/背景）
    ground    照片底部 20% 的均色
    也可以直接给颜色名或 #hex。
    """
    if not isinstance(want, str) or want in COLORS or str(want).startswith('#'):
        return _c(want)
    a = _arr(im)
    if want == 'sky':
        m = a[:max(2, a.shape[0] // 8)].reshape(-1, 3).mean(0) / 255
        h, s, v = colorsys.rgb_to_hsv(*[float(x) for x in m])
        return hsv_rgb(h, min(s, 0.30), max(0.86, min(0.97, v * 1.02)))
    if want == 'ground':
        m = a[-max(2, a.shape[0] // 5):].reshape(-1, 3).mean(0) / 255
        h, s, v = colorsys.rgb_to_hsv(*[float(x) for x in m])
        return hsv_rgb(h, min(s * 0.8, 0.34), max(0.30, min(0.62, v * 0.8)))
    h, s, v = dominant_hsv(im)
    if want == 'auto':
        return hsv_rgb(h, min(0.26, 0.10 + s * 0.30), 0.94)
    if want == 'light':
        return hsv_rgb(h, min(0.16, s * 0.22), 0.985)
    if want == 'dark':
        return hsv_rgb(h, min(0.72, 0.28 + s * 0.5), 0.16)
    if want == 'complement':
        return hsv_rgb(h + 0.5, 0.44, 0.80)
    if want == 'inked':          # 比主体深的主色相，做同色系底
        return hsv_rgb(h, min(0.80, 0.34 + s * 0.5), 0.24)
    raise ValueError(f'底色写法不支持：{want!r}')


def auto_focus(im, sat=1.0, edge=1.0, sigma=2.4):
    """无人工读数时的主体重心：饱和度 + 边缘密度，高斯平滑后取加权重心。

    它只是起点。海报构图要靠看图定，不能靠这个交差——所以回写的 spread
    可以拿来定窗口大小，但落 spec 前必须自己看过。
    """
    small = im.resize((96, 128), Image.LANCZOS)
    a = _arr(small) / 255.0
    colorf = (a.max(2) - a.min(2))
    g = _lum(a)
    gy, gx = np.gradient(g)
    e = np.abs(gx) + np.abs(gy)
    e = e / max(1e-6, float(e.max()))
    try:
        from scipy.ndimage import gaussian_filter
        s = gaussian_filter(colorf * sat + e * edge, sigma)
    except ImportError:  # pragma: no cover
        s = colorf * sat + e * edge
    s = np.clip(s - float(s.min()), 0, None)
    if float(s.sum()) < 1e-6:
        return .5, .5, .34
    w = s / s.sum()
    xs = np.linspace(0, 1, s.shape[1])[None, :]
    ys = np.linspace(0, 1, s.shape[0])[:, None]
    cx = float((w * xs).sum())
    cy = float((w * ys).sum())
    vx = float((w * (xs - cx) ** 2).sum())
    vy = float((w * (ys - cy) ** 2).sum())
    spread = float(min(.44, max(.10, 2 * math.sqrt(max(vx, 1e-6)))))
    return round(cx, 3), round(cy, 3), round(spread, 3)


def grain(im, amount=0.35, seed=7, scale=1.0):
    """印刷颗粒：贴到纯色底上像纸，贴到照片上像胶片。amount 0=不动。"""
    if amount <= 0:
        return im.convert('RGB')
    random.seed(seed)
    n = int(im.width * im.height / (2600 * scale))
    lay = Image.new('L', im.size, 128)
    d = ImageDraw.Draw(lay)
    for _ in range(n):
        v = 128 + random.randint(-1, 1) * int(60 * amount)
        d.point((random.randrange(im.width), random.randrange(im.height)), fill=v)
    lay = lay.filter(ImageFilter.GaussianBlur(0.6 * scale))
    out = im.convert('RGB')
    import fx as _fx
    a = _arr(out)
    m = (np.asarray(lay, dtype=np.float32) - 128.0) / 128.0
    b = np.clip(a * (1.0 + m[:, :, None] * 0.16 * amount), 0, 255)
    return Image.fromarray(b.astype('uint8'))


def flat_field(color, size=(W, H), seed=7, texture=0.35):
    """纯色地 + 纸纹。"""
    im = fx.paper_bg(color, seed=seed)
    if size != (W, H):
        im = im.resize(size, Image.LANCZOS)
    return grain(im, texture, seed=seed + 1, scale=1.6)


def hairline(canvas, box, color, width=3, dash=None):
    d = ImageDraw.Draw(canvas)
    if dash:
        x0, y0, x1, y1 = box
        step = dash * 2
        for x in range(int(x0), int(x1), int(step)):
            d.line([(x, y0), (min(int(x1), x + dash), y0)], fill=color, width=width)
            d.line([(x, y1), (min(int(x1), x + dash), y1)], fill=color, width=width)
        for y in range(int(y0), int(y1), int(step)):
            d.line([(x0, y), (x0, min(int(y1), y + dash))], fill=color, width=width)
            d.line([(x1, y), (x1, min(int(y1), y + dash))], fill=color, width=width)
    else:
        d.rectangle(box, outline=color, width=width)
    return canvas


# ---------- 形状 ----------
SHAPES = ('rect', 'circle', 'arch', 'capsule', 'diamond', 'triangle', 'hex', 'lens', 'cross',
          'keyhole', 'diag', 'pointed', 'star', 'fan')


def shape_mask(size, shape, box, feather=0.0, opt=None):
    m = Image.new('L', size, 0)
    d = ImageDraw.Draw(m)
    x0, y0, x1, y1 = [float(v) for v in box]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = x1 - x0, y1 - y0
    if shape == 'rect':
        d.rectangle([x0, y0, x1, y1], fill=255)
    elif shape == 'circle':
        d.ellipse([x0, y0, x1, y1], fill=255)
    elif shape == 'diamond':
        d.polygon([(cx, y0), (x1, cy), (cx, y1), (x0, cy)], fill=255)
    elif shape == 'triangle':
        d.polygon([(x0, y1), (x1, y1), (cx, y0)], fill=255)
    elif shape == 'hex':
        k = w * 0.25
        d.polygon([(x0 + k, y0), (x1 - k, y0), (x1, cy), (x1 - k, y1), (x0 + k, y1), (x0, cy)], fill=255)
    elif shape == 'arch':
        r = w / 2
        d.rectangle([x0, y0 + r, x1, y1], fill=255)
        d.pieslice([x0, y0, x1, y0 + 2 * r], 180, 360, fill=255)
    elif shape == 'capsule':
        r = min(w, h) / 2      # 高比宽还矮时半径必须跟着短边，否则上下两个半圆会互相翻过去
        d.rectangle([x0, y0 + r, x1, y1 - r], fill=255)
        d.pieslice([cx - r, y0, cx + r, y0 + 2 * r], 180, 360, fill=255)
        d.pieslice([cx - r, y1 - 2 * r, cx + r, y1], 0, 180, fill=255)
    elif shape == 'lens':
        # 梭形/叶片：上下是尖的，两侧外凸。用 x = (w/2)(1−t²)^k 采样边界，
        # k=0.5 是椭圆、k=1 是菱形，0.62 出来正好是叶片。
        # （上一版按两圆求交写，公式错了，出来是个凹边的沙漏——打样第4帧抓到）
        k = 0.62
        ts = [-1.0 + 2.0 * i / 59 for i in range(60)]      # 必须从 -1 扫到 1，只扫 0..1 会切成半个梭
        right = [(cx + (w / 2) * (1 - t * t) ** k, cy + (h / 2) * t) for t in ts]
        left = [(cx - (w / 2) * (1 - t * t) ** k, cy + (h / 2) * t) for t in reversed(ts)]
        d.polygon(right + left, fill=255)
    elif shape == 'cross':
        a, b = w / 3, h / 3
        d.polygon([(x0 + a, y0), (x0 + 2 * a, y0), (x0 + 2 * a, y0 + b), (x1, y0 + b),
                   (x1, y0 + 2 * b), (x0 + 2 * a, y0 + 2 * b), (x0 + 2 * a, y1),
                   (x0 + a, y1), (x0 + a, y0 + 2 * b), (x0, y0 + 2 * b), (x0, y0 + b),
                   (x0 + a, y0 + b)], fill=255)
    elif shape == 'diag':
        # 斜切：一条斜边把版面分成照片和空地两块，不是三角窗。
        # 三角窗两条斜边同时收向一个尖，重心被拉到角上，读起来像贴纸（2026-11-12 打样抓到）；
        # 斜切只切一刀，另一条边仍是水平/垂直，画面还站得住。
        # 要整幅斜切：scale=1、aspect=画高/画宽，让 box 铺满画布。
        drop = h * float((opt or {}).get('drop', 0.34))
        d.polygon([(x0, y0), (x1, y0), (x1, y0 + drop), (x0, y1 - drop * 0.35)], fill=255)
    elif shape == 'pointed':
        # 尖拱（哥特 lancet）：两侧竖边 + 两段圆弧在顶点相交。
        # 和拱（arch，半圆）的区别只在顶点是尖的——这是「哥特」唯一必须的那个动作。
        r = w
        ys = min(y0 + 0.866 * w, y1)
        d.pieslice([x0 - r, ys - r, x0 + r, ys + r], 270, 360, fill=255)
        d.pieslice([x1 - r, ys - r, x1 + r, ys + r], 180, 270, fill=255)
        d.rectangle([x0, ys, x1, y1], fill=255)
    elif shape == 'star':
        # 八角星（伊斯兰 girih 的简化）：外顶点与内顶点交替十六点。
        ro = min(w, h) / 2
        ri = ro * 0.58
        pts = []
        for i in range(16):
            ang = -math.pi / 2 + i * math.pi / 8
            rr = ro if i % 2 == 0 else ri
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        d.polygon(pts, fill=255)
    elif shape == 'fan':
        # 扇面：以底边中点为圆心的扇形。宽度受 2·sin(55°)≈1.64 限制，所以半径取 min(h, w/1.64)。
        R = min(h, w / 1.64)
        d.pieslice([cx - R, y1 - R, cx + R, y1 + R], 215, 325, fill=255)
    elif shape == 'keyhole':
        r = w * 0.36
        d.ellipse([cx - r, y0, cx + r, y0 + 2 * r], fill=255)
        d.polygon([(cx - r * 0.62, y0 + r * 1.5), (cx + r * 0.62, y0 + r * 1.5),
                   (cx + r * 0.9, y1), (cx - r * 0.9, y1)], fill=255)
    else:
        raise ValueError(f'未知形状 {shape!r}，可用：{"/".join(SHAPES)}')
    if feather > 0:
        m = m.filter(ImageFilter.GaussianBlur(feather))
    return m


# ---------- 1 · 形窗：照片只出现在一个巨大几何形里 ----------
def shape_window(src, p, stats=None):
    """整张海报 = 一块纯色地 + 一个形状窗，窗里是真照片。

    一组里换形状不换语法：拱、圆、梭、菱形……读起来是同一套东西。
    """
    st = stats if stats is not None else {}
    photo = fx.cut(src, W, H, p.get('cx', .5), p.get('cy', .46), p.get('zoom', 1.0),
                   raw=p.get('raw', False))
    shape = p.get('shape', 'arch')
    field = p.get('field') or 'auto'
    canvas = flat_field(field_color(photo, field), seed=p.get('seed', 7)).convert('RGBA')
    s = float(p.get('scale', .74))                       # 窗宽占画面宽的比例
    ar = float(p.get('aspect', .80))                     # 窗的高/宽
    ww = int(W * s)
    wh = int(ww * ar)
    px = int(W * float(p.get('x', .5)) - ww / 2)
    py = int(H * float(p.get('y', .46)) - wh / 2)
    box = (px, py, px + ww, py + wh)
    mask = shape_mask((W, H), shape, box, feather=float(p.get('feather', 0.0)), opt=p)
    canvas.paste(photo.convert('RGBA'), (0, 0), mask)
    ring = float(p.get('ring', .035))
    if ring > 0:
        gap = int(W * ring)
        rbox = (px - gap, py - gap, px + ww + gap, py + wh + gap)
        rc = _c(p.get('ring_color'), field_color(photo, 'dark'))
        rm = shape_mask((W, H), shape, rbox)
        inner = shape_mask((W, H), shape, box, opt=p)
        band = Image.fromarray(np.clip(np.asarray(rm, np.int16) - np.asarray(inner, np.int16), 0, 255)
                               .astype('uint8'))
        lay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        lay.paste(Image.new('RGBA', (W, H), rc + (int(255 * float(p.get('ring_alpha', .9))),)), (0, 0), band)
        canvas.alpha_composite(lay)
    shadow = float(p.get('shadow', 0.0))
    if shadow > 0:
        sb = (px + 14, py + int(26 * shadow), px + ww + 14, py + wh + int(34 * shadow))
        sm = shape_mask((W, H), shape, sb, feather=int(20 * shadow))
        lay = Image.new('L', (W, H), 0)
        ImageDraw.Draw(lay).bitmap((0, 0), sm, fill=int(90 * shadow))
        black = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        black.paste((0, 0, 0, 255), (0, 0), lay)
        canvas.alpha_composite(black)
    return grain(canvas.convert('RGB'), float(p.get('grain', .28)), seed=p.get('seed', 7))


# ---------- 2 · 大留白：图压在下沿，上面空出一片自己的天 ----------
def horizon_field(src, p, stats=None):
    """全景/长景专用：底下一条真照片，上面是同一片天的纯色 + 半透明倒影。"""
    band = float(p.get('band', .40))
    pad = int(H * float(p.get('pad', .035)))
    strip_h = int(H * band)
    strip = fx.cut(src, W, strip_h, p.get('cx', .5), p.get('cy', p.get('cy_band', .5)),
                   p.get('zoom', 1.0), raw=p.get('raw', True))
    field = _c(p.get('field')) if p.get('field') else field_color(strip, p.get('field_from', 'sky'))
    canvas = flat_field(field, seed=p.get('seed', 7)).convert('RGBA')
    top_of_photo = H - pad - strip_h
    canvas.paste(strip, (0, top_of_photo))
    ghost = float(p.get('ghost', .16))
    if ghost > 0:
        g = strip.transpose(Image.FLIP_TOP_BOTTOM)
        alpha = int(255 * ghost)
        mask = Image.new('L', g.size, alpha)
        fade = np.linspace(0.06, 1.0, g.height)[:, None]   # 越靠近照片越实，往上化掉
        mask = Image.fromarray((np.asarray(mask, np.float32) * fade).astype('uint8'))
        gap = int(H * float(p.get('gap', .03)))
        canvas.paste(g, (0, top_of_photo - gap - g.height), mask)
    rule = p.get('rule', True)
    if rule:
        d = ImageDraw.Draw(canvas)
        rc = _c(p.get('rule_color'), field_color(strip, 'dark'))
        y = top_of_photo - int(H * float(p.get('gap', .03)) / 2)
        x0 = int(W * float(p.get('rule_inset', .07)))
        d.line([(x0, y), (W - x0, y)], fill=rc + (200,), width=3)
    return grain(canvas.convert('RGB'), float(p.get('grain', .22)), seed=p.get('seed', 7))


# ---------- 3 · 抠图压色块：主体从照片里拿出来，站在纯色上 ----------
def flat_pop(src, p, stats=None):
    """cutout 出来的主体 + 纯色地 + 一块偏移的同形影（pop-art 重影）。

    依赖 cvkit.cutout：抓不住主体会写 reason，出包时报出来，不许悄悄交一张糊的。
    """
    st = stats if stats is not None else {}
    full = fx.load(src, raw=p.get('raw', False))
    base = fx.cut(full, W, H, p.get('cx', .5), p.get('cy', .5), p.get('zoom', 1.0),
                  raw=p.get('raw', False))
    rect = p.get('rect')
    if not rect:
        # 没给 rect 就按主体重心推一个框：横向半径用 spread，纵向放宽 30%（物体大多比宽）。
        # 这只是起点，抠歪了必须自己读图改 rect——闸门会看 edge_touch/roughness。
        fx0, fy0, sp = auto_focus(full)
        hw = min(.46, sp * 1.15)
        hh = min(.46, sp * 1.5)
        rect = [max(0.0, fx0 - hw), max(0.0, fy0 - hh), min(1.0, fx0 + hw), min(1.0, fy0 + hh)]
        st['auto_rect'] = [round(v, 3) for v in rect]
    sub = _cut_subject(full, rect, p, st, tag='（主体）')
    field = _c(p.get('field')) if p.get('field') else field_color(base, p.get('field_from', 'complement'))
    canvas = flat_field(field, seed=p.get('seed', 7)).convert('RGBA')
    target_w = int(W * float(p.get('scale', .74)))
    ratio = target_w / max(1, sub.width)
    size = (target_w, max(1, int(sub.height * ratio)))
    if size[1] > H * float(p.get('max_h', .82)):
        k = H * float(p.get('max_h', .82)) / size[1]
        size = (int(size[0] * k), int(size[1] * k))
    sub = sub.resize(size, Image.LANCZOS)
    _paste_subject(canvas, sub, W * float(p.get('x', .5)), H * float(p.get('y', .52)),
                   field_color(base, 'dark'), echo=float(p.get('echo', .5)),
                   echo_color=_c(p.get('echo_color'), field_color(base, 'dark')),
                   echo_dx=p.get('echo_dx', .045), echo_dy=p.get('echo_dy', -.03),
                   shadow=bool(p.get('shadow', True)))
    return grain(canvas.convert('RGB'), float(p.get('grain', .2)), seed=p.get('seed', 7))


def _paste_subject(canvas, sub, px, py, field_dark, echo=.5, echo_color=None,
                   echo_dx=.045, echo_dy=-.03, shadow=True):
    """把一个抠好的主体贴到版面上：先影、再投影、最后本体。flat_pop / flat_plate 共用。"""
    px = int(px - sub.width / 2)
    py = int(py - sub.height / 2)
    if echo:
        alpha = np.asarray(sub.split()[3], np.uint8)
        lay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        shape = Image.new('RGBA', sub.size, tuple(echo_color) + (int(210 * min(1.0, echo)),))
        layer = Image.new('RGBA', sub.size, (0, 0, 0, 0))
        layer.paste(shape, (0, 0), Image.fromarray(alpha))
        lay.paste(layer, (px + int(W * echo_dx), py + int(H * echo_dy)))
        canvas.alpha_composite(lay)
    if shadow:
        am = Image.fromarray(np.asarray(sub.split()[3], np.uint8)).filter(ImageFilter.GaussianBlur(11))
        lay = Image.new('L', (W, H), 0)
        ImageDraw.Draw(lay).bitmap((px + 8, py + 20), am, fill=78)
        black = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        black.paste((0, 0, 0, 255), (0, 0), lay)
        canvas.alpha_composite(black)
    canvas.alpha_composite(sub, (px, py))
    return canvas


def _cut_subject(base, rect, p, stats, tag=''):
    import cvkit
    rgba, cs = cvkit.cutout(base, rect, int(p.get('iters', 4)), int(p.get('close', 5)),
                            seed=int(p.get('seed', 7)))
    stats.update({k: v for k, v in cs.items()
                  if k in ('ok', 'reason', 'kept_ratio', 'roughness', 'edge_touch')})
    if not cs['ok']:
        raise ValueError(f'抠图不合格{tag}：{cs["reason"]}')
    sub = rgba.crop(cs.get('bbox') or [0, 0, W, H])
    return sub


def flat_plate(src, p, stats=None):
    """一盘：几样东西各自抠出来，码在同一块纯色地上（封面用）。

    和 fx 的 sheet 区别：sheet 是白底摆档，这套和 flat_pop 同一块地、同一支影，
    一组里"一盘 + 单样"看起来才是一件事。
    """
    st = stats if stats is not None else {}
    items = p.get('items') or []
    if not items:
        raise ValueError('flat_plate 需要 params.items：[{src, rect, tag}, …]')
    subs = []
    for k, it in enumerate(items):
        # rect 一律按【整幅原图】的归一化坐标读（和 fx 的 sheet 同一套），
        # 这样旧组里已经验过的 rect 能直接搬过来用，不用换算。
        b = fx.load(it['src'], raw=it.get('raw', p.get('raw', False)))
        subs.append(_cut_subject(b, it['rect'], it, st, tag=f'（第{k + 1}样 {it.get("tag", "")}）'))
    tone = fx.cut(items[0]['src'], W, H, .5, .5, 1.0, raw=p.get('raw', False))
    field = _c(p.get('field')) if p.get('field') else field_color(tone, p.get('field_from', 'complement'))
    dark = field_color(tone, 'dark')
    canvas = flat_field(field, seed=p.get('seed', 7)).convert('RGBA')
    n = len(subs)
    cols = int(p.get('cols')) if p.get('cols') else (2 if n <= 4 else 3)
    rows = -(-n // cols)
    mx, my = W * float(p.get('margin', .10)), H * float(p.get('margin_y', .12))
    cw = (W - 2 * mx) / cols
    chh = (H - 2 * my) / rows
    for i, sub in enumerate(subs):
        r, c = divmod(i, cols)
        cx = mx + cw * (c + .5)
        cy = my + chh * (r + .5)
        tw = cw * float(p.get('cell_scale', .86))
        ratio = tw / max(1, sub.width)
        size = (int(tw), max(1, int(sub.height * ratio)))
        maxh = chh * float(p.get('cell_scale', .86))
        if size[1] > maxh:
            k = maxh / size[1]
            size = (int(size[0] * k), int(size[1] * k))
        sub = sub.resize(size, Image.LANCZOS)
        _paste_subject(canvas, sub, cx, cy, dark, echo=float(p.get('echo', .45)),
                       echo_color=_c(p.get('echo_color'), dark),
                       echo_dx=p.get('echo_dx', .02), echo_dy=p.get('echo_dy', -.015),
                       shadow=bool(p.get('shadow', True)))
    return grain(canvas.convert('RGB'), float(p.get('grain', .2)), seed=p.get('seed', 7))


# ---------- 4 · 双色调：整张压进两支墨 ----------
def duotone(im, p, stats=None):
    """两支（或三支）墨的丝网印。深墨走暗部，亮墨走高光，中间靠 gamma 分。"""
    ink = _c(p.get('ink'), COLORS['靛'])
    accent = _c(p.get('accent'), COLORS['橘'])
    paper = _c(p.get('paper')) if p.get('paper') else None
    gamma = float(p.get('gamma', 1.0))
    lift = float(p.get('lift', 0.0))        # 抬暗部：0=全墨，>0 让最暗处也带一点纸
    a = _arr(im) / 255.0
    L = _lum(a)                                   # 0..1
    hi = float(p.get('hi', 1.0))
    t = np.clip((L / max(1e-3, hi)) ** gamma, 0, 1)
    t = t * (1 - lift) + lift * (t ** 0.45)
    lo = np.array(paper or ink, np.float32) / 255.0
    mid = np.array(ink, np.float32) / 255.0
    hi = np.array(accent, np.float32) / 255.0
    if paper is None:
        out = mid[None, None, :] * (1 - t[..., None]) + hi[None, None, :] * t[..., None]
    else:
        tt = np.clip(t * 2, 0, 1)
        half = np.clip(t * 2 - 1, 0, 1)
        out = lo[None, None, :] * (1 - tt[..., None]) + mid[None, None, :] * tt[..., None]
        out = out * (1 - half[..., None]) + hi[None, None, :] * half[..., None]
    return Image.fromarray(np.clip(out * 255, 0, 255).astype('uint8'))


def shape_duotone(src, p, stats=None):
    """双色调海报：整张压成两支墨，角落留一小块真实像素证明它来自照片。"""
    photo = fx.cut(src, W, H, p.get('cx', .5), p.get('cy', .48), p.get('zoom', 1.0),
                   raw=p.get('raw', False))
    out = duotone(photo, p, stats)
    win = p.get('window')
    if win:
        r = int(W * float(win.get('r', .16)))
        cx, cy = int(W * win.get('cx', .80)), int(H * win.get('cy', .17))
        mask = Image.new('L', (W, H), 0)
        ImageDraw.Draw(mask).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(r * 0.12))
        out = Image.composite(photo, out, mask)
        if p.get('window_ring', True):
            d = ImageDraw.Draw(out)
            col = _c(p.get('ring_color'), COLORS['纸白'])
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col + (255,), width=4)
    g = float(p.get('grain', .5))
    if g > 0:
        out = grain(out, g, seed=p.get('seed', 7))
    if p.get('frame', True):
        m = int(W * .03)
        hairline(out, (m, m, W - m, H - m), _c(p.get('frame_color'),
               field_color(photo, 'light')), width=3)
    return out


# ---------- 5 · 网点显影：整张由圆点组成，主体处慢慢显出真像素 ----------
def halftone(src, p, stats=None):
    """半色调海报：远处是网点，靠近主体点越变越小直到露出照片。"""
    photo = fx.cut(src, W, H, p.get('cx', .5), p.get('cy', .48), p.get('zoom', 1.0),
                   raw=p.get('raw', False))
    cell = int(p.get('cell', 15))
    shape = p.get('dot', 'circle')
    colored = bool(p.get('colored', True))
    ink = _c(p.get('ink'), COLORS['墨'])
    paper = _c(p.get('paper'), COLORS['暖白'])
    a = _arr(photo)
    hh, ww = a.shape[:2]
    ny, nx = hh // cell, ww // cell
    blocks = a[:ny * cell, :nx * cell].reshape(ny, cell, nx, cell, 3).mean(axis=(1, 3))
    L = _lum(blocks) / 255.0
    gam = float(p.get('gamma', 1.15))
    t = np.clip(L ** gam, 0, 1)
    rmax = cell * float(p.get('dot_max', .72))
    rad = rmax * (1.0 - t) ** float(p.get('gain', 1.2))
    canvas = Image.new('RGB', (W, H), paper)
    d = ImageDraw.Draw(canvas)
    jitter = float(p.get('jitter', 0.0))
    random.seed(int(p.get('seed', 7)))
    for j in range(ny):
        for i in range(nx):
            rr = float(rad[j, i])
            if rr < 0.35:
                continue
            cx = i * cell + cell / 2 + (random.uniform(-jitter, jitter) if jitter else 0)
            cy = j * cell + cell / 2 + (random.uniform(-jitter, jitter) if jitter else 0)
            col = tuple(int(v) for v in np.clip(blocks[j, i], 0, 255)) if colored else ink
            if shape == 'square':
                d.rectangle([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)
            elif shape == 'diamond':
                d.polygon([(cx, cy - rr), (cx + rr, cy), (cx, cy + rr), (cx - rr, cy)], fill=col)
            elif shape == 'line':
                d.line([(cx - rr, cy - rr), (cx + rr, cy + rr)], fill=col, width=max(1, int(rr)))
            else:
                d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)
    win = p.get('window')
    if win:
        # 窗口里放的是【放大后的局部】，不是同一块取景——网点本来就是糊的，
        # 再放同一片等于什么都没显出来（第一版打样就是这样，圆里圆外一个样）。
        reveal = fx.spot(src, win.get('cx', .5), win.get('cy', .5),
                         float(win.get('zoom', 2.4)), W, H)
        cxp = int(W * float(win.get('x', .5)))
        cyp = int(H * float(win.get('y', .5)))
        r = int(W * float(win.get('r', .19)))
        yy, xx = np.mgrid[0:H, 0:W]
        dist = np.sqrt((xx - cxp) ** 2 + (yy - cyp) ** 2)
        inner = r * float(win.get('core', .78))
        m = np.clip((dist - inner) / max(1.0, r - inner), 0, 1)
        m = ((1.0 - m) * 255).astype('uint8')
        mask = Image.fromarray(m).filter(ImageFilter.GaussianBlur(4))
        canvas = Image.composite(reveal, canvas, mask)
        if win.get('ring', True):
            ImageDraw.Draw(canvas).ellipse([cxp - r, cyp - r, cxp + r, cyp + r],
                                           outline=_c(win.get('ring_color'), paper) + (255,),
                                           width=max(3, int(p.get('cell', 15) * 0.55)))
    return grain(canvas, float(p.get('grain', .18)), seed=p.get('seed', 7))


# ---------- 6 · 色阶平涂：压成 4-6 档色块 + 印边 ----------
def poster_bands(src, p, stats=None):
    """把层次压成有限的几档，每档填一支墨——逆光/剪影这类"本来就没层次"的图最吃这套。"""
    photo = fx.cut(src, W, H, p.get('cx', .5), p.get('cy', .48), p.get('zoom', 1.0),
                   raw=p.get('raw', True))
    n = int(p.get('bands', 5))
    L = lum01(photo)
    # gamma>1 是【提亮】：暗部多的逆光帧要给 1.4 才分得开。写成 L**(1/gamma) 而不是 L**gamma，
    # 因为第一版按后者实现，"给暗帧加大 gamma" 反而把它压得更黑（打样第1/4/5帧抓到）。
    L = np.clip(L ** (1.0 / float(p.get('gamma', 1.0))), 0, 1)
    idx = np.clip((L * n).astype(np.int32), 0, n - 1)
    h, s, v = dominant_hsv(photo)
    hue = float(p.get('hue', h))
    sat0 = float(p.get('sat', .62))
    lo_v, hi_v = float(p.get('v_lo', .12)), float(p.get('v_hi', .97))
    ramp = []
    for k in range(n):
        t = k / max(1, n - 1)
        ramp.append(hsv_rgb(hue + float(p.get('hue_drift', .03)) * t,
                            sat0 * (1.0 - 0.72 * t) + 0.06,
                            lo_v + (hi_v - lo_v) * t))
    pal = p.get('palette')
    if pal:
        ramp = [_c(x) for x in pal][:n]
        while len(ramp) < n:
            ramp.append(ramp[-1])
    out = np.array(ramp, np.float32)[idx]
    img = Image.fromarray(np.clip(out, 0, 255).astype('uint8'))
    img = ImageEnhance.Color(img).enhance(float(p.get('saturate', 1.15)))
    if p.get('edge', True):
        import cv2
        band = idx.astype(np.int16)
        b0 = np.abs(np.diff(band, axis=0)) > 0      # (H-1, W)
        b1 = np.abs(np.diff(band, axis=1)) > 0      # (H, W-1)
        e = np.zeros(idx.shape, np.int32)
        e[:-1, :] += b0
        e[1:, :] += b0
        e[:, :-1] += b1
        e[:, 1:] += b1
        e = ((e > 0).astype(np.uint8)) * 255
        k = int(p.get('edge_w', 2))
        if k > 1:
            e = cv2.dilate(e, np.ones((k, k), np.uint8))
        ink = _c(p.get('edge_color'), hsv_rgb(hue, .82, .10))
        arr = np.asarray(img.convert('RGB'), np.float32)
        m = (e[..., None] / 255.0) * float(p.get('edge_alpha', .75))
        arr = arr * (1 - m) + np.array(ink, np.float32)[None, None, :] * m
        img = Image.fromarray(np.clip(arr, 0, 255).astype('uint8'))
    if p.get('grain', .4):
        img = grain(img, float(p.get('grain', .4)), seed=p.get('seed', 7))
    return img


# ---------- 7 · 套色错位：三块墨各自偏一点 ----------
def riso(src, p, stats=None):
    """孔版印刷：青/品/黄三块版各自偏移，边缘露出没套准的那一道。"""
    photo = fx.cut(src, W, H, p.get('cx', .5), p.get('cy', .48), p.get('zoom', 1.0),
                   raw=p.get('raw', False))
    a = _arr(photo) / 255.0
    lift = float(p.get('lift', 1.0))
    if lift != 1.0:
        # 夜景原片太暗时三块版的墨量都接近满，乘出来是一片黑；先提一档再分版
        a = np.clip(a * lift, 0, 1)
    inks = p.get('inks') or ['青', '品红', '姜黄']
    offs = p.get('offsets') or [(-0.012, -0.006), (0.010, -0.004), (0.004, 0.012)]
    levels = int(p.get('levels', 5))
    spread = float(p.get('spread', 0.6))
    paper = _c(p.get('paper'), COLORS['纸白'])
    acc = np.ones((H, W, 3), np.float32)
    chans = [2, 1, 0]     # B→青, G→品红, R→黄：反相通道当墨量
    for k, name in enumerate(inks):
        col = np.array(_c(name), np.float32) / 255.0
        ch = a[:, :, chans[k % 3]]
        cov = np.clip((1.0 - ch), 0, 1)
        if levels > 1:
            cov = np.clip(np.round(cov * (levels - 1)) / (levels - 1), 0, 1)
        if spread > 0:
            im = Image.fromarray((cov * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(spread))
            cov = np.asarray(im, np.float32) / 255.0
        dx, dy = int(W * offs[k][0]), int(H * offs[k][1])
        cov = np.roll(np.roll(cov, dy, axis=0), dx, axis=1)
        inked = 1.0 - cov[..., None] * (1.0 - col[None, None, :])
        acc = acc * inked * (1.0 / (1.0 - 0.0))
        acc = np.clip(acc, 0, 1)
    base = np.array(paper, np.float32)[None, None, :] / 255.0
    out = base * acc
    img = Image.fromarray(np.clip(out * 255, 0, 255).astype('uint8'))
    if p.get('grain', .5):
        img = grain(img, float(p.get('grain', .5)), seed=p.get('seed', 7))
    if p.get('block', False):
        lay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        bh = int(H * float(p.get('block_h', .052)))
        bc = _c(p.get('block_color'), _c(inks[0])) + (int(200),)
        d.rectangle([0, H - bh, W, H], fill=bc)
        img = img.convert('RGBA')
        img.alpha_composite(lay)
        img = img.convert('RGB')
    return img


# ---------- 8 · 方块重建：一半是色块，一半显出真照片 ----------
def block_mosaic(src, p, stats=None):
    """网格取平均色 → 方块矩阵；沿一条对角线渐渐显回真实像素。"""
    photo = fx.cut(src, W, H, p.get('cx', .5), p.get('cy', .48), p.get('zoom', 1.0),
                   raw=p.get('raw', False))
    cell = int(p.get('cell', 42))
    a = _arr(photo)
    hh, ww = a.shape[:2]
    ny, nx = max(1, hh // cell), max(1, ww // cell)
    blocks = a[:ny * cell, :nx * cell].reshape(ny, cell, nx, cell, 3).mean(axis=(1, 3))
    blocks = ImageEnhance.Color(Image.fromarray(blocks.astype('uint8'))).enhance(float(p.get('boost', 1.22)))
    mos = np.asarray(blocks, np.float32)
    mos = np.repeat(np.repeat(mos, cell, 0), cell, 1)
    if mos.shape[0] < H or mos.shape[1] < W:
        mos = np.pad(mos, ((0, H - mos.shape[0]), (0, W - mos.shape[1]), (0, 0)), 'edge')
    mos = mos[:H, :W]
    yy, xx = np.mgrid[0:H, 0:W]
    axis = p.get('axis', 'diag')
    if axis == 'v':
        t = yy / (H - 1)
    elif axis == 'h':
        t = xx / (W - 1)
    elif axis == 'rad':
        cx0, cy0 = W * float(p.get('focus_x', .5)), H * float(p.get('focus_y', .5))
        t = np.sqrt((xx - cx0) ** 2 + (yy - cy0) ** 2) / max(W, H) * 1.6
    else:
        t = (yy / (H - 1) + xx / (W - 1)) / 2
    keep = float(p.get('keep', .40))
    feather = float(p.get('feather', .18))
    m = np.clip((t - keep) / max(1e-3, feather), 0, 1)
    m = m ** float(p.get('curve', 1.0))
    real = _arr(photo)
    out = mos * (1 - m[..., None]) + real * m[..., None]
    img = Image.fromarray(np.clip(out, 0, 255).astype('uint8'))
    if p.get('grid', 0):
        lay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        gc = _c(p.get('grid_color'), COLORS['纸白']) + (int(255 * float(p.get('grid_alpha', .35))),)
        gw = int(p.get('grid'))
        for x in range(0, W + cell, cell):
            d.line([(x, 0), (x, H)], fill=gc, width=gw)
        for y in range(0, H + cell, cell):
            d.line([(0, y), (W, y)], fill=gc, width=gw)
        img = img.convert('RGBA')
        img.alpha_composite(lay)
        img = img.convert('RGB')
    return grain(img, float(p.get('grain', .2)), seed=p.get('seed', 7))


# ---------- 9 · 平涂描边：把照片变成一版一色的印画 ----------
def flatline(src, p, stats=None):
    """双边/均值平移磨平 → 限量色 → 只在色块边界压一道墨线。像素还是那张照片的像素。

    第一版用 Canny 找边，结果把广场地面、天花渐变也描成了等高线（打样里那片灰 mush），
    所以现在边只从【量化后的色块边界】来：色号不同才算边，同色内部一律干净。
    """
    import cv2
    photo = fx.cut(src, W, H, p.get('cx', .5), p.get('cy', .48), p.get('zoom', 1.0),
                   raw=p.get('raw', False))
    bgr = np.asarray(photo.convert('RGB'))[:, :, ::-1].copy()
    if p.get('shift', True):
        bgr = cv2.pyrMeanShiftFiltering(bgr, float(p.get('sp', 16)), float(p.get('sr', 42)),
                                        maxLevel=int(p.get('level', 2)))
    for _ in range(int(p.get('passes', 1))):
        bgr = cv2.bilateralFilter(bgr, 9, float(p.get('sd', 55)), float(p.get('sr2', 60)))
    rgb = bgr[:, :, ::-1]
    levels = int(p.get('levels', 7))
    img = Image.fromarray(rgb).quantize(colors=levels, method=Image.MEDIANCUT, dither=Image.NONE).convert('RGB')
    img = ImageEnhance.Color(img).enhance(float(p.get('boost', 1.16)))
    edge_w = int(p.get('edge_w', 2))
    if edge_w:
        q = np.asarray(img.convert('L'), np.int16)
        b0 = np.abs(np.diff(q, axis=0)) > int(p.get('thr', 10))
        b1 = np.abs(np.diff(q, axis=1)) > int(p.get('thr', 10))
        e = np.zeros(q.shape, np.uint8)
        e[:-1, :] = b0
        e[:, :-1] = np.maximum(e[:, :-1], b1)
        e = e * 255
        e = cv2.dilate(e, np.ones((edge_w, edge_w), np.uint8))
        if p.get('despeckle', True):
            e = cv2.morphologyEx(e, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        arr = np.asarray(img, np.float32)
        ink = np.array(_c(p.get('ink_color'), COLORS['墨']), np.float32)
        m = (e[..., None] / 255.0) * float(p.get('ink_alpha', .85))
        arr = arr * (1 - m) + ink[None, None, :] * m
        img = Image.fromarray(np.clip(arr, 0, 255).astype('uint8'))
    if float(p.get('flat_bg', 0) or 0) > 0:
        # 把占面积最大的那块（通常是天/地）整片换成一支纯色，画面立刻安静下来
        f = _c(p.get('field'), COLORS['暖白'])
        arr = np.asarray(img.convert('RGB'), np.float32)
        qq = img.quantize(colors=levels, method=Image.MEDIANCUT)
        q = np.asarray(qq, np.uint8)
        counts = np.bincount(q.reshape(-1), minlength=256)
        big = int(np.argmax(counts[1:])) + 1
        m = (q == big)[..., None].astype(np.float32) * float(p['flat_bg'])
        arr = arr * (1 - m) + np.array(f, np.float32)[None, None, :] * m
        img = Image.fromarray(np.clip(arr, 0, 255).astype('uint8'))
    return grain(img, float(p.get('grain', .4)), seed=p.get('seed', 7))


def src_rect(src_size, w, h, cx=.5, cy=.5, zoom=1.0):
    """fx.cut 实际吃到的那块【原图】范围，归一化坐标。

    为什么要有它：cut() 里 cx/cy 会被用两次（先按目标比例裁、再按 zoom 缩），
    手算取景框十次九次错，所以这里把同样的两步照抄一遍，只用来换算，不用来猜。
    """
    w0, h0 = src_size
    r = w / h
    if w0 / h0 > r:
        cw0, ch0 = h0 * r, h0
    else:
        cw0, ch0 = w0, w0 / r
    x0 = (w0 - cw0) * cx
    y0 = (h0 - ch0) * cy
    cw, ch = cw0 / zoom, ch0 / zoom
    x = x0 + (cw0 - cw) * cx
    y = y0 + (ch0 - ch) * cy
    return (x / w0, y / h0, (x + cw) / w0, (y + ch) / h0)


# ---------- 10 · 三段：一条远景 + 两条近景，竖着码起来 ----------
def band_stack(src, p, stats=None):
    """几条横带竖着排，带子之间留纸；可选把某一条的来源框画到另一条上（定位框）。

    「全景 + 局部」这类题材用它：上面一条是整张全景、下面一条是放大后的局部，
    全景上那个墨框告诉人局部在哪儿——读的人不用猜，也不压任何文字。
    """
    im = fx.load(src, raw=p.get('raw', False))
    size = im.size
    inset = int(W * float(p.get('inset', .055)))
    bw = W - inset * 2
    hs = ([int(H * v) for v in p['heights']] if p.get('heights')
          else [int(H * .30), int(H * .245), int(H * .245)])
    gap = int(H * float(p.get('gap', .045)))
    total = sum(hs) + gap * (len(hs) - 1)
    top0 = int((H - total) / 2)
    base = fx.cut(im, W, H, .5, .5, 1.0, raw=p.get('raw', False))
    field = _c(p.get('field')) if p.get('field') else field_color(base, p.get('field_from', 'light'))
    canvas = flat_field(field, seed=p.get('seed', 7)).convert('RGBA')
    seg = p.get('cx', .5)
    bands = p.get('bands') or [
        {'cy': .55, 'zoom': 1.0, 'dx': 0.0},
        {'cy': .55, 'zoom': 2.2, 'dx': -.16},
        {'cy': .55, 'zoom': 2.4, 'dx': .18},
    ]
    y = top0
    d = ImageDraw.Draw(canvas)
    placed = []
    for bh, bp in zip(hs, bands):
        cx = bp.get('cx')
        if cx is None:
            cx = min(.97, max(.03, seg + float(bp.get('dx', 0.0))))
        bcy = bp.get('cy', p.get('cy', .5))
        bz = float(bp.get('zoom', 1.0))
        strip = fx.cut(im, bw, bh, cx, bcy, bz, raw=p.get('raw', False))
        canvas.paste(strip, (inset, y))
        placed.append((y, bh, src_rect(size, bw, bh, cx, bcy, bz)))
        if p.get('rule', True):
            rc = _c(p.get('rule_color'), field_color(strip, 'dark'))
            d.line([(inset, y - 3), (inset + bw, y - 3)], fill=rc + (150,), width=2)
        y += bh + gap
    if p.get('mark') is not None and p.get('mark_on') is not None:
        my, mh, mrect = placed[int(p['mark_on'])]
        _, _, srect = placed[int(p['mark'])]
        sw = mrect[2] - mrect[0]
        sh = mrect[3] - mrect[1]
        x0 = inset + (srect[0] - mrect[0]) / max(1e-6, sw) * bw
        x1 = inset + (srect[2] - mrect[0]) / max(1e-6, sw) * bw
        y0 = my + (srect[1] - mrect[1]) / max(1e-6, sh) * mh
        y1 = my + (srect[3] - mrect[1]) / max(1e-6, sh) * mh
        mc = _c(p.get('mark_color'), field_color(base, 'dark'))
        lay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        dd = ImageDraw.Draw(lay)
        dd.rectangle([x0, y0, x1, y1], outline=mc + (255,), width=int(p.get('mark_w', 7)))
        lay = lay.filter(ImageFilter.GaussianBlur(0.6))
        canvas.alpha_composite(lay)
    if p.get('tick', True):
        # 左边一条粗墨：让几条带子看起来是「排」出来的，不是随便贴的
        tc = _c(p.get('tick_color'), field_color(base, 'dark'))
        d.rectangle([int(W * .022), top0, int(W * .032), top0 + total], fill=tc + (255,))
    return grain(canvas.convert('RGB'), float(p.get('grain', .22)), seed=p.get('seed', 7))


# ---------- 分发 ----------
def split_field(src, p, stats=None):
    """纸地 + 照片 + 主色斜带 + 辅色块 + 强调条：一张版面里真的用到四种颜色。

    为什么非要有它：`shape_window` 只能画**一整块地**，所以构成主义／风格派／至上主义
    卡里写的「纸地／主／辅／强调」四色比例根本落不了地——红会铺到 47%，
    正好撞上构成主义自己写的死法「红黑对半像警示牌」（2026-11-12 实测）。

    版面（从左到右，`side='left'`）：
        照片（`photo_w`）｜主色斜带（`band_w`，上下各收 `slant`）｜右上辅色块 + 右下强调条 + 余下纸地
    所有宽度都是画布比例，`照片占比` 直接等于 `photo_w`，剩下的按卡的 `面积比` 分配。
    """
    st = stats if stats is not None else {}
    paper = _c(p.get('paper', '#EDE4D3'), (237, 228, 211))
    main = _c(p.get('main', '#C1272D'), (193, 39, 45))
    dark = _c(p.get('dark', '#1B1917'), (27, 25, 23))
    accent = _c(p.get('accent', '#C9A227'), (201, 162, 39))
    canvas = flat_field(paper, seed=p.get('seed', 7)).convert('RGBA')

    pw = int(W * float(p.get('photo_w', .66)))
    if str(p.get('side', 'left')) == 'right':
        canvas.paste(fx.cut(src, pw, H, p.get('cx', .5), p.get('cy', .45),
                            p.get('zoom', 1.0), raw=p.get('raw', True)).convert('RGBA'),
                     (W - pw, 0))
        x0 = 0
    else:
        canvas.paste(fx.cut(src, pw, H, p.get('cx', .5), p.get('cy', .45),
                            p.get('zoom', 1.0), raw=p.get('raw', True)).convert('RGBA'),
                     (0, 0))
        x0 = pw

    bw = int(W * float(p.get('band_w', .08)))
    slant = int(H * float(p.get('slant', .12)))
    d = ImageDraw.Draw(canvas, 'RGBA')
    # 主色斜带：照片与辅色块之间那一条，形状由上下两个斜角决定
    d.polygon([(x0, slant), (x0 + bw, 0), (x0 + bw, H), (x0, H - slant)], fill=main + (255,))

    rest_x = x0 + bw
    rest_w = max(1, W - rest_x)
    dark_h = int(H * float(p.get('dark_h', .25)))
    d.polygon([(rest_x, 0), (W, 0), (W, dark_h), (rest_x, dark_h - slant)],
              fill=dark + (255,))
    ac_h = int(H * float(p.get('accent_h', .08)))
    d.rectangle([rest_x, H - ac_h, W, H], fill=accent + (255,))

    st['areas'] = {'photo': round(pw / W, 3), 'band': round(bw / W, 3),
                   'dark': round(rest_w / W * float(p.get('dark_h', .25)), 3),
                   'accent': round(rest_w / W * float(p.get('accent_h', .08)), 3)}
    return grain(canvas.convert('RGB'), float(p.get('grain', .18)), seed=p.get('seed', 7))


def tilt_field(src, p, stats=None):
    """照片斜置，色块与照片共边：一条轴线统领全版。

    和 `split_field` 的区别是骨子里的：
        split_field  照片方方正正摆在左边，右边贴三条色带 —— 颜色借来了，构法没借来。
        tilt_field   照片整体斜 `deg` 度，切出画面的角；主色带沿它的一条边、平行地长出去；
                     底部一条水平黑条压住画面。**斜的不是色块，是照片本身。**

    构成主义的「构成」就在这句：版面只有一条轴，所有元素都得服从它。
    照片不服从（正着摆），那条轴就只存在于装饰里，也就是徒有其表。
    """
    st = stats if stats is not None else {}
    paper = _c(p.get('paper', '#EDE4D3'), (237, 228, 211))
    main = _c(p.get('main', '#C1272D'), (193, 39, 45))
    dark = _c(p.get('dark', '#1B1917'), (27, 25, 23))
    accent = _c(p.get('accent'), None)

    deg = float(p.get('deg', -8.0))
    th = math.radians(deg)
    ux, uy = math.cos(th), math.sin(th)          # 照片宽边的方向
    vx, vy = -math.sin(th), math.cos(th)         # 照片高边的方向

    cx, cy = W * float(p.get('cx', .46)), H * float(p.get('cy', .47))
    a = W * float(p.get('photo_w', .78)) / 2
    b = H * float(p.get('photo_h', .74)) / 2

    # 先按正矩形裁好，再整层旋转同一个角度——这样照片边缘和后面画的色块严格共线
    pw, ph = int(a * 2), int(b * 2)
    shot = fx.cut(src, pw, ph, p.get('cx_photo', .5), p.get('cy_photo', .46),
                  p.get('zoom', 1.0), raw=p.get('raw', True)).convert('RGBA')
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    layer.paste(shot, (int(cx - a), int(cy - b)))
    layer = layer.rotate(deg, center=(cx, cy), resample=Image.BICUBIC)

    canvas = flat_field(paper, seed=p.get('seed', 7)).convert('RGBA')
    canvas.alpha_composite(layer)

    d = ImageDraw.Draw(canvas, 'RGBA')
    # 主色带：沿照片右边缘平行长出去
    gap = W * float(p.get('gap', .012))
    bw = W * float(p.get('band', .055))
    e1 = (cx + a * ux - b * vx, cy + a * uy - b * vy)
    e2 = (cx + a * ux + b * vx, cy + a * uy + b * vy)
    off = lambda t: (ux * t, uy * t)
    g = off(gap)
    band = [(e1[0] + g[0], e1[1] + g[1]), (e2[0] + g[0], e2[1] + g[1]),
            (e2[0] + g[0] + ux * bw, e2[1] + g[1] + uy * bw),
            (e1[0] + g[0] + ux * bw, e1[1] + g[1] + uy * bw)]
    d.polygon(band, fill=main + (255,))

    # 水平黑条：和斜轴成对比，把画面压住（横与斜并置才有张力）
    if p.get('bar', True):
        bh = H * float(p.get('bar_h', .10))
        d.rectangle([0, H - bh, W, H], fill=dark + (255,))
        if accent:
            d.rectangle([0, H - bh, W * float(p.get('accent_w', .18)), H], fill=accent + (255,))

    st['axis'] = {'deg': deg, 'band': round(bw / W, 3), 'photo_w': round(2 * a / W, 3)}
    return grain(canvas.convert('RGB'), float(p.get('grain', .18)), seed=p.get('seed', 7))


# ---------- 腾讯美工层：8° 真斜体 + 切角 + 一处品牌色 ----------
# 规格与出处见 references/tencent-visual.md。
# 这里最要紧的一件事：**用斜切(shear)，不用旋转(rotate)**。
# 腾讯字体 TTTGB-Medium 是「中文真斜体」——字形被水平错切，横笔仍水平；
# rotate 会把横笔一起转斜，那是构成主义 tilt_field 干的事，不是腾讯字体。
# 把字形的构造法则搬到照片边界上，才叫化用；摆正照片旁边画条蓝线，叫贴牌。

# 四级文本灰（TDesign 浅色模式：黑 90/60/40/26% 叠在 #EDEEF2 上）
TX_GRAYS_LIGHT = ('#1B1D21', '#5F6063', '#8E8F92', '#AFB0B3')
# 深色模式：白 90/55/35/22% 叠在 #1A2030 上
TX_GRAYS_DARK = ('#E8E8EC', '#9A9CA6', '#6E727E', '#505560')


def tx_grid(W, cols=12, gutter=48, margin=64):
    """12 栅格 / 16px 槽宽，纸面按 3 倍换算成 48px 槽宽。

    只返回栏边界，**不画一根线**（TDesign 层级靠背景、留白、描边，不靠网格）。
    返回 (lefts, col_w)：lefts 有 cols 个元素，第 i 栏是 [lefts[i], lefts[i]+col_w]。
    """
    cw = (W - 2 * margin - (cols - 1) * gutter) / cols
    return [margin + i * (cw + gutter) for i in range(cols)], cw


def tx_shear(im, deg=8.0):
    """真斜体：以画面中线为轴做水平错切，上下边仍水平，左右边变斜。

    AFFINE 是反向映射 output(x,y)=input(a*x+b*y+c, d*x+e*y+f)。
    想让顶部右移 s·H/2、底部左移 s·H/2（居中倾斜），反解为
    X = x + s·y − s·H/2，即 (1, s, −s·H/2, 0, 1, 0)。
    """
    if not deg:
        return im
    s = math.tan(math.radians(float(deg)))
    h = im.height
    data = (1.0, s, -s * h / 2.0, 0.0, 1.0, 0.0)
    mode = getattr(getattr(Image, 'Transform', Image), 'AFFINE', Image.AFFINE)
    try:
        return im.transform(im.size, mode, data, resample=Image.BICUBIC,
                            fillcolor=(0, 0, 0, 0))
    except TypeError:      # 老 Pillow 不接受 fillcolor
        return im.transform(im.size, mode, data, resample=Image.BICUBIC)


def _tx_page(color, seed=7):
    """腾讯美工是屏幕感的干净平涂，不要海报那层纸纹颗粒。"""
    return flat_field(color, seed=seed, texture=0.05).convert('RGBA')


def _tx_cutcorner(size, box, cut, corner='tl', radius=18):
    """圆角容器 + 切角：切掉等腰直角三角，切的是照片边界本身，不是贴装饰三角。

    对应 TDesign「控件 3px／卡片 6px 圆角，避免大圆角」（纸面 ×3 换算成 18px）
    与腾讯字体「横笔两端、竖笔顶部切角」；游戏族用对角双切，对应切角按钮。
    先画圆角矩形，再用三角形从角上减掉——两类角同时成立，才像腾讯的容器，
    不是四个直角加一个缺口。

    **默认切左上，不是右上**：8° 斜切会让顶部整条右移 tan(8°)·H/2 ≈ 116px，
    右上角本来就在出血区里，再往右一推就完全出画了，切了也看不见
    （2026-11-13 首版试片实测：五张里切角一个都看不到）。
    左上角右移后进到画面内，才是真正能被看见的那一刀。
    """
    x0, y0, x1, y1 = [int(v) for v in box]
    c = int(min(x1 - x0, y1 - y0) * float(cut))
    m = Image.new('L', size, 0)
    ImageDraw.Draw(m).rounded_rectangle([x0, y0, x1, y1],
                                        radius=max(0, int(radius)), fill=255)
    if c > 0:
        cuts = Image.new('L', size, 255)
        cd = ImageDraw.Draw(cuts)
        which = ('tl', 'br') if corner in ('tlbr', 'trbl') else \
                (('tr',) if corner == 'tr' else ('tl',))
        for w in which:
            if w == 'tl':
                cd.polygon([(x0, y0), (x0 + c, y0), (x0, y0 + c)], fill=0)
            elif w == 'tr':
                cd.polygon([(x1, y0), (x1 - c, y0), (x1, y0 + c)], fill=0)
            elif w == 'br':
                cd.polygon([(x1, y1), (x1 - c, y1), (x1, y1 - c)], fill=0)
        m = Image.fromarray(np.minimum(np.asarray(m, np.uint8),
                                       np.asarray(cuts, np.uint8)))
    poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return m, poly


def _tx_ticks(canvas, p, grays, y, sep=False):
    """下沿刻度：不写一个字、不标数值，层级靠灰度不靠字号。

    企业族（sep=False）＝四级文本灰四段，落 TDesign 的黑 90/60/40/26%。
    游戏族（sep=True）＝**分离式长短两条**，落 HUD「血条与蓝条分离、次级信息
    只在下沿不占版心」。两族不能只靠换色温区分——那就是用户判过的「中间态」。
    """
    if not p.get('tick', True):
        return
    d = ImageDraw.Draw(canvas, 'RGBA')
    lefts, cw = tx_grid(W, int(p.get('grid', 12)), int(p.get('gutter', 48)),
                        int(p.get('margin', 64)))
    x0 = lefts[int(p.get('tick_col', 0))]
    span = (lefts[min(len(lefts) - 1, int(p.get('tick_to', 7)))] + cw) - x0
    h = max(3, int(W * float(p.get('tick_h', .006))))
    if sep:
        # 两条不等长、中间留断口；只用两档灰，不做四种字号
        for frac, g in ((.62, grays[0]), (.26, grays[2])):
            if frac == .26:
                x0 = x0 + span * .70
            d.rectangle([x0, y, x0 + span * frac, y + h], fill=_c(g) + (255,))
    else:
        seg = span / len(grays)
        for i, g in enumerate(grays):
            d.rectangle([x0 + i * seg, y, x0 + (i + 1) * seg - int(seg * .06), y + h],
                        fill=_c(g) + (255,))


def _tx_dot(canvas, p, color, lefts, cw):
    """唯一一处品牌色：未读状态点。直径 ≤ 画宽 2%，落在栅格交点上。"""
    if not p.get('dot', True):
        return
    r = max(3, int(W * float(p.get('dot', .019)) / 2))
    x = int(lefts[min(len(lefts) - 1, int(p.get('dot_col', 11)))] + cw / 2)
    y = int(H * float(p.get('dot_y', .955)))
    ImageDraw.Draw(canvas, 'RGBA').ellipse([x - r, y - r, x + r, y + r],
                                           fill=_c(color) + (255,))


def _tx_card(src, p, stats=None, hud=False):
    """企业族 tx_card / 游戏族 tx_hud 共用的那一块：照片自己斜、自己缺一角。

    版面从下到上只有三层：平涂页底 → 斜切且出血的「照片＋一圈白边」 → 极少量标记。
    涂黑照片区之后，剩下的只有一圈灰底、一个 24px 的点、一条四级灰刻度——
    单看几乎是空的，所以照片是版面本身，不是嵌进去的插图。
    """
    st = stats if stats is not None else {}
    dark = bool(hud)
    page = _c(p.get('page', '#1A2030' if dark else '#EDEEF2'))
    card = _c(p.get('card', '#2A3550' if dark else '#F7F8FA'))
    brand = _c(p.get('gold' if dark else 'blue', '#C8AA6E' if dark else '#0052D9'))
    grays = TX_GRAYS_DARK if dark else TX_GRAYS_LIGHT
    deg = float(p.get('deg', 8.0))
    cut = float(p.get('cut', .075))

    canvas = _tx_page(page, seed=p.get('seed', 7))
    lefts, cw = tx_grid(W, int(p.get('grid', 12)), int(p.get('gutter', 48)),
                        int(p.get('margin', 64)))
    # 默认出血到画外，不让人读出「一张被框起来的卡片」；
    # grid_fit=True（T02 十二栅格）才把照片左右边界真的落在第 2 / 第 11 栏上，
    # 否则「栅格」只是嘴上一句话，和满幅贴照片没区别。
    if p.get('grid_fit'):
        # 左边界贴到第一栏、上下出血：照片是被栅格切开的竖幅，不是四边留白
        # 摆在灰底上的一张卡片（首版四角页底都 95%，读起来就是杂志内页）。
        x0 = int(lefts[int(p.get('col_from', 0))])
        x1 = int(lefts[int(p.get('col_to', 10))] + cw)
    else:
        x0 = int(W * float(p.get('x0', -.035)))
        x1 = int(W * float(p.get('x1', 1.035)))
    y0 = int(H * float(p.get('y0', -.02 if p.get('grid_fit') else .075)))
    y1 = int(H * float(p.get('y1', 1.02 if p.get('grid_fit') else .925)))
    corner = p.get('corner_shape', 'tlbr' if dark else 'tl')
    outer, poly = _tx_cutcorner((W, H), (x0, y0, x1, y1), cut, corner=corner,
                                radius=int(p.get('radius', 18)))
    pad = int(W * float(p.get('pad', .010)))
    ibox = (x0 + pad, y0 + pad, x1 - pad, y1 - pad)
    inner = Image.new('L', (W, H), 0)
    ImageDraw.Draw(inner).rectangle(ibox, fill=255)
    imask = Image.fromarray(np.minimum(np.asarray(outer, np.uint8),
                                       np.asarray(inner, np.uint8)))

    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    layer.paste(Image.new('RGBA', (W, H), card + (255,)), (0, 0), outer)
    iw, ih = ibox[2] - ibox[0], ibox[3] - ibox[1]
    photo = fx.cut(src, iw, ih, p.get('cx', .5), p.get('cy', .46),
                   p.get('zoom', 1.0), raw=p.get('raw', True)).convert('RGBA')
    layer.paste(photo, (ibox[0], ibox[1]), imask.crop(ibox))
    if dark:
        # 鎏金沿照片**上沿**共边画一道，画在 layer 里、和照片一起被斜切。
        # 为什么是上沿不是右斜边：真斜体 shear 保持横笔水平、只让竖笔斜，
        # 右斜边会被 tan(8°)·H/2 ≈ 116px 的位移推出画外，追它只会画出一截断线；
        # 上沿斜切后仍水平且整条都在画面里，才是腾讯字体里那根「横笔」。
        # 位置落在白边（y0..ibox[1]）里，绝不能压到照片像素——零修图口径。
        gw = max(2, int(W * float(p.get('gold_w', .006))))
        band = Image.new('L', (W, H), 0)
        ImageDraw.Draw(band).rectangle([ibox[0], ibox[1] - gw, ibox[2], ibox[1]], fill=255)
        gmask = Image.fromarray(np.minimum(np.asarray(outer, np.uint8),
                                           np.asarray(band, np.uint8)))
        layer.paste(Image.new('RGBA', (W, H), brand + (255,)), (0, 0), gmask)
    layer = tx_shear(layer, deg)
    canvas.alpha_composite(layer)

    if not dark:
        _tx_dot(canvas, p, p.get('blue', '#0052D9'), lefts, cw)
    _tx_ticks(canvas, p, grays, int(H * float(p.get('tick_y', .965))), sep=dark)

    st['tx'] = {'deg': deg, 'cut': cut, 'grid': int(p.get('grid', 12)),
                'grid_fit': bool(p.get('grid_fit')), 'corner': corner,
                'mode': 'hud' if dark else 'card',
                'photo_frac': round((iw * ih) / (W * H), 3)}
    return grain(canvas.convert('RGB'), float(p.get('grain', .04)),
                 seed=p.get('seed', 7))


def tx_card(src, p, stats=None):
    """T01/T02 企业族：浅灰页底、一圈冷白容器、8° 真斜切角、一点腾讯蓝、四级灰刻度。"""
    return _tx_card(src, p, stats, hud=False)


def tx_hud(src, p, stats=None):
    """T04 游戏族：暗靛页底、8° 斜切角、一道鎏金沿斜边共边、分段刻度、版心干净。"""
    return _tx_card(src, p, stats, hud=True)


def tx_dot(src, p, stats=None):
    """T03/T05 色彩关系卡：照片满幅不斜，整幅只有一处品牌色（点或一道细边）。

    这两张卡取的是「唯一一处／只勾一道」这个色彩关系，不额外取几何动作——
    8° 是 T01/T04 那两张卡的事，混进来就是取了第二样。
    """
    st = stats if stats is not None else {}
    dark = str(p.get('family', '')).strip() == '游戏美工'
    page = _c(p.get('page', '#161C28' if dark else '#F2F4F3'))
    brand = _c(p.get('dot_color', '#C8AA6E' if dark else '#07C160'))
    canvas = _tx_page(page, seed=p.get('seed', 7))
    lefts, cw = tx_grid(W, int(p.get('grid', 12)), int(p.get('gutter', 48)),
                        int(p.get('margin', 64)))
    # edge 模式（T05 鎏金·暗靛）要把上方留成一整片暗靛，
    # 不然「只勾一道鎏金、上方留白」这句卡面话就是假的。
    _edge = bool(p.get('edge'))
    pw = int(W * float(p.get('photo_w', .94)))
    ph = int(H * float(p.get('photo_h', .74 if _edge else .90)))
    px = int((W - pw) / 2)
    py = int(H * float(p.get('photo_y', .16 if _edge else .045)))
    photo = fx.cut(src, pw, ph, p.get('cx', .5), p.get('cy', .46),
                   p.get('zoom', 1.0), raw=p.get('raw', True))
    canvas.paste(photo.convert('RGBA'), (px, py))

    if p.get('edge'):
        # 一道细边沿照片上沿共边：鎏金不铺满，只勾一道
        w = max(2, int(W * float(p.get('edge_w', .005))))
        ImageDraw.Draw(canvas, 'RGBA').rectangle(
            [px, py - w, px + pw, py], fill=brand + (255,))
        _tx_ticks(canvas, p, TX_GRAYS_DARK, int(H * float(p.get('tick_y', .965))),
                  sep=True)
    else:
        _tx_dot(canvas, p, p.get('dot_color', '#07C160'), lefts, cw)
    st['tx'] = {'deg': 0, 'grid': int(p.get('grid', 12)), 'mode': 'dot',
                'photo_frac': round((pw * ph) / (W * H), 3)}
    return grain(canvas.convert('RGB'), float(p.get('grain', .04)),
                 seed=p.get('seed', 7))


# ---------------------------------------------------------------------------
# 米哈游 / 原神美工层
#
# 与腾讯层的分界：腾讯借的是字体（8° shear + 切角），米哈游借的是
# ①立绘压轴（改照片取景尺度）②颜色即信息（七元素语义色）③光柱切缝（照片被切开）。
# 这层一律不斜切、不做 HUD 长短条、不画整圈边框。
#
# 零修图比腾讯层再严一步：颗粒只由 flat_field 画在纸地上，照片 paste 覆盖后
# **不再对整幅跑 grain**——照片区逐像素等于 fx.cut 的输出。
# ---------------------------------------------------------------------------

MH_ELEMENTS = {
    '#EC4923': '火', '#498FCC': '水', '#359697': '风', '#6957C2': '雷',
    '#66AD16': '草', '#35AACC': '冰', '#CC9046': '岩',
}


def _mh_page(color, seed=7):
    """屏幕感的干净平涂；颗粒只属于纸地，不属于照片。"""
    return flat_field(color, seed=seed, texture=0.05).convert('RGBA')


def _mh_band(canvas, p, page_color, band_h):
    """照片下沿之外的那条窄带：照片 paste 在 [0, H-band_h)，带里的绘制不碰照片。"""
    y0 = H - band_h
    d = ImageDraw.Draw(canvas, 'RGBA')
    d.rectangle([0, y0, W, H], fill=_c(page_color) + (255,))
    return d, y0


def mh_portrait(src, p, stats=None):
    """M01 立绘·出血：把师傅放大到立绘尺度，UI 退到一条 5.5% 的窄带。

    原神角色详情／加载界面里，立绘是主体、字远小于人；这里改的是**取景与尺度**，
    不是在照片旁边加装饰。涂黑照片后只剩一条细线一点金，撑不起一页。
    """
    st = stats if stats is not None else {}
    page = p.get('page', '#E3E2DD')
    gold = _c(p.get('gold', '#DCA454'))
    ink = _c(p.get('ink', '#222B3A'))
    band_h = int(H * float(p.get('band_h', .055)))
    # 下限 1.25 是「比常规取景明显大」，不是死守一个数字：
    # 实测 1.55 会把师傅的头直接推出画面（2026-11-13 #9 五档 cx 全切头），
    # 立绘压轴的判据是「人占画高七成且头肩完整」，不是「zoom 越大越像立绘」。
    # cx/cy 逐帧按人物位置取景（取景参数不在六帧几何零变化清单里）。
    zoom = float(p.get('zoom', 1.35))
    if zoom < 1.25:
        raise ValueError('M01 立绘式出血要求 zoom ≥ 1.25，不然人没到立绘尺度')

    canvas = _mh_page(_c(page), seed=p.get('seed', 7))
    ph = H - band_h
    # 默认取景是 #9 实测出来的 (zoom 1.35, cx .70, cy .28)；
    # 换一批照片要逐帧调 cx/cy，判据是头肩完整，不是照抄这三个数。
    photo = fx.cut(src, W, ph, p.get('cx', .70), p.get('cy', .28),
                   zoom, raw=p.get('raw', True)).convert('RGBA')
    canvas.alpha_composite(photo, (0, 0))

    _, y0 = _mh_band(canvas, p, page, band_h)
    d = ImageDraw.Draw(canvas, 'RGBA')
    m = int(W * float(p.get('margin', .055)))
    ly = y0 + band_h // 2
    lw = max(2, int(W * float(p.get('line_w', .002))))
    # 一条功能性细线（原神的分割线），不是整圈边框
    d.rectangle([m, ly, W - m - int(W * .04), ly + lw], fill=ink + (150,))
    # 唯一一处强调色：五星金，直径 ≤ 画宽 2%
    r = max(3, int(W * float(p.get('dot', .019)) / 2))
    cx = W - m - r
    d.ellipse([cx - r, ly - r, cx + r, ly + r], fill=gold + (255,))
    label = (p.get('label') or '').strip()
    if label:
        size = min(16, int(p.get('label_size', 14)))
        d.text((m, ly + 8), label, font=fx._font(size, bold=False), fill=ink + (255,))

    st['mh'] = {'mode': 'portrait', 'zoom': zoom, 'band_h': band_h,
                'photo_frac': round((W * ph) / (W * H), 3),
                'label_size': min(16, int(p.get('label_size', 14))) if label else 0}
    return canvas.convert('RGB')


def mh_wish(src, p, stats=None):
    """M02 祈愿·斜缝：同一张现场被一道略斜的光缝切成两半。

    缝是**挖掉照片**露出的纸地，金线与星点用缝蒙版夹住，绝不叠到照片像素上。
    这是「照片自己服从轴」，不是把一条装饰线贴在照片上（split_field 的死法）。
    斜的是切缝，不是整幅 shear——8° 斜切是腾讯字体，不属于这一层。

    缝内纸地用暖亮弹窗 #E3E2DD，不用冷暗弹窗 #3F4555：2026-11-13 六帧目检里，
    暗缝＋金线在户外现场被读成「本来就有一根金属杆／竹竿」（照片里真有耙杆斜穿），
    装置塌成现场实物。亮缝在绿化照片里没有对应物件，才读作版面把照片切开。
    #E3E2DD 同样是拾色器实测规格，且规格写明「亮色只在重要、特殊界面用」——
    正对祈愿光柱这一次出现，不是随手挑的亮色。金线保留五星金 #DCA454，
    在亮底上 5px 会淡到看不见（实测），9px 才立得住又不像贴金胶带。
    """
    st = stats if stats is not None else {}
    page = p.get('page', '#E3E2DD')
    gold = _c(p.get('gold', '#DCA454'))
    star = _c(p.get('star', '#222B3A'))
    # 首版 .52→.46 / 1.8% 实测读起来是「照片上一道竖直划痕」，不是光柱：
    # 斜率只有 74px、缝只有 22px。改成 .60→.40（248px 位移）/ 3.0% 画幅后，
    # 照片才真的被一道斜着的光缝切开。仍留 1% 余量，不越过 4% 的杂志中缝线。
    top = W * float(p.get('seam_top', .60))
    bottom = W * float(p.get('seam_bottom', .40))
    sw = max(6, int(W * float(p.get('seam_w', .030))))

    canvas = _mh_page(_c(page), seed=p.get('seed', 7))
    seam = Image.new('L', (W, H), 0)
    ImageDraw.Draw(seam).polygon(
        [(top - sw / 2, -2), (top + sw / 2, -2),
         (bottom + sw / 2, H + 2), (bottom - sw / 2, H + 2)], fill=255)
    photo_mask = Image.fromarray((255 - np.asarray(seam, np.uint8)).astype('uint8'))
    photo = fx.cut(src, W, H, p.get('cx', .5), p.get('cy', .46),
                   p.get('zoom', 1.0), raw=p.get('raw', True)).convert('RGBA')
    canvas.paste(photo, (0, 0), photo_mask)

    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, 'RGBA')
    gw = max(2, int(p.get('gold_w', 9)))
    d.line([(top, 0), (bottom, H)], fill=gold + (255,), width=gw)
    # 神之眼星型在纸面上只许剩极小的星点，不画成图标
    for frac in (.18, .38, .62, .82):
        cy = int(H * frac)
        cx = int(top + (bottom - top) * frac)
        rr = max(2, int(p.get('star_r', 7)))
        d.polygon([(cx, cy - rr), (cx + rr, cy), (cx, cy + rr), (cx - rr, cy)],
                  fill=star + (230,))
    alpha = Image.fromarray(np.minimum(np.asarray(layer.split()[3], np.uint8),
                                       np.asarray(seam, np.uint8)))
    layer.putalpha(alpha)
    canvas.alpha_composite(layer)

    st['mh'] = {'mode': 'wish', 'seam_top': round(top / W, 3),
                'seam_bottom': round(bottom / W, 3), 'seam_w': sw,
                'photo_frac': round(1 - sw / W, 3)}
    return canvas.convert('RGB')


def _mh_diamond(d, cx, cy, r, color):
    d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)],
              fill=_c(color) + (255,))


def mh_element(src, p, stats=None):
    """M03 元素·一帧一码：颜色即信息，色由该帧现场看得见的实物定。

    一帧只一色，只出现在底部窄带里的一个 14px 菱形与一条 3px 线上；
    不铺底、不渐变、不画元素图标、不写元素名。
    """
    st = stats if stats is not None else {}
    page = p.get('page', '#E3E2DD')
    elem = str(p.get('element', '#CC9046')).strip().upper()
    if elem not in MH_ELEMENTS:
        raise ValueError(f'M03 的元素色 {elem} 不在七元素闭集 {sorted(MH_ELEMENTS)}')
    ink = _c(p.get('ink', '#222B3A'))
    band_h = int(H * float(p.get('band_h', .05)))

    canvas = _mh_page(_c(page), seed=p.get('seed', 7))
    ph = H - band_h
    photo = fx.cut(src, W, ph, p.get('cx', .5), p.get('cy', .46),
                   p.get('zoom', 1.0), raw=p.get('raw', True)).convert('RGBA')
    canvas.alpha_composite(photo, (0, 0))
    _, y0 = _mh_band(canvas, p, page, band_h)

    d = ImageDraw.Draw(canvas, 'RGBA')
    m = int(W * float(p.get('margin', .055)))
    cy = y0 + band_h // 2
    lw = max(2, int(p.get('line_w', 3)))
    # 功能性灰线，末端一小段换成元素色：色是编码，不是装饰
    d.rectangle([m + 34, cy, W - m, cy + 2], fill=ink + (110,))
    d.rectangle([m + 34, cy, m + 34 + int(W * .18), cy + lw], fill=_c(elem) + (255,))
    _mh_diamond(d, m + 12, cy, 7, elem)

    st['mh'] = {'mode': 'element', 'element': elem,
                'name': MH_ELEMENTS[elem], 'band_h': band_h,
                'photo_frac': round(ph / H, 3)}
    return canvas.convert('RGB')


def mh_cosmos(src, p, stats=None):
    """M04 星域·极细线：深海军蓝 + 一条白线 + 一小段蓝紫渐变。

    HoYoverse 的「宇宙渐变」只留 ≤12% 画宽的一小段，绝不铺满、不画完整圆环
    （画完整环就是贴 logo）。照片三边出血，涂黑后只剩底边一条线。
    """
    st = stats if stats is not None else {}
    page = p.get('page', '#1B2233')
    c1 = _c(p.get('grad_from', '#7BB1FF'))
    c2 = _c(p.get('grad_to', '#B14AED'))
    white = _c(p.get('line', '#E8E3D7'))
    band_h = int(H * float(p.get('band_h', .06)))

    canvas = _mh_page(_c(page), seed=p.get('seed', 7))
    ph = H - band_h
    photo = fx.cut(src, W, ph, p.get('cx', .5), p.get('cy', .46),
                   p.get('zoom', 1.0), raw=p.get('raw', True)).convert('RGBA')
    canvas.alpha_composite(photo, (0, 0))
    _, y0 = _mh_band(canvas, p, page, band_h)

    d = ImageDraw.Draw(canvas, 'RGBA')
    m = int(W * float(p.get('margin', .055)))
    ly = y0 + band_h // 2
    lw = max(2, int(p.get('hairline', 2)))
    d.rectangle([m, ly, W - m, ly + lw], fill=white + (190,))
    sx = int(W * float(p.get('grad_x', .10)))
    span = min(int(W * float(p.get('gradient_span', .12))), W - m - sx)
    for i in range(max(1, span)):
        t = i / max(1, span - 1)
        col = tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))
        d.line([(sx + i, ly - 1), (sx + i, ly + lw + 1)], fill=col + (255,))

    st['mh'] = {'mode': 'cosmos', 'band_h': band_h,
                'gradient_span': round(span / W, 3),
                'photo_frac': round(ph / H, 3)}
    return canvas.convert('RGB')


# ---------- 商业电影海报：上下黑边 + 片名 + 可回放调色 ----------
# 规格与出处见 references/cinema-poster.md。2026-11-13 用户认可 C2 粗宋片名。
CINEMA_TONE = {
    'wb_gain': .20, 'shoulder': .08, 'toe': .06, 'split': [6, -9],
    'contrast': 1.08, 'color': 1.06, 'vignette': .10,
    'grain': 1.5, 'sharpen': [1.0, 80, 4],
}


def _cinema_font(path, size):
    """片名字体：优先 spec 指定；否则按本机解析宋体；都没有才退回技能默认粗黑。"""
    cands = [path] if path else []
    p = fx.font_path('serif')
    if p:
        cands.append(p)
    for c in cands:
        if c and os.path.isfile(c):
            try:
                return ImageFont.truetype(c, int(size))
            except (OSError, ValueError):
                pass
    return fx._font(int(size), bold=True)


def cinema_grade(im, tone=None):
    """确定性调色：轻白平衡 → 压高光/抬暗部 → 青橙分离 → 对比饱和 → 暗角 → 颗粒 → 锐化。

    不调用任何生成模型；没有消除、扩展、换天、换主体。参数全部落 spec 可回放。
    不要直接套 fx.look('film')：实测天空死白、暗角过重、树冠橙红发脏。
    """
    t = dict(CINEMA_TONE)
    t.update(tone or {})
    out = fx.retouch(im, wb='auto', wb_gain=float(t['wb_gain']), exposure=0.0, curve=None)
    sh, toe = float(t['shoulder']), float(t['toe'])
    lut = []
    for v in range(256):
        x = v / 255.0
        x = x - sh * max(0.0, (x - 0.72) / 0.28) ** 2
        x = x + toe * (1 - x) * x * 2
        lut.append(int(round(max(0.0, min(1.0, x)) * 255)))
    out = out.point(lut * 3)
    out = fx._split(out, float(t['split'][0]), float(t['split'][1]))
    out = ImageEnhance.Contrast(out).enhance(float(t['contrast']))
    out = ImageEnhance.Color(out).enhance(float(t['color']))
    a = np.asarray(out, np.float32)
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    v = np.clip(1 - float(t['vignette']) * np.clip((r - 0.55) / 0.45, 0, 1) ** 2, 0, 1)
    out = Image.fromarray(np.clip(a * v[..., None], 0, 255).astype('uint8'))
    out = fx._grain(out, float(t['grain']), seed=int(t.get('seed', 7)))
    rad, pct, thr = t['sharpen']
    return out.filter(ImageFilter.UnsharpMask(radius=float(rad), percent=int(pct),
                                              threshold=int(thr)))


def cinema_poster(src, p, stats=None):
    """商业电影海报：照片压在上下黑边之间，片名、英文名、credit 全落在下黑边。

    照片区 73.5%，片名 106px 粗宋；所有字与金线都在照片矩形之外，绝不压像素。
    涂黑照片后只剩黑底＋片名——这是商业电影海报与投稿判据①的正面冲突，
    投稿前必须人判（见 references/cinema-poster.md）。
    """
    st = stats if stats is not None else {}
    page = _c(p.get('page', '#14120F'))
    cream = _c(p.get('cream', '#F3EBDC'))
    gold = _c(p.get('gold', '#C8AA6E'))
    grey = _c(p.get('grey', '#8A8478'))
    subcol = _c(p.get('sub_color', '#C4BCAC'))
    top = int(H * float(p.get('top', .040)))
    ph = int(H * float(p.get('photo_h', .735)))
    photo = fx.cut(src, W, ph, p.get('cx', .5), p.get('cy', .46),
                   p.get('zoom', 1.0), raw=True)
    photo = cinema_grade(photo, p.get('tone'))
    canvas = Image.new('RGB', (W, H), page)
    canvas.paste(photo, (0, top))
    d = ImageDraw.Draw(canvas)
    y0 = top + ph
    d.rectangle([0, y0, W, y0 + int(p.get('rule', 3))], fill=gold)

    def band(size, bold=False):
        return fx._font(int(size), bold=bold)

    def track(x, y, s, font, fill, gap=2, stroke=0):
        for ch in s:
            d.text((x, y), ch, font=font, fill=fill,
                   stroke_width=stroke, stroke_fill=fill)
            x += d.textlength(ch, font=font) + gap

    bh = H - y0
    track(48, top // 2 - 8, p.get('dept', '燕京理工学院 · 后勤资产处'), band(14), grey, 2)
    track(W - 116, top // 2 - 8, p.get('index', '01 / 06'), band(14), grey, 2)
    track(48, y0 + int(bh * .04), p.get('kicker', 'A  Y A N L I   A U T U M N   S T O R Y'),
          band(11), gold, 4)
    size = int(p.get('title_size', 106))
    gap = float(p.get('title_track', 18))
    track(44, y0 + int(bh * .10), p.get('title', '燕理的秋'),
          _cinema_font(p.get('title_font'), size), cream, gap,
          int(p.get('title_stroke', 2)))
    track(48, y0 + int(bh * .50), p.get('en', 'A U T U M N   I N   Y A N L I'),
          band(int(p.get('en_size', 21))), gold, float(p.get('en_track', 5)))
    d.text((48, y0 + int(bh * .61)), p.get('sub', ''), font=band(18), fill=subcol)
    d.rectangle([48, H - 66, W - 48, H - 64], fill=(52, 50, 45))
    track(48, H - 52, p.get('credit', '燕京理工学院 · 后勤资产处　秋　六帧　调色'),
          band(13), grey, 2)

    st['cinema'] = {'photo_frac': round(ph / H, 3),
                    'photo_box': [0, top, W, y0],
                    'title_px': size,
                    'title_track': gap,
                    'photo_h': round(ph / H, 4),
                    'tone': dict(CINEMA_TONE, **(p.get('tone') or {}))}
    return canvas


RECIPES = {
    'cinema_poster': cinema_poster,  # 商业电影海报（黑边＋片名＋可回放调色）
    'mh_portrait': mh_portrait,  # 米哈游·原神：立绘压轴（层级规则）
    'mh_wish': mh_wish,          # 米哈游·原神：祈愿光缝（几何动作）
    'mh_element': mh_element,    # 米哈游·原神：元素语义色（色彩关系）
    'mh_cosmos': mh_cosmos,      # 米哈游·品牌：星域极细线（色彩关系）
    'shape_window': shape_window,   # 形窗
    'split_field': split_field,     # 四色版面（纸地＋主色斜带＋辅色块＋强调条）
    'tilt_field': tilt_field,       # 照片斜置＋色块共边（构成主义真正要做的事）
    'tx_card': tx_card,             # 腾讯美工·企业族（8° 真斜切角＋一点蓝）
    'tx_hud': tx_hud,               # 腾讯美工·游戏族（暗靛＋一道鎏金）
    'tx_dot': tx_dot,               # 腾讯美工·色彩关系卡（一处品牌色，不斜）
    'horizon_field': horizon_field,  # 大留白
    'flat_pop': flat_pop,            # 抠图压色块
    'flat_plate': flat_plate,        # 一盘（多主体同地）
    'shape_duotone': shape_duotone,  # 双色调
    'halftone': halftone,            # 网点显影
    'poster_bands': poster_bands,    # 色阶平涂
    'riso': riso,                    # 套色错位
    'block_mosaic': block_mosaic,    # 方块重建
    'flatline': flatline,            # 平涂描边
    'band_stack': band_stack,        # 三段
}


def compose(src, recipe, params=None, out=None, stats=None):
    if recipe not in RECIPES:
        raise ValueError(f'未知海报手法：{recipe}（可用 {"/".join(RECIPES)}）')
    st = stats if stats is not None else {}
    im = RECIPES[recipe](src, params or {}, st)
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    if out:
        im.convert('RGB').save(out, quality=94)
    return im


def grid_probe(src, out=None, step=10, label=True):
    """带 10×10 坐标格的取景图：抠图 rect、窗口圆心这类参数只能这样读出来，不能算。"""
    im = fx.cut(src, W, H)
    d = ImageDraw.Draw(im)
    for i in range(1, step):
        x = W * i // step
        y = H * i // step
        d.line([(x, 0), (x, H)], fill=(255, 255, 255, 160), width=2)
        d.line([(0, y), (W, y)], fill=(255, 255, 255, 160), width=2)
    if label:
        f = fx._font(30)
        for i in range(step):
            for j in range(step):
                d.text((W * i // step + 6, H * j // step + 4), f'{i / step:.1f},{j / step:.1f}',
                       fill=(255, 255, 255), font=f)
    if out:
        im.save(out, quality=90)
    return im
