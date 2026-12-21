# -*- coding: utf-8 -*-
"""安装自检：解压技能包后，在技能根目录执行

    python scripts/verify_install.py

依赖 Pillow / numpy / python-docx（文案 .docx 交付）/ opencv-python-headless（poster raw 调色与自测）；
不依赖任何项目素材、不联网、不改盘上文件（临时图写在系统临时目录）。
逐项检查依赖、字体、入口文件、六套库的条数与字段、卡里配方是否真的在代码里实现、
原版素材索引里的图是否都在盘、配色是否达标、文档是否齐全，最后真实出一张 1242×1656 图。

退出码 0 = 安装完整可用；1 = 有 FAIL，按输出提示补文件或依赖。
"""
import csv
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
ASSETS = os.path.join(ROOT, 'assets')
sys.path.insert(0, HERE)

RESULTS = []


def add(name, ok, detail=''):
    RESULTS.append((name, bool(ok), detail))


def need_file(rel, label=None):
    p = os.path.join(ROOT, rel)
    add(label or rel, os.path.isfile(p), p if not os.path.isfile(p) else '')


def rows_of(name):
    p = os.path.join(ASSETS, name)
    if not os.path.isfile(p):
        return None
    with open(p, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def main():
    # 1. 运行依赖 ---------------------------------------------------------
    try:
        import PIL
        import numpy  # noqa: F401
        add('依赖 Pillow / numpy', True, f'Pillow {PIL.__version__}')
    except Exception as e:
        add('依赖 Pillow / numpy', False, f'{e} → 先 pip install pillow numpy')
        print_report()
        return 1

    # 这两个只在文案 .docx 与 poster raw 路径用到，早期自检查不到，
    # 结果就是自检全过、_selftest 却在 build_docx/poster_bands 处直接崩。
    # 和 Pillow 不同，缺了不该让自检 early return：它们是可选产线的依赖，
    # 单独报 FAIL 才能一次把该装的包列全。
    try:
        import docx  # noqa: F401
        add('依赖 python-docx（文案 .docx）', True,
            f'python-docx {docx.__version__}')
    except Exception as e:
        add('依赖 python-docx（文案 .docx）', False,
            f'{e} → 先 pip install python-docx')
    try:
        import cv2  # noqa: F401
        add('依赖 opencv-python-headless（poster raw）', True,
            f'cv2 {cv2.__version__}')
    except Exception as e:
        add('依赖 opencv-python-headless（poster raw）', False,
            f'{e} → 先 pip install opencv-python-headless')

    # 2. 字体可解析 -------------------------------------------------------
    try:
        import fx
        paths = {k: fx.font_path(k) for k in ('bold', 'regular', 'serif')}
        add('中文字体（Windows/macOS/Linux 或 HOUQIN_FONT_*）',
            bool(paths['bold']),
            ' / '.join(f'{k}={v or "缺"}' for k, v in paths.items()))
        f = fx._font(24)
        add('字体可加载并渲染', f is not None)
    except Exception as e:
        add('字体解析', False, str(e))

    # 3. 入口文件 ---------------------------------------------------------
    for rel in ('SKILL.md', 'GUIDE.html', 'assets/instance.yanli.json',
                'evals/evals.json'):
        need_file(rel)
    try:
        fm = open(os.path.join(ROOT, 'SKILL.md'), encoding='utf-8').read(1200)
        add('SKILL.md frontmatter 有 name / description',
            'name:' in fm and 'description:' in fm)
    except Exception as e:
        add('SKILL.md frontmatter', False, str(e))

    # 4. 六套库条数与字段 -------------------------------------------------
    EXPECT = {'形式库.csv': 9, '流派库.csv': 34, '腾讯美工库.csv': 5,
              '米哈游美工库.csv': 4, '电影海报库.csv': 1,
              '原版素材索引.csv': 29}
    libs = {}
    for name, low in EXPECT.items():
        rs = rows_of(name)
        libs[name] = rs or []
        # 卡库必须有 recipe；素材索引是溯源表，必须有相对路径，不要求 recipe
        key = '相对路径' if name == '原版素材索引.csv' else 'recipe'
        ok = (rs is not None and len(rs) >= low
              and all(key in r and (r.get(key) or '').strip() for r in rs))
        add(f'库 {name}', ok,
            f'{len(rs) if rs is not None else 0} 行（下限 {low}），字段 {key}')

    # 全量档案与备份，属于可追溯材料，缺了不算致命但不能静默
    for name in ('形式库_全量_1440.csv', '流派库_全量45张_地域收敛前备份.csv',
                 '原版素材_取色表.csv'):
        need_file(os.path.join('assets', name), f'档案 {name}')

    # 5. 卡里的配方必须真的在代码里实现 -----------------------------------
    try:
        import poster
        rec = set(poster.RECIPES)
        src = open(os.path.join(HERE, 'fx.py'), encoding='utf-8').read()
        fx_known = set(re.findall(r"recipe\s*==\s*['\"]([a-z_]+)['\"]", src))
        fx_known |= {'roll', 'reveal', 'plain', 'duo', 'vsplit', 'ai',
                     'upright', 'clean', 'sheet', 'pano'}
        known = rec | fx_known
        bad = []
        for name in ('形式库.csv', '流派库.csv', '腾讯美工库.csv',
                     '米哈游美工库.csv', '电影海报库.csv'):
            for r in libs.get(name, []):
                v = (r.get('recipe') or '').strip()
                v = re.sub(r'[（(].*$', '', v).strip()   # 「reveal（full_first）」→ reveal
                if v and v not in known:
                    bad.append(f'{name}:{r.get("id", "?")}={v}')
        for name in ('腾讯美工库.csv', '米哈游美工库.csv', '电影海报库.csv'):
            for r in libs.get(name, []):
                v = (r.get('recipe') or '').strip()
                if v and v not in rec:
                    bad.append(f'{name}:{r.get("id", "?")}={v} 不在 poster.RECIPES')
        add('卡里所有配方都已实现', not bad, '; '.join(bad[:8]))
        add('poster.RECIPES 配方数', len(rec) >= 21, f'{len(rec)} 个')
    except Exception as e:
        add('配方落地检查', False, str(e))

    # 6. 原版素材索引里的图都在盘 ----------------------------------------
    miss = []
    for r in libs.get('原版素材索引.csv', []):
        rel = (r.get('相对路径') or '').strip()
        if not rel or not os.path.isfile(os.path.join(ASSETS, '原版素材', rel)):
            miss.append(f"{r.get('素材id', '?')}:{rel or '(空)'}")
    add('原版素材 29 行对应文件在盘', not miss, '; '.join(miss[:6]))
    for f in ('_来源.json', '游戏官方出处.tsv'):
        need_file(os.path.join('assets', '原版素材', f), f'素材溯源 {f}')

    # 7. 配色硬指标 -------------------------------------------------------
    try:
        import palette
        probs = []
        for name in ('流派库.csv', '腾讯美工库.csv', '米哈游美工库.csv',
                     '电影海报库.csv'):
            for r in libs.get(name, []):
                probs += [f'{name}:{x}' for x in palette.check(r)]
                if hasattr(palette, 'check_brand'):
                    probs += [f'{name}:{x}' for x in palette.check_brand(r)]
        add('配色四指标（对比度/面积/强调/禁纯黑白）', not probs,
            '; '.join(probs[:6]))
    except Exception as e:
        add('配色检查', False, str(e))

    # 8. 文档与评测 -------------------------------------------------------
    refs = [f for f in os.listdir(os.path.join(ROOT, 'references'))
            if f.endswith('.md')] if os.path.isdir(os.path.join(ROOT, 'references')) else []
    add('references 规范文档', len(refs) >= 18, f'{len(refs)} 份')
    for i in ('cover.jpg', 'frames.jpg', 'fonts.jpg', 'tone.jpg', 'blackout.jpg'):
        need_file(os.path.join('docs', 'img', i), f'手册插图 docs/img/{i}')
    try:
        ev = json.load(open(os.path.join(ROOT, 'evals', 'evals.json'),
                            encoding='utf-8'))['evals']
        add('evals 评测条目', len(ev) >= 15, f'{len(ev)} 条')
    except Exception as e:
        add('evals 评测条目', False, str(e))

    # 9. 闸门模块能读到全部卡 ---------------------------------------------
    try:
        import check_gate
        loaders = [n for n in dir(check_gate) if n.startswith('load_')
                   and callable(getattr(check_gate, n))]
        bad = []
        for n in loaders:
            try:
                getattr(check_gate, n)()
            except TypeError:      # 需要位置参数的加载器，跳过
                pass
            except Exception as e:
                bad.append(f'{n}: {e}')
        add('闸门模块与各库加载器', len(loaders) >= 5 and not bad,
            f'{len(loaders)} 个加载器; ' + '; '.join(bad[:4]))
    except Exception as e:
        add('闸门模块', False, str(e))

    # 10. 端到端：真出一张 1242×1656 图 -----------------------------------
    try:
        import numpy as np
        from PIL import Image
        import poster
        tmp = tempfile.mkdtemp(prefix='houqin_verify_')
        yy, xx = np.mgrid[0:1200, 0:1600]
        arr = np.dstack([(80 + xx / 12) % 255, (60 + yy / 9) % 255,
                         (140 + (xx + yy) / 20) % 255]).astype('uint8')
        src = os.path.join(tmp, 'src.jpg')
        Image.fromarray(arr).save(src, quality=88)
        out = os.path.join(tmp, 'out.jpg')
        im = poster.compose(src, 'cinema_poster', {}, out=out)
        ok = (im.size == (1242, 1656) and os.path.isfile(out)
              and os.path.getsize(out) > 20000)
        add('端到端出图 cinema_poster', ok,
            f'{im.size}, {os.path.getsize(out) if os.path.isfile(out) else 0} bytes')
    except Exception as e:
        add('端到端出图 cinema_poster', False, repr(e))

    return print_report()


def print_report():
    bad = [r for r in RESULTS if not r[1]]
    for name, ok, detail in RESULTS:
        line = f'[ {"ok" if ok else "FAIL"} ] {name}'
        if detail and (not ok or os.environ.get('HOUQIN_VERBOSE')):
            line += f'  — {detail}'
        print(line)
    print(f'\n{len(RESULTS) - len(bad)}/{len(RESULTS)} 项通过'
          + ('' if not bad else f'，{len(bad)} 项 FAIL'))
    if bad:
        print('安装不完整，请先修复上面标 FAIL 的项。')
    else:
        print('安装完整：依赖、字体、六套库、配方落地、素材、配色、闸门、出图全部可用。')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
