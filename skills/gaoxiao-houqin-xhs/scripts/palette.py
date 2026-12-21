#!/usr/bin/env python
"""配色校验与色板预览。

配色不做"好不好看"的判断，只做能算的：对比度、面积比、颜色是否撞在一起。
判断好看的仍然是眼睛——但下面这几条不达标，眼睛看到的只会是脏、糊、或者看不见字。

四条硬指标（都来自实际出过的图）：

1. **墨色／纸地对比度 ≥ 4.5:1**（WCAG AA）。低于这个，小字在手机缩略图上直接消失。
   深底浅字也算：`墨色` 与 `纸地` 谁深谁浅都行，脚本只看两者差。
2. **面积比必须四个数、和为 100**，而且这四个数是**照片之外那部分版面**的比例。
   配色的高级感一半来自比例，不来自色号。照片占多少由 `照片占比` 单独管，
   两者不能都算整张画面——否则「照片 66」和「纸地 56」永远打架（2026-11-12 实测撞出来的）。
3. **强调色面积 ≤ 15%**。超过就不再是强调，是第二主色，画面会散。
4. **不许纯黑纯白**（#000000／#FFFFFF）。纸上没有纯黑纯白，纯色会让整张图像屏幕截图。

另外会提示：主／辅／强调三色里有两色太近（RGB 距离 < 40），那等于只有一个颜色。

腾讯美工层（`--palette assets/腾讯美工库.csv`）额外跑一条 `check_brand()`：
**品牌色只能落在「强调色」位**。腾讯蓝／微信绿／鎏金／赤金红不许当纸地、主色、
辅色或墨色——那是把交互色当地毯铺，正好违反 TDesign 自己「语义色不作装饰」。

用法：
    python palette.py --check                                        # 校验 34 张流派卡
    python palette.py --check --palette assets/腾讯美工库.csv          # 校验 5 张腾讯卡
    python palette.py --check --palette A.csv --palette B.csv          # 多张表一起
    python palette.py --preview out.jpg --palette assets/腾讯美工库.csv
"""
import argparse
import colorsys
import csv
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), 'assets')
SCHOOLS = os.path.join(ASSETS, '流派库.csv')

MIN_CONTRAST = 4.5
MAX_ACCENT = 15
MIN_PHOTO = 40
PURE = {'#000000', '#FFFFFF'}
# 美工层（腾讯 / 米哈游·原神）登记的品牌色与语义色。
# 它们只做「交互色／一道细边／一处编码」，不是地毯。
# 浅阶（#B5C7FF、#D9E1FF、#FFF1E6 之类）是色阶，可以当辅色，不在名单里。
BRAND = {
    # ---- 腾讯层 ----
    '#0052D9',   # 腾讯蓝 TDesign primary
    '#07C160',   # 微信绿
    '#C8AA6E',   # 鎏金（游戏族一道细边）
    '#B03A2E',   # 赤金红（竞技／排位）
    # ---- 米哈游·原神层：七元素语义色（萌娘百科 Genshincolor 社区色表） ----
    '#EC4923',   # 火
    '#498FCC',   # 水
    '#359697',   # 风
    '#6957C2',   # 雷
    '#66AD16',   # 草
    '#35AACC',   # 冰
    '#CC9046',   # 岩
    # ---- 稀有度与品牌 ----
    '#DCA454',   # 五星金（祈愿光缝）
    '#9174A9',   # 四星紫
    '#54A4B4',   # 三星青
    '#7BB1FF',   # HoYoverse Malibu 蓝
    '#B14AED',   # 蓝紫渐变的另一端（只作渐变端点，不单独铺色）
}
# 有「族」列且值落在这里，才按美工层校验（普通艺术史流派卡不误伤）
BRAND_FAMILIES = {
    '企业美工', '游戏美工',            # 腾讯层
    '原神·界面', '原神·元素', '米哈游·品牌',  # 米哈游层
}
# 七元素语义色闭集：M03 一帧一码只能从这里取，且色由现场实物定
ELEMENTS = {
    '#EC4923': '火', '#498FCC': '水', '#359697': '风', '#6957C2': '雷',
    '#66AD16': '草', '#35AACC': '冰', '#CC9046': '岩',
}


def hex2rgb(s):
    s = (s or '').strip().lstrip('#')
    if len(s) == 3:
        s = ''.join(c * 2 for c in s)
    if len(s) != 6:
        raise ValueError(f'不是六位十六进制：{s!r}')
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a, b):
    """WCAG 对比度，与谁深谁浅无关。"""
    la, lb = luminance(hex2rgb(a) if isinstance(a, str) else a), \
        luminance(hex2rgb(b) if isinstance(b, str) else b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def parse_ratios(s):
    parts = [p.strip() for p in (s or '').replace('／', '/').split('/') if p.strip()]
    try:
        vals = [int(p) for p in parts]
    except ValueError:
        raise ValueError(f'面积比要四个整数：{s!r}')
    return vals


def dist(a, b):
    """两个颜色的 RGB 直线距离，够用来判断"是不是同一个颜色"。"""
    ra, rb = hex2rgb(a), hex2rgb(b)
    return sum((x - y) ** 2 for x, y in zip(ra, rb)) ** 0.5


def derived(row):
    """把「照片之外的比例」换算成整张画面的占比，用来和渲染结果对照。

    例：照片 66、面积比 56/24/14/6 → 整幅：纸 19.0 / 主 8.2 / 辅 4.8 / 强调 2.0。
    """
    ph = int(str(row.get('照片占比', '')).strip() or 60)
    rest = max(0, 100 - ph) / 100.0
    vals = parse_ratios(row.get('面积比'))
    return {k: round(v * rest, 1) for k, v in
            zip(('纸地', '主色', '辅色', '强调色'), vals)}


def check(row):
    """返回问题列表。空列表＝配色这关过了。"""
    bad = []
    name = row.get('流派') or row.get('载体') or '?'
    try:
        vals = parse_ratios(row.get('面积比'))
    except ValueError as e:
        return [f'{name}：{e}']
    if len(vals) != 4:
        bad.append(f'{name}：面积比要四个数（纸地/主/辅/强调），现在 {len(vals)} 个')
    elif sum(vals) != 100:
        bad.append(f'{name}：面积比加起来 {sum(vals)}，不是 100')
    else:
        if vals[3] > MAX_ACCENT:
            bad.append(f'{name}：强调色 {vals[3]}% 超过 {MAX_ACCENT}%，它已经是第二主色了')

    for k in ('纸地', '主色', '辅色', '强调色', '墨色'):
        v = (row.get(k) or '').strip().upper()
        if v in PURE:
            bad.append(f'{name}：{k} 用了纯黑／纯白 {v}，纸上没有这个颜色')

    try:
        c = contrast(row['墨色'], row['纸地'])
    except Exception as e:
        return bad + [f'{name}：{e}']
    if c < MIN_CONTRAST:
        bad.append(f'{name}：墨色／纸地对比度 {c:.1f}:1，低于 {MIN_CONTRAST}:1，小字会看不见')

    try:
        pairs = [('主色', '辅色'), ('主色', '强调色'), ('辅色', '强调色')]
        for x, y in pairs:
            if dist(row[x], row[y]) < 40:
                bad.append(f'{name}：{x}与{y}太近（RGB 距离 {dist(row[x], row[y]):.0f}），实际只有一个颜色')
                break
    except Exception:
        pass

    try:
        ph = int(str(row.get('照片占比', '')).strip() or 0)
        if ph and ph < MIN_PHOTO:
            bad.append(f'{name}：照片只占 {ph}%，低于 {MIN_PHOTO}%——照片要当版面本身，不能当插图')
    except ValueError:
        bad.append(f'{name}：照片占比不是数字：{row.get("照片占比")!r}')
    return bad


def is_brand(row):
    """这张卡属不属于美工层（腾讯 / 米哈游）。用「族」列判，不靠文件名猜。"""
    return (row.get('族') or '').strip() in BRAND_FAMILIES


def check_brand(row):
    """美工层专用：品牌色／语义色只能落在强调位。返回问题列表，空＝过。

    TDesign 明文写着「成功绿／警告橙／错误红只承担对应语义，不作为装饰色使用」；
    原神七元素色也是语义调色板，颜色即信息。把 #0052D9 或岩金 #CC9046 铺成纸地，
    是拿交互色／信息色当地毯，既违反出处，又会把照片压成一块发光贴片（绿A 的死法）。
    """
    bad = []
    name = row.get('流派') or '?'
    if not is_brand(row):
        return bad
    for k in ('纸地', '主色', '辅色', '墨色'):
        v = (row.get(k) or '').strip().upper()
        if v in BRAND:
            bad.append(f'{name}：品牌色 {v} 被放到「{k}」——它只能做那一处强调')
    acc = (row.get('强调色') or '').strip().upper()
    if acc not in BRAND:
        bad.append(f'{name}：强调色 {acc or "(空)"} 不在美工层登记的品牌／语义色里'
                   f'——这一层靠的就是那一处品牌色或一处元素色')
    try:
        vals = parse_ratios(row.get('面积比'))
        if len(vals) == 4 and vals[3] > 5:
            bad.append(f'{name}：强调色占 {vals[3]}%，本层应压到 ≤5%'
                       f'（「只做交互色／只勾一道边」）')
    except ValueError:
        pass
    return bad


def load(path=SCHOOLS):
    with open(path, encoding='utf-8-sig') as f:
        return [r for r in csv.DictReader(f) if (r.get('流派') or '').strip()]


# ---------- 预览 ----------
def _font(size):
    try:
        import fx
        return fx._font(size, bold=False)
    except Exception:
        from PIL import ImageFont
        return ImageFont.load_default()


def preview(path, rows=None, cols=2):
    """一张色板总览：每张流派卡一行，左边名字，右边按面积比分四条色带。"""
    from PIL import Image, ImageDraw
    rows = rows or load()
    W, H = 1180, 96
    per = (len(rows) + cols - 1) // cols
    sheet = Image.new('RGB', (W * cols, H * per), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    f_name, f_hex = _font(22), _font(15)
    for i, r in enumerate(rows):
        cx, cy = (i // per) * W, (i % per) * H
        paper = r['纸地']
        d.rectangle([cx, cy, cx + W - 1, cy + H - 1], fill=paper, outline="#DDD")
        try:
            vals = parse_ratios(r['面积比'])
        except ValueError:
            vals = [60, 25, 10, 5]
        colors = [r['纸地'], r['主色'], r['辅色'], r['强调色']]
        x0, x1, y0, y1 = cx + 300, cx + W - 16, cy + 14, cy + H - 14
        total = sum(vals) or 100
        cur = float(x0)
        for v, c in zip(vals, colors):
            w = (x1 - x0) * v / total
            d.rectangle([cur, y0, cur + w - 2, y1], fill=c, outline='#9A9A9A')
            cur += w
        ink = r['墨色']
        d.text((cx + 18, cy + 16), r['流派'][:14], font=f_name, fill=ink)
        d.text((cx + 18, cy + 48), f"{r['机制']} · {r['提取物']} · {r['面积比']}",
               font=f_hex, fill=ink)
        d.text((cx + 18, cy + 68), f"{r['纸地']} {r['主色']} {r['强调色']}",
               font=f_hex, fill=ink)
    sheet.save(path, quality=92)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--preview', metavar='OUT')
    ap.add_argument('--palette', action='append', default=None,
                    help='色板 CSV，可重复；不写则校验 流派库 + 腾讯美工库 + 米哈游美工库')
    a = ap.parse_args()
    paths = a.palette or [SCHOOLS, os.path.join(ASSETS, '腾讯美工库.csv'),
                          os.path.join(ASSETS, '米哈游美工库.csv'),
                          os.path.join(ASSETS, '电影海报库.csv')]
    rows = []
    for p in paths:
        if os.path.isfile(p):
            rows += load(p)
        elif a.palette:
            print(f'找不到色板：{p}')
            return 1
    if not rows:
        print('色板是空的')
        return 1
    bad = []
    n_brand = 0
    for r in rows:
        bad += check(r)
        if is_brand(r):
            n_brand += 1
            bad += check_brand(r)
    if a.preview:
        print('写图：', preview(a.preview, rows))
    if bad:
        print(f'配色问题 {len(bad)} 条：')
        for x in bad:
            print('  -', x)
        return 1
    print(f'{len(rows)} 张卡配色全部达标（对比度 ≥ {MIN_CONTRAST}:1、面积比 100、'
          f'强调 ≤ {MAX_ACCENT}%）')
    if n_brand:
        print(f'其中 {n_brand} 张美工层卡另过一条：品牌／元素色只在强调位、且 ≤5%')
    return 0


if __name__ == '__main__':
    sys.exit(main())
