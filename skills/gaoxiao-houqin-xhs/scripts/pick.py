# -*- coding: utf-8 -*-
"""选片清点：扫一个素材目录，出编号索引表 + inventory.json，并把"该避开什么"标出来。

用法：
    python pick.py <素材目录> [--out 输出目录] [--cols 8] [--upscale 3.0]

产出：
    inventory.json   每张一条：序号/文件名/绝对路径/尺寸/横竖/精确重复/同场景簇/清晰度/可用变焦上限
    sheet_N.jpg      编号缩略总表，已按可读尺寸切片——选片必须看图，脚本只负责把图摊开

序号是给 spec 用的：直接抄每条的 ref 字段（"#17:内容md5前8位"），build_docx.py 会解析成绝对路径；
指纹对不上会当场报错，不会静默换图。
别手打文件名——本项目真实翻过一次车，手写 f3c59132 结果拿成了另一张图。
"""
import argparse
import hashlib
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

try:  # 字体按本机解析，Windows 之外也能画联系表
    import fx as _fx
except Exception:
    _fx = None

KERNEL = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)
OUT_W, OUT_H = 1242, 1656


def scan(d):
    out = []
    for f in sorted(os.listdir(d)):
        if not f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
            continue
        if f.startswith('_') or '3x4' in f:
            continue
        out.append(os.path.join(d, f))
    return out


def feats(path):
    """一次解码拿到尺寸、dHash、色直方图、清晰度，避免重复读图。"""
    im = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
    w, h = im.size
    g = im.convert('L').resize((9, 8), Image.LANCZOS)
    a = np.asarray(g, dtype=np.int16)
    bits = (a[:, :-1] > a[:, 1:]).flatten()
    small = im.resize((64, 64), Image.BILINEAR)
    arr = (np.asarray(small) // 32).astype(np.int16)
    hist = np.zeros((8, 8, 8), dtype=np.float64)
    for r, gg, b in arr.reshape(-1, 3):
        hist[r, gg, b] += 1
    hist /= (np.linalg.norm(hist) + 1e-9)
    lap = np.asarray(small.convert('L').filter(KERNEL), dtype=np.float64)
    f = {'w': w, 'h': h, 'dhash': bits, 'hist': hist, 'sharp': float(lap.var())}
    f.update(look(im))
    return f


def look(im):
    """三个描述量，不是审美判决。

    这一组是 2026-10-25 补的：此前 inventory 只有 sharp（拉普拉斯方差）和 zoom_max，
    于是选片实际上是在按「能不能放大」挑图——逆光会把对比压平，sharp 天然低，
    结果 70 张里最好看的那张（#4 白色漏斗泼红花）sharp=1032，排倒数。
      hi    高光占比（L≥245）：有没有光
      range 亮度 P99-P10：明暗跨度
      subj  中央梯度占比：画面有没有一个「主体」
      bg    四边亮度标准差：背景干不干净（低＝干净）
    这几个数只用来把「明显没光/没主体」的排到后面，最终仍以看图为准。
    """
    g = im.convert('L').copy()
    g.thumbnail((360, 360), Image.BILINEAR)
    a = np.asarray(g, dtype=np.float32)
    h, w = a.shape
    hi = float((a >= 245).mean())
    p10, p99 = np.percentile(a, [10, 99])
    gy, gx = np.gradient(a)
    mag = np.hypot(gx, gy)
    cy0, cy1, cx0, cx1 = int(h * .22), int(h * .78), int(w * .22), int(w * .78)
    subj = float(mag[cy0:cy1, cx0:cx1].sum() / max(float(mag.sum()), 1e-6))
    band = max(1, int(h * .10))
    edges = np.concatenate([a[:band].ravel(), a[-band:].ravel(),
                            a[:, :band].ravel(), a[:, -band:].ravel()])
    return {'hi': round(hi, 4), 'range': round(float(p99 - p10), 1),
            'subj': round(subj, 3), 'bg': round(float(edges.std()), 1)}


def md5(path):
    m = hashlib.md5()
    with open(path, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''):
            m.update(blk)
    return m.hexdigest()


def usable_zoom(w, h, upscale):
    """变焦 z 时裁切宽 = min(w, 0.75*h/z)；要求 1242/裁切宽 <= upscale。"""
    lo, hi = 1.0, 12.0
    def ok(z):
        return 1242.0 / min(w, 0.75 * h / z) <= upscale
    if not ok(1.0):
        return 0.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if ok(mid):
            lo = mid
        else:
            hi = mid
    return round(lo, 2)


def cluster(rows):
    """并查集：dHash 距离 <=8 或色向量化相似度 >=0.99 视为疑似同场景。"""
    n = len(rows)
    par = list(range(n))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x

    for i in range(n):
        for j in range(i + 1, n):
            d = int((rows[i]['dhash'] != rows[j]['dhash']).sum())
            c = float((rows[i]['hist'] * rows[j]['hist']).sum())
            if d <= 8 or c >= 0.99:
                a, b = find(i), find(j)
                if a != b:
                    par[a] = b
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    lab = [0] * n
    k = 0
    for root, members in sorted(groups.items(), key=lambda x: -len(x[1])):
        if len(members) < 2:
            continue
        k += 1
        for m in members:
            lab[m] = k
    return lab


def sheets(rows, out_dir, cols, thumb=172, slice_h=3):
    cw, ch, head = thumb + 6, int(thumb * 4 / 3) + 26, 26
    per = cols * slice_h
    n = len(rows)
    made = []
    for s in range(math.ceil(n / per)):
        part = rows[s * per:(s + 1) * per]
        rows_n = math.ceil(len(part) / cols)
        img = Image.new('RGB', (cols * cw, head + rows_n * ch), (18, 18, 20))
        d = ImageDraw.Draw(img)
        f = _fx._font(19, bold=True) if _fx else ImageFont.load_default()
        for off, r in enumerate(part):
            i = s * per + off
            im = Image.open(r['path'])
            im.thumbnail((cw - 4, ch - 24))
            rr, cc = divmod(off, cols)
            x, y = cc * cw + 2, head + rr * ch + 22
            img.paste(im.convert('RGB'), (x, y))
            flag = '' if r['scene'] == 0 else ' 同景'
            if r['dup_of']:
                flag += ' =重复'
            d.text((cc * cw + 2, head + rr * ch + 2), f"#{i}{flag}", font=f, fill=(255, 240, 90))
        p = os.path.join(out_dir, f'sheet_{s + 1}.jpg')
        img.save(p, quality=86)
        made.append((p, img.size, len(part)))
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('--out', default=None)
    ap.add_argument('--cols', type=int, default=8)
    ap.add_argument('--upscale', type=float, default=3.5,
                    help='允许的放大倍数；3.5 是本批 1706×1279 照片逐张看过后仍能接受的上限，'
                         '要更严就调小')
    a = ap.parse_args()
    files = scan(a.dir)
    if not files:
        print(f'{a.dir} 里没有可清点的图')
        return 1
    out = a.out or os.path.join(a.dir, '_选片')
    os.makedirs(out, exist_ok=True)

    rows = []
    skipped = []
    for i, p in enumerate(files):
        try:
            f = feats(p)
            # 序号按目录位置固定：跳过坏文件会留空号，但已写进 spec 的 "#38" 不会改指别的图
            f.update({'i': i, 'file': os.path.basename(p), 'path': os.path.abspath(p),
                      'bytes': os.path.getsize(p), 'md5': md5(p)})
        except Exception as e:
            skipped.append((os.path.basename(p), type(e).__name__))
            continue
        rows.append(f)
    for n, e in skipped:
        print(f'  跳过 {n}（{e}，读不出来）')

    seen = {}
    for r in rows:
        r['dup_of'] = seen.get(r['md5'])
        seen.setdefault(r['md5'], r['i'])
    labels = cluster(rows)
    for r, lab in zip(rows, labels):
        r['scene'] = lab
        r['zoom_max'] = usable_zoom(r['w'], r['h'], a.upscale)
        r['orient'] = '横' if r['w'] / r['h'] > 1.08 else ('竖' if r['h'] / r['w'] > 1.08 else '方')
        r['ref'] = f"#{r['i']}:{r['md5'][:8]}"  # 抄这个进 spec：带指纹，目录增删后序号挪位会当场报错而不是静默换图

    sharp = sorted(r['sharp'] for r in rows)
    med = sharp[len(sharp) // 2]
    for r in rows:
        r['soft'] = r['sharp'] < med * 0.45

    for r in rows:
        for k in ('dhash', 'hist'):
            r.pop(k, None)
    json.dump({'dir': os.path.abspath(a.dir), 'upscale_limit': a.upscale, 'photos': rows},
              open(os.path.join(out, 'inventory.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    made = sheets(rows, out, a.cols)

    land = sum(1 for r in rows if r['orient'] == '横')
    vert = sum(1 for r in rows if r['orient'] == '竖')
    print(f'清点 {len(rows)} 张：横 {land} / 竖 {vert} / 方 {len(rows) - land - vert}')
    dups = [(r['i'], r['dup_of'], r['file']) for r in rows if r['dup_of'] is not None]
    print(f'精确重复 {len(dups)} 张' + ('：' + '、'.join(f'#{a}={b}' for a, b, _ in dups[:8]) if dups else ''))
    groups = {}
    for r in rows:
        if r['scene']:
            groups.setdefault(r['scene'], []).append(r['i'])
    print(f'疑似同场景 {len(groups)} 簇（跨组选片要整簇避开，不然两组会拍同一处）')
    for k, v in sorted(groups.items())[:8]:
        print(f'  簇{k}: #' + ' #'.join(map(str, v)))
    print(f'清晰度中位 {med:.0f}，明显偏软 {sum(1 for r in rows if r["soft"])} 张'
          + ('：#' + ' #'.join(str(r['i']) for r in rows if r['soft']) if any(r['soft'] for r in rows) else ''))
    tight = [r['i'] for r in rows if r['zoom_max'] < 2.0]
    print(f'放大上限 {a.upscale}× 下，做不了紧特写（zoom<2.0）的 {len(tight)} 张'
          + ('：#' + ' #'.join(map(str, tight)) if tight else ''))
    print(f'能撑到 zoom≥3.0 的 {sum(1 for r in rows if r["zoom_max"] >= 3.0)} 张——紧特写只能从这些里挑')
    lit = sorted(rows, key=lambda r: -r['range'])[:8]
    sub = sorted(rows, key=lambda r: -r['subj'])[:8]
    print('明暗跨度最大（光最多的 8 张）：#' + ' #'.join(str(r['i']) for r in lit))
    print('主体最集中的 8 张：#' + ' #'.join(str(r['i']) for r in sub))
    print('注意：这四个数（高光/明暗/主体/背景）只是描述量，不是分数。'
          'sharp 低不等于不好看（逆光天生低），选片一律逐张看总表。')
    for p, size, cnt in made:
        print(f'  {p}  {size[0]}×{size[1]}  {cnt} 张')
    print(f'清单 -> {os.path.join(out, "inventory.json")}')
    print('spec 里直接抄每条的 ref 字段（形如 #38:1a2b3c4d，指纹是内容 md5 前 8 位），别手打文件名，也别只写不带指纹的 #38')
    return 0


if __name__ == '__main__':
    sys.exit(main())
