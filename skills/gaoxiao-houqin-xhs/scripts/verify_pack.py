# -*- coding: utf-8 -*-
"""交付包一键复核：投稿前把"交出去的东西"再验一遍。

用法：
    python verify_pack.py --out 投稿包/绿A_扫落叶 \
        [--spec 投稿/xhs1112/spec/绿A_扫落叶.json] \
        [--inventory 投稿/xhs1112/_pick/inventory.json] \
        [--corpus 投稿/xhs1112/spec] [--dhash-min 20] [--allow-date]

查这些（每一条都对应一个真实出过的事故，不是凑数）：
  1 目录构成      6 张 jpg + 1 份文案.docx，别的一律不留（_strip.jpg 这类会被一起打包）
  2 尺寸          六张全 1242×1656，缩略图看着对不代表成品对
  3 缩略条同源    文稿里嵌的缩略条必须由这六张现拼，逐字节一致
  4 文稿节标题    精简版只有 笔记标题/正文/标签 三节
  5 跨组零复用    同一张原图不得跨组出现
  6 选片区分度    对**每帧源裁切**算 9×8 dHash，组内两两汉明距离须大于阈值
  7 日期与时间词  文案里不出现日期/时间词（词表命中 FAIL，数字对命中 WARN）
  8 文稿页数      精简版转 PDF 应为 1 页（找不到 LibreOffice 就跳过并说明）

第 6 条为什么不对成品帧算：纯色场、朱红巨字、纸白窄带这些绘制层会主导整帧哈希，
实测成品帧最小汉明距离只有 19，而同样六帧按源裁切算是 24——差 5 就够把"不是连拍"
这条判据从"过"翻成"不过"。判连拍要看照片内容，不看版面。
"""
import argparse
import hashlib
import io
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx  # noqa: E402
from PIL import Image  # noqa: E402

W, H = 1242, 1656
# 文案里不该出现的词。硬 FAIL。
DATE_WORDS = re.compile(r'今天|同一天|昨日|明日|当天|日期|本月|上个月|当天晚上')
# 疑似日期的数字对。只 WARN——"6-8 个"这种区间也会撞上，交给人判断。
DATE_NUMS = re.compile(r'(?<!\d)(?:20\d{2}|\d{1,2}\s*月\s*\d{1,2}\s*日|\d{1,2}\s*周年)'
                        r'|\d{1,2}[.\-/]\d{1,2}(?!\d)(?![×x])(?![个张米天年月日次])')
# 项目专属：某些批次的素材拍摄日就是发布日，写进去等于把"当天"钉死
EXTRA_DATE = re.compile(r'11\.5|11\.05')


def dhash(im):
    a = __import__('numpy').asarray(im.convert('L').resize((9, 8), Image.LANCZOS)).astype(int)
    return (a[:, 1:] > a[:, :-1]).flatten()


def ham(a, b):
    return int(__import__('numpy').count_nonzero(a != b))


def docx_text(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read('word/document.xml').decode('utf-8', 'replace')
    return re.sub(r'<[^>]+>', '', xml)


def soffice_path():
    cands = [r'C:\Program Files\LibreOffice\program\soffice.exe',
             r'D:\Program Files\LibreOffice\program\soffice.exe',
             r'C:\Program Files (x86)\LibreOffice\program\soffice.exe']
    for p in cands:
        if os.path.isfile(p):
            return p
    return shutil.which('soffice')


def pdf_pages(docx, soff):
    """LibreOffice 转 PDF 数页数。转不动就返回 None（跳过，不是失败）。"""
    d = tempfile.mkdtemp(prefix='pdfchk_')
    try:
        r = subprocess.run([soff, '--headless', '--convert-to', 'pdf', '--outdir', d, docx],
                           capture_output=True, timeout=180)
        pdfs = [f for f in os.listdir(d) if f.lower().endswith('.pdf')]
        if not pdfs:
            return None
        try:
            import fitz
            doc = fitz.open(os.path.join(d, pdfs[0]))
            n = doc.page_count
            doc.close()
            return n
        except Exception:
            return None
    except Exception:
        return None
    finally:
        shutil.rmtree(d, ignore_errors=True)


def srcs_of(spec, inv_path):
    """本组用到的原图（解析 "#序号"）。拿不到 inventory 时回落到 src 字符串本身。"""
    inv = {}
    if inv_path and os.path.isfile(inv_path):
        try:
            inv = {r['i']: r['path'] for r in json.load(open(inv_path, encoding='utf-8'))['photos']}
        except Exception:
            inv = {}
    out = []
    for im in spec.get('images') or []:
        p = im.get('params') or {}
        cand = [im.get('src')] + list(p.get('sources') or [])
        cand += [it.get('src') for it in (p.get('items') or []) if isinstance(it, dict)]
        for c in cand:
            if not c:
                continue
            if isinstance(c, str) and c.startswith('#'):
                try:
                    c = inv.get(int(c.split(':')[0][1:]), c)
                except Exception:
                    pass
            out.append(c)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, help='交付目录（6 张 jpg + 文案.docx）')
    ap.add_argument('--spec', default=None, help='这组的 spec.json，用于查原图与文案')
    ap.add_argument('--inventory', default=None, help='pick.py 的 inventory.json')
    ap.add_argument('--corpus', default=None, help='同批其他 spec 所在目录，用于查跨组撞图')
    ap.add_argument('--dhash-min', type=int, default=20, help='组内源裁切 dHash 最小汉明距离下限')
    ap.add_argument('--allow-date', action='store_true', help='允许文案里出现日期/时间词')
    a = ap.parse_args()

    d = a.out
    ok = True
    fails, warns = [], []

    def rep(name, good, msg):
        nonlocal ok
        print(f'[{"  ok  " if good else " FAIL "}] {name}: {msg}')
        if not good:
            ok = False
            fails.append(name)

    def warn(name, good, msg):
        print(f'[{"  ok  " if good else " WARN "}] {name}: {msg}')
        if not good:
            warns.append(name)

    if not os.path.isdir(d):
        print(f'[ FAIL ] 交付目录不存在: {d}')
        return 1

    jpgs = sorted(f for f in os.listdir(d) if f.lower().endswith('.jpg'))
    docxs = sorted(f for f in os.listdir(d) if f.lower().endswith('.docx'))
    extra = [f for f in sorted(os.listdir(d)) if f not in jpgs and f not in docxs]

    # 1 目录构成
    rep('目录构成', len(jpgs) == 6 and len(docxs) == 1 and not extra,
        f'{len(jpgs)} 张 jpg + {len(docxs)} 份 docx' +
        (f'，多出 {extra}——交付只留 6 图 + 1 文稿' if extra else ''))
    if len(jpgs) != 6 or len(docxs) != 1:
        return 1

    # 2 尺寸
    bad = []
    for f in jpgs:
        try:
            sz = Image.open(os.path.join(d, f)).size
        except Exception as e:
            bad.append(f'{f} 读不出({e})')
            continue
        if sz != (W, H):
            bad.append(f'{f} {sz[0]}×{sz[1]}')
    rep('尺寸', not bad, '；'.join(bad) if bad else f'六张全 {W}×{H}')

    docx_path = os.path.join(d, docxs[0])

    # 3 缩略条同源：文稿里嵌的那条必须由这六张现拼
    from build_docx import strip
    tmp = os.path.join(tempfile.mkdtemp(prefix='stripchk_'), '_s.jpg')
    strip([os.path.join(d, f) for f in jpgs], tmp)
    with open(tmp, 'rb') as fh:
        mine = fh.read()
    try:
        with zipfile.ZipFile(docx_path) as z:
            media = [n for n in z.namelist() if n.startswith('word/media/')]
            theirs = z.read(media[0]) if media else b''
        if not media:
            rep('缩略条同源', False, '文稿里没有内嵌图片')
        elif mine == theirs:
            rep('缩略条同源', True, '文稿里的缩略条就是这六张现拼的，逐字节一致')
        else:
            a1 = Image.open(io.BytesIO(mine)).convert('RGB')
            a2 = Image.open(io.BytesIO(theirs)).convert('RGB')
            if a1.size != a2.size:
                rep('缩略条同源', False, f'尺寸不符：文稿 {a2.size}，现拼 {a1.size}')
            else:
                diff = sum(abs(x - y) for pa, pb in zip(a1.getdata(), a2.getdata())
                           for x, y in zip(pa, pb)) / (a1.size[0] * a1.size[1] * 3)
                rep('缩略条同源', diff <= 2,
                    f'与这六张对不上（平均色差 {diff:.1f}）——文稿里的图不是这六张'
                    if diff > 2 else '内容一致（重编码后允许平均色差 ≤2）')
    finally:
        shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)

    # 4 文稿节标题
    text = docx_text(docx_path)
    need = [x for x in ('笔记标题', '正文', '标签') if x not in text]
    extra_sec = [x for x in ('图序', '手法与说明', '成品文件') if x in text]
    warn('文稿节标题', not need,
         f'缺 {need}' if need else '笔记标题/正文/标签 三节齐全' +
         (f'，另含 {extra_sec}（完整版内容，交付用精简版）' if extra_sec else ''))
    # 节标题集合必须正好是这三节：正文段占进标题槽位是最隐蔽的一种错
    # （真实事故：模板只有 3 段正文槽位，正文写 4 段时第 4 段占了「标签」标题的位置）
    try:
        import docx as _dx
        heads = [p.text.strip() for p in _dx.Document(docx_path).paragraphs
                 if p.style.name.startswith('Heading')]
        odd = [h for h in heads if h not in ('笔记标题', '正文', '标签')]
        rep('节标题集合', not odd,
            f'多出非节标题的标题样式段落 {odd}——正文段占了标题槽位' if odd
            else f'节标题正好三节：{heads}')
    except Exception as e:
        print(f'[skip ] 节标题集合: 读不出段落样式（{e}）')

    # 5/6 需要 spec
    spec = None
    if a.spec and os.path.isfile(a.spec):
        spec = json.load(open(a.spec, encoding='utf-8'))
    if spec:
        mine_set = {os.path.basename(x) for x in srcs_of(spec, a.inventory)}
        if a.corpus and os.path.isdir(a.corpus):
            owner = {}
            for f in sorted(os.listdir(a.corpus)):
                if not f.endswith('.json') or os.path.join(a.corpus, f) == os.path.abspath(a.spec):
                    continue
                try:
                    other = json.load(open(os.path.join(a.corpus, f), encoding='utf-8'))
                except Exception:
                    continue
                gk = other.get('group_key', f)
                for s in srcs_of(other, a.inventory):
                    owner.setdefault(os.path.basename(s), set()).add(gk)
            clash = {f: sorted(owner[f]) for f in mine_set if f in owner
                     and owner[f] - {spec.get('group_key')}}
            rep('跨组零复用', not clash,
                str(clash) if clash else f'{len(mine_set)} 张原图，跨组零复用')

        # 选片区分度：对每帧源裁切算哈希
        hs = []
        for im in spec.get('images') or []:
            p = im.get('params') or {}
            src = im.get('src')
            if isinstance(src, str) and src.startswith('#') and a.inventory:
                try:
                    inv = {r['i']: r['path'] for r in
                           json.load(open(a.inventory, encoding='utf-8'))['photos']}
                    src = inv.get(int(src.split(':')[0][1:]))
                except Exception:
                    src = None
            if not src or not os.path.isfile(str(src)):
                continue
            crop = fx.cut(src, 600, 800, float(p.get('cx', .5)), float(p.get('cy', .5)),
                          float(p.get('zoom', 1.0) or 1.0), raw=True)
            hs.append(dhash(crop))
        if len(hs) >= 2:
            pairs = sorted((ham(x, y), i + 1, j + 1)
                           for (i, x), (j, y) in itertools.combinations(list(enumerate(hs)), 2))
            rep('选片区分度', pairs[0][0] > a.dhash_min,
                f'源裁切 dHash 最小汉明距离 {pairs[0][0]}（第{pairs[0][1]}帧 vs 第{pairs[0][2]}帧），'
                f'要求 > {a.dhash_min}——两帧太像，多半是连拍' if pairs[0][0] <= a.dhash_min
                else f'源裁切 dHash 最小汉明距离 {pairs[0][0]}（> {a.dhash_min}），'
                     f'共 {len(pairs)} 对')

        # 7 日期与时间词：只扫文案文本字段，不扫整份 JSON
        fields = []
        for k in ('note_title', 'order', 'note'):
            if spec.get(k):
                fields.append(str(spec[k]))
        fields += [str(x) for x in (spec.get('body') or [])]
        fields += [str(x) for x in (spec.get('shows') or [])]
        fields.append(str(spec.get('tags') or ''))
        blob = ''.join(fields)
        blob += docx_text(docx_path)
        if a.allow_date:
            rep('日期与时间词', True, '按要求放行')
        else:
            wh = sorted(set(DATE_WORDS.findall(blob)))
            nh = sorted(set(DATE_NUMS.findall(blob)))
            eh = sorted(set(EXTRA_DATE.findall(blob)))
            rep('日期与时间词', not wh,
                ('命中 ' + '、'.join(wh) + '——文案里不许出现日期或时间词' if wh else '没有日期/时间词'))
            warn('疑似日期数字', not (nh or eh),
                 ('命中 ' + '、'.join(nh + eh) + '——数字对也可能是区间（如 6-8 个），'
                  '确认不是日期再交' if (nh or eh) else '没有疑似日期数字'))

    # 8 页数
    soff = soffice_path()
    if not soff:
        print('[skip ] 文稿页数: 没找到 LibreOffice，跳过（要看页数就自己转一次 PDF）')
    else:
        n = pdf_pages(docx_path, soff)
        if n is None:
            print('[skip ] 文稿页数: 转 PDF 失败，跳过')
        else:
            rep('文稿页数', n == 1, f'{n} 页（精简版应为 1 页）')

    print(f'\n复核：FAIL {len(fails)} ｜ WARN {len(warns)}')
    if fails:
        print('未过项：' + '、'.join(fails))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
