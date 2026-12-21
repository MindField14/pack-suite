# -*- coding: utf-8 -*-
"""投稿包生成器：读一个 spec.json → 出 6 张 3:4 成品图 + 1 个 docx。

用法：
    python build_docx.py post.json --out 投稿包
spec 里的 images 每项：{"recipe": "...", "src": "绝对路径", "params": {...}, "outputs": 1|6}
多输出手法（roll / reveal）用 params.sources / params.points，outputs 自动取实际屏数。
"""
import json
import os
import sys
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx  # noqa: E402
from PIL import Image  # noqa: E402
from docx import Document  # noqa: E402
from docx.shared import Pt, Cm, RGBColor  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402

BRAND = (176, 32, 40)


def _apply_prep(src, prep, out_master):
    """预处理母图：遮挡 → 拉正 → 清场 → 质感。产出一张 _prep_NN.jpg 中间图，供任何手法当源用。

    这样 prep 能和 fold/reveal/plain 任意组合，不必为每种搭配再写一个手法。
    """
    im = fx.load(src)
    notes = []
    if prep.get('occlude'):
        o = prep['occlude']
        im = fx.occlude(im, o['rects'], o.get('how', 'blur'),
                        float(o.get('strength', 0.6)), float(o.get('keep', 0.34)),
                        bool(o.get('ring', False)))
        notes.append(('occlude', {'n_rects': len(o['rects']), 'how': o.get('how', 'blur')}))
    if prep.get('retouch'):
        r = prep['retouch']
        im = fx.retouch(im, r.get('wb', 'auto'), float(r.get('wb_gain', .5)),
                        float(r.get('exposure', 0)), r.get('curve', 'soft'),
                        float(r.get('clahe', 0)))
        notes.append(('retouch', {k: r[k] for k in ('wb', 'wb_gain', 'exposure', 'curve', 'clahe')
                                  if k in r}))
    if prep.get('upright') or prep.get('clean') or prep.get('grade') or prep.get('ref'):
        import cvkit
    if prep.get('upright'):
        im, s = cvkit.upright(im, prep['upright']['quad'])
        notes.append(('upright', s))
    if prep.get('clean'):
        im, s = cvkit.clean(im, prep['clean']['rects'], int(prep['clean'].get('radius', 5)))
        notes.append(('clean', s))
    if prep.get('grade') or prep.get('ref'):
        g = prep.get('grade') or {}
        ref = fx.load(prep['ref']) if prep.get('ref') else None
        im, s = cvkit.grade(im, float(g.get('detail', 0.0)), float(g.get('clahe', 0.25)),
                            ref, float(g.get('strength', 0.6)))
        notes.append(('grade', s))
    im.save(out_master, quality=95)
    return out_master, notes


def ai_side(spec, out_dir, inv=None, paths=None):
    """产线 B 必出的三样：_ai.json 台账、_aiproof.jpg 真/生成并排验收图、交付件里的隐式标识。

    为什么自动做：AI 帧最容易出的两件事——「过两天自己也分不清哪张是生成的」，
    以及「重采样时把生图工具写进元数据的 AIGC 标识整段丢掉」（实测确实会丢，
    交付 JPEG 里只剩 jfif）。台账把每帧钉回它基于的那张真照片，验收图逼着人把两组
    像素并排看一遍，标识搬运让交出去的 JPEG 仍然带着「这是生成的」这句话。
    """
    import ai
    if not ai.ai_entries(spec):
        return None, None
    p, recs = ai.record(spec, out_dir, inv)
    pairs = []
    for r in recs:
        c = r.get('fed_crop') or {}
        fed = fx.cut(r['base_path'], 621, 828, c.get('cx', .5), c.get('cy', .5), c.get('zoom', 1.0))
        pairs.append((fed, r['master'],
                      f"第{r['frame']}帧 {r.get('base_ref') or ''} {r['mode']} 成品用「{r.get('gen_part', '全幅')}」",
                      r['drift']))
        if paths:
            i = r['frame'] - 1
            if 0 <= i < len(paths):
                r['delivered'] = os.path.abspath(paths[i])
                r['label'] = ai.carry_label(r['master'], paths[i])
    if paths:
        with open(p, 'w', encoding='utf-8') as f:
            json.dump({'group_key': spec.get('group_key'), 'line': spec.get('line', 'AI'),
                       'modes': {k: v['name'] for k, v in ai.MODES.items()},
                       'thresholds': {'layout_min': ai.LAYOUT_MIN, 'aspect_max': ai.ASPECT_MAX},
                       'frames': recs}, f, ensure_ascii=False, indent=1)
    png = ai.proof(pairs, os.path.join(out_dir, '_aiproof.jpg'))
    return p, png


def render_images(spec, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    gk = spec.get('group_key', 'G')
    for i, im in enumerate(spec.get('images') or [], 1):
        recipe = im.get('recipe')
        p = im.get('params') or {}
        src = im.get('src')
        warns = []
        if im.get('prep'):
            src, warns = _apply_prep(src, im['prep'],
                                     os.path.join(out_dir, f'_prep_{i:02d}.jpg'))
        stats = {}
        if recipe in ('roll', 'reveal'):
            paths += fx.render_multi(src, recipe, p, out_dir, f'{gk}_{i:02d}')
        else:
            paths.append(os.path.join(out_dir, f'{gk}_{i:02d}.jpg'))
            fx.render(src, recipe, p, paths[-1], stats)
        # 看相（风格）统一在整组层声明；单帧可用 params.look 覆盖
        lk = p.get('look') or spec.get('look')
        if lk:
            if isinstance(lk, str):
                lk = {'name': lk}
            for q in paths[-1:]:
                _im = Image.open(q).convert('RGB')
                fx.look(_im, lk['name'], float(lk.get('strength', 1.0)),
                        lk.get('grain'), float(lk.get('vignette', 0.0))).save(q, quality=96)
        for name, s in warns:
            if not s.get('ok', True):
                print(f'  ! {gk}_{i:02d} 预处理 {name}：{s.get("reason")}')
        if stats and not stats.get('ok', True):
            print(f'  ! {gk}_{i:02d} {recipe}：{stats.get("reason")}')
    return paths


def strip(paths, out, tw=420, th=560):
    n = len(paths)
    S = Image.new('RGB', (n * tw + 10 * (n + 1), th + 20), (245, 242, 236))
    for i, p in enumerate(paths):
        im = Image.open(p)
        im.thumbnail((tw, th))
        S.paste(im, (10 + i * (tw + 10), 10))
    S.save(out, quality=88)
    return out


def build_docx(spec, paths, out_docx, instance=None, ai_recs=None, slim=False):
    """出文稿。

    slim=True 出**精简版交付稿**：抬头只有「学校 · 部门」一行，节标题只留
    「笔记标题 / 正文 / 标签」，内嵌一条六图缩略条，不含图序、手法与说明、成品文件。
    2026-11-12 定：投稿方要的是能直接贴进后台的一篇稿子，不是带制作记录的工程文档；
    完整版（含图序与说明）留着做闸门稿与内部留档。

    精简版还改掉了一个交付事故：完整版会把缩略条写成 `_strip.jpg` 落在成品目录里，
    交稿时那个文件会被一起打包。精简版的缩略条写进临时目录，目录保持 6 图 + 1 文稿。
    """
    doc = Document()
    st = doc.styles['Normal']
    st.font.name = '微软雅黑'
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    for s in doc.sections:
        s.left_margin = s.right_margin = Cm(2.2)

    def cn(r):
        r.font.name = '微软雅黑'
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    def head(t, lv=1, color=BRAND, size=None):
        p = doc.add_heading('', level=lv)
        r = p.add_run(t)
        cn(r)
        r.font.color.rgb = RGBColor(*color)
        r.font.size = Pt(size or (16 if lv == 1 else 12.5))
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)

    def para(t, bold=False, size=10.5, color=None):
        p = doc.add_paragraph()
        r = p.add_run(t)
        r.bold = bold
        r.font.size = Pt(size)
        cn(r)
        if color:
            r.font.color.rgb = RGBColor(*color)
        p.paragraph_format.space_after = Pt(3)

    inst = instance or {}
    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if slim:
        r = t.add_run(f"{inst.get('school','')} · {inst.get('dept','')}")
    else:
        r = t.add_run(f"{inst.get('school','')} · {inst.get('dept','')}\n{spec.get('group_title','')}")
    r.bold = True
    r.font.size = Pt(18 if not slim else 14)
    cn(r)
    if slim:
        import tempfile
        tmpdir = tempfile.mkdtemp(prefix='strip_')
        strip_path = strip(paths, os.path.join(tmpdir, '_strip.jpg'))
    else:
        # 缩略条写在文稿旁边，不写在图片旁边：闸门稿放到 spec/ 目录时，
        # 成品目录就不会被 _strip.jpg 污染（交付只留 6 图 + 1 文稿）
        strip_path = strip(paths, os.path.join(os.path.dirname(out_docx), '_strip.jpg'))
    doc.add_picture(strip_path, width=Cm(15.2))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    head('笔记标题', 2, (60, 60, 60))
    para(spec.get('note_title', ''), bold=True, size=12)
    head('正文', 2, (60, 60, 60))
    for ln in spec.get('body') or []:
        para(ln)
    head('标签', 2, (60, 60, 60))
    para(spec.get('tags', ''), color=BRAND)
    if slim:
        # 精简版只留三节；AI 声明不能省——那是合规要求，不是制作记录
        if ai_recs:
            head('AI 生成声明', 2, BRAND)
            ai_n = '、'.join(f'第 {r["frame"]} 帧' for r in ai_recs)
            para(f'本组 {ai_n} 的画面由宿主生图工具按下列真照片重绘（图生图），不是实拍。'
                 '发布时必须在小红书里走：发布笔记 →【笔记内容声明】→ 勾选【笔记含AI合成内容】。',
                 color=BRAND)
        doc.save(out_docx)
        try:
            import shutil
            shutil.rmtree(os.path.dirname(strip_path), ignore_errors=True)
        except Exception:
            pass
        return out_docx
    head('图序', 2, (60, 60, 60))
    para(spec.get('order', ''), size=9.5, color=(90, 90, 90))
    head('手法与说明', 2, (60, 60, 60))
    para(spec.get('note', ''), size=9.5, color=(90, 90, 90))
    if ai_recs:
        head('AI 生成声明', 2, BRAND)
        ai_n = '、'.join(f'第 {r["frame"]} 帧' for r in ai_recs)
        para(f'本组 {ai_n} 的画面由宿主生图工具按下列真照片重绘（图生图），不是实拍。'
             '发布时必须在小红书里走：发布笔记 →【笔记内容声明】→ 勾选【笔记含AI合成内容】。'
             '平台明确说了主动标识不影响流量；不标被系统识别出来会由平台统一加标，'
             '且属于「AI 违规」里信息不透明那一类。', color=BRAND)
        for r in ai_recs:
            lb = r.get('label') or {}
            para(f'第 {r["frame"]} 帧｜{r["mode"]}｜基于 {r.get("base_ref") or os.path.basename(r["base_path"])}'
                 f'｜边界布局 {r["drift"]["layout"]}｜隐式标识 '
                 f'{"已随交付件携带" if lb.get("kept") else ("母图无" if lb and not lb.get("master_has_label") else "未携带")}｜'
                 f'{r["disclose"]}', size=9, color=(90, 90, 90))
        para('发布前必须逐对看过 _aiproof.jpg：边界布局这个数只保证「不是另一张照片」，'
             '机位与轮廓有没有被模型改掉，只有眼睛看得出。', size=9, color=(90, 90, 90))
    head('成品文件', 2, (60, 60, 60))
    # 一行放下：六个文件名竖排会把「成品文件」这一节挤到第二页，留下大半张空页
    para('　'.join(os.path.basename(p) for p in paths), size=9, color=(90, 90, 90))
    doc.save(out_docx)
    return out_docx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('spec')
    ap.add_argument('--out', default='投稿包')
    ap.add_argument('--instance', default=None)
    ap.add_argument('--inventory', default=None, help='pick.py 生成的 inventory.json，用于解析 "#序号"')
    ap.add_argument('--slim', action='store_true',
                    help='出精简版交付稿：抬头一行，节标题只有 笔记标题/正文/标签，'
                         '缩略条写临时目录，成品目录保持 6 图 + 1 文稿')
    ap.add_argument('--gate-docx', default=None,
                    help='同时另存一份完整版到指定路径（闸门稿/内部留档），不落在成品目录里')
    a = ap.parse_args()
    spec = json.load(open(a.spec, encoding='utf-8'))
    import refs
    inv = refs.load_inventory(spec, a.inventory)
    refs.resolve_spec(spec, inv)
    inst = {}
    ip = a.instance or spec.get('instance_config')
    if ip:
        inst = json.load(open(ip, encoding='utf-8'))
    out_dir = os.path.join(a.out, spec.get('group_key', 'G'))
    os.makedirs(out_dir, exist_ok=True)
    paths = render_images(spec, out_dir)
    led, png = ai_side(spec, out_dir, inv, paths)
    recs = []
    if led:
        import json as _j
        recs = _j.load(open(led, encoding='utf-8'))['frames']
        for r in recs:
            d = r['drift']
            lb = r.get('label') or {}
            print(f'  AI 第{r["frame"]}帧 布局={d["layout"]} 比例差={d["aspect_delta"]:.1%} '
                  + ('ok' if d['ok'] else '!! ' + d['reason'])
                  + (f'｜隐式标识 {"带上了" if lb.get("kept") else "无/未带上：" + lb.get("reason", "")}'
                     if lb else ''))
    docx = build_docx(spec, paths, os.path.join(out_dir, '文案.docx'), inst, recs, slim=a.slim)
    if a.gate_docx:
        build_docx(spec, paths, a.gate_docx, inst, recs, slim=False)
        print(f'闸门稿 -> {a.gate_docx}')
    print(f'出图 {len(paths)} 张 -> {out_dir}')
    print(f'文稿 -> {docx}' + ('（精简版）' if a.slim else ''))
    if led:
        print(f'AI 台账 -> {led}\nAI 验收图 -> {png}（必须逐对看过再交）')
    if len(paths) != 6:
        print(f'注意：实际 {len(paths)} 张，投稿基准是 6 张')
    return 0


if __name__ == '__main__':
    sys.exit(main())
