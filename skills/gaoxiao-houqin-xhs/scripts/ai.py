# -*- coding: utf-8 -*-
"""产线 B（AI）的溯源与验收。

生图这件事本模块不做——由宿主的生图工具做（图生图）。本模块只管三件脚本判得了的事：
**记**（哪张真照片 + 哪段提示词 + 哪个文件）、**量**（生成帧和真照片是不是同一个场景）、
**看**（把真/生成并排成一张验收图 `_aiproof.jpg`）。

为什么必须有这一层：这个号卖的是「别人拍不到的现场」。一旦允许 AI，最坏的失效不是
画面不好看，而是**有一张 AI 图被当成实拍发出去，而发的人自己也忘了它是 AI 图**。
台账和验收图就是防这个的：交出去的六张里哪几张是生成的，机器说得出、也看得见。

## layout() 这个数能挡什么、挡不住什么（2026-10-25 在本组五对真/生成帧上量的）

    同一张图自相关            1.0
    饱和度 +40% / 压暗 30%     1.0 / 1.0      ← 对调色免疫，这是要的
    五张换骨帧（合格）        0.586 – 0.979
    两张无关照片             -0.179 / 0.325
    把源图整体挪 6% 像素      0.617           ← 落在合格带里，挡不住

所以 LAYOUT_MIN 只设在 0.45，含义是「这不是另一张照片」。**模型偷偷挪机位、改建筑轮廓、
把雕塑画成另一个形状，这个数量不出来**——换掉的面积越大分数越低（整片树冠换成毛线只有
0.586，比挪机位的 0.617 还低），拿它当严格闸门会误杀改动最狠、也最好的那几张。
真正拦这一条的是 `_aiproof.jpg`：用了 AI 就必须看这张图，和 `sheet` 必须看 `_cutproof.jpg`
同一条规矩。别再加第二个数值判据，先加的那几个都在 _cutproof 上翻过车。

用法：
    python ai.py log   F.json --out 投稿/out/F [--inventory 选片/inventory.json]
    python ai.py check --ledger 投稿/out/F/_ai.json
    python ai.py drift --real 原图.jpg --ai 生成.png
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 生成模式：每种改的东西不同，要防的错也不同。加一种就要同时说清「验收看什么」。
MODES = {
    'material': {
        'name': '换骨（只换表面材质，机位/几何/光影不动）',
        'watch': '物件轮廓与位置有没有被模型顺手改掉；背景里的人、车、字有没有被动过',
    },
    'insert': {
        'name': '植入（往真照片里加一个不存在的东西）',
        'watch': '影子方向与软硬、透视灭点、边缘白边——本技能还没实测过这一模式，用前先试',
    },
    'remove': {
        'name': '消除（抹掉画面里真有的东西：路人、杂物、车）',
        'watch': '2026-10-25 在 #69（逆光白桦道，七个行人）上实测三种做法，全都有确定的失败法：'
                 '① 整张重画——人抹干净了，但石球列被接长、背景楼和围栏被重绘、光斑挪位，'
                 '这张图不再是那个现场；② 按粗 mask 只贴洞里——手画的椭圆差 20px 就把真人糊成半透明鬼影；'
                 '③ 只把一块补丁交给模型再贴回——补丁内部的铺装缝/石球列/围栏与外部接不上，边界处断线。'
                 '结论：宿主这个生图工具做不了"只改这一块、别的一个像素不动"。'
                 '要用这一模式，得换带 mask 的局部修补模型（LaMa/SD-inpainting）＋分割出 tight mask，本机未装。'
                 '在此之前，车牌/正脸/铭牌一律走 fx.occlude（遮挡是看得见的处理，不假装那里没东西）。',
    },
    'restyle': {
        'name': '整图转绘（水彩/插画那一类）',
        'watch': '这一族学校已发过四篇，默认不许用（见配置 family_blocked.转绘）',
    },
}

LAYOUT_MIN = 0.45      # 只挡「另一张照片」，依据见模块头的量数

# 消除模式（mode=remove）不许抹掉的东西：**安全隐患**。
# 抹掉一辆乱停的自行车是美化，抹掉一个敞口的井是替处里说"这儿没有事"——后者是机构口径造假，
# 比不拍这张照片更糟。判据读的是我们自己写的 removed 描述，写错词会被误拦，改措辞即可。
HAZARD_WORDS = ['锥桶', '围挡', '警戒', '裸露', '破损', '裂缝', '塌陷', '积水', '井盖', '敞口',
                '未盖', '缺失', '倒伏', '断裂', '锈穿', '漏电', '隐患']
ASPECT_MAX = 0.06      # 源帧与生成帧长宽比不一致，缩到 3:4 会拉变形

# 《人工智能生成合成内容标识办法》第五条：服务提供者应当在生成合成内容的**文件元数据**中
# 添加隐式标识（内容属性、服务提供者名称或编码、内容编号）。配套强制性国标
# GB 45438-2025 用的是 TC260 命名空间的 XMP 字段，生图工具产出的 PNG 里就带着。
# 第十条：任何组织和个人不得恶意删除、篡改、伪造、隐匿标识。
# 我们这条产线把 768×1024 的母图重采样成 1242×1656 交付——PIL 另存会把 XMP 整段丢掉，
# 实测交付件里只剩 jfif。那不是"恶意删除"，但结果一样是标识没了，所以必须搬运。
AIGC_KEY = b'TC260:AIGC'


def xmp_packet(path):
    """原样取出文件里的 XMP 包（PNG 的 iTXt / JPEG 的 APP1 都能用字节扫出来）。"""
    with open(path, 'rb') as f:
        raw = f.read()
    m = re.search(b'<x:xmpmeta.*?</x:xmpmeta>', raw, re.S)
    return m.group(0) if m else b''


def read_label(path):
    """解析隐式标识里的字段。没有 AIGC 段就返回空 dict。"""
    p = xmp_packet(path)
    if not p or AIGC_KEY not in p:
        return {}
    m = re.search(rb'<TC260:AIGC>(.*?)</TC260:AIGC>', p, re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(1).decode('utf-8'))
    except Exception:
        return {'_raw': m.group(1)[:120].decode('utf-8', 'replace')}
    return {k: v for k, v in d.items() if isinstance(v, (str, int))}


def carry_label(master, delivered):
    """把母图的隐式标识原样搬进交付件：直接往 JPEG 里插 APP1 段，不重编码，像素一字节不动。"""
    p = xmp_packet(master)
    if not p:
        return {'ok': True, 'master_has_label': False, 'kept': False,
                'reason': '生图工具没在母图里写隐式标识，交付件也无从搬运——只能靠发布时主动声明兜底'}
    if AIGC_KEY not in p:
        return {'ok': True, 'master_has_label': False, 'kept': False,
                'reason': '母图的 XMP 里没有 AIGC 字段'}
    with open(delivered, 'rb') as f:
        raw = f.read()
    if re.search(b'<x:xmpmeta.*?</x:xmpmeta>', raw, re.S):
        return {'ok': True, 'master_has_label': True, 'kept': True, 'fields': read_label(delivered)}
    ns = b'http://ns.adobe.com/xap/1.0/\x00'
    seg = p[:65519]                      # APP1 长度域是 16 位，留足命名空间与长度字
    body = ns + seg
    block = b'\xff\xe1' + struct.pack('>H', len(body) + 2) + body
    if not raw.startswith(b'\xff\xd8'):
        return {'ok': False, 'master_has_label': True, 'kept': False,
                'reason': '交付件不是 JPEG，搬不了 APP1——得走 PNG 的 iTXt'}
    out = raw[:2] + block + raw[2:]
    with open(delivered, 'wb') as f:
        f.write(out)
    ok = xmp_packet(delivered) == p
    return {'ok': ok, 'master_has_label': True, 'kept': ok, 'fields': read_label(delivered),
            'reason': '' if ok else '搬过去了但字节不完全一致，别宣称原样携带'}


def md5(path, n=12):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()[:n]


def _gray(im, w=256):
    """按宽 256 归一的灰度数组；比例不同的两张先各自缩到同网格再比。"""
    if isinstance(im, str):
        im = Image.open(im)
    im = im.convert('L')
    h = max(2, int(round(im.height * w / im.width)))
    return np.asarray(im.resize((w, h), Image.BILINEAR), dtype=np.float32)


def _boxblur(a, r):
    """积分图盒式模糊，纯 numpy，不依赖 cv2。"""
    pad = np.pad(a, r, mode='edge')
    c = np.cumsum(np.cumsum(np.pad(pad, ((1, 1), (1, 1)), constant_values=0), axis=0), axis=1)
    k = float((2 * r + 1) ** 2)
    return (c[2 * r + 1:, 2 * r + 1:] - c[:-(2 * r + 1), 2 * r + 1:]
            - c[2 * r + 1:, :-(2 * r + 1)] + c[:-(2 * r + 1), :-(2 * r + 1)]) / k


def _feat(im, r=7):
    """梯度幅值 → 模糊 → 24×32。留「边界在哪儿」，扔亮度与颜色。"""
    gy, gx = np.gradient(_gray(im))
    a = _boxblur(np.hypot(gx, gy), r)
    return np.asarray(Image.fromarray(a).resize((24, 32)), dtype=np.float64).ravel()


def layout(a, b):
    """两张图的边界布局相关系数。1 = 边界位置一致；对调色免疫。"""
    x, y = _feat(a), _feat(b)
    x = x - x.mean()
    y = y - y.mean()
    d = float(np.sqrt((x * x).sum() * (y * y).sum()))
    return round(float((x * y).sum() / d), 3) if d else 0.0


def _lapvar(im):
    g = np.asarray(im.convert('L').resize((512, 683)), dtype=np.float64)
    k = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]])
    h, w = g.shape
    out = np.zeros((h - 2, w - 2))
    for i in range(3):
        for j in range(3):
            out -= k[i, j] * g[i:h - 2 + i, j:w - 2 + j]
    return float(out.var())


def drift(real, gen):
    """生成帧 vs 真照片的体检。ok=False 只在「像是另一张照片」或比例不符时报。"""
    a = real if isinstance(real, Image.Image) else Image.open(real)
    b = gen if isinstance(gen, Image.Image) else Image.open(gen)
    c = layout(a, b)
    ra, rb = a.size[0] / a.size[1], b.size[0] / b.size[1]
    s = {'layout': c, 'tex': round(_lapvar(b) / max(_lapvar(a), 1e-6), 2),
         'real_size': list(a.size), 'gen_size': list(b.size),
         'aspect_delta': round(abs(ra - rb) / ra, 3)}
    if c < LAYOUT_MIN:
        s['ok'] = False
        s['reason'] = (f'边界布局相关只有 {c}（<{LAYOUT_MIN}）——这基本不是原来那个场景了，'
                       '要么拿错了源图，要么模型重画了整张构图')
    elif s['aspect_delta'] > ASPECT_MAX:
        s['ok'] = False
        s['reason'] = f'长宽比偏了 {s["aspect_delta"]:.1%}，源帧与生成帧比例不一致，缩到 3:4 会拉变形'
    else:
        s['ok'] = True
        s['note'] = ('这个数只保证不是另一张照片；机位与轮廓有没有被改它量不出来，必须看 _aiproof.jpg'
                     + (f'（换掉的面积大，相关只有 {c}，更要逐张对）' if c < 0.7 else ''))
    return s


def harmonize(gen, real, strength=0.35):
    """把生成帧的 LAB 统计往真照片拉一点，让一组里 AI 帧与实拍帧不至于两套色温。

    只拉低频色，不动结构。0.35 是保守值——拉满会把 AI 帧的对比压平，反而更假。
    用不用、用多少，看 proof 决定，别默认开。
    """
    import cvkit
    im, s = cvkit.grade(gen, detail=0.0, clahe=0.0, ref=real, strength=strength)
    return im, s


def ai_entries(spec):
    out = []
    for i, im in enumerate(spec.get('images') or [], 1):
        blk = im.get('ai')
        if blk or im.get('recipe') == 'ai':
            out.append((i, im, blk or {}))
    return out


def record(spec, out_dir, inv=None):
    """给每个 AI 帧落一条台账。缺 base / master / disclose 直接抛错，不做「先记着再说」。"""
    import refs
    recs = []
    for i, im, blk in ai_entries(spec):
        base = blk.get('base') or im.get('src')
        master = blk.get('master')
        if not base:
            raise ValueError(f'第 {i} 帧是 AI，但没写 ai.base——它基于哪张真照片？')
        base_path = (refs.resolve(base, inv)
                     if (inv and isinstance(base, str) and base.startswith('#')) else base)
        if not os.path.isfile(base_path):
            raise ValueError(f'第 {i} 帧的 ai.base 指向不存在的文件：{base}')
        if not master or not os.path.isfile(master):
            raise ValueError(f'第 {i} 帧找不到生成文件 ai.master：{master!r}——'
                             '文件不在就不算生成过，不许留空台账')
        mode = blk.get('mode') or 'material'
        if mode not in MODES:
            raise ValueError(f'第 {i} 帧 mode={mode} 不在已定义模式里：{sorted(MODES)}')
        if not blk.get('disclose'):
            raise ValueError(f'第 {i} 帧没写 ai.disclose——AI 帧必须写清画面里哪部分是生成的')
        # 喂给模型的通常是真照片的一个 3:4 裁切。体检要跟这一帧比，不是跟整张原图比——
        # 拿原图比会先撞在长宽比上（实测 43.5%），把「喂进去的框」记进台账才是可复现的那一步。
        fed = base_path
        fed_saved = ''
        if blk.get('crop'):
            import fx
            c = blk['crop']
            fed = fx.cut(base_path, 621, 828, c.get('cx', .5), c.get('cy', .5), c.get('zoom', 1.0))
            # 把"喂给模型的那一框"也落盘：只记 cx/cy 的话，原图一动这套溯源就复原不出来
            fed_saved = os.path.abspath(os.path.join(out_dir, f'_fed_{i:02d}.jpg'))
            fed.convert('RGB').save(fed_saved, quality=95)
        # 成品里哪一半是生成的：duo 只有右半，整帧 AI 是全幅
        blk['gen_part'] = '右半' if im.get('recipe') == 'duo' else '全幅'
        recs.append({
            'frame': i, 'mode': mode, 'watch': MODES[mode]['watch'],
            'base_ref': blk.get('base_ref') or (base if str(base).startswith('#') else ''),
            'base_path': os.path.abspath(base_path),
            'base_md5': md5(base_path), 'fed_crop': blk.get('crop') or {'cx': .5, 'cy': .5, 'zoom': 1.0},
            'gen_part': blk.get('gen_part', '全幅'),
            'fed_saved': fed_saved,
            'master': os.path.abspath(master),
            'master_md5': md5(master), 'prompt': blk.get('prompt', ''),
            'tool': blk.get('tool', '宿主生图工具（图生图）'),
            'disclose': blk['disclose'], 'drift': drift(fed, master),
            'made_at': blk.get('made_at') or datetime.date.today().isoformat(),
        })
    os.makedirs(out_dir, exist_ok=True)
    p = os.path.join(out_dir, '_ai.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump({'group_key': spec.get('group_key'), 'line': spec.get('line', 'AI'),
                   'modes': {k: v['name'] for k, v in MODES.items()},
                   'thresholds': {'layout_min': LAYOUT_MIN, 'aspect_max': ASPECT_MAX},
                   'frames': recs}, f, ensure_ascii=False, indent=1)
    return p, recs


def check_ledger(path):
    """复验台账：文件还在不在、内容有没有被换过、每一帧有没有 disclose 与体检、标识还在不在。"""
    led = json.load(open(path, encoding='utf-8'))
    bad = []
    for r in led.get('frames') or []:
        if not os.path.isfile(r['master']):
            bad.append(f'第 {r["frame"]} 帧的生成文件不在了：{r["master"]}')
        elif md5(r['master']) != r['master_md5']:
            bad.append(f'第 {r["frame"]} 帧的生成文件在交稿后被换过'
                       f'（{r["master_md5"]} → {md5(r["master"])}）')
        if not os.path.isfile(r['base_path']):
            bad.append(f'第 {r["frame"]} 帧的原图不在了：{r["base_path"]}')
        elif md5(r['base_path']) != r['base_md5']:
            bad.append(f'第 {r["frame"]} 帧的原图与台账不符——素材目录被动过')
        if not r.get('disclose'):
            bad.append(f'第 {r["frame"]} 帧没有 disclose 说明')
        d = r.get('drift') or {}
        if not d.get('ok', True):
            bad.append(f'第 {r["frame"]} 帧体检没过：{d.get("reason")}')
        # 交付件自己再看一遍，不信台账里那句"搬好了"
        dv = r.get('delivered')
        if dv:
            if not os.path.isfile(dv):
                bad.append(f'第 {r["frame"]} 帧的成品文件不在了：{dv}')
            elif (r.get('label') or {}).get('master_has_label') and not read_label(dv):
                bad.append(f'第 {r["frame"]} 帧的成品丢了 AIGC 隐式标识——'
                           '《标识办法》第十条禁止删除、篡改、伪造、隐匿标识')
    return bad


def proof(pairs, out, cell_w=430):
    """并排验收图：左真右生成，每对下面标体检数。用了 AI 就必须看这张，同 _cutproof 的规矩。"""
    from PIL import ImageDraw
    H = int(cell_w / 0.75)
    step = cell_w * 2 + 26
    S = Image.new('RGB', (len(pairs) * step + 26, H + 66), (24, 24, 24))
    d = ImageDraw.Draw(S)
    for k, (real, gen, label, st) in enumerate(pairs):
        x = 26 + k * step
        for j, im in enumerate((real, gen)):
            if isinstance(im, str):
                im = Image.open(im)
            t = im.convert('RGB').copy()
            t.thumbnail((cell_w, H))
            S.paste(t, (x + j * (cell_w + 26), 30))
            d.text((x + j * (cell_w + 26) + 4, 8),
                   ('真照片  ' if j == 0 else 'AI 生成  ') + label, fill=(255, 230, 120))
        d.text((x + 4, H + 42),
               f'边界布局 {st["layout"]}（只保证不是另一张图）  比例差 {st["aspect_delta"]:.1%}  '
               f'{"ok" if st["ok"] else "FAIL " + st.get("reason", "")}',
               fill=(200, 200, 200) if st['ok'] else (255, 120, 120))
    S.save(out, quality=90)
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('log')
    a.add_argument('spec')
    a.add_argument('--out', required=True)
    a.add_argument('--inventory', default=None)
    b = sub.add_parser('check')
    b.add_argument('--ledger', required=True)
    c = sub.add_parser('drift')
    c.add_argument('--real', required=True)
    c.add_argument('--ai', required=True)
    x = ap.parse_args()
    if x.cmd == 'drift':
        print(json.dumps(drift(x.real, x.ai), ensure_ascii=False))
        return 0
    if x.cmd == 'check':
        bad = check_ledger(x.ledger)
        for m in bad:
            print(' FAIL', m)
        if not bad:
            print('台账自洽：文件都在、md5 没变、每帧都有标注与体检')
        return 1 if bad else 0
    spec = json.load(open(x.spec, encoding='utf-8'))
    import refs
    inv = refs.load_inventory(spec, x.inventory)
    p, recs = record(spec, x.out, inv)
    for r in recs:
        d = r['drift']
        print(f'  第{r["frame"]}帧 {r["mode"]} base={r["base_ref"]} 布局={d["layout"]} '
              + ('ok' if d['ok'] else '!! ' + d['reason']))
    print(f'台账 -> {p}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
