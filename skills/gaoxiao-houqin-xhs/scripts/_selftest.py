# -*- coding: utf-8 -*-
"""技能自测：每个样例声明预期结果与必须命中的检查项，跑完逐条断言。

退出码 0 = 全部符合预期；1 = 有样例与预期不符。
反例失败是正常的，只有"反例没失败"或"正例失败"才算自测不通过。
"""
import json
import csv
import os
import shutil
import subprocess
import sys
import tempfile

SK = os.path.dirname(os.path.abspath(__file__))
INST = os.path.abspath(os.path.join(SK, '..', 'assets', 'instance.yanli.json'))

# 夹具照片名。以前 MAT 写死本机素材目录，换台机器自测就崩；
# 现在优先用真实素材（本机回归强度不变），找不到就自动生成合成夹具，
# 保证技能包解压到任意目录都能跑自测。可用 HOUQIN_MAT 显式指定素材根。
FIXTURE_FILES = [
    '0530a62bd70a019f47f639eeb330d9b5.jpg', '7e40ca354b4c8b7dee230be0ac84297d.jpg',
    '3f92c2c270e46d84f583a410305a624e.jpg', 'fa463e4687595b32c0ee31b5886f2448.jpg',
    '0e80340bd7d2daddba04e3297fc64511.jpg', '2eda71d200de02e4466ef4eaa19dc076.jpg',
    '12b2b8b12e164d35bc068b2625190a63.jpg', '2f51f243a8c48375f93f15057be59165.jpg',
]


def _synth_fixture(root):
    """在临时目录造 8 张彼此不同的大图 + 一份 inventory.json，供无素材的机器跑自测。"""
    import numpy as _np
    from PIL import Image as _Im, ImageDraw as _Dr
    mdir = os.path.join(root, '素材')
    idir = os.path.join(root, '投稿', '选片')
    os.makedirs(mdir, exist_ok=True)
    os.makedirs(idir, exist_ok=True)
    yy, xx = _np.mgrid[0:1200, 0:1600]
    for k, n in enumerate(FIXTURE_FILES):
        p = os.path.join(mdir, n)
        if os.path.isfile(p) and os.path.getsize(p) > 10000:
            continue
        ph = k * 0.78
        r = (90 + 110 * _np.sin(xx / 190 + ph) ** 2 + yy / 26).astype('uint8')
        g = (70 + 120 * _np.cos(yy / 160 + ph * 1.3) ** 2 + xx / 34).astype('uint8')
        b = (80 + 100 * _np.sin((xx + yy) / 230 + ph) ** 2).astype('uint8')
        im = _Im.fromarray(_np.dstack([r, g, b]).astype('uint8'))
        d = _Dr.Draw(im)
        x0 = 120 + k * 155
        d.rectangle([x0, 160, x0 + 620, 900], fill=(30 + k * 22, 60 + k * 14, 110 + k * 11))
        d.ellipse([x0 + 90, 250, x0 + 530, 690], fill=(210 - k * 12, 150 + k * 10, 60 + k * 14))
        d.rectangle([0, 1020, 1600, 1200], fill=(40, 44, 50))
        im.save(p, quality=90)
    inv = {'dir': root,
           'photos': [{'i': i, 'path': os.path.join(mdir, FIXTURE_FILES[i % 8])}
                      for i in range(70)]}
    json.dump(inv, open(os.path.join(idir, 'inventory.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    return root


SYNTHETIC = False     # 是否用了无纹理的合成夹具；个别依赖真实照片纹理的用例要据此降级


def _fixture_root():
    global SYNTHETIC
    env = os.environ.get('HOUQIN_MAT')
    cands = [env] if env else []
    for root in cands:
        if root and all(os.path.isfile(os.path.join(root, '素材', n)) for n in FIXTURE_FILES):
            print(f'[夹具] 真实素材：{root}')
            return root
    root = os.path.join(tempfile.gettempdir(), 'houqin_selftest_fixtures_v1')
    print(f'[夹具] 本机无真实素材，使用合成夹具：{root}')
    SYNTHETIC = True
    return _synth_fixture(root)


MAT = _fixture_root()
S = lambda n: os.path.join(MAT, '素材', n)


def real_inventory():
    """找一份真实的素材清单。

    2026-11-12：项目目录重组后 `投稿/选片/` 没了，夹具挪到了各工程自己的 `_pick/` 下。
    硬编码单一路径会让 cv/ai/工具三组用例全部报"找不到素材清单"——那是夹具搬家，不是用例失败。
    找不到就返回 None，让用例走"跳过"，但要打印出来，不能悄悄当成通过。
    """
    cands = [
        os.path.join(MAT, '投稿', '选片', 'inventory.json'),
        os.path.join(MAT, '投稿', 'xhs1107', '_pick', 'inventory.json'),
        os.path.join(MAT, '投稿', 'xhs1112', '_pick', 'inventory.json'),
        os.path.join(MAT, '投稿', 'xhs1105', '_pick', 'inventory.json'),
    ]
    for p in cands:
        if os.path.isfile(p):
            return p
    return None

A, B, C = (S('0530a62bd70a019f47f639eeb330d9b5.jpg'),
           S('7e40ca354b4c8b7dee230be0ac84297d.jpg'),
           S('3f92c2c270e46d84f583a410305a624e.jpg'))
D, E, F = (S('fa463e4687595b32c0ee31b5886f2448.jpg'),
           S('0e80340bd7d2daddba04e3297fc64511.jpg'),
           S('2eda71d200de02e4466ef4eaa19dc076.jpg'))
# 注：原 F 用的 03932efa 被 ai/tamper 用例反复改写、已毁成缩略图，换成 2eda71
G, H = S('12b2b8b12e164d35bc068b2625190a63.jpg'), S('2f51f243a8c48375f93f15057be59165.jpg')

BODY = ['这六处框都是现场就有的，门框、窗框、栏杆、柱子，把手机塞进去就能框住。',
        '框住的那块亮，正常走过去是看不见的。',
        '框是现成的，路是天天走的，只是很少有人从这个角度往里看。',
        '你天天路过哪一个？']
ORDER = '天光 / 两排树 / 钟楼 / 校名石 / 花坛 / 露台'
HOOK = '六处框都是现场就有的'
SHOWS = ['一处被框住的天光', '两排树夹出的路', '窗玻璃后的钟楼',
         '两根旗杆后面的校名石', '栏杆底下的花坛', '玻璃栏板尽头的露台']


def spec(gk, fmt, srcs, **kw):
    d = {
        'group_key': gk, 'group_title': f'{gk} · 自测', 'format': fmt,
        'relation': '六张是同一条路的六个位置',
        'device': '六个框框住同一条路',
        'note_title': '这6处框，你天天路过', 'body': BODY,
        'tags': '#燕京理工学院 #小红书高校YOUNG计划 #校园风景 #秋天 #构图',
        'order': ORDER, 'shows': SHOWS, 'note': '自测夹具', 'cover_hook': HOOK,
        'instance_config': INST,
        'images': [{'recipe': 'plain', 'src': s, 'params': {'cx': .5, 'cy': .45}} for s in srcs],
    }
    d.update(kw)
    return d


# 每个样例跑在自己的语料目录里，peers 是同批的其他组，用来造跨组撞图
# 序号引用：造一份最小 inventory，验证 "#N" 能解析、手打路径会被挡
INV_PHOTOS = [{'i': k, 'path': os.path.abspath(p)} for k, p in
              enumerate([A, B, C, D, E, F, G, H])]

CASES = {
    # 正例：非阻塞机制、六个独立原图、图序与逐张描述一致
    't_ok.json': (spec('OK', '框中框', [A, B, C, D, E, F]), [], 0, []),
    # 正例：src 全部走 "#序号"
    't_ref.json': (spec('REF', '框中框', [f'#{k}' for k in range(6)], inventory='__INV__'),
                   [], 0, [], INV_PHOTOS),
    # 反例：有 inventory 却手打路径
    't_typed.json': (spec('TYP', '框中框', [A, B, C, D, E, F], inventory='__INV__'),
                     [], 1, ['选片用序号'], INV_PHOTOS),
    # 反例：序号挪位后指纹对不上，必须在出图前就炸，不能静默换图
    't_stale.json': (spec('STL', '框中框', [f'#{k}:ffffffff' for k in range(6)], inventory='__INV__'),
                     [], 0, [], INV_PHOTOS, '已失效'),
    # 反例：机制撞已发（遮挡揭示 → 遮挡）。
    # 提纯库（2026-11-12）已删掉遮挡揭示——它属 hard block 族，本来就交不出去。
    # 这条留着的目的是单独验"撞车"这个分支，所以给它一个只含该载体的临时库。
    't_family.json': (spec('FAM', '遮挡揭示', [A, B, C, D, E, F]), [], 1, ['撞已发机制'],
                      None, None, [{'载体': '遮挡揭示', '状态': '已实现', '族': '遮挡'}]),
    # 反例：提纯时被淘汰的载体，库里没有了，闸门必须拒（防止旧稿换个名字混过去）
    't_cut.json': (spec('CUT', '极致特写', [A, B, C, D, E, F]), [], 1, ['载体可交付']),
    # 反例：载体不在库里，等于绕开机制比对
    't_nolib.json': (spec('NOLIB', '我自己编的载体', [A, B, C, D, E, F]), [], 1, ['载体可交付']),
    # 反例：同批另一组用了同一张原图
    't_dup.json': (spec('DUP', '框中框', [A, B, C, D, E, F]),
                   [spec('PEER', '框中框', [A, G, H, B, C, D])], 1, ['跨组撞原图']),
    # 反例：图序写了「蓝色雕塑」，逐张描述里没有
    't_shows.json': (spec('SHW', '框中框', [A, B, C, D, E, F],
                          order='遮阳伞 / 橙色椅子 / 蓝色雕塑 / 花箱 / 空椅 / 露台',
                          shows=['遮阳伞顶', '藤椅和橙色的椅子', '玻璃栏板和红砖楼',
                                 '一整箱鸡冠花的花箱', '四把空椅', '整张露台']), [], 1, ['图文对得上']),
    # 反例：标题一句钩子都没有（拆爆款拆到的：标题要在 2 秒里给一个点进来的理由）
    't_title.json': (spec('TTL', '框中框', [A, B, C, D, E, F],
                          note_title='校园里的框景若干'), [], 1, ['标题有钩子']),
    # 反例：没写首图冲突（封面 0.3 秒定生死，反差要压在首图）
    't_cover.json': (spec('CVR', '框中框', [A, B, C, D, E, F], cover_hook=''), [], 1, ['封面有冲突']),
    # 反例：前 100 字全在抒情，没有一个可核对的具体
    't_anchor.json': (spec('ANC', '框中框', [A, B, C, D, E, F],
                           body=['这里的秋天很好看，风也温柔，'
                                 '走过的人都慢下来了，想把这样的日子留住。',
                                 '你路过过吗？']), [], 1, ['前100字有锚点']),
}


# (真素材序号, rect, 标签) —— rect 是照这些具体照片调出来的，不能换图用
CUT_GOOD = [(34, [.30, .28, .72, .92], '陶盆'), (4, [.28, .05, .78, .95], '红花雕塑'),
            (12, [.18, .40, .72, .98], '千日红'), (48, [.12, .22, .62, .86], '万寿菊'),
            (63, [.20, .20, .80, .84], '黄菊')]
CUT_BAD = (20, [.10, .10, .90, .90], '海棠特写')


def cv_cases(root):
    """OpenCV 那批的三条：摆盘能出图并自动落待核图；坏抠图要当场拦；同 spec 重跑必须逐字节一样。

    第三条是这轮真发现的洞——grabCut 内部 kmeans 不钉种子时，同一张同一框连跑四次
    粗糙度能出 4.88 / 4.90 / 6.02 / 6.56，跨度大到翻转合格判定。
    """
    import hashlib
    out = []
    real = real_inventory()
    if not real:
        return [('cv(跳过)', ['找不到素材清单（投稿/选片 或各工程 _pick/）——先跑 pick.py 再验 cv 用例'])]
    by_i = {r['i']: r['path'] for r in json.load(open(real, encoding='utf-8'))['photos']}
    want = [c[0] for c in CUT_GOOD] + [CUT_BAD[0]]
    if any(w not in by_i for w in want):
        return [('cv(跳过)', [f'素材清单里缺序号 {sorted(set(want) - set(by_i))}'])]
    photos = [{'i': k, 'path': by_i[idx]} for k, idx in enumerate(want)]

    def mk_items(bad=False):
        srcs = [f'#{k}' for k in range(len(CUT_GOOD))]
        items = [{'src': s, 'rect': r, 'tag': t} for s, (i, r, t) in zip(srcs, CUT_GOOD)]
        if bad:
            items.append({'src': f'#{len(want) - 1}', 'rect': CUT_BAD[1], 'tag': CUT_BAD[2]})
        return items

    for name, items, gk, want_fail in (('sheet', mk_items(), 'CVOK', False),
                                       ('badcut', mk_items(bad=True), 'CVBAD', True)):
        if want_fail and SYNTHETIC:
            # 合成夹具是无纹理色块；grabCut「坏抠图」阈值是按真实照片纹理调的
            # （CUT_BAD 注释写明 rect 照具体照片调、不能换图）。不伪造判据、
            # 不静默跳过：显式标注为「干净环境未验证」，有真实素材时照常严格跑。
            out.append(('cv/badcut(跳过)', [
                '合成夹具为无纹理色块，坏抠图阈值依赖真实照片纹理，无法复现；'
                '本用例在干净环境未验证，需含完整序号的真实素材清单才会严格跑。']))
            continue
        d = os.path.join(root, 'cv_' + name)
        os.makedirs(d)
        invp = os.path.join(d, 'inventory.json')
        json.dump({'dir': MAT, 'photos': photos}, open(invp, 'w', encoding='utf-8'),
                  ensure_ascii=False)
        sp = spec(gk, '一盘', [f'#{k}' for k in range(6)], inventory=invp)
        sp['images'] = [{'recipe': 'sheet', 'src': '#0',
                         'params': {'layout': 'grid', 'items': items}}]
        p = os.path.join(d, f'{name}.json')
        json.dump(sp, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        b = subprocess.run([sys.executable, os.path.join(SK, 'build_docx.py'), p, '--out', d],
                           capture_output=True)
        err = b.stderr.decode('utf-8', 'replace')
        gp = os.path.join(d, gk)
        if want_fail:
            if not b.returncode:
                out.append((f'cv/{name}', ['坏抠图没被拦下，仍然出了图']))
            elif '抠图不合格' not in err:
                out.append((f'cv/{name}', [f'拦下了但理由不对：{err[-200:]}']))
            else:
                out.append((f'cv/{name}', []))
            continue
        bad = []
        if b.returncode:
            bad.append('五个好例被拦了：' + err[-260:])
        if not os.path.isfile(os.path.join(gp, f'{gk}_01.jpg')):
            bad.append(f'没出图（{gk}_01.jpg 不存在）')
        if not os.path.isfile(os.path.join(gp, '_cutproof.jpg')):
            bad.append('没自动落 _cutproof.jpg——数值判据盖不住"连背景一起抠回来"，必须靠它')
        out.append((f'cv/{name}', bad))

    d = os.path.join(root, 'cv_repro')
    os.makedirs(d)
    invp = os.path.join(d, 'inventory.json')
    json.dump({'dir': MAT, 'photos': photos}, open(invp, 'w', encoding='utf-8'),
              ensure_ascii=False)
    sp = spec('CVREP', '一盘', [f'#{k}' for k in range(6)], inventory=invp)
    sp['images'] = [{'recipe': 'sheet', 'src': '#0',
                     'params': {'layout': 'grid', 'items': mk_items()}}]
    p = os.path.join(d, 'repro.json')
    json.dump(sp, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    digests = []
    for run in ('r1', 'r2'):
        subprocess.run([sys.executable, os.path.join(SK, 'build_docx.py'), p, '--out',
                        os.path.join(d, run)], capture_output=True)
        g2 = os.path.join(d, run, 'CVREP')
        h = hashlib.md5()
        for f in sorted(os.listdir(g2)):
            if f.endswith('.jpg') and not f.startswith('_'):
                h.update(open(os.path.join(g2, f), 'rb').read())
        digests.append(h.hexdigest())
    out.append(('cv/repro', [] if digests[0] == digests[1] and digests[0]
                else [f'同 spec 两次出图不一致：{digests[0][:8]} vs {digests[1][:8]}']))
    return out


def ai_cases(root):
    """产线 B 的四条：能出包并自动落台账与验收图；缺标注/缺文件当场拦；
    交稿后偷换生成文件必须被复验抓出来；restyle（整图转绘）不许用。

    这里把 master 直接指向真照片本身——测的是"溯源与验收这套管子通不通"，
    不是测模型画得像不像，后者只能靠人看 _aiproof.jpg。
    """
    import hashlib
    out = []
    real = real_inventory()
    if not real:
        return [('ai(跳过)', ['找不到素材清单（投稿/选片 或各工程 _pick/）'])]
    from PIL import Image as _Im
    paths = [r['path'] for r in json.load(open(real, encoding='utf-8'))['photos']
             if _Im.open(r['path']).size[0] >= 1200][:6]   # 跳过被毁的缩略图，别拿它当母图
    # 把图复制进临时目录再用：tamper 用例会改写 master，直接指向素材库会**把源照片毁掉**
    # （2026-10-26 真实发生过：素材/03932efa…jpg 被改成 300×400，原图已不可恢复）
    safe = []
    for k, src in enumerate(paths):
        dst = os.path.join(root, f'real_{k}.jpg')
        shutil.copy2(src, dst)
        safe.append(dst)
    paths = safe
    photos = [{'i': k, 'path': p} for k, p in enumerate(paths)]

    # 生成帧母版必须与投喂裁切同比例（3:4），否则台账体检会判"长宽比偏了"——
    # 真实产线里生成图就是 3:4 的交付尺寸。之前这里直接拿横构图源照片当母版，
    # 一旦夹具恢复就会 FAIL（这条用例因此被静默跳过了很久）。
    import fx as _fx
    master0 = os.path.join(root, 'master0.jpg')
    _fx.cut(safe[0], 621, 828, .5, .5, 1.0, raw=True).save(master0, quality=95)

    def build(name, mutate=None, gk='AI'):
        d = os.path.join(root, 'ai_' + name)
        os.makedirs(d)
        invp = os.path.join(d, 'inventory.json')
        json.dump({'dir': MAT, 'photos': photos}, open(invp, 'w', encoding='utf-8'),
                  ensure_ascii=False)
        sp = spec(gk, '织物化', [f'#{k}' for k in range(6)], inventory=invp, line='AI')
        sp['note'] = ('自测夹具：第 1 帧是 AI 换骨，其余为原片裁切。'
                      '发布时走【笔记内容声明】勾选【笔记含AI合成内容】。')
        sp['images'][0] = {
            'recipe': 'ai', 'src': '#0',
            'params': {'master': master0, 'cx': .5, 'cy': .5, 'zoom': 1.0},
            'ai': {'mode': 'material', 'base': '#0', 'master': master0,
                   'crop': {'cx': .5, 'cy': .5, 'zoom': 1.0},
                   'prompt': 'selftest fixture prompt',
                   'disclose': '这一帧的毛线是生成的'}}
        if mutate:
            mutate(sp)
        p = os.path.join(d, f'{name}.json')
        json.dump(sp, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        b = subprocess.run([sys.executable, os.path.join(SK, 'build_docx.py'), p, '--out', d],
                           capture_output=True)
        # 织物化／AI换骨 2026-11-12 被提纯出库，但这批用例验的是"材质族 soft + AI 台账"，
        # 给它一份只含这两个载体的临时库，别为了一条用例把提纯库改回去。
        libp = os.path.join(d, 'library.csv')
        with open(libp, 'w', encoding='utf-8-sig', newline='') as lf:
            w = csv.DictWriter(lf, fieldnames=['载体', '状态', '族'])
            w.writeheader()
            w.writerows([{'载体': '织物化', '状态': '已实现', '族': '材质'},
                         {'载体': 'AI换骨', '状态': '已实现', '族': '材质'}])
        g = subprocess.run([sys.executable, os.path.join(SK, 'check_gate.py'), p,
                            '--instance', INST, '--corpus', d, '--out', d,
                            '--library', libp],
                           capture_output=True)
        return d, b, g, g.stdout.decode('utf-8', 'replace')

    # 1) 正例：出包 + 台账 + 验收图 + 文稿里的 AI 声明
    d, b, g, gate = build('ok')
    bad = []
    if b.returncode:
        bad.append('正例被拦：' + b.stderr.decode('utf-8', 'replace')[-260:])
    for f in ('_ai.json', '_aiproof.jpg'):
        if not os.path.isfile(os.path.join(d, 'AI', f)):
            bad.append(f'没自动落 {f}')
    if 'AI 生成声明' not in _docx_text(os.path.join(d, 'AI', '文案.docx')):
        bad.append('文稿里没有「AI 生成声明」这一段——交稿的人拿不到"哪几张是生成的"')
    if g.returncode:
        bad.append('闸门退出码 %d（材质族只是 soft，应当 WARN 不 FAIL）' % g.returncode)
    out.append(('ai/ok', bad))

    # 2) 反例：没写 disclose 就不许记账
    d, b, g, gate = build('nodisclose', lambda sp: sp['images'][0]['ai'].pop('disclose'))
    err = b.stderr.decode('utf-8', 'replace')
    out.append(('ai/nodisclose',
                [] if b.returncode and 'disclose' in err else
                [f'缺 disclose 没被拦下（rc={b.returncode}）']))

    # 3) 反例：master 文件不存在＝没真生成过
    def kill(sp):
        sp['images'][0]['ai']['master'] = sp['images'][0]['params']['master'] = \
            os.path.join(root, 'ai_absent.png')
    d, b, g, gate = build('nomaster', kill)
    err = b.stderr.decode('utf-8', 'replace')
    out.append(('ai/nomaster',
                [] if b.returncode and 'master' in err else
                [f'生成文件不存在却仍然出图（rc={b.returncode}）；报错：{err[-160:]}']))

    # 4) 反例：交稿之后偷偷换掉生成文件
    d, b, g, gate = build('tamper')
    led = os.path.join(d, 'AI', '_ai.json')
    master = json.load(open(led, encoding='utf-8'))['frames'][0]['master']
    from PIL import Image
    Image.open(master).resize((300, 400)).save(master, quality=60)
    p = os.path.join(d, 'tamper.json')
    g = subprocess.run([sys.executable, os.path.join(SK, 'check_gate.py'), p,
                        '--instance', INST, '--corpus', d, '--out', d], capture_output=True)
    gate = g.stdout.decode('utf-8', 'replace')
    out.append(('ai/tamper',
                [] if g.returncode and 'AI 台账与验收图' in gate else
                ['交稿后换了生成文件，复验没抓出来']))

    # 5) 反例：restyle（整图转绘）撞已发的水彩/插画那一族
    def restyle(sp):
        sp['images'][0]['ai']['mode'] = 'restyle'
    d, b, g, gate = build('restyle', restyle)
    out.append(('ai/restyle',
                [] if g.returncode and 'AI 可追溯可标注' in gate else
                ['声明 restyle 整图转绘却没被挡下——这一族学校发过四篇']))

    # 5b) 消除模式：没列「抹掉了什么」要挡；列了隐患词更要挡；合规的杂物不许误拦
    def rm_nolist(sp):
        sp['images'][0]['ai']['mode'] = 'remove'
    d, b, g, gate = build('rm_nolist', rm_nolist)
    out.append(('ai/remove-nolist',
                [] if g.returncode and 'AI 可追溯可标注' in gate else
                ['mode=remove 却没写 ai.removed，闸门没挡']))

    def rm_hazard(sp):
        sp['images'][0]['ai']['mode'] = 'remove'
        sp['images'][0]['ai']['removed'] = ['井圈缺失的那块盖板']
    d, b, g, gate = build('rm_hazard', rm_hazard)
    out.append(('ai/remove-hazard',
                [] if g.returncode and '隐患词' in gate else
                ['抹掉安全隐患（缺失盖板）没被挡下——这等于替处里说「这儿没有事」']))

    def rm_ok(sp):
        sp['images'][0]['ai']['mode'] = 'remove'
        sp['images'][0]['ai']['removed'] = ['一辆乱停的自行车', '两个塑料袋']
    d, b, g, gate = build('rm_ok', rm_ok)
    hit = [l for l in gate.splitlines() if 'AI 可追溯可标注' in l and 'FAIL' in l]
    out.append(('ai/remove-ok',
                ['合规的消除被误拦：' + hit[0][:120]] if hit else []))

    # 5c) 遮挡：只许改框内的像素，框外必须逐字节相同；退化的框要当场报错
    def occ():
        import fx as _fx
        base = _fx.Image.new('RGB', (400, 400))
        base.putdata([((x * 3) % 256, (y * 5) % 256, (x * y) % 256)
                      for y in range(400) for x in range(400)])
        box = (100, 100, 200, 200)
        strips = [(0, 0, 400, 100), (0, 200, 400, 400), (0, 100, 100, 200), (200, 100, 400, 200)]
        prob = []
        for how in ('blur', 'pixel', 'dark'):
            b = _fx.occlude(base.copy(), [[.25, .25, .5, .5]], how=how)
            if list(base.crop(box).getdata()) == list(b.crop(box).getdata()):
                prob.append(f'{how} 没改框内任何像素')
            for s in strips:
                if list(base.crop(s).getdata()) != list(b.crop(s).getdata()):
                    prob.append(f'{how} 动了框外 {s}（遮挡必须只改框内）')
                    break
        try:
            _fx.occlude(base, [[.5, .5, .5, .5]])
            prob.append('退化的框没报错')
        except ValueError:
            pass
        try:
            _fx.occlude(base, [[.25, .25, .5, .5]], how='sharpen')
            prob.append('未知遮挡方式没报错')
        except ValueError:
            pass
        return prob
    out.append(('fx/occlude', occ()))

    # 6) 反例：只声明产线 B，一帧都没挂 ai 块
    def strip_ai(sp):
        sp['images'][0]['recipe'] = 'plain'
        sp['images'][0].pop('ai')
    d, b, g, gate = build('lineonly', strip_ai)
    out.append(('ai/lineonly',
                [] if g.returncode and 'AI 可追溯可标注' in gate else
                ['声明了产线 B 却没有可追的帧，闸门没挡']))

    # 7) 提示词边界：否定式（no logo / no watermark）不许误判，真点名画风与商标的必须挡
    def neg(sp):
        sp['images'][0]['ai']['prompt'] = ('knit the trunk in cream wool; '
                                           'no text, no watermark, no logo')
    d, b, g, gate = build('promptneg', neg)
    hit = [l for l in gate.splitlines() if 'AI 提示词边界' in l and 'FAIL' in l]
    out.append(('ai/promptneg',
                ['否定式提示词被误判成违规：' + hit[0][:120]] if hit else []))

    def bad(sp):
        sp['images'][0]['ai']['prompt'] = 'make it in the style of 宫崎骏, with the 校徽 on it'
    d, b, g, gate = build('promptbad', bad)
    out.append(('ai/promptbad',
                [] if g.returncode and 'AI 提示词边界' in gate else
                ['提示词点名画风与商标却没挡下——平台把"模仿受版权保护的作品"列为 AI 侵权']))

    # 8) 反例：AI 帧超过常规上限（>3/6）又没写理由
    def many(sp):
        for k in (1, 2, 3):
            sp['images'][k + 1] = dict(sp['images'][0])
    d, b, g, gate = build('majority', many)
    out.append(('ai/majority',
                [] if g.returncode and 'AI 帧占比' in gate else
                ['四帧生成、没写 ai_majority 理由，闸门没挡']))
    return out


def _docx_text(path):
    import zipfile
    import re
    try:
        with zipfile.ZipFile(path) as z:
            return re.sub(r'<[^>]+>', '', z.read('word/document.xml').decode('utf-8', 'replace'))
    except Exception:
        return ''



def tool_cases(root):
    """工具层：raw 能不能绕过预设、retouch 是否确定且中性可还原、
    闸门会不会对「没表态调色」和「远近同框几何对不上」出声。"""
    import fx
    out = []
    real = real_inventory()
    if not real:
        return [('工具层(跳过)', ['找不到素材清单（投稿/选片 或各工程 _pick/）'])]
    from PIL import Image as _Im
    paths = [r['path'] for r in json.load(open(real, encoding='utf-8'))['photos']
             if _Im.open(r['path']).size[0] >= 1200][:6]   # 跳过被毁的缩略图，别拿它当母图
    p0 = paths[0]

    a, b = fx.load(p0), fx.load(p0, raw=True)
    out.append(('fx/raw', ['raw=True 与默认预设出了同一张图——预设没被绕过']
                if a.tobytes() == b.tobytes() else []))

    prob = []
    neutral = fx.retouch(b, wb='auto', wb_gain=0, exposure=0, curve='none', clahe=0)
    if neutral.tobytes() != b.tobytes():
        prob.append('中性参数改了像素（wb_gain=0 / curve=none / exposure=0 应原样返回）')
    r1 = fx.retouch(b, wb='auto', wb_gain=.5, exposure=.05, curve='soft')
    r2 = fx.retouch(b, wb='auto', wb_gain=.5, exposure=.05, curve='soft')
    if r1.tobytes() != r2.tobytes():
        prob.append('同一组参数两次结果不同——不可复现')
    if r1.tobytes() == b.tobytes():
        prob.append('开了白平衡与曲线却一个像素没动')
    try:
        fx.retouch(b, curve='hard')
        prob.append('未知 curve 没报错')
    except ValueError:
        pass
    out.append(('fx/retouch', prob))

    pl = []
    k1, k2 = fx.look(b, 'film', 0.7), fx.look(b, 'film', 0.7)
    if k1.tobytes() != k2.tobytes():
        pl.append('look 同一参数两次结果不同')
    if k1.tobytes() == b.tobytes():
        pl.append('look 没改任何像素')
    try:
        fx.look(b, 'nope')
        pl.append('未知看相没报错')
    except ValueError:
        pass
    out.append(('fx/look', pl))

    def gate_of(name, mutate):
        d = os.path.join(root, 'tool_' + name)
        os.makedirs(d, exist_ok=True)
        invp = os.path.join(d, 'inventory.json')
        json.dump({'dir': MAT, 'photos': [{'i': k, 'path': p} for k, p in enumerate(paths)]},
                  open(invp, 'w', encoding='utf-8'), ensure_ascii=False)
        sp = spec('TL', '框中框', [f'#{k}' for k in range(6)], inventory=invp)
        if mutate:
            mutate(sp)
        sp_path = os.path.join(d, f'{name}.json')
        json.dump(sp, open(sp_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        subprocess.run([sys.executable, os.path.join(SK, 'build_docx.py'), sp_path, '--out', d],
                       capture_output=True)
        g = subprocess.run([sys.executable, os.path.join(SK, 'check_gate.py'), sp_path,
                            '--instance', INST, '--corpus', d, '--out', d], capture_output=True)
        return g.stdout.decode('utf-8', 'replace')

    g1 = gate_of('nograde', None)
    out.append(('gate/调色表态', [] if '调色已表态' in g1 and 'WARN' in g1 else
                ['没写 raw/prep.retouch，闸门没提醒这是调色']))

    def withraw(sp):
        for im in sp['images']:
            im.setdefault('params', {})['raw'] = True
    g2 = gate_of('withraw', withraw)
    out.append(('gate/raw 免提醒', ['写了 raw 还被提醒调色']
                if any('调色已表态' in l and 'WARN' in l for l in g2.splitlines()) else []))

    def badgeo(sp):
        sp['images'][0].update({'recipe': 'duo', 'src': '#0',
                                'params': {'gen': '#1', 'cx': .46, 'cy': .5, 'zoom': 1.6,
                                           'gcx': .95, 'gcy': .5, 'gzoom': 4.0, 'x': .52}})
    def withlook(sp):
        sp['look'] = {'name': 'film', 'strength': .7}
    g4 = gate_of('withlook', withlook)
    out.append(('gate/look 免提醒', ['写了 spec.look 还被提醒调色']
                if any('调色已表态' in l and 'WARN' in l for l in g4.splitlines()) else []))

    g3 = gate_of('badgeo', badgeo)
    out.append(('gate/远近同框几何', [] if '远近同框的几何' in g3 and 'WARN' in g3 else
                ['近景中心远在左半之外，闸门没出声']))

    # 过审口径：疑问句标题要提醒（过审 5 条全是陈述句，未过审 3 条里 2 条是疑问句）
    def asktitle(sp):
        sp['note_title'] = '把扫落叶刻进一叶宋版书？'
    g_ask = gate_of('asktitle', asktitle)
    out.append(('gate/标题疑问句', [] if ('标题不用疑问句' in g_ask and 'WARN' in g_ask) else
                ['疑问句标题没被提醒']))
    # 陈述句标题不该被误伤（用一条真过审的标题锁住反例）
    def okttitle(sp):
        sp['note_title'] = '一扇窗借来六处园子'
    g_ok = gate_of('oktitle', okttitle)
    out.append(('gate/陈述句标题不误报',
                ['陈述句标题被误判成疑问句']
                if any('标题不用疑问句' in l and 'WARN' in l for l in g_ok.splitlines()) else []))

    # 关系说得清：设计的第一步，六张之间没有可测关系就不许开工
    def norelation(sp):
        sp.pop('relation', None)
    g_rel0 = gate_of('norelation', norelation)
    out.append(('gate/关系必填', [] if 'FAIL' in g_rel0 and '关系说得清' in g_rel0 else
                ['没写 spec.relation，闸门没拦']))

    # 装置一句话：设计层的入口，没写就不许交（references/design-method.md）
    def nodevice(sp):
        sp.pop('device', None)
    g_dev0 = gate_of('nodevice', nodevice)
    out.append(('gate/装置必填', [] if 'FAIL' in g_dev0 and '装置一句话' in g_dev0 else
                ['没写 spec.device，闸门没拦']))

    def devcopy(sp):
        # device 直接抄载体名 = 只选了形式库，没想这组具体怎么做
        sp['device'] = sp['format']
    g_dev1 = gate_of('devcopy', devcopy)
    out.append(('gate/装置抄载体名', [] if ('装置不是载体名' in g_dev1 and 'WARN' in g_dev1) else
                ['device 抄了 format，闸门没提醒']))

    def devlong(sp):
        sp['device'] = '用一条硬边斜线把六张秋景从对角线位置整整齐齐地劈成两半'
    g_dev2 = gate_of('devlong', devlong)
    out.append(('gate/装置太长', [] if ('FAIL' in g_dev2 and '装置一句话' in g_dev2) else
                ['超长 device 没被拦']))

    # ---------------- 海报语法（poster.py）----------------
    import poster
    from PIL import Image as _I
    pp = []
    box = (100, 200, 700, 1200)
    for sh in poster.SHAPES:
        m = poster.shape_mask((1242, 1656), sh, box)
        a = _I.new('L', (1242, 1656), 0)
        if m.getbbox() is None:
            pp.append(f'{sh} 蒙版是空的')
            continue
        xs = [i for i in range(1242) if m.getpixel((i, 700))]
        ys = [i for i in range(1656) if m.getpixel((400, i))]
        if sh == 'lens':
            # 上一版把参数从 0 扫到 1，梭形只剩下半截：顶行必须有宽度、首尾必须收尖
            top = [i for i in range(1656) if m.getpixel((400, i))][:1]
            if not top or abs(top[0] - ys[0]) > 2:
                pp.append('lens 顶部没收到尖——又被切成半个梭了')
            if len(xs) < 300:
                pp.append(f'lens 中段只有 {len(xs)}px 宽，形状不对')
    if pp:
        out.append(('poster/形状蒙版', pp))
    else:
        out.append(('poster/形状蒙版', []))

    dp = []
    im1 = fx.render(p0, 'shape_window', {'shape': 'arch', 'field': '#EFE6D6'})
    if im1.size != (1242, 1656):
        dp.append(f'shape_window 出图 {im1.size}，不是 1242×1656')
    im2 = fx.render(p0, 'shape_window', {'shape': 'arch', 'field': '#EFE6D6'})
    if im1.tobytes() != im2.tobytes():
        dp.append('同一组参数两次结果不同——海报手法没走 seed，spec 落不了回放')
    if im1.tobytes() == fx.render(p0, 'plain', {}).tobytes():
        dp.append('shape_window 和 plain 出一样的图——分发没走到海报层')
    try:
        fx.render(p0, 'poster_nope', {})
        dp.append('未知手法没报错')
    except ValueError:
        pass
    out.append(('poster/分发与确定性', dp))

    gp = []
    g1x = poster.poster_bands(p0, {'gamma': 1.0, 'bands': 5, 'raw': True})
    g2x = poster.poster_bands(p0, {'gamma': 1.7, 'bands': 5, 'raw': True})
    m1 = sum(g1x.convert('L').getdata()) / (1242 * 1656)
    m2 = sum(g2x.convert('L').getdata()) / (1242 * 1656)
    if not m2 > m1 + 4:
        gp.append(f'gamma 1.0→1.7 平均亮度 {m1:.1f}→{m2:.1f}，没提亮——语义又反了，暗帧会被压成一片黑')
    out.append(('poster/gamma 提亮', gp))

    def posterfmt(sp):
        for k, im in enumerate(sp['images']):
            im['recipe'] = 'shape_duotone'
            im['params'] = {'ink': '靛', 'accent': '姜黄'}
    g5 = gate_of('posterfmt', posterfmt)
    out.append(('gate/海报手法免提醒', ['用了海报手法还被提醒调色表态']
                if any('调色已表态' in l and 'WARN' in l for l in g5.splitlines()) else []))

    BANDS = [{'cx': .5, 'cy': .5, 'zoom': 1.0}, {'cy': .55, 'zoom': 2.6}]

    def bandstack(sp):
        for im in sp['images']:
            im['recipe'] = 'band_stack'
            im['params'] = {'cx': .4, 'heights': [.30, .50], 'bands': BANDS,
                            'mark': 1, 'mark_on': 0, 'field': '#EFE6D6'}
    g6 = gate_of('bandok', bandstack)
    bad6 = [l for l in g6.splitlines() if '有效分辨率' in l and 'FAIL' in l]
    out.append(('gate/三段分辨率', ['带子不是 3:4，闸门却按 3:4 判：' + ';'.join(bad6)]
                if bad6 else []))

    def banddeep(sp):
        bandstack(sp)
        # 放大到"必糊"为止：倍数随源图宽度变，固定写 9 在 4096 宽的素材上只到 2.43×（还在 2.5 阈值内）。
        # 阈值是 2.5×，带子宽 1242*(1-2*inset)，所以要超过它需要 zoom > 2.5*w0/bw。
        w0 = _Im.open(paths[0]).size[0]
        bw = 1242 * (1 - 2 * 0.055)
        deep = (2.5 * w0 / bw) * 1.4
        for im in sp['images']:
            im['params']['bands'] = [BANDS[0], {'cy': .55, 'zoom': deep}]
    g7 = gate_of('bandbad', banddeep)
    out.append(('gate/三段分辨率能抓糊', [] if any('有效分辨率' in l and 'FAIL' in l
                                                for l in g7.splitlines())
                else ['放大 9 倍的带子没被抓到——这条判据是摆设']))

    # 流派与配色：艺术史那一层只管"取哪一样"，取错了要当场说
    def badschool(sp):
        sp['school'] = '我自己编的流派'
    g_s0 = gate_of('bschool', badschool)
    out.append(('gate/流派在库里',
                [] if 'FAIL' in g_s0 and '流派在库里' in g_s0 else ['库外流派没被拦下']))

    def mixschool(sp):
        sp['school'] = '园林借景·月洞'      # 这张卡挂的机制是「形窗」，而夹具 format 是「框中框」
    g_s1 = gate_of('mschool', mixschool)
    out.append(('gate/流派与机制打架',
                [] if any('流派与机制一致' in l and 'WARN' in l for l in g_s1.splitlines())
                else ['流派与 format 不一致没提醒']))

    def okschool(sp):
        sp['school'] = '园林借景·月洞'
        sp['format'] = '形窗'
    g_s2 = gate_of('okschool', okschool)
    out.append(('gate/流派对得上不误报',
                ['配对正确却被 WARN']
                if any('流派与机制一致' in l and 'WARN' in l for l in g_s2.splitlines()) else []))

    # split_field：四色版面必须真的画出四种颜色，否则又退回"一整块地"
    import numpy as _np
    _im = __import__('fx').render(paths[0], 'split_field',
                                  {'paper': '#EDE4D3', 'main': '#C1272D', 'dark': '#1B1917',
                                   'accent': '#C9A227', 'photo_w': .66, 'band_w': .08,
                                   'slant': .12, 'dark_h': .19, 'accent_h': .08})
    _a = _np.asarray(_im.convert('RGB')).reshape(-1, 3)
    _bad = []
    for _k, _c in [('纸', '#EDE4D3'), ('主', '#C1272D'), ('辅', '#1B1917'), ('强调', '#C9A227')]:
        _v = _np.array([int(_c[i:i + 2], 16) for i in (1, 3, 5)])
        _share = (abs(_a - _v).max(1) <= 8).mean()
        if not (0.005 <= _share <= 0.40):
            _bad.append(f'{_k}色占 {_share:.1%}')
    out.append(('fx/split_field 四色齐全', _bad))

    # tilt_field：照片必须真的斜置出血——四色要在，而且画面四角不能全是纸
    _im2 = __import__('fx').render(paths[0], 'tilt_field',
                                   {'paper': '#EDE4D3', 'main': '#C1272D', 'dark': '#1B1917',
                                    'accent': '#C9A227', 'deg': -10, 'cx': .30, 'cy': .50,
                                    'photo_w': 1.00, 'photo_h': 1.22, 'band': .07,
                                    'bar_h': .11, 'accent_w': .16})
    _b = _np.asarray(_im2.convert('RGB')).reshape(-1, 3)
    _paper = _np.array([237, 228, 211])
    _red = _np.array([193, 39, 45])
    _sh = lambda v: (abs(_b - v).max(1) <= 8).mean()
    _bad2 = []
    if not (0.03 <= _sh(_paper) <= 0.40):
        _bad2.append(f'纸地占 {_sh(_paper):.1%}，照片没出血或纸太多')
    if not (0.01 <= _sh(_red) <= 0.25):
        _bad2.append(f'主色占 {_sh(_red):.1%}，色带没画出来')
    out.append(('fx/tilt_field 斜置共边', _bad2))

    # 形窗太小＝图章：卡自己写着这条死法，闸门得真的出声
    def tinywin(sp):
        sp['format'] = '形窗'          # 这条检查只对形窗生效，夹具得换成形窗
        for im in sp['images']:
            im['recipe'] = 'shape_window'
            im['params'] = {'scale': .6}
    g_t0 = gate_of('tinywin', tinywin)
    out.append(('gate/形窗不能太小',
                [] if any('形窗不能太小' in l and 'WARN' in l for l in g_t0.splitlines())
                else ['window 缩到 0.6 也没提醒，照片会变成图章']))

    import palette as pal

    def prow(**kw):
        r = {'流派': '自测', '纸地': '#E8DCC0', '主色': '#2E6E8E', '辅色': '#8C5A3C',
             '强调色': '#B03A2E', '墨色': '#1C1A17', '面积比': '60/25/10/5', '照片占比': '60'}
        r.update(kw)
        return r
    pal_probes = [
        ('合规', prow(), False),
        ('对比度不足', prow(墨色='#C8BCA0'), True),
        ('面积比不到 100', prow(**{'面积比': '60/25/10'}), True),
        ('强调色过大', prow(**{'面积比': '60/10/10/20'}), True),
        ('用了纯黑', prow(纸地='#000000'), True),
        ('照片占比过低', prow(**{'照片占比': '30'}), True),
        ('两色太近', prow(主色='#2E6E8E', 辅色='#2F6F8F'), True),
    ]
    badp = [n for n, r, want in pal_probes if bool(pal.check(r)) != want]
    out.append(('pal/四条硬指标', [f'{n} 判错了' for n in badp]))

    # 形式库扩容工具：库结构一坏，闸门就多一个假选项（提纯前 1440 条就是这么来的）
    import lib_tool as lib

    def card(**kw):
        c = {k: '自测' for k in lib.COLS}
        c.update({'载体': '自测卡', '状态': '已实现', '族': '版面', '档': 'C',
                  '关系型': '同构', 'recipe': 'plain',
                  '会烂在哪': '死法一；死法二', '证据': '自测'})
        c.update(kw)
        return c

    probes = [
        ('lib/合规卡通过', card(), False),
        ('lib/库外 recipe', card(recipe='我自己编的手法'), True),
        ('lib/硬撞族', card(族='物件化'), True),
        ('lib/A 档无过审', card(档='A'), True),
        ('lib/只有一种死法', card(**{'会烂在哪': '只写了一种死法'}), True),
        ('lib/关系型不在闭集', card(关系型='玄学'), True),
    ]
    bad = [n for n, c, want in probes if bool(lib.validate(c, [], [])) != want]
    out.append(('lib/准入校验', [f'{n} 判错了' for n in bad]))

    r = subprocess.run([sys.executable, os.path.join(SK, 'lib_tool.py'), 'audit'],
                       capture_output=True)
    txt = (r.stdout or b'').decode('utf-8', 'replace')
    out.append(('lib/库结构合规', [] if r.returncode == 0 and '结构合规' in txt
                else ['lib_tool.py audit 没过：' + txt.strip()[-200:]]))
    out.append(('lib/腾讯库体检', [] if '腾讯美工库' in txt and '结构合规' in txt
                else ['audit 没把腾讯美工库纳入体检']))

    # ---------------- 腾讯美工层（references/tencent-visual.md）----------------
    import poster as _poster
    import palette as _pal

    # ① 真斜体＝斜切，不是旋转：上下边必须仍水平，左右边变斜。
    # 用一条横线做探针：旋转会把它转斜，shear 不会。
    probe = _I.new('RGBA', (200, 200), (0, 0, 0, 0))
    _I_draw = __import__('PIL.ImageDraw', fromlist=['Draw']).Draw(probe)
    _I_draw.rectangle([20, 20, 180, 30], fill=(255, 0, 0, 255))   # 顶部一条水平线
    _I_draw.rectangle([20, 20, 30, 180], fill=(0, 0, 255, 255))   # 左边一条竖线
    sh = _poster.tx_shear(probe, 8)
    a_sh = _np.asarray(sh)
    red_rows = sorted(set(int(y) for y in _np.where((a_sh[:, :, 0] > 200) &
                                                     (a_sh[:, :, 3] > 200))[0]))
    blue_cols_top = set(int(x) for x in _np.where((a_sh[25, :, 2] > 200) &
                                                   (a_sh[25, :, 3] > 200))[0])
    blue_cols_bot = set(int(x) for x in _np.where((a_sh[170, :, 2] > 200) &
                                                   (a_sh[170, :, 3] > 200))[0])
    sh_bad = []
    # 探针横线本身有 10px 高，shear 会把它整条平移但**行数不变**；
    # rotate 会把它转成一条跨越几十行的斜线。判据是行数，不是行内位置。
    if not red_rows or (max(red_rows) - min(red_rows)) > 12:
        sh_bad.append('顶部横线被转斜了——用的是 rotate 不是 shear，那就不是真斜体')
    if blue_cols_top and blue_cols_bot and \
            abs(min(blue_cols_top) - min(blue_cols_bot)) < 5:
        sh_bad.append('竖线没有倾斜——8° 没生效')
    if _poster.tx_shear(probe, 0).tobytes() != probe.tobytes():
        sh_bad.append('deg=0 应该原样返回')
    out.append(('tx/斜切不是旋转', sh_bad))

    # ② 三套配方可出图、确定性、且互不雷同
    tx_bad = []
    outs = {}
    for _r, _pp in (('tx_card', {'deg': 8, 'cut': .075, 'page': '#EDEEF2',
                                 'card': '#F7F8FA', 'blue': '#0052D9', 'raw': True}),
                    ('tx_hud', {'deg': 8, 'cut': .075, 'page': '#1A2030',
                                'card': '#2A3550', 'gold': '#C8AA6E', 'raw': True}),
                    ('tx_dot', {'photo_w': .94, 'page': '#F2F4F3',
                                'dot_color': '#07C160', 'raw': True})):
        try:
            _im1 = fx.render(p0, _r, _pp)
            _im2 = fx.render(p0, _r, _pp)
            outs[_r] = _im1
            if _im1.size != (1242, 1656):
                tx_bad.append(f'{_r} 出图 {_im1.size}')
            if _im1.tobytes() != _im2.tobytes():
                tx_bad.append(f'{_r} 同参数两次不一致（seed 没钉）')
        except Exception as e:
            tx_bad.append(f'{_r} 出图失败：{e}')
    if len(outs) == 3 and len({v.tobytes() for v in outs.values()}) != 3:
        tx_bad.append('三套配方出了同一张图——两族只是换了个名字')
    out.append(('tx/三套配方出图与确定性', tx_bad))

    # ③ 切角真的落在照片边界上：左上角的页底占比必须明显高于右上
    _a = _np.asarray(outs.get('tx_card', _I.new('RGB', (1242, 1656))).convert('RGB'))
    if _a.shape[:2] == (1656, 1242):
        _pg = _np.array([0xED, 0xEE, 0xF2])
        _m = (abs(_a.astype(int) - _pg).max(2) <= 10)
        tl = _m[80:200, 60:180].mean()
        tr = _m[80:200, 1060:1180].mean()
        out.append(('tx/切角可见', [] if tl > tr + .15 else
                    [f'左上 {tl:.2f} 与右上 {tr:.2f} 差不多——切角被斜切推出画外了']))
    else:
        out.append(('tx/切角可见', ['tx_card 没出图，量不了']))

    # ④ 品牌色只能在强调位：换了位置必须被抓
    _row = {'流派': '自测', '族': '企业美工', '纸地': '#EDEEF2', '主色': '#F7F8FA',
            '辅色': '#B5C7FF', '强调色': '#0052D9', '墨色': '#1B1D21',
            '面积比': '62/22/12/4', '照片占比': '66'}
    pb = [('合规', _row.copy(), False),
          ('蓝当纸地', dict(_row, 纸地='#0052D9'), True),
          ('强调不是品牌色', dict(_row, 强调色='#7A3E9D'), True),
          ('强调占比过大', dict(_row, **{'面积比': '50/20/10/20'}), True),
          ('普通流派卡不误伤', dict(_row, 族='中国'), False)]
    badb = [n for n, rr, want in pb if bool(_pal.check_brand(rr)) != want]
    out.append(('pal/品牌色只在强调位', [f'{n} 判错了' for n in badb]))

    # ⑤ 闸门：卡在库／8° 不许改／几何零变化／贴牌词／配方落地
    def txgate(name, mutate):
        d = os.path.join(root, 'tx_' + name)
        os.makedirs(d, exist_ok=True)
        invp = os.path.join(d, 'inventory.json')
        json.dump({'dir': MAT, 'photos': [{'i': k, 'path': p} for k, p in enumerate(paths)]},
                  open(invp, 'w', encoding='utf-8'), ensure_ascii=False)
        sp = spec('TX', '形窗', [f'#{k}' for k in range(6)], inventory=invp,
                  tencent='腾讯字体·8°切角')
        for im in sp['images']:
            im['recipe'] = 'tx_card'
            im['params'] = {'deg': 8, 'cut': .075, 'grid': 12, 'radius': 18,
                            'page': '#EDEEF2', 'card': '#F7F8FA',
                            'blue': '#0052D9', 'raw': True}
        if mutate:
            mutate(sp)
        sp_path = os.path.join(d, name + '.json')
        json.dump(sp, open(sp_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        g = subprocess.run([sys.executable, os.path.join(SK, 'check_gate.py'), sp_path,
                            '--instance', INST, '--corpus', d, '--out', d], capture_output=True)
        return g.stdout.decode('utf-8', 'replace')

    g0 = txgate('ok', None)
    out.append(('gate/腾讯层正例', [] if '腾讯卡在库里' in g0 and
                not any('FAIL' in l and '腾讯' in l for l in g0.splitlines())
                else ['合规的腾讯组被闸门拦了：' +
                      ';'.join(l for l in g0.splitlines() if 'FAIL' in l)[:200]]))

    g1 = txgate('nocard', lambda sp: sp.update(tencent='我自己编的卡'))
    out.append(('gate/腾讯卡在库里', [] if any('腾讯卡在库里' in l and 'FAIL' in l
                                          for l in g1.splitlines()) else ['库外卡没被拦']))

    def baddeg(sp):
        sp['images'][2]['params']['deg'] = 12
    g2 = txgate('baddeg', baddeg)
    out.append(('gate/8° 是规格不是参数', [] if any('8° 是规格' in l and 'FAIL' in l
                                              for l in g2.splitlines()) else
                ['逐帧改角度没被拦']))

    def badgeo(sp):
        sp['images'][3]['params']['cut'] = .2
    g3 = txgate('badgeo', badgeo)
    out.append(('gate/腾讯六帧几何零变化', [] if any('几何零变化' in l and 'FAIL' in l
                                              for l in g3.splitlines()) else
                ['单帧改切角没被拦']))

    def nobrand(sp):
        sp['images'][0]['recipe'] = 'plain'
        sp['images'][0]['params'] = {'raw': True}
    g4 = txgate('noframe', nobrand)
    out.append(('gate/腾讯配方落地', [] if any('配方落地' in l and 'FAIL' in l
                                          for l in g4.splitlines()) or
                any('配方一致' in l and 'WARN' in l for l in g4.splitlines())
                else ['挂了卡名却不出腾讯版式，闸门没出声']))

    def branding(sp):
        sp['note_title'] = '把绿化做成王者荣耀皮肤'
    g5 = txgate('branding', branding)
    out.append(('gate/腾讯美工不贴牌', [] if any('不贴牌' in l and 'FAIL' in l
                                           for l in g5.splitlines()) else
                ['读者文案点名游戏 IP 没被拦']))

    # ---------------- 米哈游／原神美工层（references/mihoyo-visual.md）----------------
    out.append(('lib/米哈游库体检',
                [] if '米哈游美工库' in txt and '结构合规' in txt
                else ['audit 没把米哈游美工库纳入体检']))

    mh_params = (
        ('mh_portrait', dict(zoom=1.35, cx=.70, cy=.28, band_h=.055, raw=True)),
        ('mh_wish', dict(seam_top=.60, seam_bottom=.40, seam_w=.030,
                         page='#E3E2DD', gold='#DCA454', gold_w=9,
                         star='#222B3A', cx=.5, cy=.46, raw=True)),
        ('mh_element', dict(element='#CC9046', cx=.5, cy=.46, band_h=.05, raw=True)),
        ('mh_cosmos', dict(cx=.5, cy=.46, band_h=.06, raw=True)),
    )
    mh_bad, mh_outs = [], {}
    for _r, _pp in mh_params:
        try:
            _a = fx.render(p0, _r, _pp)
            _b = fx.render(p0, _r, _pp)
            mh_outs[_r] = _a
            if _a.size != (1242, 1656):
                mh_bad.append(f'{_r} 出图 {_a.size}')
            if _a.tobytes() != _b.tobytes():
                mh_bad.append(f'{_r} 同参数两次不一致')
        except Exception as e:
            mh_bad.append(f'{_r} 出图失败：{e}')
    if len(mh_outs) == 4 and len({v.tobytes() for v in mh_outs.values()}) != 4:
        mh_bad.append('四套配方出了重复的图，等于换色皮')
    out.append(('mh/四套配方出图与确定性', mh_bad))

    # 零修图：照片区逐像素等于源裁切；斜缝只许「挖掉」照片，不许在照片上画线
    z = []
    for _r, _pp in mh_params:
        if _r == 'mh_wish' or _r not in mh_outs:
            continue
        _ph = 1656 - int(1656 * _pp.get('band_h', .05))
        _ref = fx.cut(p0, 1242, _ph, _pp['cx'], _pp['cy'],
                      _pp.get('zoom', 1.0), raw=True)
        _dif = int(_np.abs(_np.asarray(mh_outs[_r].crop((0, 0, 1242, _ph)), int)
                           - _np.asarray(_ref, int)).max())
        if _dif:
            z.append(f'{_r} 照片区被改了 {_dif}')
    if 'mh_wish' in mh_outs:
        _wp = dict(mh_params)['mh_wish']
        _top, _bot = 1242 * _wp['seam_top'], 1242 * _wp['seam_bottom']
        _sw = max(6, int(1242 * _wp['seam_w']))
        _sm = _I.new('L', (1242, 1656), 0)
        __import__('PIL.ImageDraw', fromlist=['Draw']).Draw(_sm).polygon(
            [(_top - _sw / 2, -2), (_top + _sw / 2, -2),
             (_bot + _sw / 2, 1658), (_bot - _sw / 2, 1658)], fill=255)
        _sa = _np.asarray(_sm, bool)
        _ref = fx.cut(p0, 1242, 1656, _wp['cx'], _wp['cy'], 1.0, raw=True)
        _wa, _ra = _np.asarray(mh_outs['mh_wish'], int), _np.asarray(_ref, int)
        _out_dif = int(_np.abs(_wa[~_sa] - _ra[~_sa]).max())
        if _out_dif:
            z.append(f'mh_wish 缝外照片被改了 {_out_dif}')
        # 缝内断言不能靠「与照片的均值差」：缝内纸地换成暖亮弹窗后，
        # 亮底与照片的均值差会变小，旧断言会误判。改成直接查缝内露出的是不是纸地色。
        _page_rgb = _np.array(_poster._c(_wp['page']), int)
        _near = float((_np.abs(_wa[_sa] - _page_rgb).max(axis=1) <= 42).mean())
        if _near < .50:
            z.append(f'mh_wish 缝内没露出纸地（接近纸地色的像素只占 {_near:.1%}），'
                     f'那只是贴了一条装饰线')
    out.append(('mh/照片区零叠加与斜缝挖空', z))

    ec = []
    try:
        _poster.mh_element(p0, {'element': '#123456', 'raw': True})
        ec.append('库外元素色没被拒')
    except ValueError:
        pass
    except Exception as e:
        ec.append(f'抛的不是 ValueError：{e}')
    out.append(('mh/元素色闭集', ec))

    _mr = {'流派': '自测', '族': '原神·元素', '纸地': '#E3E2DD',
           '主色': '#EDEAE1', '辅色': '#9AA9B4', '强调色': '#CC9046',
           '墨色': '#222B3A', '面积比': '64/20/12/4', '照片占比': '80'}
    mp = [('合规', _mr.copy(), False),
          ('岩金当纸地', dict(_mr, 纸地='#CC9046'), True),
          ('强调不是品牌色', dict(_mr, 强调色='#7A3E9D'), True),
          ('普通流派卡不误伤', dict(_mr, 族='中国'), False)]
    badm = [n for n, rr, want in mp if bool(_pal.check_brand(rr)) != want]
    out.append(('pal/米哈游元素色只在强调位', [f'{n} 判错了' for n in badm]))

    def mhgate(name, mutate):
        d = os.path.join(root, 'mh_' + name)
        os.makedirs(d, exist_ok=True)
        invp = os.path.join(d, 'inventory.json')
        json.dump({'dir': MAT, 'photos': [{'i': k, 'path': p}
                                          for k, p in enumerate(paths)]},
                  open(invp, 'w', encoding='utf-8'), ensure_ascii=False)
        sp = spec('MH', '大留白', [f'#{k}' for k in range(6)], inventory=invp,
                  mihoyo='元素·一帧一码')
        sp['shows'] = ['落叶堆里一个人拖耙'] * 6
        sp['order'] = ' / '.join(['落叶上 · 拖耙'] * 6)
        for im in sp['images']:
            im['recipe'] = 'mh_element'
            im['params'] = {'element': '#CC9046', 'band_h': .05,
                            'page': '#E3E2DD', 'raw': True}
        if mutate:
            mutate(sp)
        sp_path = os.path.join(d, name + '.json')
        json.dump(sp, open(sp_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        g = subprocess.run([sys.executable, os.path.join(SK, 'check_gate.py'), sp_path,
                            '--instance', INST, '--corpus', d, '--out', d],
                           capture_output=True)
        return g.stdout.decode('utf-8', 'replace')

    h0 = mhgate('ok', None)
    out.append(('gate/米哈游层正例', [] if '米哈游卡在库里' in h0 and
                not any('FAIL' in l and ('米哈游' in l or '元素色' in l)
                        for l in h0.splitlines())
                else ['合规的米哈游组被闸门拦了：' +
                      ';'.join(l for l in h0.splitlines() if 'FAIL' in l)[:220]]))

    def _has(g, key):
        return any(key in l and 'FAIL' in l for l in g.splitlines())

    h1 = mhgate('nocard', lambda sp: sp.update(mihoyo='我自己编的卡'))
    out.append(('gate/米哈游卡在库里',
                [] if _has(h1, '米哈游卡在库里') else ['库外卡没被拦']))

    h2 = mhgate('borrow', lambda sp: sp['images'][2]['params'].update(deg=8))
    out.append(('gate/米哈游不借腾讯 8°',
                [] if _has(h2, '不借 8° 斜切') else ['借了腾讯斜切参数没被拦']))

    h3 = mhgate('badgeo', lambda sp: sp['images'][3]['params'].update(band_h=.12))
    out.append(('gate/米哈游六帧几何零变化',
                [] if _has(h3, '几何零变化') else ['单帧改窄带高度没被拦']))

    h4 = mhgate('badelem', lambda sp: sp['images'][1]['params'].update(element='#123456'))
    out.append(('gate/元素色在七元素闭集里',
                [] if _has(h4, '七元素闭集') else ['库外色值没被拦']))

    def mismatch(sp):
        sp['shows'][2] = '草坪上一个人拉着耙子'
    h5 = mhgate('mismatch', mismatch)
    out.append(('gate/元素色由现场实物定',
                [] if _has(h5, '现场实物定') else ['色与画面无关没被拦']))

    def rainbow(sp):
        cols = ['#EC4923', '#498FCC', '#359697', '#6957C2', '#66AD16', '#35AACC']
        for i, im in enumerate(sp['images']):
            im['params']['element'] = cols[i]
    h6 = mhgate('rainbow', rainbow)
    out.append(('gate/元素色不是帧序色阶',
                [] if _has(h6, '帧序色阶') else ['六帧排六色没被拦']))

    h7 = mhgate('noframe', lambda sp: sp['images'][0].update(
        recipe='plain', params={'raw': True}))
    out.append(('gate/米哈游配方落地',
                [] if _has(h7, '配方落地') else ['挂卡名不出米哈游版式没被拦']))

    h8 = mhgate('branding', lambda sp: sp.update(note_title='把绿化做成原神祈愿'))
    out.append(('gate/米哈游美工不贴牌',
                [] if _has(h8, '不贴牌') else ['读者文案点名原神没被拦']))

    h9 = mhgate('mixed', lambda sp: sp.update(tencent='腾讯字体·8°切角'))
    out.append(('gate/两层美工不混用',
                [] if _has(h9, '两层美工不混用') else ['同时挂腾讯与原神没被拦']))

    # ⑥ 原版素材层：授权白名单 / 标题不匹配绝不 fallback / 素材只作参照物不进成图
    import materials as _mat
    out.append(('mat/授权白名单', [] if (
        _mat.license_level('Public domain') == 'A' and
        _mat.license_level('CC0') == 'A' and
        _mat.license_level('CC BY-SA 4.0') == 'B' and
        _mat.license_level('CC BY-NC 4.0') == '' and
        _mat.license_level('Fair use') == '')
        else ['授权分级判错了']))
    _wronghit = [{'title': 'File:Catalogue of early German and Flemish woodcuts.jpg',
                  'level': 'A', 'license': 'Public domain', 'thumb': 'x'}]
    out.append(('mat/错配标题不收', [] if _mat.pick(_wronghit, r'Nianhua|door god') is None
                else ['标题不匹配的图被 fallback 收进来了']))
    _idx = os.path.join(SK, '..', 'assets', '原版素材索引.csv')
    if os.path.isfile(_idx):
        _mc = subprocess.run([sys.executable, os.path.join(SK, 'materials.py'), 'check'],
                             capture_output=True)
        out.append(('mat/索引校验', [] if _mc.returncode == 0 else
                    ['素材索引校验没过：' +
                     _mc.stdout.decode('utf-8', 'replace')[-260:]]))
    else:
        out.append(('mat/索引校验(跳过)', ['素材还没下载，先跑 materials.py fetch']))

    def matgate(name, mutate):
        d = os.path.join(root, 'mat_' + name)
        os.makedirs(d, exist_ok=True)
        sp = spec('MAT', '框中框', paths[:6], school='构成主义·斜切红黑',
                  material='S20_goucheng')
        if mutate:
            mutate(sp)
        p = os.path.join(d, name + '.json')
        json.dump(sp, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        g = subprocess.run([sys.executable, os.path.join(SK, 'check_gate.py'), p,
                            '--instance', INST, '--corpus', d, '--out', d],
                           capture_output=True)
        return g.stdout.decode('utf-8', 'replace')

    m0 = matgate('ok', None)
    out.append(('gate/原版素材正例', [] if '原版素材在索引里' in m0 and
                not any('FAIL' in l and '原版素材' in l for l in m0.splitlines())
                else ['合规的素材引用被闸门拦了']))
    m1 = matgate('inimg', lambda sp: sp.update(material_in_image=True))
    out.append(('gate/原版素材不进成图', [] if _has(m1, '不进成图')
                else ['写 material_in_image 没被拦']))
    m2 = matgate('noid', lambda sp: sp.update(material='NOT_EXIST'))
    out.append(('gate/原版素材在索引里', [] if _has(m2, '在索引里')
                else ['库外素材 id 没被拦']))
    m3 = matgate('wrongcard', lambda sp: sp.update(school='汝窑天青'))
    out.append(('gate/原版素材与卡对应', [] if _has(m3, '与卡对应')
                else ['素材挂的卡与 spec 的 school 对不上却没被拦']))
    # ---------------- 电影海报层（references/cinema-poster.md）----------------
    # 这一层 2026-11-13 才接入：配方出图、片名不压照片、调色结构自证，再加闸门正反例。
    import poster as _cp
    cn_tone = {'wb_gain': .20, 'shoulder': .08, 'toe': .06, 'split': [6, -9],
               'contrast': 1.08, 'color': 1.06, 'vignette': .10,
               'grain': 1.5, 'sharpen': [1.0, 80, 4]}
    cn_params = dict(top=.040, photo_h=.735, cx=.5, cy=.46, zoom=1.0,
                     title='燕理的秋', title_size=106, title_track=18,
                     title_stroke=2, sub='自测副标', tone=cn_tone)
    cz = []
    try:
        im1 = _cp.cinema_poster(p0, cn_params)
        im2 = _cp.cinema_poster(p0, cn_params)
        if im1.size != (1242, 1656):
            cz.append(f'出图 {im1.size}')
        if im1.tobytes() != im2.tobytes():
            cz.append('同参数两次不一致')
        ph = int(1656 * .735)
        top_px = int(1656 * .040)
        raw = fx.cut(p0, 1242, ph, .5, .46, 1.0, raw=True)
        toned = _cp.cinema_grade(raw, cn_tone)
        diff = int(_np.abs(_np.asarray(im1.crop((0, top_px, 1242, top_px + ph)), int)
                           - _np.asarray(toned, int)).max())
        if diff:
            cz.append(f'照片区被版面压到，差 {diff}')
        g1 = _np.asarray(raw.convert('L').resize((64, 64)), float)
        g2 = _np.asarray(toned.convert('L').resize((64, 64)), float)
        corr = float(_np.corrcoef(g1.ravel(), g2.ravel())[0, 1])
        if corr < .97:
            cz.append(f'调色后结构相关只有 {corr:.3f}')
    except Exception as e:
        cz.append(f'出图失败：{e}')
    out.append(('cinema/出图、片名不压照片、结构未变', cz))

    def cngate(name, mutate):
        d = os.path.join(root, 'cn_' + name)
        os.makedirs(d, exist_ok=True)
        invp = os.path.join(d, 'inventory.json')
        json.dump({'dir': MAT, 'photos': [{'i': k, 'path': p}
                                          for k, p in enumerate(paths)]},
                  open(invp, 'w', encoding='utf-8'), ensure_ascii=False)
        sp = spec('CN', '大留白', [f'#{k}' for k in range(6)], inventory=invp,
                  cinema='商业电影海报·黑边片名', look='cinema')
        for im in sp['images']:
            im['recipe'] = 'cinema_poster'
            im['params'] = dict(cn_params)
        if mutate:
            mutate(sp)
        pp = os.path.join(d, name + '.json')
        json.dump(sp, open(pp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        g = subprocess.run([sys.executable, os.path.join(SK, 'check_gate.py'), pp,
                            '--instance', INST, '--corpus', d, '--out', d],
                           capture_output=True)
        return g.stdout.decode('utf-8', 'replace')

    c0 = cngate('ok', None)
    out.append(('gate/电影海报层正例',
                [] if '电影海报卡在库里' in c0 and
                not any('FAIL' in l and '电影海报' in l for l in c0.splitlines())
                else ['合规的电影海报组被闸门拦了：' +
                      ';'.join(l for l in c0.splitlines() if 'FAIL' in l)[:220]]))
    c1 = cngate('nocard', lambda sp: sp.update(cinema='我自己编的电影卡'))
    out.append(('gate/电影海报卡在库里',
                [] if _has(c1, '电影海报卡在库里') else ['库外卡没被拦']))
    c2 = cngate('toolarge', lambda sp: sp['images'][0]['params'].update(photo_h=.99))
    out.append(('gate/电影海报片名不压照片',
                [] if _has(c2, '片名不压照片') else ['照片占满没被拦']))
    c3 = cngate('notone', lambda sp: sp['images'][0]['params'].pop('tone'))
    out.append(('gate/电影海报调色可回放',
                [] if _has(c3, '调色可回放') else ['没写 tone 没被拦']))
    c4 = cngate('aisky', lambda sp: sp['images'][0]['params'].update(sky='sunset'))
    out.append(('gate/电影海报无 AI 参数',
                [] if _has(c4, '无 AI') else ['换天参数没被拦']))
    c5 = cngate('badgeo', lambda sp: sp['images'][1]['params'].update(title_size=120))
    out.append(('gate/电影海报六帧几何零变化',
                [] if _has(c5, '几何零变化') else ['单帧改片名没被拦']))
    c6 = cngate('mixed', lambda sp: sp.update(tencent='腾讯字体·8°切角'))
    out.append(('gate/三层美工不混用',
                [] if _has(c6, '三层美工不混用') else ['cinema+tencent 没被拦']))

    return out


def main():
    root = tempfile.mkdtemp(prefix='houqin_selftest_')
    ok = True
    try:
        for name, case in CASES.items():
            sp, peers, want_rc, want_msgs = case[:4]
            inv_photos = case[4] if len(case) > 4 else None
            build_err = case[5] if len(case) > 5 else None
            lib_extra = case[6] if len(case) > 6 else None
            d = os.path.join(root, name.replace('.json', ''))
            os.makedirs(d)
            sp = json.loads(json.dumps(sp, ensure_ascii=False))
            if inv_photos:
                invp = os.path.join(d, 'inventory.json')
                json.dump({'dir': MAT, 'photos': inv_photos},
                          open(invp, 'w', encoding='utf-8'), ensure_ascii=False)
                sp['inventory'] = invp
            json.dump(sp, open(os.path.join(d, name), 'w', encoding='utf-8'),
                      ensure_ascii=False, indent=1)
            for i, peer in enumerate(peers):
                q = json.loads(json.dumps(peer, ensure_ascii=False))
                if inv_photos:
                    q['inventory'] = sp['inventory']
                json.dump(q, open(os.path.join(d, f'peer{i}.json'), 'w', encoding='utf-8'),
                          ensure_ascii=False, indent=1)
            p = os.path.join(d, name)
            b = subprocess.run([sys.executable, os.path.join(SK, 'build_docx.py'), p, '--out', d],
                               capture_output=True)
            gate_cmd = [sys.executable, os.path.join(SK, 'check_gate.py'), p,
                        '--instance', INST, '--corpus', d, '--out', d]
            if lib_extra:
                # 提纯库删掉的载体要靠临时库单独验分支，别为了一条用例把库改回去
                libp = os.path.join(d, 'library.csv')
                with open(libp, 'w', encoding='utf-8-sig', newline='') as lf:
                    w = csv.DictWriter(lf, fieldnames=['载体', '状态', '族'])
                    w.writeheader()
                    w.writerows(lib_extra)
                gate_cmd += ['--library', libp]
            g = subprocess.run(gate_cmd, capture_output=True)
            gate = g.stdout.decode('utf-8', 'replace')
            bad = []
            err = b.stderr.decode('utf-8', 'replace')
            if build_err:
                if not b.returncode:
                    bad.append(f'指纹已失效却仍然出图成功——应当当场报错')
                elif build_err not in err:
                    bad.append(f'出图失败但报错里没有「{build_err}」：{err[-200:]}')
            elif b.returncode:
                bad.append('build_docx 失败：' + err[-300:])
            if build_err:
                print(f'[ ok ] {name}  失效指纹被当场拦下（{build_err}）' if not bad
                      else f'[FAIL] {name}')
                for x in bad:
                    ok = False
                    print('       ' + x)
                continue
            if g.returncode != want_rc:
                bad.append(f'退出码 {g.returncode}，预期 {want_rc}')
            for m in want_msgs:
                if not [l for l in gate.splitlines() if ('FAIL' in l or 'WARN' in l) and m in l]:
                    bad.append(f'没命中预期检查项「{m}」')
            gp = os.path.join(d, sp['group_key'])
            n = len([f for f in os.listdir(gp) if f.endswith('.jpg') and not f.startswith('_')]) \
                if os.path.isdir(gp) else 0
            if n != 6:
                bad.append(f'实际出图 {n} 张，预期 6')
            if bad:
                ok = False
                print(f'[FAIL] {name}')
                for x in bad:
                    print('       ' + x)
                print('       --- 闸门输出 ---')
                print('\n'.join('       ' + l for l in gate.splitlines()))
            else:
                print(f'[ ok ] {name}  退出码 {g.returncode}，六张图，命中 {want_msgs or "无"}')
        for label, bad in cv_cases(root) + ai_cases(root) + tool_cases(root):
            if '(跳过)' in label:
                # 夹具（素材清单）不在了不等于用例失败——但必须打印出来，不能悄悄当通过
                print(f'[skip] {label}')
                for x in bad:
                    print('       ' + x)
                continue
            if bad:
                ok = False
                print(f'[FAIL] {label}')
                for x in bad:
                    print('       ' + x)
            else:
                print(f'[ ok ] {label}')
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('\n自测通过' if ok else '\n自测不通过')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
