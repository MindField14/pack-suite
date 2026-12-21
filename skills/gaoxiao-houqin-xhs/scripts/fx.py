# -*- coding: utf-8 -*-
"""高校后勤小红书 · 图像手法库（产线 A：几何拼贴，只用原图，不生成新画面）

用法：
    from fx import render
    render(src_path, 'stamp', {'cx':0.5,'cy':0.42}, out_path)

多输出手法（roll / reveal）一次产出 6 屏，返回路径列表。
所有手法都基于同一张或几张真实原图，可复现、可审计。

upright / clean / sheet / pano 走 cvkit（OpenCV），它们会往 stats 里写 ok 与 reason：
这些原语在复杂背景上会"跑成功但结果很糟"，所以出包时会把不合格的原因打出来，别只看有没有报错。
"""
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageEnhance, ImageFilter
import math
import os
import random
import sys

W, H = 1242, 1656          # 小红书 3:4 推荐上限
PAPER = (247, 243, 236)
INK = (38, 34, 40, 255)
NO_HEAD = set('。，、；：？！）】》”’%℃')

# 字体按「本机可用」解析，不写死 Windows 盘符。
# 顺序 = Windows → macOS → Linux；可用环境变量 HOUQIN_FONT_* 覆盖，
# 便于在没有预装中文字体的机器上指定自己的字体文件。
FONT_CANDIDATES = {
    'bold': [
        'C:/Windows/Fonts/msyhbd.ttc', 'C:/Windows/Fonts/simhei.ttf',
        '/System/Library/Fonts/PingFang.ttc',
        '/System/Library/Fonts/STHeiti Medium.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
        '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    ],
    'regular': [
        'C:/Windows/Fonts/msyh.ttc', 'C:/Windows/Fonts/simsun.ttc',
        '/System/Library/Fonts/PingFang.ttc',
        '/System/Library/Fonts/STHeiti Light.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    ],
    'serif': [
        'C:/Windows/Fonts/STZHONGS.TTF', 'C:/Windows/Fonts/simsun.ttc',
        '/System/Library/Fonts/Songti.ttc',
        '/System/Library/Fonts/STSong.ttc',
        '/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc',
        '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf',
    ],
}
FONT_ENV = {'bold': 'HOUQIN_FONT_BOLD', 'regular': 'HOUQIN_FONT_REGULAR',
            'serif': 'HOUQIN_FONT_SERIF'}


def font_path(kind='bold'):
    """返回本机第一个真实存在的字体文件路径；一个都没有时返回 None。"""
    override = os.environ.get(FONT_ENV.get(kind, ''))
    if override and os.path.isfile(override):
        return override
    for p in FONT_CANDIDATES.get(kind, []):
        if os.path.isfile(p):
            return p
    return None


def load_font(size, kind='bold'):
    """取字体；全系统都没有中文字体时退到 Pillow 默认字（不崩，但中文会是方块）。"""
    p = font_path(kind)
    if p:
        try:
            return ImageFont.truetype(p, int(size))
        except (OSError, ValueError):
            pass
    return ImageFont.load_default()


def _font(size, bold=True):
    return load_font(size, 'bold' if bold else 'regular')


# ---------- 基础 ----------
HOUSE_GRADE = (1.10, 1.06, 1.03)   # 饱和 / 对比 / 亮度。这是「本技能的默认调色」，不是原片


def load(src, raw=False):
    """EXIF 转正 + 统一调色，保证一组内色温一致。

    raw=True 时只转正、不套预设——纪实、逆光、皮肤多的题材要这个。
    这条参数是 2026-10-25 补的：预设一直藏在 load 里、每张都过一遍，
    于是文案里写「没调色」就是假的（实测 #69 上它把树干烧成死黑、地面烧成橘色）。
    新组要在 spec 里显式写 raw（见 references/image-lines.md），闸门会对没表态的组报 WARN。
    """
    im = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
    if raw:
        return im
    im = ImageEnhance.Color(im).enhance(HOUSE_GRADE[0])
    im = ImageEnhance.Contrast(im).enhance(HOUSE_GRADE[1])
    return ImageEnhance.Brightness(im).enhance(HOUSE_GRADE[2])


def retouch(im, wb='auto', wb_gain=0.5, exposure=0.0, curve='soft', clahe=0.0):
    """修图：白平衡 → 曝光 → 曲线 → 局部对比。全部确定性，参数落进 spec 就能回放。

    为什么单独做成一步：之前唯一的"修图"是 load() 里那个写死的预设，
    等于用一个滤镜冒充了判断；而且每张都一样，逆光和平光吃同一剂药。
    wb='auto' 用灰度世界假设（整幅拉回中性），wb_gain 控制拉多少，0 就是不动；
    curve='soft' 只抬暗部、压一点高光，不动中间调。
    """
    out = im.convert('RGB')
    if wb == 'auto' and wb_gain > 0:
        import numpy as np
        a = np.asarray(out, dtype=np.float32)
        mean = a.reshape(-1, 3).mean(axis=0) + 1e-6
        target = mean.mean()
        gain = 1.0 + (target / mean - 1.0) * float(wb_gain)
        a = np.clip(a * gain[None, None, :], 0, 255)
        out = Image.fromarray(a.astype('uint8'))
    if exposure:
        out = ImageEnhance.Brightness(out).enhance(1.0 + float(exposure))
    if curve == 'soft':
        lut = []
        for v in range(256):
            t = v / 255.0
            t = t * 0.94 + 0.055 * (1 - t) * t * 4 * 0.5   # 抬暗部
            t = t - (t ** 5) * 0.10                         # 压高光
            lut.append(max(0, min(255, int(t * 255))))
        out = out.point(lut * 3)
    elif curve not in (None, 'none'):
        raise ValueError(f'curve 只支持 soft/none，给了 {curve!r}')
    if clahe:
        import cvkit
        out, _ = cvkit.grade(out, 0.0, float(clahe))
    return out


def crop_ratio(im, ratio, cx=0.5, cy=0.5):
    w, h = im.size
    if w / h > ratio:
        ch, cw = h, int(h * ratio)
    else:
        cw, ch = w, int(w / ratio)
    x = int((w - cw) * cx)
    y = int((h - ch) * cy)
    return im.crop((x, y, x + cw, y + ch))


def cut(src, w=W, h=H, cx=0.5, cy=0.5, zoom=1.0, raw=False):
    """裁成目标比例并缩到精确像素——坐标只有先归一到目标尺寸才对得上。也接受已打开的图。"""
    im = load(src, raw=raw) if isinstance(src, str) else src
    im = crop_ratio(im, w / h, cx, cy)
    if zoom != 1.0:
        cw, ch = int(im.width / zoom), int(im.height / zoom)
        x, y = int((im.width - cw) * cx), int((im.height - ch) * cy)
        im = im.crop((x, y, x + cw, y + ch))
    return im.resize((w, h), Image.LANCZOS)


def spot(src, cx=0.5, cy=0.5, zoom=3.0, w=W, h=H):
    """按【原图】相对坐标取局部并放大——二次裁切会偏移，所以不复用 cut。"""
    im = load(src)
    iw, ih = im.size
    rw = min(iw, (0.75 * ih) / zoom)
    rh = rw / 0.75
    x = max(0, min(iw - rw, cx * iw - rw / 2))
    y = max(0, min(ih - rh, cy * ih - rh / 2))
    return im.crop((int(x), int(y), int(x + rw), int(y + rh))).resize((w, h), Image.LANCZOS)


def paper_bg(tone=PAPER, seed=7):
    random.seed(seed)
    im = Image.new('RGB', (W, H), tone)
    d = ImageDraw.Draw(im)
    for _ in range(26000):
        v = random.randint(-14, 10)
        d.point((random.randrange(W), random.randrange(H)),
                fill=tuple(max(0, min(255, c + v)) for c in tone))
    return Image.blend(im, im.filter(ImageFilter.GaussianBlur(0.4)), 0.35)


# ---------- 看相（look）：把"风格"拆成能调准的四件事 ----------
# 2026-10-26 查了胶片模拟的做法（Dehancer / Retrofi / Film Simulator 的产品说明）与几份中文调色教程，
# 能落地的就这四样：**颗粒、halation（高光溢出的橙红光晕）、bloom（柔光）、边缘软化**，
# 再加印片曲线与分离色调。所谓"胶片感"不是套一个 LUT，是这几件事各给多少。
# 所以这里不做一堆滤镜，只做四个可解释的预设，每个参数都能说清在干什么。
LOOKS = {
    'doc': {    # 纪实：只压高光抬暗部，色相不动。后勤现场、人像多的组用它
        'name': '纪实',
        'curve': (0.94, 0.06, 0.10, 0.00),   # 暗部抬、肩部压、力度、无
        'split': (0, 0), 'grain': 0.0, 'halation': 0.0, 'bloom': 0.0, 'soft': 0.0,
    },
    'film': {   # 胶片：暖印片、高光橙红光晕、阴影偏青、细颗粒
        'name': '胶片',
        'curve': (0.96, 0.04, 0.18, 0.06),
        'split': (7, -5),                     # 阴影 +红? 负值=偏青蓝（见 _split 实现）
        'grain': 3.2, 'halation': 0.35, 'bloom': 0.22, 'soft': 0.25,
    },
    'jp': {     # 日系：整体偏青蓝、低对比亮调、肤色区补洋红、无暗角
        'name': '日系',
        'curve': (1.02, 0.08, 0.06, 0.10),
        'split': (-9, 4), 'grain': 2.0, 'halation': 0.18, 'bloom': 0.30, 'soft': 0.30,
    },
    'cold': {   # 冷暗：蓝冷暗调、高灰度、黄蓝对比
        'name': '冷暗',
        'curve': (0.86, 0.02, 0.26, 0.02),
        'split': (-12, 8), 'grain': 2.6, 'halation': 0.10, 'bloom': 0.12, 'soft': 0.20,
    },
}


def _tone_lut(curve, gamma=1.0):
    """印片曲线：暗部抬（toe）、肩部压（shoulder）、中间调不动太多。"""
    lift, shoulder, contrast, gamma_k = curve
    lut = []
    for v in range(256):
        t = (v / 255.0) ** gamma
        t = t * lift + (1 - lift) * (t ** 1.18)          # 暗部抬起
        t = t - (t ** 6) * shoulder                       # 高光滚降
        t = 0.5 + (t - 0.5) * (1.0 + contrast)            # 对比
        t = max(0.0, min(1.0, t))
        lut.append(int(round(t * 255)))
    return lut


def _split(im, warm, cool):
    """分离色调：亮部往暖、暗部往冷（warm/cool 为正＝暖/负＝冷，单位是通道偏移）。"""
    if warm == 0 and cool == 0:
        return im
    import numpy as np
    a = np.asarray(im, dtype=np.float32)
    l = a.mean(axis=2, keepdims=True) / 255.0
    hi, lo = l ** 2, (1 - l) ** 2
    out = a.copy()
    out[..., 0] += hi[..., 0] * warm + lo[..., 0] * (-cool) * 0.5
    out[..., 2] += lo[..., 0] * (-cool) + hi[..., 0] * (-warm) * 0.5
    return Image.fromarray(np.clip(out, 0, 255).astype('uint8'))


def _grain(im, amount, seed=7):
    """多倍频颗粒：胶片颗粒在中间调/暗部最明显，高光干净。"""
    if not amount:
        return im
    import numpy as np
    a = np.asarray(im, dtype=np.float32)
    rng = np.random.default_rng(seed)
    h, w = a.shape[:2]
    n = np.zeros((h, w), dtype=np.float32)
    for octave, weight in ((1, .6), (2, .3), (4, .1)):
        small = rng.normal(0, 1, (max(1, h // octave), max(1, w // octave)))
        up = np.asarray(Image.fromarray(((small - small.min()) / (np.ptp(small) + 1e-6) * 255)
                                        .astype('uint8')).resize((w, h), Image.BILINEAR), dtype=np.float32)
        n += (up / 255.0 - 0.5) * weight
    l = a.mean(axis=2) / 255.0
    weight = amount * (1.0 - l ** 2 * 0.8)          # 高光处几乎不加
    out = a + (n * weight)[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype('uint8'))


def _glow(im, halation=0.0, bloom=0.0, tint=(255, 118, 58)):
    """halation：高光溢出的橙红光晕；bloom：整体柔光。两者都只吃高光。"""
    if not halation and not bloom:
        return im
    import numpy as np
    a = np.asarray(im.convert('RGB'), dtype=np.float32)
    l = a.mean(axis=2)
    h, w = l.shape
    out = a
    if halation:
        mask = np.clip((l - 205) / 50, 0, 1)
        m = Image.fromarray((mask * 255).astype('uint8')).filter(
            ImageFilter.GaussianBlur(max(2, int(min(h, w) * 0.012))))
        mm = np.asarray(m, dtype=np.float32) / 255.0 * halation
        for i, c in enumerate(tint):
            out[..., i] = out[..., i] + mm * c * 0.55
    if bloom:
        mask = np.clip((l - 215) / 40, 0, 1)
        m = Image.fromarray((mask * 255).astype('uint8')).filter(
            ImageFilter.GaussianBlur(max(2, int(min(h, w) * 0.02))))
        mm = np.asarray(m, dtype=np.float32) / 255.0 * bloom
        out = out + mm[..., None] * 255.0 * 0.35
    return Image.fromarray(np.clip(out, 0, 255).astype('uint8'))


def look(im, name='doc', strength=1.0, grain=None, vignette=0.0, seed=7):
    """套一个「看相」。strength 0–1 与原图混合，粒度和暗角可单独覆盖。

    暗角默认 0：实测的调色教程里明确写了「晴天四周光足，不要加暗角」——
    多数预设一上来就压四角，那是把天气改成了另一种天气。
    """
    if name not in LOOKS:
        raise ValueError(f'没有这个看相：{name}（可选 {sorted(LOOKS)}）')
    p = LOOKS[name]
    out = im.convert('RGB').point(_tone_lut(p['curve']) * 3)
    out = _split(out, p['split'][0], p['split'][1])
    out = _glow(out, p['halation'], p['bloom'])
    if p['soft']:
        out = Image.blend(out, out.filter(ImageFilter.GaussianBlur(0.6)), p['soft'])
    g = p['grain'] if grain is None else grain
    out = _grain(out, g, seed)
    if vignette:
        import numpy as np
        a = np.asarray(out, dtype=np.float32)
        h, w = a.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w]
        r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
        v = np.clip(1 - vignette * np.clip((r - 0.55) / 0.45, 0, 1) ** 2, 0, 1)
        out = Image.fromarray(np.clip(a * v[..., None], 0, 255).astype('uint8'))
    if strength < 1.0:
        out = Image.blend(im.convert('RGB'), out, max(0.0, min(1.0, strength)))
    return out


def occlude(im, rects, how='blur', strength=0.6, keep=0.34, ring=False):
    """遮挡画面里不该出现的东西：车牌、配电柜铭牌、合同纸面、路人正脸。

    与 AI 消除的区别是**不假装那里本来没有东西**——糊掉/压暗是看得见的处理，
    观众知道这块被遮了；AI 抹除是把现场改成"当时没人"。红线要求不拍车牌与正脸，
    所以本技能默认走遮挡，不走抹除。rects 用归一化 [x0,y0,x1,y1]（对整张原图）。
    how：blur 高斯糊｜pixel 马赛克｜dark 压暗。
    强度按**框的短边**算而不是按图宽——一张 4080 宽的照片里 120px 的脸，
    按图宽缩放只会糊出 6px 半径，脸照样认得出来。
    """
    w, h = im.size
    out = im.convert('RGB')
    for i, r in enumerate(rects):
        x0, y0, x1, y1 = [int(round(v * s)) for v, s in zip(r, (w, h, w, h))]
        x0, x1 = max(0, min(w - 1, x0)), max(0, min(w, x1))
        y0, y1 = max(0, min(h - 1, y0)), max(0, min(h, y1))
        pw, ph = x1 - x0, y1 - y0
        if pw < 2 or ph < 2:
            raise ValueError(f'第 {i + 1} 个遮挡框退化成一个点：{r}（归一化坐标，宽高各要留出 2px）')
        patch = out.crop((x0, y0, x1, y1))
        s = max(2, int(float(strength) * min(pw, ph)))
        if how == 'blur':
            patch = patch.filter(ImageFilter.GaussianBlur(s))
        elif how == 'pixel':
            patch = (patch.resize((max(1, pw // s), max(1, ph // s)), Image.NEAREST)
                     .resize((pw, ph), Image.NEAREST))
        elif how == 'dark':
            patch = ImageEnhance.Brightness(patch).enhance(keep)
        else:
            raise ValueError(f'遮挡方式只支持 blur/pixel/dark，给了 {how!r}')
        out.paste(patch, (x0, y0))
        if ring:
            ImageDraw.Draw(out).rectangle([x0 - 1, y0 - 1, x1, y1], outline=(255, 255, 255), width=2)
    return out


def shadow(im, box, blur=18, alpha=70, dy=10):
    layer = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rectangle([box[0], box[1] + dy, box[2], box[3] + dy], fill=(60, 45, 30, alpha))
    im.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))
    return im


# ---------- 撕纸 / 胶带 ----------
def torn_edge(width, amp=26, seed=3, steps=170):
    """不规则撕纸轮廓：低频起伏 + 中频缺口 + 高频纤维，避免饼干模具式锯齿。"""
    random.seed(seed)
    phase = random.uniform(0, 6.28)
    bumps = [(random.uniform(1.5, 6.5), random.uniform(0, 6.28), random.uniform(0.25, 0.6)) for _ in range(5)]
    pts = []
    for i in range(steps + 1):
        t = i / steps
        low = math.sin(t * 3.3 + phase) * amp * 0.45
        mid = sum(a * math.sin(t * f * 6.28 + ph) for f, ph, a in bumps) * amp * 0.5
        fiber = random.uniform(-1, 1) * amp * 0.22
        if random.random() < 0.05:
            fiber += random.choice([-1, 1]) * amp * 0.5
        pts.append(low + mid + fiber)
    return pts


def torn_photo(im, y_split, seed=3, amp=46):
    w, h = im.size
    out = im.convert('RGBA')
    mask = Image.new('L', (w, h), 255)
    pts = torn_edge(w, amp, seed)
    poly = [(0, h)] + [(int(i / (len(pts) - 1) * w), int(y_split + o)) for i, o in enumerate(pts)] + [(w, h)]
    ImageDraw.Draw(mask).polygon(poly, fill=0)
    out.putalpha(mask)
    return out


def tape(im, cx, cy, w, h, angle, color=(255, 214, 120, 150), seed=1):
    """和纸胶带。矩形必须画在正坐标的小图层上再旋转——画在负坐标会被裁成 1/4。"""
    random.seed(seed)
    pad = int(h * 0.9)
    layer = Image.new('RGBA', (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x0, y0 = pad, pad
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=color)
    for i in range(w):
        x = x0 + i
        d.line([(x, y0), (x, y0 + random.randint(0, 8))], fill=(255, 255, 255, 70), width=2)
        d.line([(x, y0 + h), (x, y0 + h - random.randint(0, 8))], fill=(255, 255, 255, 70), width=2)
    for i in range(0, h, 3):
        y = y0 + i
        d.line([(x0, y), (x0 + random.randint(0, 7), y)], fill=(255, 255, 255, 60), width=2)
        d.line([(x0 + w, y), (x0 + w - random.randint(0, 7), y)], fill=(255, 255, 255, 60), width=2)
    layer = layer.rotate(angle, expand=True, resample=Image.BICUBIC)
    sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
    sh.paste(Image.new('RGBA', layer.size, (70, 55, 40, 60)), (0, 0), layer.split()[3])
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)),
                       (int(cx - layer.width / 2) + 4, int(cy - layer.height / 2) + 6))
    im.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))
    return im


def sticker(im, photo, box, radius=8, border=16):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    pm = Image.new('L', (w, h), 0)
    ImageDraw.Draw(pm).rounded_rectangle([0, 0, w - 1, h - 1], radius, fill=255)
    ph = photo.resize((w, h), Image.LANCZOS).convert('RGBA')
    ph.putalpha(pm)
    bm = Image.new('L', im.size, 0)
    ImageDraw.Draw(bm).rounded_rectangle([x0 - border, y0 - border, x1 + border, y1 + border],
                                         radius + border, fill=255)
    shadow(im, (x0 - border, y0 - border, x1 + border, y1 + border), blur=20, alpha=70, dy=12)
    im.paste(Image.new('RGBA', im.size, (255, 255, 255, 255)), (0, 0), bm)
    im.alpha_composite(ph, (x0, y0))
    return im


# ---------- 邮票 ----------
def stamp(im, photo, box, hole=33, gap=58, seed=5, pad=34):
    x0, y0, x1, y1 = box
    random.seed(seed)
    shadow(im, (x0 - pad, y0 - pad, x1 + pad, y1 + pad), blur=22, alpha=60, dy=12)
    d = ImageDraw.Draw(im)
    d.rectangle([x0 - pad, y0 - pad, x1 + pad, y1 + pad], fill=(255, 255, 255))
    im.paste(photo.resize((x1 - x0, y1 - y0), Image.LANCZOS), (x0, y0))
    d.rectangle([x0 - 12, y0 - 12, x1 + 12, y1 + 12], outline=(215, 205, 190), width=2)
    holes = Image.new('RGBA', im.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(holes)
    bx0, by0, bx1, by1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    for x in range(bx0, bx1 + 1, gap):
        for y in (by0, by1):
            hd.ellipse([x - hole, y - hole, x + hole, y + hole], fill=PAPER + (255,))
    for y in range(by0, by1 + 1, gap):
        for x in (bx0, bx1):
            hd.ellipse([x - hole, y - hole, x + hole, y + hole], fill=PAPER + (255,))
    im.alpha_composite(holes)
    return im


def postmark(im, cx, cy, r, seed=9):
    """邮戳：双圈 + 横线 + 波纹，纯几何无文字。"""
    random.seed(seed)
    layer = Image.new('RGBA', im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = (112, 100, 96, 150)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=7)
    d.ellipse([cx - r + 16, cy - r + 16, cx + r - 16, cy + r - 16], outline=col, width=3)
    for i in range(5):
        d.line([cx - r + 30, cy - 18 + i * 9, cx + r - 30, cy - 18 + i * 9], fill=col, width=3)
    for k in range(3):
        d.line([(cx + r + 14 + t * 3, cy - 30 + k * 26 + int(9 * math.sin(t / 5.0))) for t in range(46)],
               fill=col, width=4, joint='curve')
    im.alpha_composite(layer)
    return im


# ---------- 色卡 ----------
def palette_of(im, n=5):
    """先抢最饱和的一支再按面积补，否则整排都会是阴影灰。"""
    import colorsys
    q = im.resize((300, int(300 * im.height / im.width))).quantize(colors=n * 6, method=Image.MEDIANCUT)
    pal = q.getpalette()
    rgbs = [(c, tuple(pal[i * 3:i * 3 + 3])) for c, i in sorted(q.getcolors(), reverse=True)]

    def sv(rgb):
        return colorsys.rgb_to_hsv(*[x / 255 for x in rgb])[1] * colorsys.rgb_to_hsv(*[x / 255 for x in rgb])[2]
    picked = [max(rgbs, key=lambda t: sv(t[1]))[1]]
    for _, rgb in rgbs:
        if len(picked) >= n:
            break
        if all(sum(abs(a - b) for a, b in zip(rgb, p)) > 70 for p in picked):
            picked.append(rgb)
    while len(picked) < n:
        picked.append(picked[-1])
    return picked[:n]


# ---------- 手绘 ----------
def _resample(pts, step=2.6):
    out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
        out += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
    out.append(pts[-1])
    return out


def ink(im, pts, width, color=INK, wobble=1.8, seed=1, taper=0.35, grain=0.55, k=1.0):
    """变径圆点描边：起收笔细、中段粗，带手抖与笔锋颗粒。"""
    random.seed(seed)
    layer = Image.new('RGBA', im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = _resample(pts, 2.6 / k)
    wobble *= k
    n = len(pts)
    ph = random.uniform(0, 6.28)
    for i, (x, y) in enumerate(pts):
        t = i / max(1, n - 1)
        r = width * 0.5 * (1 - taper * abs(2 * t - 1) ** 1.6) * (1 + 0.13 * math.sin(t * 9.2 + ph)) * random.uniform(0.9, 1.1)
        jx, jy = x + random.uniform(-wobble, wobble), y + random.uniform(-wobble, wobble)
        d.ellipse([jx - r, jy - r, jx + r, jy + r], fill=color)
    if grain > 0:
        g = Image.new('RGBA', im.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(g)
        col = color[:3] + (int(255 * grain * 0.5),)
        for _ in range(int(len(pts) * 1.4)):
            x, y = pts[random.randrange(len(pts))]
            gd.point((x + random.uniform(-3, 3) * k, y + random.uniform(-3, 3) * k), fill=col)
        layer = Image.alpha_composite(layer, g)
    im.alpha_composite(layer)
    return im


def fold(im, axis='h', at=0.5, keep='top'):
    """沿一条画面里真实存在的线对折：一半原样，一半是它的镜像。"""
    w, h = im.size
    if axis == 'h':
        y = int(h * at)
        pc = im.crop((0, 0, w, y)) if keep == 'top' else im.crop((0, y, w, h))
        o = Image.new('RGB', (w, 2 * pc.height))
        if keep == 'top':
            o.paste(pc, (0, 0))
            o.paste(pc.transpose(Image.FLIP_TOP_BOTTOM), (0, pc.height))
        else:
            o.paste(pc.transpose(Image.FLIP_TOP_BOTTOM), (0, 0))
            o.paste(pc, (0, pc.height))
    else:
        x = int(w * at)
        pc = im.crop((0, 0, x, h)) if keep == 'left' else im.crop((x, 0, w, h))
        o = Image.new('RGB', (2 * pc.width, h))
        if keep == 'left':
            o.paste(pc, (0, 0))
            o.paste(pc.transpose(Image.FLIP_LEFT_RIGHT), (pc.width, 0))
        else:
            o.paste(pc.transpose(Image.FLIP_LEFT_RIGHT), (0, 0))
            o.paste(pc, (pc.width, 0))
    return o


def hand_rect_pts(x0, y0, x1, y1, step=26.0, seed=2, wob=0.012):
    """一圈手绘矩形（首尾闭合，交给 ink 画）。"""
    random.seed(seed)
    w, h = x1 - x0, y1 - y0
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    pts = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        n = max(2, int(math.hypot(bx - ax, by - ay) / step))
        for i in range(n):
            t = i / n
            jx, jy = random.uniform(-wob, wob), random.uniform(-wob, wob)
            pts.append((ax + (bx - ax) * t + w * jx, ay + (by - ay) * t + h * jy))
    pts.append(corners[-1])
    return pts


def crop_rect(iw, ih, cx, cy, zoom, ratio=0.75):
    """spot() 同一个算法，但只回矩形——答案图要按它标位置。"""
    rw = min(iw, (ratio * ih) / zoom)
    rh = rw / ratio
    x = max(0, min(iw - rw, cx * iw - rw / 2))
    y = max(0, min(ih - rh, cy * ih - rh / 2))
    return x / iw, y / ih, (x + rw) / iw, (y + rh) / ih


def cut_window(iw, ih, cx, cy, zoom=1.0, ratio=0.75):
    """cut() 实际取到的那块窗口，用原图归一化坐标表示。"""
    if iw / ih > ratio:
        ch, cw = ih, ih * ratio
    else:
        cw, ch = iw, iw / ratio
    x0, y0 = (iw - cw) * cx, (ih - ch) * cy
    if zoom != 1.0:
        cw2, ch2 = cw / zoom, ch / zoom
        x0, y0 = x0 + (cw - cw2) * cx, y0 + (ch - ch2) * cy
        cw, ch = cw2, ch2
    return x0 / iw, y0 / ih, (x0 + cw) / iw, (y0 + ch) / ih


def marked_full(src, points, cx=.5, cy=.5, zoom=1.0, seed=3):
    """满幅 3:4 底图 + 手绘框标出每处特写的位置。封面、地图、证据合成一张。"""
    im = cut(src, W, H, cx, cy, zoom).convert('RGBA')
    wx0, wy0, wx1, wy1 = cut_window(*load(src).size, cx, cy, zoom)
    for i, pt in enumerate(points):
        x0, y0, x1, y1 = crop_rect(*load(src).size, pt[0], pt[1], pt[2])
        u0, v0 = (x0 - wx0) / (wx1 - wx0), (y0 - wy0) / (wy1 - wy0)
        u1, v1 = (x1 - wx0) / (wx1 - wx0), (y1 - wy0) / (wy1 - wy0)
        if u1 < 0 or v1 < 0 or u0 > 1 or v0 > 1:
            raise ValueError(f'第{i + 1}个特写 ({pt[0]:.2f},{pt[1]:.2f}) 落在这张底图外面，框不出来')
        pts = hand_rect_pts(max(0, u0) * W, max(0, v0) * H, min(1, u1) * W, min(1, v1) * H,
                            seed=seed + i)
        ink(im, pts, 7, color=(255, 255, 255, 245), wobble=2.2, seed=seed + i,
            taper=0.12, grain=0.2)
        ink(im, pts, 4, color=(228, 120, 40, 250), wobble=1.6, seed=seed + i + 40,
            taper=0.12, grain=0.15)
    return im


def answer_sheet(src, points, pad=70, seed=3, gap=44, thumbs=True):
    """整张原图裱在纸上，手绘框标出前几张特写的位置；thumbs=True 时下方等距回贴那几张。"""
    im = load(src)
    c = paper_bg(seed=seed).convert('RGBA')
    ph = int((W - 2 * pad) * im.height / im.width)
    th = 270 if thumbs else 0
    gy = (H - (ph + (gap + th if thumbs else 0))) // 2
    pw, px, py = W - 2 * pad, pad, max(pad, gy)
    shadow(c, (px, py, px + pw, py + ph), blur=22, alpha=64, dy=12)
    c.paste(im.resize((pw, ph), Image.LANCZOS), (px, py))
    ImageDraw.Draw(c).rectangle([px - 4, py - 4, px + pw + 4, py + ph + 4],
                                outline=(214, 206, 194), width=3)
    for i, pt in enumerate(points):
        x0, y0, x1, y1 = crop_rect(im.width, im.height, pt[0], pt[1], pt[2])
        ink(c, hand_rect_pts(px + x0 * pw, py + y0 * ph, px + x1 * pw, py + y1 * ph,
                             seed=seed + i), 7, color=(255, 255, 255, 245),
            wobble=2.2, seed=seed + i, taper=0.12, grain=0.2)
        ink(c, hand_rect_pts(px + x0 * pw, py + y0 * ph, px + x1 * pw, py + y1 * ph,
                             seed=seed + i), 4, color=(228, 120, 40, 250),
            wobble=1.6, seed=seed + i + 40, taper=0.12, grain=0.15)
    if not thumbs:
        return c
    tw = int((pw - 4 * 22) / 5)
    ty = py + ph + gap
    for i, pt in enumerate(points):
        tc = spot(src, pt[0], pt[1], pt[2], w=tw, h=th)
        x = px + i * (tw + 22)
        shadow(c, (x, ty, x + tw, ty + th), blur=12, alpha=52, dy=6)
        c.paste(tc, (x, ty))
        ImageDraw.Draw(c).rectangle([x, ty, x + tw, ty + th], outline=(255, 255, 255, 235), width=3)
    return c


def loupe(src, fx=0.5, fy=0.5, r=250, zoom=2.2, pad=70, seed=6):
    """整张照片裱在纸上，一枚放大镜压在被放大的那个点上。全程信息可见，不藏。"""
    im = load(src)
    c = paper_bg(seed=seed).convert('RGBA')
    pw = W - 2 * pad
    ph = int(pw * im.height / im.width)
    px, py = pad, (H - ph) // 2
    shadow(c, (px, py, px + pw, py + ph), blur=24, alpha=66, dy=12)
    c.paste(im.resize((pw, ph), Image.LANCZOS), (px, py))
    ImageDraw.Draw(c).rectangle([px - 4, py - 4, px + pw + 4, py + ph + 4],
                                outline=(214, 206, 194), width=3)
    return magnifier(c, im.resize((pw, ph), Image.LANCZOS),
                     int(px + fx * pw), int(py + fy * ph), r, zoom, fx, fy)


def hand_ellipse_pts(cx, cy, rx, ry, seed=1, wob=0.05, n=34):
    random.seed(seed)
    return [(cx + math.cos(a) * rx * (1 + random.uniform(-wob, wob) + 0.03 * math.sin(a * 3)),
             cy + math.sin(a) * ry * (1 + random.uniform(-wob, wob) + 0.03 * math.sin(a * 3)))
            for a in [i / n * 2 * math.pi for i in range(n + 1)]]


def fill_blob(im, pts, color, seed=1, blur=0.6):
    random.seed(seed)
    layer = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).polygon([(x + random.uniform(-2, 2), y + random.uniform(-2, 2)) for x, y in pts], fill=color)
    im.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))
    return im


def hand_face(im, cx, cy, gap, r, mouth='smile', look=(0, 0), tilt=0.04, seed=1, k=1.0):
    random.seed(seed)
    dy = gap * tilt
    for kk, sx in enumerate((-1, 1)):
        ex, ey = cx + sx * gap, cy + (dy if kk else -dy)
        rr = r * (1 + random.uniform(-0.05, 0.05))
        pts = hand_ellipse_pts(ex, ey, rr, rr * 0.97, seed=seed + kk * 3, wob=0.04)
        fill_blob(im, pts, (252, 250, 246, 255), seed=seed + kk, blur=0.9 * k)
        ink(im, pts, max(4.0, rr * 0.115), wobble=1.4, seed=seed + kk * 7, taper=0.12, k=k)
        pr = rr * 0.40
        px = ex + look[0] * rr * 0.34 + random.uniform(-1.5, 1.5) * k
        py = ey + look[1] * rr * 0.34 + random.uniform(-1.5, 1.5) * k
        fill_blob(im, hand_ellipse_pts(px, py, pr, pr * 0.96, seed=seed + 11 + kk, wob=0.05),
                  INK, seed=seed + 5 + kk, blur=0.8 * k)
        hr = pr * 0.40
        ImageDraw.Draw(im, 'RGBA').ellipse([px - hr, py - hr * 1.75, px + hr, py - hr * 0.15], fill=(255, 255, 255, 235))
    mw = gap * 1.55
    my = cy + r * 1.3
    if mouth == 'smile':
        ink(im, [(cx - mw / 2 + mw * i / 25, my + math.sin(i / 25 * math.pi) * mw * 0.30) for i in range(26)],
            max(5.0, r * 0.16), wobble=1.5, seed=seed + 21, taper=0.6, k=k)
    else:
        pts = hand_ellipse_pts(cx, my + mw * 0.16, mw * 0.40, mw * 0.32, seed=seed + 31, wob=0.06, n=30)
        fill_blob(im, pts, (46, 30, 34, 255), seed=seed + 2, blur=1.0 * k)
        ink(im, pts, max(5.0, r * 0.15), wobble=1.6, seed=seed + 33, taper=0.10, k=k)
    for sx in (-1, 1):
        bx, by = cx + sx * (gap + r * 1.2), cy + r * 0.95
        for i in range(4):
            ink(im, [(bx - 12 + i * 7, by - 7), (bx - 18 + i * 7, by + 8)], max(4.0, r * 0.20),
                color=(233, 140, 142, 95), wobble=1.6, seed=seed + 40 + i, taper=0.7, grain=0.2, k=k)
    return im


def hand_star(im, cx, cy, r, color=(255, 255, 255, 235), seed=1, w=4.5, k=1.0):
    for i, ang in enumerate((0, math.pi / 2)):
        a = ang + random.Random(seed + i).uniform(-0.09, 0.09)
        ink(im, [(cx - math.cos(a) * r, cy - math.sin(a) * r), (cx + math.cos(a) * r, cy + math.sin(a) * r)],
            w * k, color=color, wobble=1.2, seed=seed + i, k=k)
    return im


def face(im, cx, cy, gap, r, ss=3, **kw):
    """整张脸画在 3 倍层上再缩回来——直接在成品尺寸上画抖线会出锯齿。"""
    lay = Image.new('RGBA', (im.width * ss, im.height * ss), (0, 0, 0, 0))
    hand_face(lay, cx * ss, cy * ss, gap * ss, r * ss, k=ss, **kw)
    for i, (ox, oy, rr) in enumerate(kw.get('stars', [])):
        hand_star(lay, (cx + ox) * ss, (cy + oy) * ss, rr * ss, w=4.5, seed=kw.get('seed', 1) + i * 5, k=ss)
    im.alpha_composite(lay.resize(im.size, Image.LANCZOS))
    return im


# ---------- 放大镜 / 线稿 ----------
def magnifier(im, src_im, cx, cy, r, zoom, fx, fy):
    w, h = src_im.size
    side = int(2 * r / zoom)
    x = max(0, min(w - side, int(fx * w - side / 2)))
    y = max(0, min(h - side, int(fy * h - side / 2)))
    crop = src_im.crop((x, y, x + side, y + side)).resize((2 * r, 2 * r), Image.LANCZOS)
    mask = Image.new('L', (2 * r, 2 * r), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, 2 * r - 1, 2 * r - 1], fill=255)
    sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - r + 8, cy - r + 14, cx + r + 8, cy + r + 14], fill=(40, 30, 20, 95))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    gw, gl = int(r * 0.20), int(r * 1.55)
    grip = Image.new('RGBA', (gw, gl), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grip)
    gd.rounded_rectangle([0, 0, gw - 1, gl - 1], gw // 2, fill=(48, 41, 38, 255))
    gd.rounded_rectangle([3, 3, gw - 4, gl // 3], gw // 3, fill=(96, 84, 78, 255))
    grip = grip.rotate(-45, expand=True)
    d = int(r * math.cos(math.radians(45))) - gw // 2
    im.alpha_composite(grip, (cx + d, cy + d))
    im.paste(crop, (cx - r, cy - r), mask)
    dr = ImageDraw.Draw(im)
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(250, 248, 244, 255), width=int(r * 0.075))
    dr.ellipse([cx - r - 5, cy - r - 5, cx + r + 5, cy + r + 5], outline=(70, 58, 50, 190), width=int(r * 0.05))
    dr.arc([cx - r * 0.82, cy - r * 0.86, cx + r * 0.34, cy + r * 0.2], 190, 265, fill=(255, 255, 255, 150), width=int(r * 0.07))
    return im


def inkify(im, thr=26, dim=0.42, preblur=0.0):
    """压暗去色作底叠白线。高频纹理要先高斯，否则排线会变成雪花点。"""
    base = ImageEnhance.Contrast(ImageEnhance.Brightness(ImageEnhance.Color(im).enhance(0.35)).enhance(dim)).enhance(1.25)
    s = im.filter(ImageFilter.GaussianBlur(preblur)) if preblur else im
    e = s.convert('L').filter(ImageFilter.FIND_EDGES).point(lambda p: 255 if p > thr else 0).filter(ImageFilter.GaussianBlur(0.4))
    out = base.convert('RGBA')
    lines = Image.new('RGBA', im.size, (0, 0, 0, 0))
    lines.paste(Image.new('RGBA', im.size, (252, 250, 246, 255)), (0, 0), e)
    out.alpha_composite(lines)
    return out


def vsplit(left, right, x_frac=0.52, seed=4, amp=34, seam='torn'):
    """左右并置。seam='torn' 出撕纸白边（真假同框用），'cut' 是硬切，不留任何装饰。"""
    w, h = left.size
    if seam == 'cut':
        x = int(x_frac * w)
        out = right.copy()
        out.paste(left.crop((0, 0, x, h)), (0, 0))
        return out
    random.seed(seed)
    pts = torn_edge(h, amp, seed, steps=120)
    line = [(int(x_frac * w + o), int(i / (len(pts) - 1) * (h - 1))) for i, o in enumerate(pts)]
    mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(mask).polygon([(0, 0)] + line + [(0, h)], fill=255)
    out = right.copy()
    out.paste(left, (0, 0), mask)
    ImageDraw.Draw(out, 'RGBA').line(line, fill=(255, 255, 255, 120), width=4)
    return out


# ---------- 无缝长卷 ----------
def seamless_roll(sources, step=1490):
    """多张拼成一条竖长卷，相邻两屏共享过渡带，切成 N 屏后滑动不断。"""
    frames = [cut(s, W, H) for s in sources]
    ov = H - step
    roll = Image.new('RGB', (W, step * (len(frames) - 1) + H))
    for k, im in enumerate(frames):
        roll.paste(im, (0, k * step))
    for k in range(len(frames) - 1):
        a = frames[k].crop((0, step, W, H))
        b = frames[k + 1].crop((0, 0, W, ov))
        roll.paste(Image.blend(a, b, 0.5), (0, (k + 1) * step))
    return [roll.crop((0, k * step, W, k * step + H)) for k in range(len(frames))]


# ---------- 文字（仅在需要图卡时用；默认产线不压标题） ----------
def wrap_cn(s, size, max_w, bold=False):
    f = _font(size, bold)
    lines, line = [], ''
    for ch in s:
        if line and f.getlength(line + ch) > max_w:
            lines.append(line)
            line = ch
        else:
            line += ch
    if line:
        lines.append(line)
    for i in range(1, len(lines)):
        if lines[i] and lines[i][0] in NO_HEAD and len(lines[i - 1]) > 2:
            lines[i - 1] += lines[i][0]
            lines[i] = lines[i][1:]
    return [l for l in lines if l]


# ---------- 手法分发 ----------
def render(src, recipe, params=None, out=None, stats=None):
    """单输出手法返回 PIL 图；roll / reveal 是多输出，用 render_multi。"""
    p = params or {}
    if recipe in ('roll', 'reveal'):
        raise ValueError(f'{recipe} 是多输出手法，请用 render_multi')
    im = _single(src, recipe, p, stats)
    if out:
        im.convert('RGB').save(out, quality=94)
        # stats 可以不传（只想拿图的时候），_single 内部会自己造一个临时的
        pairs = (stats or {}).pop('_proof', None)
        if pairs:
            _cv().cutout_proof(pairs, os.path.join(os.path.dirname(os.path.abspath(out)),
                                                   '_cutproof.jpg'))
    return im


def _cv():
    """OpenCV 那批手法按需加载 cvkit；没装 opencv 时说清装什么，别抛 ImportError。"""
    import importlib
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        return importlib.import_module('cvkit')
    except ImportError as e:  # pragma: no cover
        raise RuntimeError('这条手法需要 opencv-python：pip install opencv-python') from e


def _single(src, recipe, p, stats=None):
    st = stats if stats is not None else {}
    cv = _cv() if recipe in ('upright', 'clean', 'sheet', 'pano') else None
    if recipe == 'upright':
        im, s = cv.upright(load(src), p['quad'])
        st.update({k: v for k, v in s.items() if k in ('ok', 'reason', 'before_skew_deg')})
        return cut(im, W, H, p.get('cx', .5), p.get('cy', .5), p.get('zoom', 1.0))
    if recipe == 'clean':
        im, s = cv.clean(load(src), p['rects'], int(p.get('radius', 5)), p.get('method', 'telea'))
        st.update({k: v for k, v in s.items() if k in ('ok', 'reason', 'flatness')})
        return cut(im, W, H, p.get('cx', .5), p.get('cy', .5), p.get('zoom', 1.0))
    if recipe == 'pano':
        im, s = cv.stitch([load(src)] + [load(r) for r in p.get('refs') or []],
                          p.get('mode', 'panorama'))
        st.update({k: v for k, v in s.items() if k in ('ok', 'reason', 'kept_ratio', 'aspect')})
        return cut(im, W, H, p.get('cx', .5), p.get('cy', .5), p.get('zoom', 1.0))
    if recipe == 'sheet':
        items, pairs = [], []
        for k, it in enumerate(p['items']):
            rgba, cs = cv.cutout(load(it['src']), it['rect'],
                                 int(it.get('iters', 4)), int(it.get('close', 5)),
                                 seed=int(p.get('seed', 7)))
            tag = it.get('tag') or os.path.basename(it['src'])[:10]
            pairs.append((f'{k + 1} {tag}', rgba, cs))
            if not cs['ok']:
                raise ValueError(f'第 {k + 1} 个主体（{tag}）抠图不合格：{cs["reason"]}')
            items.append(rgba)
        im, s = cv.sheet(items, p.get('layout', 'grid'), sort=p.get('sort'))
        st.update({k: v for k, v in s.items() if k in ('ok', 'reason', 'n')})
        st['_proof'] = pairs          # render() 会把它落成 _cutproof_*.jpg
        return im
    if recipe == 'ai':
        """产线 B：像素来自宿主生图工具产出的文件，本函数只做裁切与可选的配色统一。

        src 仍然是那张真照片（溯源用），master 才是出图的像素来源。
        没有 master 文件就抛错——不许把 AI 帧悄悄退化成一张真照片。
        """
        m = p.get('master')
        if not m or not os.path.isfile(m):
            raise ValueError(f'recipe=ai 需要 params.master 指向生图工具产出的文件，找不到：{m!r}')
        im = load(m)
        st['source'] = 'AI'
        if p.get('match'):
            import ai as _ai
            k = float(p['match']) if isinstance(p['match'], (int, float)) else 0.35
            im, _s = _ai.harmonize(im, load(src), k)
            st['match'] = round(k, 2)
        return cut(im, W, H, p.get('cx', .5), p.get('cy', .5), p.get('zoom', 1.0))
    if recipe == 'duo':
        """同帧并置：左半一块、右半一块，中间一道撕边。

        两种用法：① 真假同框（右半是 AI 帧）——反差压在封面上，0.3 秒看得懂；
        ② 两半都真（同一张或两张照片各取一块）——加工更轻，但并置本身就是发现。
        燕理号自己 124/158 赞那两条属于第二种，所以 ② 才是首选，① 要用就得标 AI。
        src=左块的图，params.gen=右块的图，两块各自定框、互不影响。
        """
        g = p.get('gen')
        if not g or not os.path.isfile(g):
            raise ValueError(f'recipe=duo 需要 params.gen 指向右半那张图，找不到：{g!r}')
        raw = bool(p.get('raw', False))
        real = cut(src, W, H, p.get('cx', .5), p.get('cy', .5), p.get('zoom', 1.0), raw=raw).convert('RGBA')
        # 右半不写 gcx/gcy/gzoom 时，沿用左半的取景——真假同框时右半是左半生成出来的，
        # 两套框会把两半错开成两个地方（这个回归被交付哈希当场抓到过）
        gen = cut(g, W, H, p.get('gcx', p.get('cx', .5)), p.get('gcy', p.get('cy', .5)),
                  p.get('gzoom', p.get('zoom', 1.0)), raw=raw).convert('RGBA')
        # seam 默认 torn（真假同框要那道撕边）；「正面律」这类要硬切，写 seam='cut'
        out = vsplit(real, gen, p.get('x', .5), seed=p.get('seed', 7),
                     seam=p.get('seam', 'torn'))
        st['halves'] = p.get('halves', 'left=一块 right=另一块')
        return out.convert('RGB')
    if recipe == 'vsplit':
        """同一张源图剪两块并置：左半是路过看到的样，右半是凑近才看得到的样。

        两块来自同一次拍摄，光线与焦段天然一致——这正是「远近同框」能成立的前提，
        换成两张照片拍同一处，光差一眼就假。左块默认原样，右块默认推近到 1.6 倍，
        两块各自能改框（`lx/ly/lzoom`、`rx/ry/rzoom`），接缝位置用 `x`。
        """
        left = cut(src, W, H, p.get('lx', .42), p.get('ly', .5),
                   p.get('lzoom', 1.0), raw=bool(p.get('raw', False))).convert('RGBA')
        right = cut(src, W, H, p.get('rx', .58), p.get('ry', .5),
                    p.get('rzoom', 1.6), raw=bool(p.get('raw', False))).convert('RGBA')
        # 默认硬切：这张卡的死法之一就是"接缝做成装饰"。要撕边得显式写 seam='torn'
        out = vsplit(left, right, p.get('x', .5), seed=p.get('seed', 7),
                     seam=p.get('seam', 'cut'))
        st['halves'] = f'left={p.get("lzoom", 1.0)}x right={p.get("rzoom", 1.6)}x'
        return out.convert('RGB')
    if recipe == 'plain':
        return cut(src, W, H, p.get('cx', .5), p.get('cy', .5), p.get('zoom', 1.0),
                   raw=p.get('raw', False))
    if recipe == 'stamp':
        c = paper_bg(seed=p.get('seed', 5)).convert('RGBA')
        stamp(c, cut(src, 964, 1285, p.get('cx', .5), p.get('cy', .45)),
              (139, 185, 1103, 1470), seed=p.get('pseed', 7))
        postmark(c, p.get('pmx', 1015), 1408, 142, seed=p.get('pseed', 7))
        return c
    if recipe == 'colorcard':
        ph = cut(src, 1242, 1020, p.get('cx', .5), p.get('cy', .5), p.get('zoom', 1.0))
        c = paper_bg(seed=p.get('seed', 9)).convert('RGBA')
        c.paste(ph, (0, 0))
        d = ImageDraw.Draw(c)
        d.line([0, 1020, W, 1020], fill=(232, 226, 216), width=3)
        x = 46
        for col in palette_of(ph, 5):
            shadow(c, (x, 1160, x + 208, 1448), blur=12, alpha=45, dy=7)
            d.rounded_rectangle([x, 1152, x + 208, 1492], 10, fill=col + (255,), outline=(228, 221, 210, 255), width=2)
            x += 239
        return c
    if recipe == 'magnifier':
        detail = crop_ratio(load(src), W / H, p.get('bcx', .5), p.get('bcy', .5))
        base = ImageEnhance.Color(ImageEnhance.Brightness(detail).enhance(0.68)).enhance(0.86).convert('RGBA')
        magnifier(base, detail, int(W * p.get('lx', .5)), int(H * p.get('ly', .4)),
                  p.get('r', 262), p.get('zoom', 2.6), p.get('fx', .5), p.get('fy', .5))
        return base
    if recipe == 'halfsketch':
        ph = cut(src, W, H)
        return vsplit(inkify(ph, thr=p.get('thr', 26), dim=p.get('dim', .42), preblur=p.get('pb', 0.0)),
                      ph.convert('RGBA'), p.get('x', .52), seed=p.get('seed', 7)).convert('RGB')
    if recipe == 'face':
        im = cut(src, W, H).convert('RGBA')
        g, r = p.get('gap', 46), p.get('r', 30)
        face(im, int(W * p.get('cx', .5)), int(H * p.get('cy', .3)), g, r,
             mouth=p.get('mouth', 'smile'), look=p.get('look', (0, .1)), tilt=p.get('tilt', .05),
             seed=p.get('seed', 11),
             stars=[(-g * 2.9, -r * 3.4, 17), (g * 3.1, -r * 1.0, 12), (g * 0.4, r * 3.6, 9)])
        return im
    if recipe == 'loupe':
        return loupe(src, p.get('fx', .5), p.get('fy', .5), int(p.get('r', 250)),
                     p.get('zoom', 2.2), p.get('pad', 70), p.get('seed', 6))
    if recipe == 'fold':
        return cut(fold(load(src), p.get('axis', 'h'), p.get('at', .5), p.get('keep', 'top')),
                   W, H, p.get('cx', .5), p.get('cy', .5), p.get('zoom', 1.0))
    if recipe == 'torn_collage':
        c = paper_bg(seed=p.get('seed', 3)).convert('RGBA')
        c.alpha_composite(torn_photo(cut(src, 1242, 980, .5, .42), y_split=800, seed=p.get('tseed', 4), amp=46))
        if p.get('b1'):
            sticker(c, cut(p['b1'], 470, 470), (86, 1000, 556, 1470), border=16)
        if p.get('b2'):
            sticker(c, cut(p['b2'], 500, 372), (620, 1074, 1120, 1446), border=16)
        tape(c, 150, 1006, 300, 78, -22, color=(255, 204, 116, 205), seed=p.get('tseed', 4))
        tape(c, 1064, 1080, 270, 74, 17, color=(146, 202, 172, 200), seed=p.get('tseed', 4) + 3)
        tape(c, 512, 1452, 320, 76, 5, color=(226, 142, 142, 195), seed=p.get('tseed', 4) + 6)
        return c
    _poster = _poster_mod()
    if _poster is not None and recipe in _poster.RECIPES:
        return _poster.compose(src, recipe, p, stats=st)
    raise ValueError(f'未知手法：{recipe}（可用：plain/stamp/colorcard/magnifier/halfsketch/face/fold/'
                     f'sheet/upright/clean/pano/torn_collage/roll/reveal + poster 的 9 套海报语法）')


def _poster_mod():
    """海报语法在 poster.py，按需导入（它带 scipy/cv2，不该拖慢只用裁切的组）。"""
    import importlib
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        return importlib.import_module('poster')
    except ImportError:      # pragma: no cover
        return None


def render_multi(src, recipe, params, out_dir, prefix, fmt='{}.jpg'):
    """多输出手法：roll 吃一组源图出 N 屏；reveal 吃一张源图出 N 屏。"""
    from os import makedirs
    import os
    makedirs(out_dir, exist_ok=True)
    paths = []
    if recipe == 'roll':
        frames = seamless_roll(params['sources'], params.get('step', 1490))
    elif recipe == 'reveal':
        pts = params['points']
        frames = [spot(src, *pt) for pt in pts]
        if params.get('include_full', True):
            mk = params.get('mark')
            if mk == 'crop':
                full = marked_full(src, pts, params.get('cx', .5), params.get('cy', .5),
                                   params.get('zoom', 1.0), params.get('aseed', 3))
            elif mk:
                full = answer_sheet(src, pts, seed=params.get('aseed', 3),
                                    thumbs=params.get('thumbs', True))
            else:
                full = cut(src, W, H)
            frames = [full] + frames if params.get('order') == 'full_first' else frames + [full]
    else:
        raise ValueError(f'{recipe} 不是多输出手法')
    for i, im in enumerate(frames, 1):
        p = os.path.join(out_dir, fmt.format(f'{prefix}_{i}'))
        im.convert('RGB').save(p, quality=94)
        paths.append(p)
    return paths
