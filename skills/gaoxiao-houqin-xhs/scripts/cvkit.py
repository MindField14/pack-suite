# -*- coding: utf-8 -*-
"""cvkit —— 产线 A 的 OpenCV 原语。只用真实像素做确定性变换，不生成任何新画面。

设计约束（都是这轮项目里真踩过坑定下来的）：
1. **不许静默出坏结果**。每个函数返回 (图, 统计)，统计里带一个 ok 布尔和 reason。
   grabCut / inpaint 在复杂背景上会"跑成功但结果很糟"，所以必须给出可判的数。
2. **函数只收 PIL 图、只回 PIL 图**，不 import fx，避免循环依赖；读图与统一调色仍归 fx.load。
3. cv2 没装时抛 RuntimeError 说清装什么，而不是 ImportError 崩栈。

命令行（给选片流程喂母图用）：
    python cvkit.py stitch <输出.jpg> <图A> <图B> [<图C> …]
拼出来的母图丢进素材目录再跑 pick.py，就能拿到更大的 zoom 上限。
"""
import math
import sys

import numpy as np
from PIL import Image, ImageOps

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None

STITCH_RC = {0: '成功', 1: 'ERR_NEED_MORE_IMGS：两图重叠不足或特征太少',
             2: 'ERR_HOMOGRAPHY_EST_FAIL：对不齐，通常是拍摄位置移动太大',
             3: 'ERR_CAMERA_PARAMS_ADJUST_FAIL：曝光/白平衡差太多'}


def _need():
    if cv2 is None:
        raise RuntimeError('本手法需要 opencv-python（本机已验证 4.13 可用）：pip install opencv-python')
    return cv2


def _seed(n):
    """grabCut 内部用 kmeans，不钉种子时同一张同一框连跑四次能跑出 4.88–6.56，
    跨度大到翻转合格判定。本技能对外承诺可复现，所以每个入口都先钉死随机源。"""
    if cv2 is not None:
        cv2.setRNGSeed(int(n))


def _bgr(im):
    return cv2.cvtColor(np.asarray(im.convert('RGB')), cv2.COLOR_RGB2BGR)


def _pil(bgr):
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def _rect_norm(rect, w, h):
    x0, y0, x1, y1 = rect
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    return (int(x0 * w), int(y0 * h), int(max(x1 * w, x0 * w + 2)), int(max(y1 * h, y0 * h + 2)))


# ---------- 1. 全景拼接 ----------
def _largest_valid_rect(mask):
    """在全景的非黑掩膜里找最大的「整行整列都有效」矩形。
    只裁包围盒是不够的——拼出来的图上下是锯齿黑楔，包围盒里照样带黑角。"""
    full_rows = np.where(mask.all(axis=1))[0]
    if not len(full_rows):
        score = mask.mean(axis=1)
        full_rows = np.where(score >= score.max() - 1e-9)[0]
    r0, r1 = int(full_rows[0]), int(full_rows[-1]) + 1
    band = mask[r0:r1]
    full_cols = np.where(band.all(axis=0))[0]
    if not len(full_cols):
        score = band.mean(axis=0)
        full_cols = np.where(score >= score.max() - 1e-9)[0]
    c0, c1 = int(full_cols[0]), int(full_cols[-1]) + 1
    return c0, r0, c1, r1


def stitch(images, mode='panorama', crop_black=True, seed=7):
    """把同一处相邻拍的 2–4 张拼成一张超宽母图。统计里给有效区与重叠判定。"""
    c = _need()
    _seed(seed)
    if len(images) < 2:
        raise ValueError('拼接至少要两张')
    bgrs = [_bgr(i) for i in images]
    flag = c.Stitcher_PANORAMA if mode == 'panorama' else c.Stitcher_SCANS
    st = c.Stitcher_create(flag)
    rc, pano = st.stitch(bgrs)
    if rc != 0:
        raise RuntimeError(f'拼接失败 rc={rc}（{STITCH_RC.get(rc, "未知")}）——换相邻重叠更大的两张')
    stats = {'rc': rc, 'raw_size': [int(pano.shape[1]), int(pano.shape[0])]}
    raw_black = float((pano.sum(axis=2) <= 6).mean())
    stats['raw_black'] = round(raw_black, 4)
    if crop_black and raw_black > 0.002:
        nz = (pano.sum(axis=2) > 6)
        x0, y0, x1, y1 = _largest_valid_rect(nz)
        pano = pano[y0:y1, x0:x1]
        stats['valid_rect'] = [x0, y0, x1, y1]
    h, w = pano.shape[:2]
    black = float((pano.sum(axis=2) <= 6).mean())
    kept = (w * h) / max(stats['raw_size'][0] * stats['raw_size'][1], 1)
    # 能不能用，只看一件事：从这张里能不能取出一块够大的 3:4 窗口
    ins_w = min(w, 0.75 * h)
    stats.update(black_ratio=round(black, 4), kept_ratio=round(kept, 3),
                 aspect=round(w / h, 2), inscribed_34=[int(ins_w), int(ins_w / 0.75)])
    stats['ok'] = (black < 0.02 and kept > 0.5 and ins_w >= 900)
    stats['reason'] = ('' if stats['ok'] else
                       f'残留黑边 {black:.0%}／只保住原画 {kept:.0%}／能取的 3:4 窗口宽 {ins_w:.0f}px'
                       '（要 ≥900 才够出图）——这两张不是扫拍，重叠不够，别硬拼')
    return _pil(pano), stats


# ---------- 2. 抠图 ----------
def _keep_largest(keep):
    """只留最大连通块。grabCut 常甩出一圈毛边碎块，留着比看着更脏。"""
    c = _need()
    n, lab, stats, _ = c.connectedComponentsWithStats(keep, 8)
    if n <= 2:
        return keep, 0
    areas = stats[1:, c.CC_STAT_AREA]
    big = 1 + int(np.argmax(areas))
    out = np.where(lab == big, 255, 0).astype(np.uint8)
    return out, int((areas > max(40, areas.max() * 0.01)).sum()) - 1


def _roughness(keep):
    """轮廓周长 / sqrt(面积)。干净的建筑或花盆约 3–5；带毛边、草叶、碎块会到 8 以上。"""
    c = _need()
    cnts, _ = c.findContours(keep, c.RETR_EXTERNAL, c.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return 99.0
    per = sum(c.arcLength(k, True) for k in cnts)
    area = max(sum(c.contourArea(k) for k in cnts), 1.0)
    return round(float(per / math.sqrt(area)), 2)


def _bbox_fill(keep):
    """主体填了多少自身外接框。只当参考值，不当闸门：实测「抠得最干净的陶盆」92%，
    而「连背景一起抠回来」的吊灯 87%、钟楼 72%——两个方向都反，12 个样本上分不开。
    这种失败必须靠看，所以 cutout_proof() 会强制产出一张待核图。"""
    ys, xs = np.where(keep > 0)
    if not len(ys):
        return 0.0
    box = (xs.max() - xs.min() + 1) * (ys.max() - ys.min() + 1)
    return round(float((keep > 0).sum()) / max(box, 1), 3)


def _edge_touch(keep, box):
    """主体有多少像素贴在 rect 边界上。贴得多＝被 rect 切断了，不是完整物件。"""
    x0, y0, x1, y1 = box
    h, w = keep.shape
    band = np.zeros((h, w), np.uint8)
    t = 3
    band[y0:min(y0 + t, h), x0:x1] = 1
    band[max(0, y1 - t):y1, x0:x1] = 1
    band[y0:y1, x0:min(x0 + t, w)] = 1
    band[y0:y1, max(0, x1 - t):x1] = 1
    tot = int((keep > 0).sum())
    return round(float(((keep > 0) & (band > 0)).sum()) / max(tot, 1), 3)


def cutout(im, rect, iters=4, close=5, largest_only=True, max_side=1400, seed=7):
    """按 rect 抠出主体，回 RGBA。统计给保留比例、碎块数、边缘粗糙度与贴边率。

    grabCut 是逐像素迭代，4096×3072 的原图一张要跑几十秒，所以先在 max_side 内的工作副本上算，
    再把掩膜放回原尺寸——粗糙度是无量纲的（周长/√面积），贴边率也在原尺寸上量，标定不会失效。
    """
    c = _need()
    _seed(seed)
    rgb = im.convert('RGB')
    w, h = rgb.size
    scale = min(1.0, max_side / max(w, h))
    ww, hh = max(1, int(w * scale)), max(1, int(h * scale))
    x0, y0, x1, y1 = _rect_norm(rect, ww, hh)
    work = rgb.resize((ww, hh), Image.LANCZOS) if scale < 1.0 else rgb
    bgr = _bgr(work)
    mask = np.full((hh, ww), c.GC_BGD, np.uint8)
    mask[y0:y1, x0:x1] = c.GC_PR_BGD
    mask[y0 + max(1, (y1 - y0) // 6):max(y0 + 2, y1 - (y1 - y0) // 6),
         x0 + max(1, (x1 - x0) // 6):max(x0 + 2, x1 - (x1 - x0) // 6)] = c.GC_PR_FGD
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    c.grabCut(bgr, mask, (x0, y0, x1 - x0, y1 - y0), bgd, fgd, iters, c.GC_INIT_WITH_MASK)
    keep = np.where((mask == c.GC_FGD) | (mask == c.GC_PR_FGD), 255, 0).astype(np.uint8)
    if close:
        # 核大小不随降采样放大：之前按 scale 放大核，把白拱的毛边直接抹平了，粗糙度从 7.3 掉到 5.9，
        # 判据跟着一起说谎。工作副本和原图尺寸接近，用同一个核就够。
        keep = c.morphologyEx(keep, c.MORPH_CLOSE, np.ones((close, close), np.uint8))
        keep = c.morphologyEx(keep, c.MORPH_OPEN, np.ones((max(1, close // 2),) * 2, np.uint8))
    if scale < 1.0:
        keep = np.asarray(Image.fromarray(keep).resize((w, h), Image.BILINEAR))
        keep = np.where(keep > 127, 255, 0).astype(np.uint8)
    specks = 0
    if largest_only:
        keep, specks = _keep_largest(keep)
    rough = _roughness(keep)
    fx0, fy0, fx1, fy1 = _rect_norm(rect, w, h)
    touch = _edge_touch(keep, (fx0, fy0, fx1, fy1))
    rgba = rgb.convert('RGBA')
    rgba.putalpha(Image.fromarray(keep))
    box = np.argwhere(keep > 0)
    area = float((keep > 0).mean())
    rect_area = (fx1 - fx0) * (fy1 - fy0) / (w * h)
    bf = _bbox_fill(keep)
    stats = {'kept_ratio': round(area, 4), 'fill': round(area / max(rect_area, 1e-6), 2),
             'specks': specks, 'roughness': rough, 'edge_touch': touch, 'bbox_fill': bf,
             'seed': int(seed), 'work_side': ww if scale < 1.0 else 0}
    if area < 1e-4:
        why = '什么都没抠到，rect 给偏了'
    elif area > 0.85:
        why = f'抠住了 {area:.0%} 画面——等于没抠，rect 太大或前景背景太接近'
    elif touch > 0.05:
        why = (f'{touch:.0%} 的像素贴在 rect 边界上——主体被切断了。'
               '把 rect 放大到完整包住主体（白拱这类细长结构最容易切到腿）')
    elif rough > 6.5:
        # 阈值是拿本批真图定的：陶盆 4.75、红花雕塑 5.77 都干净；白拱 7.1–7.3 全是毛边
        why = (f'边缘粗糙度 {rough}（>6.5）——带毛边/草叶/碎块。grabCut 啃不动细格栅和镂空结构，'
               '这种主体换裁切或摆盘以外的手法')
    else:
        why = ''
    stats.update(ok=not why, reason=why)
    if len(box):
        (ry0, rx0), (ry1, rx1) = box.min(0), box.max(0)
        stats['bbox'] = [int(rx0), int(ry0), int(rx1) + 1, int(ry1) + 1]
    return rgba, stats


def _mean_hue(im):
    """带 alpha 的圆均值色相（度）。颜色归堆必须用圆均值——直接对 H 取平均会在 359°/1° 处错。"""
    rgba = im.convert('RGBA')
    hsv = np.asarray(rgba.convert('RGB').convert('HSV'), np.float64)
    a = np.asarray(rgba)[..., 3] > 40
    if not a.any():
        return -1.0
    ang = np.radians(hsv[..., 0][a] * (360.0 / 255.0))
    return float(np.degrees(math.atan2(np.sin(ang).mean(), np.cos(ang).mean())) % 360)


def _drop_shadow(layer, sub, dy=8, blur=7, alpha=64):
    """把主体的 alpha 轮廓下移模糊当投影。画在自己的小图层上，别反复叠到 layer 本身。"""
    from PIL import ImageFilter
    a = np.asarray(sub)[..., 3]
    sil = np.zeros_like(a)
    ys, xs = np.where(a > 40)
    if not len(ys):
        return layer
    sil[ys, xs] = alpha
    sh = Image.fromarray(sil).filter(ImageFilter.GaussianBlur(blur))
    col = Image.new('L', sh.size, 0)
    shadow = Image.merge('RGBA', (col, col, col, sh))
    layer.alpha_composite(shadow, (0, dy))
    return layer


def cutout_proof(pairs, out, cols=4, cell=300):
    """把每张抠图结果画在浅底上、标上判据，逼着出包前先看一眼。
    pairs: [(标签, rgba, stats), …]。grabCut 会"跑成功但结果很糟"，数值判据盖不住全部情况。"""
    from PIL import ImageDraw, ImageFont
    rows = math.ceil(len(pairs) / cols)
    sheet_im = Image.new('RGB', (cols * cell, rows * (cell + 24)), (250, 248, 244))
    d = ImageDraw.Draw(sheet_im)
    try:
        import fx
        f = fx._font(16, bold=True)
    except Exception:
        f = ImageFont.load_default()
    for i, (tag, rgba, st) in enumerate(pairs):
        x, y = (i % cols) * cell, (i // cols) * (cell + 24)
        t = rgba.copy()
        t.thumbnail((cell - 12, cell - 36))
        sheet_im.paste(t, (x + 6, y + 24), t)
        ok = st.get('ok', True)
        d.text((x + 4, y + 4), f'{tag} {"OK" if ok else "NO"} r{st.get("roughness")} '
                               f'f{st.get("bbox_fill", 0):.2f}', font=f,
               fill=(200, 30, 30) if not ok else (20, 110, 40))
    sheet_im.save(out, quality=88)
    return out


def sheet(items, layout='grid', pad=54, gap=26, bg=(247, 243, 236), sort=None, W=1242, H=1656):
    """把抠出来的主体摆成一张：grid 3×2 / row 一行；sort='hue' 按色相归堆。

    items: [rgba图, …]；只重排真实像素，不生成内容。
    """
    if len(items) < 2:
        raise ValueError('摆盘至少两个主体')
    pairs = [(im, _mean_hue(im)) for im in items]
    if sort == 'hue':
        pairs.sort(key=lambda t: t[1])
    # 列数跟着件数走：4 件排 2×2，6 件排 3×2，3 件排 2+1——写死 3 会让四件变成难看的 3+1
    cols = len(pairs) if layout == 'row' else (2 if len(pairs) <= 4 else 3)
    rows = math.ceil(len(pairs) / cols)
    cell_w = (W - 2 * pad - (cols - 1) * gap) / cols
    cell_h = (H - 2 * pad - (rows - 1) * gap) / rows
    out = Image.new('RGBA', (W, H), bg + (255,))
    placed = []
    for k, (im, hue) in enumerate(pairs):
        r, cc = divmod(k, cols)
        bb = im.getbbox() or (0, 0, im.width, im.height)
        sub = im.crop(bb)
        s = min(cell_w / sub.width, cell_h / sub.height)
        sub = sub.resize((max(1, int(sub.width * s)), max(1, int(sub.height * s))), Image.LANCZOS)
        x = int(pad + cc * (cell_w + gap) + (cell_w - sub.width) / 2)
        y = int(pad + r * (cell_h + gap) + (cell_h - sub.height) / 2)
        layer = Image.new('RGBA', (sub.width, sub.height + 24), (0, 0, 0, 0))
        _drop_shadow(layer, sub)
        out.alpha_composite(layer, (x, y - 4))
        out.alpha_composite(sub, (x, y))
        placed.append({'i': k, 'hue': round(hue, 1),
                       'box': [x, y, x + sub.width, y + sub.height], 'scale': round(s, 3)})
    thin = [p for p in placed if p['scale'] <= 0.12]
    stats = {'n': len(pairs), 'layout': layout, 'placed': placed,
             'ok': not thin,
             'reason': '' if not thin else f'{len(thin)} 个主体被缩到 12% 以下，格子太小'}
    return out.convert('RGB'), stats


# ---------- 3. 清场 ----------
def _gstd(bgr):
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    return cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))


def clean(im, rects, radius=5, method='telea'):
    """把 rects 里的东西抹掉（路人、杂物）。

    护栏：inpaint 是「往外扩散颜色」，抹掉一个有纹理的人之后常留下一块比周围明显更平的糊斑，
    所以量补丁内部的梯度均值与外圈环的比值——比值低就是抹成一块糊了。
    """
    c = _need()
    rgb = im.convert('RGB')
    w, h = rgb.size
    bgr = _bgr(rgb)
    m = np.zeros((h, w), np.uint8)
    for r in rects:
        x0, y0, x1, y1 = _rect_norm(r, w, h)
        c.ellipse(m, ((x0 + x1) // 2, (y0 + y1) // 2), ((x1 - x0) // 2, (y1 - y0) // 2),
                  0, 0, 360, 255, -1)
    raw = m.copy()
    m = c.dilate(m, np.ones((radius * 2 + 1,) * 2, np.uint8))
    flag = c.INPAINT_TELEA if method == 'telea' else c.INPAINT_NS
    out_bgr = c.inpaint(bgr, m, radius, flag)
    ring = c.dilate(m, np.ones((4 * radius + 1,) * 2, np.uint8)) - m
    gi = float(_gstd(out_bgr)[m > 0].mean()) if (m > 0).any() else 0.0
    gr = float(_gstd(out_bgr)[ring > 0].mean()) if (ring > 0).any() else 0.0
    flat = gi / max(gr, 1e-6)
    area = float((raw > 0).mean())
    if area == 0:
        why = '没抹到东西，rect 给偏了'
    elif area > 0.12:
        why = f'要抹 {area:.0%} 画面，太多——inpaint 会糊成一片，改用裁切避开'
    elif flat < 0.6:
        why = (f'补丁内部梯度只有周围的 {flat:.0%}——抹完是一块比周围更平的糊斑，'
               '这种位置别清场，宁可整张换掉或裁掉')
    else:
        why = ''
    return _pil(out_bgr), {'inpainted_ratio': round(area, 4), 'flatness': round(flat, 3),
                           'ok': not why, 'reason': why}


# ---------- 4. 透视校正 ----------
def upright(im, quad):
    """quad = 4 个归一化角点（左上起顺时针）。把歪的立面拉回正。"""
    c = _need()
    rgb = im.convert('RGB')
    w, h = rgb.size
    src = np.array([[x * w, y * h] for x, y in quad], np.float32)
    wd = int(max(np.linalg.norm(src[1] - src[0]), np.linalg.norm(src[2] - src[3])))
    ht = int(max(np.linalg.norm(src[3] - src[0]), np.linalg.norm(src[2] - src[1])))
    if min(wd, ht) < 40:
        raise ValueError(f'四点构成的区域太小（{wd}×{ht}），拉出来会糊')
    dst = np.array([[0, 0], [wd, 0], [wd, ht], [0, ht]], np.float32)
    out = _pil(c.warpPerspective(_bgr(rgb), c.getPerspectiveTransform(src, dst), (wd, ht)))
    skew = float(abs(np.degrees(math.atan2(float(src[1][1] - src[0][1]),
                                           float(src[1][0] - src[0][0])))))
    stats = {'out_size': [int(wd), int(ht)], 'before_skew_deg': round(skew, 2),
             'ok': skew < 12,
             'reason': '' if skew < 12 else f'顶边倾斜 {skew:.1f}°，四点挑歪了'}
    return out, stats


# ---------- 5. 质感与成套 ----------
def _grad_std(bgr):
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    return float(np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)).std())


def grade(im, detail=0.0, clahe=0.25, ref=None, strength=0.6):
    """detail 边缘增强、clahe 局部对比、ref 把这张的色调搬到参考帧上（整组成套）。

    护栏：detail/clahe 会把脏玻璃、噪点、色带一起放大，所以量「梯度强度被放大了几倍」；
    跨时段搬色调（白天→夜里）会把整张压暗，所以量 LAB 三通道各被搬了多少。
    """
    c = _need()
    bgr0 = _bgr(im.convert('RGB'))
    bgr = bgr0
    if detail:
        bgr = c.detailEnhance(bgr, sigma_s=10 * float(detail), sigma_r=0.15)
    if clahe:
        lab = c.cvtColor(bgr, c.COLOR_BGR2LAB)
        l, a, b = c.split(lab)
        l = c.createCLAHE(clipLimit=float(clahe) * 3.0, tileGridSize=(8, 8)).apply(l)
        bgr = c.cvtColor(c.merge([l, a, b]), c.COLOR_LAB2BGR)
    boost = round(_grad_std(bgr) / max(_grad_std(bgr0), 1e-6), 2)
    shifts = [0.0, 0.0, 0.0]
    if ref is not None:
        src = c.cvtColor(bgr, c.COLOR_BGR2LAB).astype(np.float32)
        tgt = c.cvtColor(_bgr(ref.convert('RGB')), c.COLOR_BGR2LAB).astype(np.float32)
        out = np.empty_like(src)
        for ch in range(3):
            sm, ss = src[..., ch].mean(), src[..., ch].std() + 1e-6
            tm, ts = tgt[..., ch].mean(), tgt[..., ch].std()
            ratio = min(2.0, max(0.5, ts / ss))
            out[..., ch] = (src[..., ch] - sm) * (1 + (ratio - 1) * strength) + sm + (tm - sm) * strength
            shifts[ch] = round(float(abs(out[..., ch].mean() - src[..., ch].mean())), 1)
        bgr = c.cvtColor(np.clip(out, 0, 255).astype(np.uint8), c.COLOR_LAB2BGR)
    if boost >= 1.9:
        why = (f'梯度被放大 {boost}×——detail 在本批实测只会把噪点、光晕和玻璃脏污一起放大，'
               'detail 保持 0，要质感只用 clahe')
    elif max(shifts) >= 14:
        why = f'LAB 被搬了 {shifts}，跨时段硬凑一套会失真——换同光线时段的参考帧'
    else:
        why = ''
    return _pil(bgr), {'grad_boost': boost, 'lab_shift': shifts, 'ok': not why, 'reason': why}


def main(argv):
    if len(argv) < 4 or argv[1] != 'stitch':
        print(__doc__)
        return 2
    out = argv[2]
    ims = [ImageOps.exif_transpose(Image.open(p)).convert('RGB') for p in argv[3:]]
    img, st = stitch(ims)
    img.save(out, quality=94)
    print(f'拼成 {img.size[0]}×{img.size[1]} -> {out}')
    print(f'  宽高比 {st["aspect"]}，残留黑边 {st["black_ratio"]:.1%}，ok={st["ok"]} {st["reason"]}')
    print('把它放进素材目录再跑 pick.py，zoom 上限会重算')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
