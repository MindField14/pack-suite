# -*- coding: utf-8 -*-
"""看相对照表：同一张、同一取景，把「原图 / house 预设 / 四个看相」并排渲出来。

用法：
    python look_sheet.py <src> [--cx .5 --cy .5 --zoom 1.0] [--out x.jpg]

为什么要有这个脚本：风格不能靠文字选。参数写在 fx.LOOKS 里，选哪个看这张表。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image  # noqa: E402
import fx  # noqa: E402

CELL_W, CELL_H = 400, 533


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('--cx', type=float, default=.5)
    ap.add_argument('--cy', type=float, default=.5)
    ap.add_argument('--zoom', type=float, default=1.0)
    ap.add_argument('--out', default=None)
    a = ap.parse_args()

    raw = fx.cut(a.src, 1242, 1656, a.cx, a.cy, a.zoom, raw=True)
    house = fx.cut(a.src, 1242, 1656, a.cx, a.cy, a.zoom)
    cells = [('原图（只转正）', raw), ('house 预设（在用）', house)]
    for name in ('doc', 'film', 'jp', 'cold'):
        cells.append((fx.LOOKS[name]['name'] + f'（{name}）', fx.look(raw, name)))

    cols, gap, pad, lab = 3, 12, 14, 30
    rows = (len(cells) + cols - 1) // cols
    out = Image.new('RGB', (cols * CELL_W + (cols - 1) * gap + pad * 2,
                            rows * (CELL_H + lab) + (rows - 1) * gap + pad * 2), (18, 18, 20))
    from PIL import ImageDraw
    d = ImageDraw.Draw(out)
    f = fx._font(21)
    for i, (name, im) in enumerate(cells):
        r, c = divmod(i, cols)
        x = pad + c * (CELL_W + gap)
        y = pad + r * (CELL_H + lab + gap)
        out.paste(im.resize((CELL_W, CELL_H), Image.LANCZOS), (x, y))
        d.text((x, y + CELL_H + 4), name, fill=(235, 232, 226), font=f)
    o = a.out or os.path.join(os.path.dirname(os.path.abspath(a.src)), '_looks.jpg')
    out.save(o, quality=92)
    print('写好了', o, out.size)


if __name__ == '__main__':
    main()
