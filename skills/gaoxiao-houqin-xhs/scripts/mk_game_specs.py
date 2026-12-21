#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成游戏美工「原版规格复刻图」与官方出处清单。

重要：这些图是**按已核实规格用代码复刻的对照图**，不是腾讯／米哈游官方美术资源。
官方 UI 截图、角色立绘、图标、logo 一律不整图内置、不进成图、不对外发布。
出处与口径见 references/original-materials.md。

    python scripts/mk_game_specs.py
"""
import os
import io
import sys
import math

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import materials as M                                    # noqa: E402

GAME = M.GAME
W, H = 1200, 800
PAPER, INK, MUTED = '#F2F1ED', '#222B3A', '#6B6A65'
NAVY, PALE = '#1B2233', '#EDEEF2'
TBLUE, WGREEN, GOLD = '#0052D9', '#07C160', '#C8AA6E'
MIDNIGHT, FIVEGOLD = '#1A2030', '#DCA454'
BRIGHT, DARKPOPUP = '#E3E2DD', '#3F4555'
HOYO, PURPLE = '#7BB1FF', '#B14AED'

FOOT = '规格复刻 · 非官方美术资源 · 只作风格基准，不进成图 · 出处见 assets/原版素材/游戏官方出处.tsv'


def frame(title, sub, dark=False):
    bg = NAVY if dark else PAPER
    fg = PALE if dark else INK
    soft = '#9DA3AD' if dark else MUTED
    cv = Image.new('RGB', (W, H), bg)
    d = ImageDraw.Draw(cv)
    d.text((40, 26), title, font=M._font(33, True), fill=fg)
    d.text((40, 74), sub, font=M._font(17), fill=soft)
    d.line([(40, 112), (W - 40, 112)], fill=soft, width=1)
    d.line([(40, H - 62), (W - 40, H - 62)], fill=soft, width=1)
    d.text((40, H - 48), FOOT, font=M._font(15), fill=soft)
    return cv, d, fg, soft


def txt(d, xy, s, size=17, fill=None, bold=False):
    d.text(xy, s, font=M._font(size, bold), fill=fill)


def cut_rect(d, box, cut, fill, corners=('tl',), outline=None, width=1):
    x0, y0, x1, y1 = box
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    out = []
    for i, p in enumerate(pts):
        corner = [('tl'), ('tr'), ('br'), ('bl')][i]
        if corner in corners:
            # 在角两侧各退 cut，形成斜切口
            prev = pts[(i - 1) % 4]
            nxt = pts[(i + 1) % 4]
            def toward(a, b):
                dx, dy = b[0] - a[0], b[1] - a[1]
                L = max(1, math.hypot(dx, dy))
                return (a[0] + dx * cut / L, a[1] + dy * cut / L)
            out.append(toward(p, prev))
            out.append(toward(p, nxt))
        else:
            out.append(p)
    d.polygon(out, fill=fill)
    if outline:
        d.line(out + [out[0]], fill=outline, width=width, joint='curve')


def diamond(d, cx, cy, r, fill):
    d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=fill)


def shear_text(layer, deg=8):
    s = math.tan(math.radians(deg))
    h = layer.height
    return layer.transform((layer.width + int(s * h) + 40, h), Image.AFFINE,
                           (1, -s, s * h / 2 + 20, 0, 1, 0),
                           resample=Image.BICUBIC)


def g01():
    cv, d, fg, soft = frame('G01  腾讯字体 · 8° 真斜体与切角',
                            'TTTGB-Medium：横笔仍水平、竖笔才斜；切角在左上，不是旋转', dark=True)
    layer = Image.new('RGBA', (720, 140), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.text((14, 12), '后勤资产处', font=M._font(76, True), fill=(237, 238, 242, 255))
    sh = shear_text(layer, 8)
    cv.paste(sh, (52, 156), sh)
    d.line([(52, 300), (700, 300)], fill='#5A6480', width=2)
    txt(d, (760, 322), '横笔平行于参考线（shear）', 16, '#AEB6C4')
    txt(d, (60, 315), 'X = x + tan(8°)·y − tan(8°)·H/2     ← shear，不是 rotate', 19, '#AEB6C4')
    cut_rect(d, (760, 170, 1080, 268), 26, TBLUE, corners=('tl',))
    txt(d, (812, 202), '确认', 34, '#FFFFFF', bold=True)
    txt(d, (760, 288), '左上切角 / 6px 圆角 / 一处蓝 ≤5%', 16, '#AEB6C4')
    rot = layer.rotate(-8, expand=True, resample=Image.BICUBIC)
    rot.putalpha(rot.getchannel('A').point(lambda v: int(v * .55)))
    cv.paste(rot, (80, 410), rot)
    d.line([(70, 400), (700, 565)], fill='#B03A2E', width=5)
    d.line([(700, 400), (70, 565)], fill='#B03A2E', width=5)
    d.line([(70, 578), (700, 578)], fill='#5A6480', width=2)
    txt(d, (760, 592), '横笔不平行于参考线（rotate）', 16, '#E8B4A8')
    txt(d, (760, 430), '旋转 8° ≠ 真斜体', 26, '#E8B4A8', bold=True)
    txt(d, (760, 478), '横笔一起转斜＝构成主义斜轴，', 17, '#AEB6C4')
    txt(d, (760, 506), '那是 tilt_field，不是腾讯字体。', 17, '#AEB6C4')
    txt(d, (60, 610), '借的是几何动作；品牌名、字标、logo 一概不进画面。', 18, soft)
    return cv


def g02():
    cv, d, fg, soft = frame('G02  TDesign · 12 栅格 / 圆角 / 四级灰',
                            '语义色不作装饰：品牌色只能落在强调位，且 ≤5%')
    gx0, gx1, gy0, gy1 = 60, 1140, 150, 610
    for i in range(13):
        x = gx0 + (gx1 - gx0) * i / 12
        d.line([(x, gy0), (x, gy1)], fill='#DCDAD4', width=1)
    d.rounded_rectangle([100, 190, 700, 560], radius=6, fill='#FFFFFF',
                        outline='#D8D6D0', width=1)
    for i, (label, col, sz) in enumerate([
            ('一级标题 · 600', '#1F2329', 30),
            ('二级标题 · 600', '#4E5969', 24),
            ('辅助说明 · 400', '#86909C', 20),
            ('禁用/占位 · 400', '#C9CDD4', 18)]):
        txt(d, (140, 225 + i * 78), label, sz, col, bold=(i < 2))
    d.rectangle([140, 505, 380, 525], fill=TBLUE)
    d.ellipse([400, 503, 424, 527], fill=WGREEN)
    txt(d, (140, 540), '一点蓝 + 一点绿，只做交互强调', 16, MUTED)
    txt(d, (760, 205), '色板', 24, fg, bold=True)
    for i, (c, name) in enumerate([
            (TBLUE, '腾讯蓝 #0052D9'), (WGREEN, '微信绿 #07C160'),
            ('#EDEEF2', '浅灰页底'), ('#FFFFFF', '白容器')]):
        y = 250 + i * 86
        d.rectangle([760, y, 830, y + 58], fill=c, outline='#C9C7C1', width=1)
        txt(d, (850, y + 16), name, 18, fg)
    txt(d, (760, 610), '3px / 6px 圆角 · 400 / 600 两档字重', 17, MUTED)
    return cv


def g03():
    cv, d, fg, soft = frame('G03  腾讯企业族 tx_card · 白容器 + 一点蓝',
                            '8° 斜切角 + 四级灰刻度；六帧几何零变化')
    cut_rect(d, (110, 165, 1090, 640), 46, '#FFFFFF',
             corners=('tl',), outline='#D8D6D0', width=1)
    layer = Image.new('RGBA', (520, 110), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((10, 8), '一处现场记录',
                               font=M._font(56, True), fill=(31, 35, 41, 255))
    sh = shear_text(layer, 8)
    cv.paste(sh, (170, 215), sh)
    for i, (w, col) in enumerate([(320, '#4E5969'), (210, '#86909C'), (140, '#C9CDD4')]):
        y = 370 + i * 46
        d.rectangle([175, y, 175 + w, y + 12], fill=col)
    d.rectangle([175, 540, 300, 552], fill=TBLUE)
    txt(d, (175, 568), '蓝只这一处，面积 ≤5%', 17, MUTED)
    for i in range(4):
        x = 760 + i * 72
        d.line([(x, 250), (x, 250 + (26 if i % 2 else 44))], fill='#86909C', width=3)
    txt(d, (740, 320), '四级灰刻度', 17, MUTED)
    txt(d, (740, 360), '不是 HUD，不加长短条', 17, MUTED)
    txt(d, (110, 680), '白容器、浅灰页底、一处蓝、8° 斜切角——四样之外不再加。', 18, soft)
    return cv


def g04():
    cv, d, fg, soft = frame('G04  腾讯游戏族 tx_hud · 暗靛 + 一道鎏金',
                            'Spark More / 移动电竞 HUD：对角双切、分离式长短条、版心干净', dark=True)
    cut_rect(d, (70, 150, 1130, 660), 56, MIDNIGHT, corners=('tl', 'br'),
             outline='#2E3750', width=1)
    d.line([(120, 250), (1080, 250)], fill=GOLD, width=2)
    txt(d, (120, 268), '一道鎏金 #C8AA6E，只勾一条边，不做整圈边框', 17, '#B9BFCB')
    for i, (x, y, w) in enumerate([(120, 400, 300), (120, 440, 150),
                                   (120, 480, 220), (120, 520, 90)]):
        d.rounded_rectangle([x, y, x + w, y + 10], radius=3,
                            fill='#5A6480' if i % 2 else '#8B96AE')
    txt(d, (500, 410), '分离式长短条', 22, PALE, bold=True)
    txt(d, (500, 448), '两条一组，不连成一条刻度尺', 17, '#9DA3AD')
    txt(d, (500, 500), '版心留空：暗靛是纸地，不是给照片压冷色', 17, '#9DA3AD')
    txt(d, (120, 600), '对角双切 tl + br；右上会被 8° shear 推出画布，所以切左上。', 17, '#9DA3AD')
    return cv


def g05():
    cv, d, fg, soft = frame('G05  原神 · 七元素语义色表',
                            '色是编码不是装饰：由该帧 shows 里看得见的实物定', dark=True)
    elems = [('#EC4923', '火', '红叶·红砖'), ('#498FCC', '水', '浇水·水桶'),
             ('#359697', '风', '针叶·深绿'), ('#6957C2', '雷', '紫花·暮色'),
             ('#66AD16', '草', '绿篱·修剪'), ('#35AACC', '冰', '刷白·浅蓝'),
             ('#CC9046', '岩', '落叶·竹竿')]
    x0, bw, gap = 50, 148, 8
    for i, (c, name, obj) in enumerate(elems):
        x = x0 + i * (bw + gap)
        d.rectangle([x, 170, x + bw, 470], fill=c)
        txt(d, (x + 14, 190), name, 40, '#FFFFFF', bold=True)
        txt(d, (x + 12, 495), c, 17, PALE)
        txt(d, (x + 12, 524), obj, 17, '#C9CFDA')
    txt(d, (50, 590), '一组最多四种色；六帧排六色 = 帧序色阶 = 算法排的，不是语义编码。', 20, '#E8B4A8')
    txt(d, (50, 630), '社区色表非官方规范；色值可用，「该用在哪个位置」由零修图口径定。', 17, '#9DA3AD')
    return cv


def g06():
    cv, d, fg, soft = frame('G06  原神 · 明暗弹窗与五星金',
                            'UE 拾色器实测：亮色只在重要／特殊界面用')
    d.rounded_rectangle([60, 165, 570, 640], radius=8, fill=BRIGHT,
                        outline='#CFCBC2', width=1)
    d.rounded_rectangle([630, 165, 1140, 640], radius=8, fill=DARKPOPUP,
                        outline='#2C3241', width=1)
    txt(d, (90, 195), '亮弹窗 #E3E2DD', 24, INK, bold=True)
    txt(d, (660, 195), '暗弹窗 #3F4555', 24, PALE, bold=True)
    d.line([(90, 300), (540, 300)], fill=FIVEGOLD, width=9)
    d.line([(660, 300), (1110, 300)], fill=FIVEGOLD, width=9)
    for k in range(4):
        diamond(d, 160 + k * 100, 380, 9, INK)
        diamond(d, 730 + k * 100, 380, 9, '#E8E3D7')
    txt(d, (90, 440), '五星金 #DCA454 / 9px', 20, INK)
    txt(d, (90, 478), '星点在亮底用墨 #222B3A', 18, MUTED)
    txt(d, (660, 440), '同色同线宽', 20, PALE)
    txt(d, (660, 478), '白星点在暗底才看得见', 18, '#C9CFDA')
    txt(d, (60, 680), '2026-11-13 目检：暗缝在户外照片里被读成现场一根杆，故光柱缝改亮弹窗。', 17, soft)
    return cv


def g07():
    cv, d, fg, soft = frame('G07  祈愿光柱 · 斜缝构造（几何示意）',
                            '缝是挖掉照片露出的纸地；金线与星点只画在缝内，不叠照片像素')
    # 左：亮缝（正确）
    px, py, pw, ph = 60, 160, 520, 500
    d.rectangle([px, py, px + pw, py + ph], fill='#7C8A82')
    # 灰块只放几块浅灰形代表现场物件；不加斜纹——斜纹会让缝读成纹理里的杆
    for bx, by, bw, bh in [(px + 40, py + 90, 150, 84), (px + 310, py + 320, 160, 104)]:
        d.rectangle([bx, by, bx + bw, by + bh], fill='#8C988F')
    top = px + pw * .60
    bot = px + pw * .40
    sw = pw * .030
    d.polygon([(top - sw / 2, py), (top + sw / 2, py),
               (bot + sw / 2, py + ph), (bot - sw / 2, py + ph)], fill=BRIGHT)
    d.line([(top, py), (bot, py + ph)], fill=FIVEGOLD, width=9)
    for k in range(4):
        y = py + 70 + k * 120
        x = top + (bot - top) * (y - py) / ph
        diamond(d, int(x), y, 7, INK)
    txt(d, (60, 680), '顶 .60 → 底 .40 / 缝宽 3.0% / 亮弹窗 #E3E2DD', 18, fg, bold=True)
    # 右：暗缝（错误）
    qx = 660
    d.rectangle([qx, py, qx + 480, py + ph], fill='#7C8A82')
    for bx, by, bw, bh in [(qx + 40, py + 90, 140, 84), (qx + 290, py + 320, 150, 104)]:
        d.rectangle([bx, by, bx + bw, by + bh], fill='#8C988F')
    t2, b2 = qx + 480 * .60, qx + 480 * .40
    sw2 = sw * 2.2
    d.polygon([(t2 - sw2 / 2, py), (t2 + sw2 / 2, py),
               (b2 + sw2 / 2, py + ph), (b2 - sw2 / 2, py + ph)], fill=DARKPOPUP)
    d.line([(t2, py), (b2, py + ph)], fill=FIVEGOLD, width=9)
    d.line([(qx + 30, py + 30), (qx + 450, py + ph - 30)], fill='#B03A2E', width=5)
    d.line([(qx + 450, py + 30), (qx + 30, py + ph - 30)], fill='#B03A2E', width=5)
    txt(d, (660, 680), '暗缝 + 金线 = 现场又一根杆（已否掉）', 18, '#B03A2E', bold=True)
    return cv


def g08():
    cv, d, fg, soft = frame('G08  米哈游 · 星域极细线与蓝紫渐变',
                            'HoYoverse 蓝 #7BB1FF → #B14AED；极细线，不铺金边角隅', dark=True)
    a = tuple(int(HOYO[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(PURPLE[i:i + 2], 16) for i in (1, 3, 5))
    x0, y0, length, thick = 100, 300, 1000, 7
    for i in range(length):
        t = i / (length - 1)
        c = tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))
        d.line([(x0 + i, y0), (x0 + i, y0 + thick)], fill=c)
    for k in range(26):
        x = 100 + (k * 173) % 1000
        y = 200 + (k * 97) % 300
        if abs(y - y0) < 26:
            y += 60
        diamond(d, x, y, 2 + (k % 3), '#C8CEDA')
    txt(d, (100, 190), '一条极细渐变线 + 疏星点', 24, PALE, bold=True)
    txt(d, (100, 360), '#7BB1FF', 19, HOYO)
    txt(d, (960, 360), '#B14AED', 19, PURPLE)
    txt(d, (100, 470), '这一层只取色彩关系：取了渐变就不能再取 8° 几何动作。', 19, '#C9CFDA')
    txt(d, (100, 510), '整圈金边 / 四角花纹 / 满幅纹样 = 腾讯游戏族换皮，明确否掉。', 19, '#E8B4A8')
    txt(d, (100, 590), '照片一律 raw；纸地颗粒都不许碰到照片像素。', 18, '#9DA3AD')
    return cv


SOURCE_ROWS = [
    ('O01', '腾讯', 'TDesign 官方设计价值观', '官方',
     'https://static.tdesign.tencent.com/design',
     '品牌视觉与语义色口径来源；只取规格，不取 logo'),
    ('O02', '腾讯', 'TDesign Web 设计语言整理（色阶／栅格／字重／四级灰）', '第三方整理',
     'https://github.com/kryoncode/TDesign-DESIGN/blob/main/TDesign-DESIGN.md',
     'G02 的 12 栅格 / 3px·6px 圆角 / 400·600 两档字重'),
    ('O03', '腾讯', '腾讯字体 TTTGB-Medium（8° 真斜体与切角）', '公开报道',
     'https://baike.baidu.com/item/%E8%85%BE%E8%AE%AF%E5%AD%97%E4%BD%93',
     'G01 的 8° 与切角；shear 不是 rotate'),
    ('O04', '腾讯', '微信绿 #07C160 色值', '第三方色卡',
     'https://colorarchive.org/brands/wechat', '事实性 sRGB 值'),
    ('O05', '腾讯', '腾讯游戏「Spark More」品牌升级官方新闻', '官方',
     'https://gameinstitute.qq.com/news/detail/78', 'G04 游戏族出处'),
    ('O06', '腾讯', '移动电竞版式拆解（梯形阵列／动态栅格）', '第三方拆解',
     'https://www.opst.cn/26119.html', 'G04 HUD 长短条依据'),
    ('O07', '米哈游', '原神 UI 设计系统深度拆解（五层架构／七元素编码）', '第三方拆解',
     'http://mp.weixin.qq.com/s?__biz=MzY4NjI2ODAzMw==&mid=2247483737&idx=1&sn=e5ab7c5057586f3f9c939c1682e15caa',
     'G05 语义色编码依据'),
    ('O08', '米哈游', 'Curio《原神 UI 是什么风格》', '第三方拆解',
     'https://designbycurio.com/zh/learn/mihoyo-genshin-ui-2024',
     'G08 宇宙渐变与「密度即丰富感」'),
    ('O09', '米哈游', '《原神》UE 分析（明暗弹窗拾色器实测）', '第三方拆解',
     'http://mp.weixin.qq.com/s?__biz=MzUzMTc4MTk1NQ==&mid=2247483715&idx=1&sn=782543d3e973afa4ce227f9128c80849',
     'G06 的 #E3E2DD / #3F4555'),
    ('O10', '米哈游', '站酷《浅谈原神美术风格与 UI 视觉包装》', '第三方拆解',
     'https://m.zcool.com.cn/article/ZMTE4Mjg4NA==.html', 'G07 祈愿光柱'),
    ('O11', '米哈游', '萌娘百科 Genshincolor 七元素与品质色 HEX', '社区色表',
     'http://moegirl.org.cn/Template:Genshincolor/doc', 'G05 七个色号，非官方规范'),
    ('O12', '米哈游', '抽卡动画拆解（五星金流星）', '第三方拆解',
     'https://www.g7games.com/66535.html', 'G06 五星金 #DCA454'),
    ('O13', '米哈游', 'HoYoverse 品牌色 #7BB1FF', '第三方色卡',
     'http://brandfetch.com/hoyoverse.com', 'G08 渐变起点'),
    ('O14', '米哈游', 'HoYoverse 字标与蓝紫渐变圆环', '第三方整理',
     'https://1000logos.net/hoyoverse-logo/', 'G08 渐变终点 #B14AED'),
]


def write_sources():
    head = ['编号', '层', '名称', '类型', 'URL', '用途限制']
    with io.open(M.SOURCES, 'w', encoding='utf-8-sig', newline='') as f:
        import csv
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(SOURCE_ROWS)
        w.writerow(['—', '全部', '官方美术资源不整图内置', '口径',
                    '见 references/original-materials.md',
                    '角色立绘 / UI 截图 / 图标 / logo / 游戏截图：不下载、不进成图、不对外发布'])
    print(f'官方出处清单：{M.SOURCES}（{len(SOURCE_ROWS)} 条）')


def main():
    os.makedirs(GAME, exist_ok=True)
    makers = [('G01_腾讯字体8度真斜体', g01), ('G02_TDesign色板栅格', g02),
              ('G03_企业族白容器', g03), ('G04_游戏族暗靛HUD', g04),
              ('G05_原神七元素色表', g05), ('G06_明暗弹窗五星金', g06),
              ('G07_祈愿光柱斜缝', g07), ('G08_星域极细线', g08)]
    for name, fn in makers:
        im = fn()
        p = os.path.join(GAME, name + '.jpg')
        im.save(p, 'JPEG', quality=92)
        print('  OK ', os.path.basename(p), im.size)
    write_sources()
    M.build_index(M.load_meta())
    return 0


if __name__ == '__main__':
    sys.exit(main())
