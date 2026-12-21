# -*- coding: utf-8 -*-
"""投稿前自检闸门：能机检的先机检，机检不了的明确报 OPEN 且不计入 PASS。

用法：
    python check_gate.py post.json [--instance assets/instance.yanli.json]
                                   [--corpus 目录] [--out 投稿包目录] [--library 形式库.csv]
    python check_gate.py 视频spec.json [--recent 已发清单.json]   # spec 含 video 块时自动走视频闸门

视频闸门只查文案与帧句对应，不跑六图组的图像硬指标；细则见 references/video-copy.md。
退出码 0 = 无 FAIL；1 = 有 FAIL。
OPEN 项不算通过——它们在总结里单独计，不进 PASS。
"""
import json
import re
import sys
import csv
import argparse
import os
import zipfile
from PIL import Image

ABSOLUTE = ['最美', '最大的', '最全', '最牛', '最好的一', '最治愈', '唯一', '首个', '顶级',
            '国家级', '史上最', '遥遥领先', '无可替代']
# 「第一张」「第一次」是序数不是排他宣称；只有单独用「第一」当名次时才算违规
ABSOLUTE_RE = [r'第一(?!张|帧|处|次|天|步|眼|个|排|段|批|轮)']
# 「最想」「最后」「最近」是口语不是宣称，所以只匹配上面这些成词，别拿单字「最」去撞
PROMISE = ['保证', '承诺', '一定会', '马上修好', '明天就', '包您', '确保']
SLOP = ['时光', '岁月', '静好', '温柔了', '治愈系', '美到窒息', '氛围感', '拉满', '赋能', '不忘初心',
        '替你', '守着', '看着', '集齐了', '不负', '遇见更好的', '人间', '诗意', '小确幸']
# 词表里有几个词本身就是常用词的一部分，硬匹配会误伤。
# 2026-11-12 实测：「不负责」里的「不负」被判成文艺空话词，一整组白跑一遍。
# 规则：命中位置往后接上这些字时不算空话（接不上才是那个意思）。
SLOP_EXCEPT_AFTER = {
    '不负': ('责',),        # 不负责 / 不负其责——常用词的一部分，不是空话
}
IMG_COUNT = 6
MIN_CHARS = 70
TAG_MIN, TAG_MAX = 5, 7
QUESTION_MAX = 26
# 小红书《AI 内容治理规则》把「AI 侵权」单列一类：未经授权生成他人可识别肖像、
# 模仿受版权保护的视觉/文学/音乐作品。提示词里点名画风与 IP 就是往这条上撞。
AI_PROMPT_BANNED = [
    r'吉卜力|宫崎骏|新海诚|迪士尼|皮克斯|漫威|奥特曼|皮卡丘|梵高|莫奈|葛饰北斋|浮世绘',
    r'logo|校徽|商标|品牌',
    r'去水印|消除水印|watermark|规避审核|绕过审核|洗稿',
]
# 生图里出现"人"就要过肖像这一关：脚本分不清背景路人和被生成出来的人脸，所以只提醒
AI_PROMPT_PERSON = r'人|师傅|学生|工人|老师|portrait|person|people|face|student|worker'
AI_MAX_DEFAULT = 3      # 一组六张里 AI 帧的常规上限，超过要显式声明理由
# 提示词里 "no text, no watermark, no logo" 是**要求不要出现**，不是要生成。
# 直接拿关键词撞会把这句判成违规（本项目第一版就这么误判过自己的 F 组），
# 所以先看命中词前面有没有否定词，否定的放过。
NEG_BEFORE = re.compile(r'(?:^|[\s,;.])(?:no|not|without|never|不要|不得|禁止|避免|无)\s*$', re.I)


def prompt_banned(prompt):
    hits = []
    for pat in AI_PROMPT_BANNED:
        for m in re.finditer(pat, prompt, re.I):
            if NEG_BEFORE.search(prompt[max(0, m.start() - 24):m.start()]):
                continue
            hits.append(m.group(0))
    return hits


# 拆爆款拆下来的两类硬指标（来源与出处见 references/viral-playbook.md）：
# 标题要在 2 秒里给一个钩子；前 100 字要给一个"用得上"的锚点。
TITLE_HOOKS = [
    (r'\d|[一二两三四五六七八九十]+[个张处栋米分秒次天周月年]', '数字'),
    (r'新生|大一|毕业|宿舍|学生|燕理er|同学|租房党|打工人', '身份'),
    (r'入冬|开学|军训|迎新|毕业|考试|深夜|早八|下雪|供暖|周末', '场景'),
    (r'其实|原来|竟然|居然|不是|而是|假的|是真的|没想到|以为|骗', '反差'),
    (r'[？?]|为什么|凭什么|怎么办|猜猜|藏|秘密|还有这种', '悬念'),
]
# 可核对的具体：数字、地点名、构件名，任一即可
# 2026-10 查到的平台红线：引流词与诱导互动是压得最狠的两类——图上一个二维码、文案里一句"加V"就够
LEAK = ['微信', 'QQ', '手机号', '二维码', '公众号', '网址', 'http', '加V', '加v', '私我', '扣1', '私信']
INDUCE = ['点赞', '收藏', '关注', '转发', '求扩散', '评论区抽']
# poster.py 那套海报语法：像素仍来自真照片，但版面与色彩是设计过的，
# 分辨率算法和"调色是否表态"都要按它们改一遍（否则整组会被误判成"没声明"）。
POSTER_RECIPES = {'shape_window', 'horizon_field', 'flat_pop', 'flat_plate', 'shape_duotone',
                  'halftone', 'poster_bands', 'riso', 'block_mosaic', 'flatline', 'band_stack',
                  'split_field', 'tilt_field', 'tx_card', 'tx_hud', 'tx_dot',
                  'mh_portrait', 'mh_wish', 'mh_element', 'mh_cosmos'}
# 腾讯美工层：8° 是腾讯字体 TTTGB-Medium 的确证数字，不许逐帧调、也不许换个数
TX_DEG = 8.0
TX_RECIPES = {'tx_card': 'T01/T02', 'tx_hud': 'T04', 'tx_dot': 'T03/T05'}
# 贴牌词：学校后勤号发品牌物料是事故，不是设计（references/tencent-visual.md 第五节）
TX_BANNED = ('企鹅', 'QQ', '微信', '腾讯', '王者荣耀', '和平精英', '英雄联盟',
             '皮肤', '英雄', '段位', '峡谷', '开黑', 'Tencent', 'Spark More',
             'logo', '火花标识', '游戏截图', '技能图标', '血条', '召唤师')

# 米哈游美工层：spec.mihoyo 写卡名。规格见 references/mihoyo-visual.md。
# 这一层不许借腾讯的 8° shear（那是 TTTGB 字体），也不许把七元素色排成帧序色阶。
MH_RECIPES = {'mh_portrait': 'M01', 'mh_wish': 'M02',
              'mh_element': 'M03', 'mh_cosmos': 'M04'}
# 六帧几何零变化清单。取景 cx/cy 与语义色 element 都不在里面：
# 前者要逐帧按人物位置调，后者本来就该由现场实物定。
MH_GEO = ('band_h', 'seam_top', 'seam_bottom', 'seam_w', 'gold_w', 'star_r',
          'gradient_span', 'hairline', 'grad_x', 'line_w', 'dot', 'dot_col',
          'label_size', 'page', 'gold', 'line', 'ink', 'grad_from', 'grad_to',
          'zoom', 'photo_h', 'photo_y', 'margin', 'tick', 'tick_h')
# 电影海报层：spec.cinema 写卡名。规格见 references/cinema-poster.md。
CINEMA_RECIPES = {'cinema_poster': 'C01'}
CINEMA_GEO = ('top', 'photo_h', 'title', 'title_size', 'title_track',
              'title_font', 'title_stroke', 'en', 'en_size', 'en_track',
              'rule', 'page', 'cream', 'gold', 'kicker')
# 这些键出现在 params 里就是「用 AI 改主体」或「把参照物贴进成图」，直接判错
CINEMA_AI = ('gen', 'ai', 'inpaint', 'erase', 'sky', 'relight',
             'material', 'material_id', '素材', '原版素材')

# 七元素色 → 该帧 shows 里必须出现的现场实物关键词（色是编码，不是随手挑的）
MH_HINTS = {
    '#EC4923': ('红叶', '红砖', '橙', '马甲', '红花'),
    '#498FCC': ('浇水', '水桶', '水管', '喷水', '水'),
    '#359697': ('针叶', '松', '深绿', '青'),
    '#6957C2': ('紫花', '紫', '暮色'),
    '#66AD16': ('绿篱', '草坪', '草地', '修剪', '新叶'),
    '#35AACC': ('刷白', '白干', '浅蓝', '天空', '霜'),
    '#CC9046': ('落叶', '黄叶', '银杏', '土石', '竹竿', '砖'),
}
MH_BANNED = ('米哈游', 'HoYoverse', 'HOYOVERSE', '原神', '提瓦特', '派蒙',
             '神之眼', '元素反应', '祈愿', '抽卡', '命座', '圣遗物', '原石',
             '冒险等阶', '旅行者', '崩坏', '星穹铁道', '绝区零', '米游社',
             'HoYoLAB', '角色立绘', '游戏截图', '技能图标', '元素图标',
             '五星角色', '四星角色', '字标', 'logo')

ANCHOR = re.compile(r'\d|[一二两三四五六七八九十]+[个张处栋米分秒次天周月年]|'
                    r'楼|台阶|花坛|灯杆|树干|根部|盆|管|阀|窗|桥|凳|椅')

# 文案内容层四条 WARN 的信号词（细则见 references/copy-workflow.md）。
# 只报信号、不计 FAIL：机检查不了"有没有信息增量""是不是后勤号口吻"的真值。
COPY_MECHANISM = ['因为', '所以', '其实', '原来', '不是', '而是', '一般', '通常',
                  '要先', '再', '得', '藏在', '垫', '连盆', '摆进', '泄空', '涂白',
                  '铺装', '管线', '苗圃', '盆沿', '归成堆', '清运', '检修', '巡',
                  '记下了', '反馈', '按段', '阀门']
COPY_VAGUE_Q = ['你怎么看', '有什么看法', '想和谁', '你有什么', '对吗', '好不好',
                '是不是', '会不会', '你猜']
COPY_IDENTITY = ['我们', '后勤', '处里', '师傅', '绿化', '物业', '巡查', '检修',
                 '摆', '养', '修', '管', '记下了', '反馈']
COPY_TITLE_BAD = re.compile(r'^(这|那|一组|六张|这六张|秋日|春日|夏日|冬日|浪漫|限定|关于|最美)')

# 2026-12-05 去同质化：口吻(voice)×切入角(angle) 与 AI 腔信号。
# 这些句式在真人稿里也会偶尔出现一条，所以报的是"一篇里反复出现 / 几篇里同一个模子"，
# 一律 WARN 不 FAIL。真值靠把几篇并排读（copy-workflow.md 第九轴）。
AI_TICS = [
    (re.compile(r'不是[^。！？!?]{1,14}?而是'), '不是X而是Y'),
    (re.compile(r'不是[^。！？!?]{1,14}?[，,]是'), '不是X，是Y'),
    (re.compile(r'与其说[^。！？!?]{1,16}?不如说'), '与其说…不如说'),
    (re.compile(r'你以为[^。！？!?]{1,16}?其实'), '你以为…其实'),
    (re.compile(r'(?:似乎|仿佛|像是)[^。！？!?]{1,12}?又像'), '像…又像'),
    (re.compile(r'总(?:会)?有人'), '总有人'),
    (re.compile(r'每一个[^。！？!?]{1,10}?都'), '每一个…都'),
    (re.compile(r'愿你|希望你[^。！？!?]{1,10}|这就是[^。！？!?]{1,12}?的模样|大概就是'),
     '万能收尾'),
    (re.compile(r'把[^。！？!?]{1,10}?写进'), '把…写进'),
    (re.compile(r'悄悄(?:地)?|偷偷(?:地)?'), '悄悄/偷偷拟人'),
    (re.compile(r'见证着?|守护着?|陪伴着?'), '见证/守护/陪伴'),
    (re.compile(r'温柔地'), '温柔地'),
]
# 开场套路：只查第一段第一句。这些词不是禁词，但连着几篇都这么起头就是同一台机器。
OPENING_CLICHE = ('最近', '这几天', '这段时间', '一直以来', '说到', '关于', '每当',
                  '每到', '不知不觉', '秋天来了', '秋天的校园')


def ai_tic_hits(text):
    """返回 [(标签, 次数)]，按标签去重后计数。"""
    out = []
    for pat, label in AI_TICS:
        n = len(pat.findall(text))
        if n:
            out.append((label, n))
    return out


def sentence_lengths(text):
    """按句末标点切句，太短的语气词不计入句长方差。"""
    return [len(norm(s)) for s in re.split(r'[。！？!?；;]', text) if len(norm(s)) >= 4]


def load_recent(path):
    """读已发清单：{"recent":[{voice,angle,opening,closing},...]} 或直接给列表。"""
    if not path:
        return []
    try:
        data = json.load(open(path, encoding='utf-8'))
    except Exception:
        return []
    items = data.get('recent') if isinstance(data, dict) else data
    return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []


def slop_hits(text):
    """命中文艺空话词；带例外后缀的用法放过（如「不负责」里的「不负」）。"""
    hits = []
    for w in SLOP:
        if w not in text:
            continue
        exc = SLOP_EXCEPT_AFTER.get(w)
        if exc:
            idx, real = 0, False
            while True:
                i = text.find(w, idx)
                if i < 0:
                    break
                tail = text[i + len(w):i + len(w) + 4]
                if not any(tail.startswith(e) for e in exc):
                    real = True
                    break
                idx = i + len(w)
            if not real:
                continue
        hits.append(w)
    return hits


def norm(s):
    return re.sub(r'\s+', '', s or '')


def plain_key(s):
    """开场/收口比对用：去掉标点，避免手写的清单条目和正文标点不一致导致漏报。"""
    return re.sub(r'[，。、；：·—…！？!?（）()「」“”"]', '', norm(s))


def chars(body):
    return len(norm(''.join(body)))


def src_list(im):
    """一张 spec 条目用到的所有原图：src、多输出的 sources、摆盘的 items、预处理的参考帧。"""
    p = im.get('params') or {}
    out = [im.get('src')] + list(p.get('sources') or [])
    out += [it.get('src') for it in (p.get('items') or []) if isinstance(it, dict)]
    prep = im.get('prep') or {}
    if prep.get('ref'):
        out.append(prep['ref'])
    return [x for x in out if x]


def frame_count(images):
    def outs(im):
        rec, p = im.get('recipe'), im.get('params') or {}
        if rec == 'roll':
            return len(p.get('sources') or [])
        if rec == 'reveal':
            return len(p.get('points') or []) + (1 if p.get('include_full', True) else 0)
        return int(im.get('outputs', 1))
    return sum(outs(i) for i in images)


def load_library(path):
    seen = {}
    with open(path, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            seen.setdefault(r['载体'], r)
    return seen


def load_schools(path=None):
    """流派库：按流派名取整行（配色、机制、死法、禁用都在里面）。"""
    p = path or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             '..', 'assets', '流派库.csv')
    out = {}
    if not os.path.isfile(p):
        return out
    with open(p, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            name = (r.get('流派') or '').strip()
            if name:
                out.setdefault(name, r)
    return out


def load_tencent(path=None):
    """腾讯美工层：按卡名取整行（族、提取物、配色、recipe、死法）。"""
    p = path or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             '..', 'assets', '腾讯美工库.csv')
    out = {}
    if not os.path.isfile(p):
        return out
    with open(p, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            name = (r.get('流派') or '').strip()
            if name:
                out.setdefault(name, r)
    return out


def load_mihoyo(path=None):
    """米哈游美工层：按卡名取整行（族、提取物、配色、recipe、死法）。"""
    p = path or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             '..', 'assets', '米哈游美工库.csv')
    out = {}
    if not os.path.isfile(p):
        return out
    with open(p, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            name = (r.get('流派') or '').strip()
            if name:
                out.setdefault(name, r)
    return out


def load_cinema(path=None):
    """电影海报层：按卡名取整行（族、提取物、配色、recipe、死法）。"""
    p = path or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             '..', 'assets', '电影海报库.csv')
    out = {}
    if not os.path.isfile(p):
        return out
    with open(p, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            name = (r.get('流派') or '').strip()
            if name:
                out.setdefault(name, r)
    return out


def load_materials(path=None):
    """原版素材层：按素材id 取索引行（授权、级别、卡id、相对路径、出处）。"""
    p = path or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             '..', 'assets', '原版素材索引.csv')
    out = {}
    if not os.path.isfile(p):
        return out
    with open(p, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            mid = (r.get('素材id') or '').strip()
            if mid:
                out.setdefault(mid, r)
    return out


def spec_card_ids(spec):
    """spec 里 school / tencent / mihoyo 三个字段命中的卡 id，用于核对素材关联。"""
    assets = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets')
    pairs = [('school', '流派库.csv'), ('tencent', '腾讯美工库.csv'),
             ('mihoyo', '米哈游美工库.csv')]
    out = set()
    for key, fn in pairs:
        name = norm(spec.get(key))
        if not name:
            continue
        p = os.path.join(assets, fn)
        if not os.path.isfile(p):
            continue
        with open(p, encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                if (r.get('流派') or '').strip() == name:
                    out.add((r.get('id') or '').strip())
    return out


def docx_problems(docx_path, paths, spec, slim=False):
    """文稿必须与 spec 一致、缩略条必须由这六张现拼——防 A/B 组的图文串位。

    slim=True 表示这是**精简版交付稿**（抬头一行、节标题只有 笔记标题/正文/标签）：
    它本来就不含图序与手法说明，所以那两项不比对；其余（标题/正文段/标签/
    内嵌缩略条与这六张同源）照查，另加一条「节标题只该是这三节」。
    """
    out = []
    if not os.path.isfile(docx_path):
        return [f'找不到 {docx_path}']
    with zipfile.ZipFile(docx_path) as z:
        xml = z.read('word/document.xml').decode('utf-8', 'replace')
        text = norm(re.sub(r'<[^>]+>', '', xml))
        labels = [('笔记标题', spec.get('note_title')), ('标签', spec.get('tags'))]
        if not slim:
            labels += [('图序', spec.get('order')), ('说明', spec.get('note'))]
        for label, s in labels:
            if s and norm(s) not in text:
                out.append(f'文稿里的{label}与 spec 不一致')
        for ln in spec.get('body') or []:
            if norm(ln) not in text:
                out.append(f'文稿缺正文段落：{ln[:14]}…')
        if slim:
            for need in ('笔记标题', '正文', '标签'):
                if need not in text:
                    out.append(f'精简版缺节标题「{need}」')
            for extra in ('图序', '手法与说明', '成品文件'):
                if extra in text:
                    out.append(f'精简版里不该出现「{extra}」这一节')
        media = sorted(n for n in z.namelist() if n.startswith('word/media/'))
        if len(media) != 1:
            out.append(f'文稿内嵌 {len(media)} 张图，应为 1 条缩略条')
        else:
            import io
            from PIL import Image
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from build_docx import strip
            tmp = os.path.join(os.path.dirname(docx_path), '_chk_strip.jpg')
            strip(paths, tmp)
            with open(tmp, 'rb') as fh:
                mine = fh.read()
            theirs = z.read(media[0])
            if mine != theirs:
                a = Image.open(io.BytesIO(mine)).convert('RGB')
                b = Image.open(io.BytesIO(theirs)).convert('RGB')
                if a.size != b.size:
                    out.append(f'缩略条尺寸不符：文稿 {b.size}，按现有六张重拼 {a.size}')
                else:
                    d = sum(abs(x - y) for pa, pb in zip(a.getdata(), b.getdata())
                            for x, y in zip(pa, pb)) / (a.size[0] * a.size[1] * 3)
                    if d > 2:
                        out.append(f'缩略条与这六张对不上（平均色差 {d:.1f}）——文稿里的图不是这六张')
            os.remove(tmp)
    return out


def check_video(spec, instance, recent=None, base_dir=None):
    """视频文案闸门（2026-12-05）：文案层照查，另加帧句对应与视频专属信号。

    spec 写 video 块就走这条；六图组专属的图像检查（图片数/形式库/分辨率/AI 台账）
    一条都不跑，否则视频稿会被六张图的硬指标误判成 FAIL。细则见 references/video-copy.md。
    """
    r = []
    add = lambda ok, name, msg, kind='FAIL': r.append((kind if not ok else 'PASS', name, msg))
    warn = lambda ok, name, msg: r.append(('PASS' if ok else 'WARN', name, msg))
    open_ = lambda name, msg: r.append(('OPEN', name, msg))

    v = spec.get('video') or {}
    body = [x for x in (spec.get('body') or []) if norm(x)]
    text = norm(''.join(body))
    tags = [t for t in (spec.get('tags') or '').split() if t.startswith('#')]
    lines = [x for x in (v.get('lines') or []) if isinstance(x, dict)]
    frames = [x for x in (v.get('frames') or []) if isinstance(x, dict)]

    def abs_path(p):
        return p if os.path.isabs(p) else os.path.join(base_dir or '', p)

    fdata = {}
    fp = v.get('frames_file')
    if fp:
        fp = abs_path(fp)
        if os.path.isfile(fp):
            try:
                fdata = json.load(open(fp, encoding='utf-8')) or {}
            except Exception as e:
                warn(False, '帧元数据可读', f'frames.json 解析失败：{e}')
        else:
            warn(False, '帧元数据可读', f'找不到 {fp}——"镜头几乎没动"这一项没法查')
    duration = 0.0
    try:
        duration = float(v.get('duration') or fdata.get('duration') or 0)
    except (TypeError, ValueError):
        pass

    # —— 视频专属硬约束
    add(not (spec.get('images') or []), '视频不混排',
        'spec 同时写了 images（六图组）——视频单独成篇，不许混排'
        if spec.get('images') else '视频单独成篇，没混六图组')
    src = v.get('source')
    if src:
        add(os.path.isfile(abs_path(src)), '视频文件在盘',
            f'找不到视频 {src}' if not os.path.isfile(abs_path(src)) else f'{os.path.basename(src)} 在盘')
    else:
        warn(bool(fdata), '视频文件在盘',
             '没写 video.source，也没有可读的 frames.json——截帧证据无从核对'
             if not fdata else '没写 source，但有 frames.json 可作截帧证据')

    nf = len(frames)
    add(3 <= nf <= 8, '截帧数量',
        f'{nf} 帧——建议 3–8 帧：少于 3 看不出顺序，多于 8 文案扛不住'
        if not (3 <= nf <= 8) else f'{nf} 帧，在 3–8 的建议区间')
    no_note = [i + 1 for i, x in enumerate(frames) if len(norm(x.get('note'))) < 4]
    warn(not no_note, '帧无画面描述',
         f'第 {no_note} 帧的 note 太短——每帧写清"这一帧看得见什么"，'
         '否则帧句对应只是对齐时间戳' if no_note else '每帧都写了画面描述')
    add(len(lines) >= nf, '帧句对应',
        f'{len(lines)} 句 / {nf} 帧——一句占一帧，不能有帧白给'
        if len(lines) < nf else f'{len(lines)} 句覆盖 {nf} 帧')

    far = []
    for i, fr in enumerate(frames[:len(lines)]):
        try:
            dt = abs(float(lines[i].get('t')) - float(fr.get('t')))
        except (TypeError, ValueError):
            continue
        if dt > 3:
            far.append(f'{i + 1}:{dt:.1f}s')
    warn(not far, '帧句时差过大',
         f'第 {far} 帧与其对应句的时差超过 3 秒——句子说的多半不是这一帧'
         if far else '每句落在自己那一帧（±3 秒内）')

    long_cap = [i + 1 for i, x in enumerate(lines) if len(norm(x.get('caption'))) > 15]
    warn(not long_cap, '字幕过长',
         f'第 {long_cap} 句字幕超过 15 字——字幕是口播的删减版，不是第二篇稿'
         if long_cap else '字幕都在 15 字以内')

    def bigrams(s):
        return [s[i:i + 2] for i in range(len(s) - 1)
                if '\u4e00' <= s[i] <= '\u9fff' and '\u4e00' <= s[i + 1] <= '\u9fff']

    extra_cap = []
    for i, ln in enumerate(lines):
        spoken = norm(ln.get('text'))
        more = [g for g in bigrams(norm(ln.get('caption'))) if g not in spoken]
        if len(more) > 2:
            extra_cap.append(f'{i + 1}({"、".join(more[:3])})')
    warn(not extra_cap, '字幕加了口播没有的信息',
         f'第 {extra_cap} 句字幕出现口播里没有的词——给读者两套事实，二选一'
         if extra_cap else '字幕没有引入口播之外的新事实')

    spoken_all = norm(''.join(norm(x.get('text')) for x in lines))
    est = len(spoken_all) / 4.0
    if duration > 0 and est > 0:
        dev = abs(est - duration) / duration
        warn(dev <= 0.3, '口播时长对不上',
             f'口播约 {len(spoken_all)} 字 ÷4 ≈ {est:.0f}s，视频 {duration:.0f}s，'
             f'差 {dev:.0%}——按 4 字/秒重算句子数量' if dev > 0.3 else
             f'口播约 {est:.0f}s / 视频 {duration:.0f}s，差 {dev:.0%}')
    else:
        warn(False, '口播时长对不上',
             '没读到 duration 或 lines.text 为空——语速对不上就没法判"看不看得完"')

    shots = norm(v.get('shots'))
    warn(bool(shots) and len(shots) <= 30, '镜头关系待补',
         (f'shots 写「{shots}」{len(shots)} 字——一句话说清先后，≤30 字'
          if shots else '没写 video.shots——这几帧之间到底发生了什么？')
         if not shots or len(shots) > 30 else f'镜头关系：{shots}')

    first_line = norm(lines[0].get('text')) if lines else (body[0] if body else '')
    cliche = [w for w in ('大家好', '本期', '今天带大家', '欢迎来到', '接下来我们', '今天我们')
              if first_line.startswith(w)]
    warn(not cliche, '开场铺垫',
         f'第一句以「{cliche[0]}」起头——视频只有 3 秒留人，直接给现场锚点'
         if cliche else '开场直接落在现场')

    scene_words = ('花坛', '盆', '灯', '扫', '叶', '路', '门', '树', '管', '阀', '袋', '车',
                   '窗', '墙', '桌', '人', '手', '桥', '凳', '梯', '杆', '箱', '架', '宿',
                   '食堂', '快递', '试卷', '走廊')
    frame_text = norm(''.join(norm(x.get('note')) for x in frames))
    scene_hits = {w for w in scene_words if w in frame_text}
    # 单字「手」「人」很容易被文案用词误命中（"暖了赶早课的手"），
    # 所以出现书法/海报信号时要求至少两个不同的现场物件词才算有证据。
    poster_signals = [w for w in ('书法', '竖排', '大字', '字幕', '海报', '落款',
                                  '字体', '排版', '色块', '衬底', '美术字') if w in frame_text]
    has_scene = len(scene_hits) >= 2 or (bool(scene_hits) and not poster_signals)
    warn(has_scene or nf == 0, '帧里没有现场',
         f'逐帧描述只命中 {sorted(scene_hits)}，且有 {"、".join(poster_signals) or "排版"} 信号——'
         '这是字幕/海报视频，帧不能当现场证据；拿旁白稿或现场事实写，'
         '别把美术字改写成"我们做了什么"' if not has_scene and nf else
         f'帧里能读到现场物件（{"、".join(sorted(scene_hits)[:5])}）')

    fd = fdata.get('frames') or []
    same = [x.get('i') for x in fd if x.get('same_as_prev')]
    warn(not (len(fd) >= 3 and len(same) / len(fd) >= 0.6), '镜头几乎没动',
         f'frames.json 里第 {same} 帧与前一帧几乎相同——换区间重截，'
         '不要给同一个镜头配两句话' if len(fd) >= 3 and len(same) / len(fd) >= 0.6 else
         '帧与帧之间确有变化')

    # —— 文案层：与 copy-workflow / check() 同一套判据
    add(len(spoken_all) >= 50, '口播有内容',
        f'口播只有 {len(spoken_all)} 字——撑不起一条信息差'
        if len(spoken_all) < 50 else f'口播 {len(spoken_all)} 字')
    title = norm(spec.get('note_title'))
    kinds = [k for pat, k in TITLE_HOOKS if re.search(pat, title or '')]
    add(bool(kinds), '标题有钩子',
        f'「{spec.get("note_title", "")}」命中 {"/".join(kinds)}' if kinds else
        f'「{spec.get("note_title", "")}」没命中数字/身份/场景/反差/悬念——信息流里没人停')
    warn(not title or len(title) <= 20, '标题长度',
         f'标题 {len(title)} 字，会被截断' if title and len(title) > 20 else f'{len(title)} 字')
    ask = bool(re.search(r'[？?]\s*$|[吗呢]\s*$|^(为什么|怎么|如何|凭什么|你见过)', title or ''))
    warn(not ask, '标题不用疑问句',
         f'「{spec.get("note_title", "")}」是疑问句——问句只留最后一句口播'
         if ask else '标题是陈述句')
    bad_title = COPY_TITLE_BAD.match(title or '')
    warn(bad_title is None, '标题实物主语',
         f'标题以「{bad_title.group(0)}」起头——视频标题也要落在具体场景或实物上'
         if bad_title else '标题不是以图/季节/形容词开头')

    add(TAG_MIN <= len(tags) <= TAG_MAX, '标签数量', f'{len(tags)} 个（要求 {TAG_MIN}–{TAG_MAX}）')
    must = instance.get('must_tags') or []
    miss = [t for t in must if t not in tags]
    add(not miss, '必带标签', '缺 ' + ' '.join(miss) if miss else '、'.join(must))

    hit = [w for w in ABSOLUTE if w in text] + [m for m in ABSOLUTE_RE if re.search(m, text)]
    add(not hit, '绝对化表述', '命中 ' + ' '.join(hit) if hit else '无')
    hit = [w for w in PROMISE if w in text]
    add(not hit, '承诺时效/结果', '命中 ' + ' '.join(hit) if hit else '无')
    hit = slop_hits(text)
    add(not hit, '文艺空话词', '命中 ' + ' '.join(hit) if hit else '无')
    hit = [w for w in LEAK if w in text]
    add(not hit, '无引流词', '命中 ' + '、'.join(hit) if hit else '无')
    hit = [w for w in INDUCE if w in text]
    add(not hit, '无诱导互动', '命中 ' + '、'.join(hit) if hit else '无')

    last = norm(lines[-1].get('text')) if lines else (body[-1] if body else '')
    isq = last.endswith('？') or last.endswith('?')
    add(isq, '结尾是问句', last[:30] or '(口播为空)')
    if isq:
        add(len(last) <= QUESTION_MAX, '问句可短答',
            f'{len(last)} 字（要求 ≤{QUESTION_MAX}）')
    vq = [w for w in COPY_VAGUE_Q if w in last]
    warn(not vq, '问句可答',
         f'结尾问句命中空泛问法「{"、".join(vq)}」——五个字以内能答' if vq else '结尾问句没有空泛问法')

    m = ANCHOR.search(text[:100])
    add(bool(m), '前100字有锚点',
        f'前 100 字给了可核对的具体（命中「{m.group(0)}」）' if m else
        '口播前 100 字没有数字、地点或构件名')
    mech = [w for w in COPY_MECHANISM if w in text]
    warn(bool(mech), '信息差待补',
         '口播没有解释性词——像在描述画面，没给读者一条自己看不出来的信息；机检只是信号'
         if not mech else '口播给出机制信号：' + '、'.join(mech[:4]))
    warn('你' in text, '有第二人称',
         '口播没有"你"——视频里没有对话感' if '你' not in text else '口播里有"你"')
    ident = [w for w in COPY_IDENTITY if w in text]
    warn(bool(ident), '后勤身份',
         '口播没有身份或动作词——删掉"后勤"两字学生号也能发'
         if not ident else '口播有身份信号：' + '、'.join(ident[:4]))

    tics = ai_tic_hits(text)
    heavy = [(k, n) for k, n in tics if n >= 2]
    tic_bad = bool(heavy) or (len(tics) >= 2 and sum(n for _, n in tics) >= 3)
    warn(not tic_bad, 'AI 腔句式',
         ('句式扎堆：' + '、'.join(f'{k}×{n}' for k, n in tics) +
          '——留一处就够，其余换成现场事实' if tic_bad else f'AI 腔信号 {len(tics)} 类，未形成套路'))
    warn(text.count('——') < 3, '破折号过密',
         f'{text.count("——")} 处破折号——口语里没这么多停顿'
         if text.count('——') >= 3 else '破折号不密')

    voice_now, angle_now = norm(spec.get('voice')), norm(spec.get('angle'))
    warn(bool(voice_now) and bool(angle_now), '口吻与切入角已登记',
         'spec 没写 voice / angle——连发查重无从谈起'
         if not (voice_now and angle_now) else
         f'voice={spec.get("voice")} angle={spec.get("angle")}')
    if recent:
        same_v = [i + 1 for i, x in enumerate(recent)
                  if voice_now and norm(x.get('voice') or '') == voice_now]
        warn(not same_v, '撞近期口吻',
             f'voice「{spec.get("voice")}」与近期第 {same_v} 篇相同——换一种口吻'
             if same_v else '口吻与近期不重复')
        same_a = [i + 1 for i, x in enumerate(recent)
                  if angle_now and norm(x.get('angle') or '') == angle_now]
        warn(not same_a, '撞近期切入角',
             f'angle「{spec.get("angle")}」与近期第 {same_a} 篇相同——换一个切入角'
             if same_a else '切入角与近期不重复')
        cur_open = plain_key(first_line)
        same_o = [i + 1 for i, x in enumerate(recent)
                  if len(cur_open) >= 6 and plain_key(x.get('opening'))[:6] == cur_open[:6]]
        warn(not same_o, '开场撞近期',
             f'开头前 6 字与近期第 {same_o} 条一样——换起句锚点' if same_o else '开头与近期不重复')
        cur_close = plain_key(last)
        same_c = [i + 1 for i, x in enumerate(recent)
                  if len(cur_close) >= 6 and plain_key(x.get('closing'))[:8] == cur_close[:8]]
        warn(not same_c, '收口撞近期',
             f'结尾问句与近期第 {same_c} 条同款——换问法' if same_c else '收口与近期不重复')

    open_('肖像与声音授权', '画面里有正脸或现场人声时，发布前确认授权——脚本判不了')
    open_('配乐版权', '用了平台曲库以外的音乐，确认授权——脚本判不了')
    open_('事实口径', '作业流程、时间、价格、人名需处里确认；没确认的句子删掉——脚本判不了')

    bad = [x for x in r if not (isinstance(x, tuple) and len(x) == 3
                                and x[0] in ('PASS', 'FAIL', 'WARN', 'OPEN'))]
    if bad or not r:
        raise AssertionError(f'视频闸门结果被写坏了（{len(bad)} 项不是四态元组）：{bad[:3]}')
    return r


def check(spec, instance, corpus_dir=None, out_dir=None, library=None, typed=0, inv_path=None,
          docx_path=None, slim=False, schools=None, recent=None):
    r = []
    add = lambda ok, name, msg, kind='FAIL': r.append((kind if not ok else 'PASS', name, msg))
    warn = lambda ok, name, msg: r.append(('PASS' if ok else 'WARN', name, msg))
    open_ = lambda name, msg: r.append(('OPEN', name, msg))

    fmt = spec.get('format') or ''
    body = spec.get('body') or []
    text = norm(''.join(body))
    tags = [t for t in (spec.get('tags') or '').split() if t.startswith('#')]
    images = spec.get('images') or []
    n = frame_count(images)

    add(n == IMG_COUNT, '图片数', f'{n} 张（要求 {IMG_COUNT}）')

    # 原版素材层：spec.material 只作「风格基准／取色／并排目检」的参照物。
    # 最容易被误用成把原作贴进成图，那同时踩零修图、贴牌与过审判据三条线。
    _raw_mat = spec.get('material')
    mat_ids = [str(x).strip() for x in
               (_raw_mat if isinstance(_raw_mat, (list, tuple)) else
                re.split(r'[,\s，]+', str(_raw_mat or '')))
               if str(x).strip()]
    if mat_ids:
        _mrows = load_materials()
        _assets = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets')
        missing = [x for x in mat_ids if x not in _mrows]
        add(not missing, '原版素材在索引里',
            '索引里没有 ' + ' '.join(missing) + '——先跑 materials.py fetch 与 check'
            if missing else f'{len(mat_ids)} 张素材都在 assets/原版素材索引.csv 里')
        _rows = [_mrows[x] for x in mat_ids if x in _mrows]
        _badlv = [r['素材id'] for r in _rows if r.get('级别') not in ('A', 'B', 'C')]
        add(not _badlv, '原版素材授权分级',
            '级别异常：' + ' '.join(_badlv) if _badlv else
            '授权级别 ' + '/'.join(sorted({r.get('级别', '') for r in _rows})))
        _noby = [r['素材id'] for r in _rows
                 if r.get('级别') == 'B' and
                 (not (r.get('作者') or '').strip() or not (r.get('来源页') or '').strip())]
        add(not _noby, '原版素材署名齐全',
            'B 级素材缺署名或来源页：' + ' '.join(_noby) + '——CC BY/SA 不许漏署名'
            if _noby else 'B 级素材都带署名与来源页')
        _nofile = [r['素材id'] for r in _rows
                  if not os.path.isfile(os.path.join(
                      _assets, '原版素材',
                      (r.get('相对路径') or '').replace('/', os.sep)))]
        add(not _nofile, '原版素材文件在',
            '文件缺失：' + ' '.join(_nofile) if _nofile else '素材文件都在盘上')
        _cids = spec_card_ids(spec)
        if _cids:
            _wrong = [r['素材id'] for r in _rows
                      if (r.get('卡id') or '').strip() not in _cids]
            add(not _wrong, '原版素材与卡对应',
                '这些素材挂的卡与 spec 的 school/tencent/mihoyo 对不上：' + ' '.join(_wrong)
                if _wrong else
                f'{len(_rows)} 张素材都挂在 spec 指定的卡上（{"/".join(sorted(_cids))}）')
        else:
            warn(False, '原版素材与卡对应',
                 '写了 material 却没写 school/tencent/mihoyo——参照哪张卡说不清')
        _in_img = bool(spec.get('material_in_image')) or any(
            any(k in (im.get('params') or {}) for k in
                ('material', 'material_id', '素材', '原版素材')) or
            '原版素材' in str(im.get('src') or '')
            for im in images)
        add(not _in_img, '原版素材不进成图',
            '素材被写进 params / src 或 material_in_image=true——参照物不是贴纸，'
            '把原作叠到照片上同时踩零修图、贴牌与「照片即版面」三条线'
            if _in_img else '素材只作风格基准，六帧照片区没有被引用')
        open_('原版素材目检',
              '把原作缩略图与单帧成品并排看：确认只取了一样（几何动作／色彩关系／层级规则），'
              '没有把整幅画的层级照抄过来——绿A 书叶七层全上就是这么没过的')

    # 素材质量：成品帧的有效分辨率。源图裁到这么小再放到 1242，放大几倍就是几倍软。
    # 这条是 2026-10-26 加的：13 组用 1706 宽的源做到 4.6 倍（有效放大 4.0），六帧全糊，只能整组删。
    _inv = {}
    if inv_path and os.path.isfile(inv_path):
        try:
            _inv = {r['i']: r['path'] for r in json.load(open(inv_path, encoding='utf-8'))['photos']}
        except Exception:
            _inv = {}

    def _src_path(v):
        if isinstance(v, str) and v.startswith('#'):
            try:
                return _inv.get(int(v.split(':')[0][1:]))
            except Exception:
                return None
        return v

    ups = []
    for i, im in enumerate(images, 1):
        rec = im.get('recipe')
        if rec not in ('plain', 'duo', 'ai', 'fold') and rec not in POSTER_RECIPES:
            continue
        pr = im.get('params') or {}
        src = _src_path(im.get('src'))
        if not isinstance(src, str) or not os.path.isfile(src):
            continue
        try:
            w0, h0 = Image.open(src).size
        except Exception:
            continue
        cw = (h0 * 0.75) if w0 / h0 > 0.75 else w0
        if rec == 'band_stack':
            # 带子不是 3:4，套 1242/(cw/z) 会把 1.7 倍误判成 3.4 倍。
            # 直接问 poster.src_rect：这条带子实际吃掉了原图多宽，再除以它要铺到的像素宽。
            import poster
            inset = float(pr.get('inset', .055))
            bw_px = 1242 * (1 - 2 * inset)
            hs = pr.get('heights') or [.30, .245, .245]
            for bh_frac, b in zip(hs, pr.get('bands') or []):
                if not isinstance(b, dict):
                    continue
                rr = poster.src_rect((w0, h0), bw_px, 1656 * bh_frac,
                                     b.get('cx', pr.get('cx', .5)), b.get('cy', pr.get('cy', .5)),
                                     float(b.get('zoom', 1.0)))
                used = max(1e-6, (rr[2] - rr[0]) * w0)
                ups.append((i, round(bw_px / used, 2)))
            continue
        zs = [float(pr.get('zoom', 1.0) or 1.0), float(pr.get('gzoom', 1.0) or 1.0)]
        if rec == 'halftone' and isinstance(pr.get('window'), dict):
            # 网点里那块"显影"是 fx.spot 放大出来的，它才是这帧最吃分辨率的地方
            zs.append(float(pr['window'].get('zoom', 1.0)))
        z = max(zs)
        if rec in ('flat_pop', 'flat_plate'):
            # 主体是从整幅原图里抠出来再放大的，量的是主体那条边，不是背景
            rects = ([pr.get('rect')] if pr.get('rect') else
                     [it.get('rect') for it in (pr.get('items') or [])])
            for rc in [x for x in rects if x]:
                subj = max(1e-6, (float(rc[2]) - float(rc[0])) * w0)
                ups.append((i, round(float(pr.get('scale', .74)) * 1242 / subj, 2)))
            continue
        ups.append((i, round(1242 / (cw / max(z, 1e-6)), 2)))
    bad = [f'第{i}帧 {u}×' for i, u in ups if u > 2.5]
    soft = [f'第{i}帧 {u}×' for i, u in ups if 2.0 < u <= 2.5]
    add(not bad, '有效分辨率', ('放大超过 2.5 倍：' + '、'.join(bad) + '——换更清楚的源图或降低 zoom，否则整组糊')
        if bad else (f'最大 {max(u for _, u in ups)}×' if ups else '无可估算的帧'))
    if soft:
        warn(False, '有效分辨率偏软', '放大 2.0–2.5 倍：' + '、'.join(soft) + '——能用，但别再加 zoom')

    # 调色表态：house 预设本身就是调色，spec 必须说清用不用——否则文案里"没调色"是假话
    declared = bool(spec.get('look')) or any(('raw' in (im.get('params') or {}))
                   or any(k in (im.get('prep') or {}) for k in ('retouch', 'grade', 'ref'))
                   or im.get('recipe') in POSTER_RECIPES
                   for im in images)
    warn(declared, '调色已表态',
         ('已声明调色方式（look / raw / prep.retouch / prep.grade / 海报手法）' if declared else
          '一张都没写 raw / prep.retouch / prep.grade / look——默认套的是 house 预设'
          '（饱和 1.10 / 对比 1.06 / 亮度 1.03）。这条只做制作记录：怎么出的色写在 docx 的'
          '交稿说明里即可；读者文案一律不写调色、滤镜、预设这类词。'))

    # 远近同框的几何前提：左半只显示宽景的 0–x 这一段，近景中心必须落在里面
    bad_geo = []
    for i, im in enumerate(images, 1):
        p = im.get('params') or {}
        if im.get('recipe') != 'duo':
            continue
        zf, cf = float(p.get('zoom', 1.0)), float(p.get('cx', .5))
        seam, gx = float(p.get('x', .5)), float(p.get('gcx', cf))
        if zf > 1:
            u = (gx - cf * (1 - 1 / zf)) * zf
            if u < -.08 or u > seam + .08:
                bad_geo.append(f'第{i}帧：近景中心落在宽景 u={u:.2f}，左半只显示 0–{seam:.2f}，两半会对不上')
    warn(not bad_geo, '远近同框的几何',
         '；'.join(bad_geo) if bad_geo else '近景中心都落在左半可见范围内')

    # 形窗太小＝图章。这是「形窗」卡自己写下的死法（"形太小则照片变图章"），
    # 2026-11-12 三张流派卡打样证实：scale .62 的尖拱 / 星形并排看，像贴纸不像版面。
    # 只对 format=形窗 的组生效：大留白／一盘 这类本来就要小照片，不能误伤。
    tiny = []
    if fmt == '形窗':
        for i, im in enumerate(images, 1):
            p = im.get('params') or {}
            if im.get('recipe') != 'shape_window':
                continue
            sc = float(p.get('scale', .74))
            if sc < .75:
                tiny.append(f'第{i}帧：窗口只占宽 {sc:.2f}，小于 0.75，照片会变成图章')
        warn(not tiny, '形窗不能太小',
             '；'.join(tiny) if tiny else '窗口都在 0.75 以上，照片是版面本身')
    add(chars(body) >= MIN_CHARS, '正文字数', f'{chars(body)} 字（要求 ≥{MIN_CHARS}）')
    add(TAG_MIN <= len(tags) <= TAG_MAX, '标签数', f'{len(tags)} 个（要求 {TAG_MIN}-{TAG_MAX}）')
    must = instance.get('must_tags') or []
    miss = [t for t in must if t not in tags]
    add(not miss, '必带标签', '缺 ' + ' '.join(miss) if miss else '、'.join(must))

    hit = [w for w in ABSOLUTE if w in text] + [m for m in ABSOLUTE_RE if re.search(m, text)]
    add(not hit, '绝对化表述', '命中 ' + ' '.join(hit) if hit else '无')
    hit = [w for w in PROMISE if w in text]
    add(not hit, '承诺时效/结果', '命中 ' + ' '.join(hit) if hit else '无')
    hit = slop_hits(text)
    add(not hit, '文艺空话词', '命中 ' + ' '.join(hit) if hit else '无')

    last = (body[-1] if body else '').strip()
    isq = last.endswith('？') or last.endswith('?')
    add(isq, '结尾是问句', last[:30] or '(正文为空)')
    if isq:
        add(len(norm(last)) <= QUESTION_MAX, '问句可短答',
            f'{len(norm(last))} 字（要求 ≤{QUESTION_MAX}，太长没人愿意答）')

    hit = [w for w in LEAK if w in text]
    add(not hit, '无引流词', ('命中 ' + '、'.join(hit) + '——站外引流是压得最狠的一类') if hit else '无')
    hit = [w for w in INDUCE if w in text]
    add(not hit, '无诱导互动', ('命中 ' + '、'.join(hit) + '——明示"点赞收藏关注"属违规营销，只能靠内容自然引发') if hit else '无')
    first = (body[0] if body else '')
    pict = re.match(r'^(这|那)?(\d+|[一二两三四五六七八九十]+)\s*[张组些]'
                    r'|^(这|那)?\s*(图|照片|画面|片)', first)
    warn(pict is None, '开头面向读者',
         (f'第一段以「{first[:12]}」起头——主语是图，不是读者的处境。' if pict else '')
         + ('拆爆款看到的三条开法：抛痛点 / 给结论 / 讲故事' if pict else '开头主语不是图片本身'))
    warn('你' in text, '有第二人称',
         '全文没有"你"——没有第二人称就没有对话感，读者觉得在看通告' if '你' not in text else '正文里有"你"')

    # 关系说得清：设计的第一步（references/design-method.md 第二节）。
    # 六张之间必须有一条能在画面里看见的关系；写不出来通常意味着六帧只是"都好看"，可以互换顺序。
    rel = norm(spec.get('relation'))
    if not rel:
        add(False, '关系说得清',
            '没写 spec.relation——六张之间那条能在画面里看见的关系是什么？'
            '（量／向／同构／动作／对照）自检：打乱六帧顺序，读者看得出来乱了吗？看不出来就是没有关系')
    else:
        hitr = slop_hits(rel)
        msg = f'{len(rel)} 字'
        if len(rel) > 30:
            msg += '——超过 30 字，关系要一句话说完'
        if hitr:
            msg += f'——命中空话词 {"、".join(hitr)}，关系要可测量，不是形容'
        add(len(rel) <= 30 and not hitr, '关系说得清', msg)

    # 装置一句话：唯一能在动手前拦住平庸设计的字段（references/design-method.md 第三节）。
    # 过审五组的 device 都 ≤12 字且含具体名词（窗／斜线／字／线）；写不出来通常意味着还在套模板。
    dev = norm(spec.get('device'))
    if not dev:
        add(False, '装置一句话',
            '没写 spec.device——这组的装置是什么？一句话说清（≤12 字，含一个具体名词，'
            '如「一扇窗借来六处园子」「一道斜线，劈开6张秋景」）。说不出来说明还在套模板')
    else:
        core = re.sub(r'[，。、；：·—…！？,.;:!?（）()「」""\s]', '', dev)
        hitd = slop_hits(dev)
        msg = f'「{dev}」{len(core)} 字'
        if len(core) > 12:
            msg += '——超过 12 字，装置要短到能一句话说出口'
        if hitd:
            msg += f'——命中空话词 {"、".join(hitd)}，装置要是一个动作或物件，不是形容'
        add(len(core) <= 12 and not hitd, '装置一句话', msg)
        warn(dev != norm(spec.get('format')), '装置不是载体名',
             f'device 与 format 一模一样（都是「{dev}」）——device 要说这组具体怎么做，'
             '不是抄形式库里的载体名' if dev == norm(spec.get('format')) else 'device 与载体名不同')
        if rel:
            warn(rel != dev, '关系不是装置',
                 'relation 与 device 一模一样——关系是"六张之间有什么"，'
                 '装置是"把它变成什么动作"，两者不该同一句' if rel == dev else '关系与装置分开写了')

    order = spec.get('order') or ''
    items = [x for x in re.split(r'[、/→]', order) if norm(x)]

    # —— 爆款三查：标题钩子 / 封面冲突 / 前 100 字锚点（细则见 references/viral-playbook.md）
    title = norm(spec.get('note_title'))
    kinds = [k for pat, k in TITLE_HOOKS if re.search(pat, title or '')]
    add(bool(kinds), '标题有钩子',
        f'「{spec.get("note_title", "")}」命中 {"/".join(kinds)}' if kinds else
        f'「{spec.get("note_title", "")}」没命中 数字/身份/场景/反差/悬念 任何一种——'
        '标题是"开口第一句话"，太书面就没人停')
    warn(not title or len(title) <= 20, '标题长度',
         f'标题 {len(title)} 字，信息流里会被截断（20 字这个数来自行业稿，官方未核到，'
         '以站内为准）' if title and len(title) > 20 else f'{len(title)} 字，不超一行')
    # 过审口径（2026-11-12 八组实审）：过审 5 条标题全是陈述句，未过审 3 条里 2 条是疑问句。
    # 疑问句把"装置"说成猜测，读者得先回答"是不是"才轮得到看图；问句只留给正文末句。
    ask = bool(re.search(r'[？?]\s*$|[吗呢]\s*$|^(为什么|怎么|如何|凭什么|你见过)', title or ''))
    warn(not ask, '标题不用疑问句',
         (f'「{spec.get("note_title", "")}」是疑问句——过审的 5 条标题全是陈述句'
          '（{实物}，{动词}{六}），问句只留给正文最后一句' if ask else '标题是陈述句'))

    # 文案内容层四条 WARN：信号而非结论（references/copy-workflow.md 第五节）。
    # 这四条要的是"想没想过"，不是"词填没填"——真值仍由八轴人判。
    mech = [w for w in COPY_MECHANISM if w in text]
    warn(bool(mech), '信息差待补',
         ('正文没有解释性词（因为/其实/不是…是/先…再/藏在/连盆/泄空/涂白…）——'
          '像是在描述画面，没有给读者一条自己看不出来的信息；机检只是信号，真值人判'
          if not mech else '正文给出机制信号：' + '、'.join(mech[:4])))
    bad_start = COPY_TITLE_BAD.match(title or '')
    warn(bad_start is None, '标题实物主语',
         (f'标题以「{bad_start.group(0)}」起头——六图组要「{{实物}}，{{动词}}…」，'
          '单图稿也要具体场景或身份，别用图/季节/形容词开头' if bad_start else
          '标题不是以图/季节/形容词开头'))
    vq = [w for w in COPY_VAGUE_Q if w in last]
    warn(not vq, '问句可答',
         ('结尾问句命中空泛问法「' + '、'.join(vq) + '」——改成五个字以内能答的具体问题'
          if vq else '结尾问句没有空泛问法'))
    ident = [w for w in COPY_IDENTITY if w in text]
    warn(bool(ident), '后勤身份',
         ('正文没有「我们/师傅/处里/后勤/巡查/记下了」这类身份或动作词——'
          '删掉"后勤"两字学生号也能发；机检只查词，身份真值人判'
          if not ident else '正文有身份信号：' + '、'.join(ident[:4])))

    hook = norm(spec.get('cover_hook'))
    add(bool(hook), '封面有冲突',
        f'首图冲突：{spec.get("cover_hook")}' if hook else
        '没写 cover_hook：第一张凭什么让人点？拆到的说法是封面只有 0.3–3 秒，'
        '反差要压在首图而不是留在结尾')
    if hook:
        first = norm((spec.get('shows') or [''])[0])
        grams = [hook[j:j + 2] for j in range(max(1, len(hook) - 1))]
        on = any(g in first for g in grams)
        warn(on, '首图描述对得上冲突',
             f'cover_hook 写「{spec.get("cover_hook")}」，但逐张看图第一条是「{first[:24]}」'
             '——看图时没看到同一个冲突' if not on else '首图的逐张描述里能看到那个冲突')
    head100 = norm(''.join(body))[:100]
    m = ANCHOR.search(head100)
    add(bool(m), '前100字有锚点',
        f'前 100 字里给了可核对的具体（命中「{m.group(0)}」）' if m else
        '正文前 100 字里没有数字、地点或构件名——读者在这里算的是"我用得上的话要花多少功夫"')

    # 复述图片：列举本身未必错（连卷要报路线、揭晓要报五样），所以只 WARN 不 FAIL
    listed = [seg for seg in re.split(r'[，。；]', text) if seg.count('、') >= 3]
    dup = sum(1 for it in items if norm(it) and norm(it)[:3] in text)
    warn(not (listed and dup >= 4), '正文疑似复述图片',
         f'正文有 {len(listed)} 处长顿号列举、命中图序 {dup} 项——如果列举本身就是机制就留着，否则删掉')

    # —— 2026-12-05 去同质化：AI 腔与跨篇撞车（粗信号，不替代"并排读一遍"）
    # 真人文案也会用「其实」「不是…是…」，所以单处不报；报的是"一篇里反复出现 / 几篇一个模子"。
    tics = ai_tic_hits(text)
    heavy = [(label, n) for label, n in tics if n >= 2]
    tic_bad = bool(heavy) or (len(tics) >= 2 and sum(n for _, n in tics) >= 3)
    warn(not tic_bad, 'AI 腔句式',
         ('句式扎堆：' + '、'.join(f'{label}×{n}' for label, n in tics) +
          '——留一处就够，其余换成现场事实；这些句式本身不禁，报的是"像模板"的信号'
          if tic_bad else f'AI 腔信号 {len(tics)} 类，未形成套路'))
    dash = text.count('——')
    warn(dash < 3, '破折号过密',
         f'正文 {dash} 处破折号——三处以上像公众号长文，口语里没这么多停顿' if dash >= 3 else '破折号不密')
    seq = len(re.findall(r'先[^。！？!?]{1,12}?再', text))
    warn(seq < 2, '先再结构重复',
         f'「先…再…」出现 {seq} 次——说明书腔，留一次即可' if seq >= 2 else '「先…再…」不重复')
    lens = sentence_lengths(text)
    voice_now, angle_now = norm(spec.get('voice')), norm(spec.get('angle'))
    if len(lens) >= 5 and voice_now not in ('清单速记', '现场播报'):
        spread = max(lens) - min(lens)
        warn(spread >= 7, '句长太齐',
             f'{len(lens)} 句，最长 {max(lens)} / 最短 {min(lens)} 字，差 {spread}——'
             '全一个长度读起来像机器写的，插一句短句或一句长句' if spread < 7 else
             f'句长有起伏（{min(lens)}–{max(lens)} 字，差 {spread}）')
    segs = [norm(s) for s in re.split(r'[。！？!?；;]', text) if len(norm(s)) >= 3]
    lead_count = {}
    for s in segs:
        k = s[:3]
        lead_count[k] = lead_count.get(k, 0) + 1
    repeated = [(k, v) for k, v in lead_count.items() if v >= 3]
    warn(not repeated, '排比开头过密',
         '、'.join(f'「{k}…」×{v}' for k, v in repeated) +
         '——三句同一个起头就是排比朗读，删掉两句' if repeated else '没有三句同起头')
    first_para = norm(body[0]) if body else ''
    cliche = [w for w in OPENING_CLICHE if first_para.startswith(w)]
    warn(not cliche, '开场套路',
         f'第一段以「{cliche[0]}」起头——换一个具体锚点（构件/位置/数量）起句；'
         '这个词不是禁词，连着几篇都这么起才算问题' if cliche else '开头不是套路起手式')

    registered = bool(voice_now) and bool(angle_now)
    warn(registered, '口吻与切入角已登记',
         'spec 没写 voice / angle——单篇也能写，但连发查重无从谈起；'
         '去 voice-bank.md / angle-bank.md 各选一个写进 spec' if not registered else
         f'voice={spec.get("voice")} angle={spec.get("angle")}')
    if recent:
        same_v = [i + 1 for i, x in enumerate(recent)
                  if voice_now and norm(x.get('voice') or '') == voice_now]
        warn(not same_v, '撞近期口吻',
             f'voice「{spec.get("voice")}」与近期第 {same_v} 篇相同——换一种口吻再写'
             if same_v else '口吻与近期不重复')
        same_a = [i + 1 for i, x in enumerate(recent)
                  if angle_now and norm(x.get('angle') or '') == angle_now]
        warn(not same_a, '撞近期切入角',
             f'angle「{spec.get("angle")}」与近期第 {same_a} 篇相同——换一个切入角'
             if same_a else '切入角与近期不重复')
        cur_open = plain_key(first_para)
        same_o = [i + 1 for i, x in enumerate(recent)
                  if len(cur_open) >= 6 and plain_key(x.get('opening'))[:6] == cur_open[:6]]
        warn(not same_o, '开场撞近期',
             f'开头前 6 字与近期第 {same_o} 篇一样——换一个起句锚点' if same_o else '开头与近期不重复')
        cur_close = plain_key(last)
        same_c = [i + 1 for i, x in enumerate(recent)
                  if len(cur_close) >= 6 and plain_key(x.get('closing'))[:8] == cur_close[:8]]
        warn(not same_c, '收口撞近期',
             f'结尾问句与近期第 {same_c} 篇同款——换问法' if same_c else '收口与近期不重复')
    elif body:
        warn(False, '跨篇比对未开',
             '未提供 --recent，只查了本篇；连发时传已发清单（格式见 angle-bank.md 末节）才能查撞口吻/撞切入角')

    # 载体：库里有状态和族，先判能不能做，再判撞不撞机制
    fmt = spec.get('format') or ''
    row = (library or {}).get(fmt)
    if not library:
        # 库没读到（路径写错/文件不在）时，"不在形式库里"这句话会误导人：
        # 真正的问题是这两项检查根本没跑，而不是这个载体没被收录。
        add(False, '形式库可用',
            '没读到形式库（--library 的路径不存在或为空）——载体能不能做、有没有撞已发机制'
            '这两项都无从比对，等于把撞车检查绕过去了')
    elif not fmt:
        add(False, '载体可交付', '未声明 format，无法比对')
    elif row is None:
        add(False, '载体可交付',
            f'「{fmt}」不在形式库里——机制与状态都无法比对，等于绕开了撞车检查；先补进形式库再提交')
    else:
        add(row.get('状态') == '已实现', '载体可交付',
            f'「{fmt}」状态={row.get("状态")}（需补拍/无实现的载体做不出成品）')
        fam = row.get('族') or ''
        blk = (instance.get('family_blocked') or {}).get(fam)
        if not blk:
            add(True, '撞已发机制', f'「{fmt}」属「{fam}」，学校没发过这个机制')
        elif blk.get('severity') == 'hard':
            add(False, '撞已发机制', f'「{fmt}」属「{fam}」——{blk.get("why", "")}')
        else:
            warn(False, '撞已发机制', f'「{fmt}」属「{fam}」——{blk.get("why", "")}')

    # 流派层：艺术史那一栏给的是"从这里取哪一样"，不是"整套照搬"。
    # 只取一件的规矩与死法见 references/art-schools.md；配色按 palette.py 的四条硬指标算。
    sch = norm(spec.get('school'))
    if sch:
        _sch = schools if schools is not None else load_schools()
        srow = _sch.get(sch)
        if srow is None:
            add(False, '流派在库里',
                f'「{sch}」不在流派库里——先补进 assets/流派库.csv，或从现有 '
                f'{len(_sch)} 张里选；库外的流派没有配色与死法可查')
        else:
            add(True, '流派在库里',
                f'「{sch}」{srow.get("地域", "")}·{srow.get("年代", "")}，取的是{srow.get("提取物", "")}')
            mech = (srow.get('机制') or '').strip()
            warn(not mech or mech == fmt, '流派与机制一致',
                 f'流派挂的机制是「{mech}」，format 写的是「{fmt}」——'
                 '对不上时配色按流派走、版面按 format 走，两张卡会互相拆台'
                 if mech and mech != fmt else f'流派与 format 都指向「{mech}」')
            # 流派卡写了用哪个 recipe，spec 里却没用它 —— 多半是"卡是这么说的，做的是另一套"
            card_rc = (srow.get('recipe') or '').strip()
            used = {im.get('recipe') for im in images if im.get('recipe')}
            if card_rc and used and card_rc not in used:
                warn(False, '流派配方一致',
                     f'流派卡用的是「{card_rc}」，spec 里用的是「{"/".join(sorted(used))}」'
                     f'——卡和成品不是一回事，配色比例多半落不了地')
            elif card_rc and used:
                warn(True, '流派配方一致', f'都用「{card_rc}」')

            try:
                import palette
                probs = palette.check(srow)
                ok_pal = not probs
                msg = ('；'.join(probs) if probs else
                       f'{srow.get("面积比")}，纸地/墨色对比度 '
                       f'{palette.contrast(srow["墨色"], srow["纸地"]):.1f}:1，'
                       f'强调色 {palette.parse_ratios(srow["面积比"])[3]}%')
            except Exception as e:  # 配色表坏了要说清，不能静默放过
                ok_pal, msg = False, f'配色校验跑不起来：{e}'
            add(ok_pal, '配色达标', msg)

    # 腾讯美工层：spec.tencent 写卡名。这一层最容易被做成「贴牌」或「六帧参数渐变」，
    # 所以除了配色，还要机检 8° 是不是被当成可调参数、六帧几何有没有变、文案有没有品牌词。
    # 规格与禁用清单见 references/tencent-visual.md。
    tx = norm(spec.get('tencent'))
    if tx:
        trow = load_tencent().get(tx)
        if trow is None:
            add(False, '腾讯卡在库里',
                f'「{tx}」不在 assets/腾讯美工库.csv——库外的卡没有配色、recipe 与死法可查')
        else:
            add(True, '腾讯卡在库里',
                f'「{tx}」{trow.get("族", "")}，取的是{trow.get("提取物", "")}')
            card_rc = (trow.get('recipe') or '').strip()
            used = {im.get('recipe') for im in images if im.get('recipe')}
            warn(not card_rc or not used or card_rc in used, '腾讯配方一致',
                 f'卡写的是「{card_rc}」，spec 用的是「{"/".join(sorted(x for x in used if x))}」'
                 f'——卡和成品不是一回事，配色的那一处品牌色多半落不了地'
                 if card_rc and used and card_rc not in used else f'都用「{card_rc}」')
            tx_frames = [im for im in images if im.get('recipe') in TX_RECIPES]
            # 必须**六帧全落地**：只挂一两帧、其余用 plain，等于挂卡名偷懒，
            # 六帧总览会裂成两套版式（2026-11-13 自测抓到这个洞）。
            add(len(tx_frames) == n, '腾讯配方落地',
                f'只有 {len(tx_frames)}/{n} 帧走腾讯配方，其余是别的版式——'
                f'写了 tencent 就得六帧全用 tx_card / tx_hud / tx_dot'
                if len(tx_frames) != n else f'{n} 帧全部走腾讯美工配方')

            # 一个卡只准取一样：只有「几何动作」的卡才许 8° 斜；
            # 取色彩关系／层级规则的卡再斜一次，就是取了第二样（绿A 七层全上的死法）。
            want_deg = TX_DEG if (trow.get('提取物') or '').strip() == '几何动作' else 0.0
            degs = [float((im.get('params') or {}).get('deg', want_deg)) for im in tx_frames]
            off = [d for d in degs if abs(d - want_deg) > .01]
            add(not off, '腾讯 8° 是规格不是参数',
                f'卡取的是「{trow.get("提取物")}」，斜切应为 {want_deg}°；'
                f'实际 {"/".join(str(d) for d in off)}°——腾讯字体汉字倾斜 8° 是有出处的定值，'
                f'逐帧改角度就是参数渐变' if off else
                f'{len(degs)} 帧都是 {want_deg}°（几何动作卡取 8°，其余不额外取几何）')

            # 六帧几何零变化：只换照片，不换位置／角度／切角／圆角／点
            geo = ('deg', 'cut', 'grid', 'radius', 'corner_shape', 'grid_fit',
                   'x0', 'x1', 'y0', 'y1', 'pad', 'dot', 'dot_col',
                   'tick_y', 'photo_w', 'photo_h', 'photo_y')
            sigs = {tuple(str((im.get('params') or {}).get(k, '')) for k in geo)
                    for im in tx_frames}
            add(len(sigs) <= 1, '腾讯六帧几何零变化',
                f'{len(sigs)} 套不同的几何参数——v5–v8 连否四版就是这么死的，只许换照片'
                if len(sigs) > 1 else '六帧共用一套几何参数')

            try:
                import palette
                probs = palette.check(trow) + palette.check_brand(trow)
                add(not probs, '腾讯配色达标',
                    '；'.join(probs) if probs else
                    f'{trow.get("面积比")}，品牌色 {trow.get("强调色")} 只在强调位')
            except Exception as e:
                add(False, '腾讯配色达标', f'配色校验跑不起来：{e}')

            # 贴牌词只查面向读者的文字；spec.tencent 卡名里含「腾讯」不算
            reader = norm(''.join([spec.get('note_title') or '',
                                   ''.join(body or []), spec.get('tags') or '',
                                   spec.get('note') or '', spec.get('order') or '',
                                   spec.get('cover_hook') or '',
                                   ''.join(spec.get('shows') or [])]))
            low = reader.lower()
            hits = [w for w in TX_BANNED if w in reader or w.lower() in low]
            add(not hits, '腾讯美工不贴牌',
                '读者文案里出现 ' + ' '.join(hits) + '——学校后勤号发品牌物料是事故，不是设计'
                if hits else '读者文案里没有品牌／游戏词')
            open_('涂黑照片区',
                  '把每帧照片区涂黑，只剩灰底／暗靛、一个 24px 点、一条刻度才算照片是版面本身；'
                  '这一条闸门看不见像素，必须人判')

    # 米哈游／原神美工层：spec.mihoyo 写卡名。与腾讯层并列，不许混用。
    # 这层最容易被做成「暗底＋金边换皮」或「逐帧排七色」，所以机检管三件事：
    # 有没有借腾讯 8°、六帧几何有没有变、元素色是不是由现场实物定。
    mh = norm(spec.get('mihoyo'))
    if tx and mh:
        add(False, '两层美工不混用',
            '同一组既写 tencent 又写 mihoyo——8° 斜切与元素语义色是两套语法，'
            '混起来就是贴皮，不是一个卡只取一样')
    if mh:
        mrow = load_mihoyo().get(mh)
        if mrow is None:
            add(False, '米哈游卡在库里',
                f'「{mh}」不在 assets/米哈游美工库.csv——库外的卡没有配色、recipe 与死法可查')
        else:
            add(True, '米哈游卡在库里',
                f'「{mh}」{mrow.get("族", "")}，取的是{mrow.get("提取物", "")}')
            card_rc = (mrow.get('recipe') or '').strip()
            used = {im.get('recipe') for im in images if im.get('recipe')}
            warn(not card_rc or not used or card_rc in used, '米哈游配方一致',
                 f'卡写的是「{card_rc}」，spec 用的是「{"/".join(sorted(x for x in used if x))}」'
                 f'——卡和成品不是一回事，那一处元素色／光缝多半落不了地'
                 if card_rc and used and card_rc not in used else f'都用「{card_rc}」')
            mh_frames = [im for im in images if im.get('recipe') in MH_RECIPES]
            add(len(mh_frames) == n, '米哈游配方落地',
                f'只有 {len(mh_frames)}/{n} 帧走米哈游配方，其余是别的版式——'
                f'写了 mihoyo 就得六帧全用同一套 mh_*'
                if len(mh_frames) != n else f'{n} 帧全部走米哈游美工配方')

            # 8° 是腾讯字体 TTTGB-Medium 的确证数字，这一层一律不许借；
            # 米哈游的几何动作是竖向斜缝，不是整幅 shear。
            borrow = [i for i, im in enumerate(mh_frames, 1)
                      if any(k in (im.get('params') or {})
                             for k in ('deg', 'cut', 'corner_shape', 'tx_shear'))]
            add(not borrow, '米哈游不借 8° 斜切',
                f'第 {"/".join(str(i) for i in borrow)} 帧带了腾讯层的 deg/cut/corner_shape'
                f'——斜的是切缝，不是整幅 8° shear' if borrow else
                f'{len(mh_frames)} 帧都没有整幅斜切参数')

            sigs = {tuple(str((im.get('params') or {}).get(k, '')) for k in MH_GEO)
                    for im in mh_frames}
            add(len(sigs) <= 1, '米哈游六帧几何零变化',
                f'{len(sigs)} 套不同的几何参数——只许换照片与取景，不许换版面'
                if len(sigs) > 1 else '六帧共用一套几何参数（cx/cy 取景可逐帧调）')

            try:
                import palette
                probs = palette.check(mrow) + palette.check_brand(mrow)
                add(not probs, '米哈游配色达标',
                    '；'.join(probs) if probs else
                    f'{mrow.get("面积比")}，元素／品牌色 {mrow.get("强调色")} 只在强调位')
            except Exception as e:
                add(False, '米哈游配色达标', f'配色校验跑不起来：{e}')

            # M03：颜色即信息。色必须在七元素闭集里，且由该帧 shows 的实物决定；
            # 六帧换色太频就是按帧序排色阶，不是语义编码。
            if card_rc == 'mh_element':
                els = [str((im.get('params') or {}).get('element', '')).strip().upper()
                       for im in mh_frames]
                outside = [e for e in els if e not in MH_HINTS]
                add(not outside, '元素色在七元素闭集里',
                    '出现库外色值 ' + ' '.join(outside) + '——这一层只认七元素语义色'
                    if outside else f'{len(els)} 帧都在七元素闭集内')
                sh = [str(s or '') for s in (spec.get('shows') or [])]
                mismatch = [i for i, e in enumerate(els, 1)
                            if e in MH_HINTS and i <= len(sh)
                            and not any(h in sh[i - 1] for h in MH_HINTS[e])]
                add(not mismatch, '元素色由现场实物定',
                    f'第 {"/".join(str(i) for i in mismatch)} 帧的元素色与逐张描述里的实物对不上'
                    f'——色要靠文案解释才懂，就是装饰不是编码' if mismatch else
                    f'{len(els)} 帧的元素色都能在画面里找到对应实物')
                add(len(set(els)) <= 4, '元素色不是帧序色阶',
                    f'六帧用了 {len(set(els))} 种元素色——按帧序排色阶是算法排的，'
                    f'不是颜色即信息；一组最多四种' if len(set(els)) > 4 else
                    f'全组 {len(set(els))} 种元素色，由现场定')

            reader = norm(''.join([spec.get('note_title') or '',
                                   ''.join(body or []), spec.get('tags') or '',
                                   spec.get('note') or '', spec.get('order') or '',
                                   spec.get('cover_hook') or '',
                                   ''.join(spec.get('shows') or [])]))
            low = reader.lower()
            hits = [w for w in MH_BANNED if w in reader or w.lower() in low]
            add(not hits, '米哈游美工不贴牌',
                '读者文案里出现 ' + ' '.join(hits) + '——学校后勤号发游戏物料是事故，不是设计'
                if hits else '读者文案里没有米哈游／原神品牌与游戏词')
            open_('涂黑照片区',
                  '把每帧照片区涂黑，只剩一条底边窄带／一道斜缝才算照片是版面本身；'
                  '这一条闸门看不见像素，必须人判')

    # 电影海报层：spec.cinema 写卡名。与腾讯／米哈游并列，不许混挂。
    # 这层最容易被做成「片名压照片」「调色没参数」「用 AI 换天/消除杂物」，
    # 所以机检管四件事：卡与配方、片名不压照片、调色可回放、无 AI 参数。
    cn = norm(spec.get('cinema'))
    if cn and (tx or mh):
        add(False, '三层美工不混用',
            '同一组既写 cinema 又写 tencent／mihoyo——黑边片名与 8° 斜切、元素语义色是三套语法，'
            '混起来就是贴皮，不是一个卡只取一样')
    if cn:
        cw = load_cinema().get(cn)
        if cw is None:
            add(False, '电影海报卡在库里',
                f'「{cn}」不在 assets/电影海报库.csv——库外的卡没有配色、recipe 与死法可查')
        else:
            add(True, '电影海报卡在库里',
                f'「{cn}」{cw.get("族", "")}，取的是{cw.get("提取物", "")}')
            card_rc = (cw.get('recipe') or '').strip()
            used = {im.get('recipe') for im in images if im.get('recipe')}
            warn(not card_rc or not used or card_rc in used, '电影海报配方一致',
                 f'卡写的是「{card_rc}」，spec 用的是「{"/".join(sorted(x for x in used if x))}」'
                 f'——卡和成品不是一回事' if card_rc and used and card_rc not in used
                 else f'都用「{card_rc}」')
            cn_frames = [im for im in images if im.get('recipe') in CINEMA_RECIPES]
            add(len(cn_frames) == n, '电影海报配方落地',
                f'只有 {len(cn_frames)}/{n} 帧走电影海报配方，其余是别的版式——'
                f'写了 cinema 就得六帧全用 cinema_poster'
                if len(cn_frames) != n else f'{n} 帧全部走电影海报配方')

            bad = []
            for i, im in enumerate(cn_frames, 1):
                q = im.get('params') or {}
                top_px, ph_px = float(q.get('top', .04)), float(q.get('photo_h', .735))
                if top_px + ph_px > 1.0:
                    bad.append(f'第{i}帧照片占到 {top_px + ph_px:.1%}，片名/黑边会压照片')
                if not q.get('tone'):
                    bad.append(f'第{i}帧没写 tone，调色参数不可回放')
                hit = [k for k in CINEMA_AI if k in q]
                if hit:
                    bad.append(f'第{i}帧 params 出现 ' + '/'.join(hit) +
                               '——这层允许调色，不允许 AI 换天/消除/贴素材')
            add(not bad, '电影海报：片名不压照片／调色可回放／无 AI',
                '；'.join(bad[:4]) if bad else
                f'{len(cn_frames)} 帧照片都在黑边之间，tone 可回放，无 AI 参数')

            sigs = {tuple(str((im.get('params') or {}).get(k, '')) for k in CINEMA_GEO)
                    for im in cn_frames}
            add(len(sigs) <= 1, '电影海报六帧几何零变化',
                f'{len(sigs)} 套不同的几何／片名参数——只许换照片与副标，不许换版式'
                if len(sigs) > 1 else '六帧共用一套黑边与片名参数（cx/cy 取景可逐帧调）')

            try:
                import palette
                probs = palette.check(cw)
                add(not probs, '电影海报配色达标',
                    '；'.join(probs) if probs else
                    f'{cw.get("面积比")}，纸地/字色对比度 '
                    f'{palette.contrast(cw["墨色"], cw["纸地"]):.1f}:1')
            except Exception as e:
                add(False, '电影海报配色达标', f'配色校验跑不起来：{e}')

            open_('涂黑照片区',
                  '商业电影海报涂黑后只剩黑底＋片名＋credit，能自成一页文字海报——'
                  '这正是投稿判据①要排除的；投稿前必须人判，闸门全绿不等于过审')

    # 逐张看图：每张必须写下真看见了什么，且与图序对得上
    shows = [s for s in (spec.get('shows') or [])]
    ok_len = len(shows) == n and len(items) == n
    add(ok_len, '逐张看图', f'shows {len(shows)} 条 / 图序 {len(items)} 条 / 实际 {n} 张，三者必须相等')
    if ok_len:
        bad = []
        for i, (it, sh) in enumerate(zip(items, shows), 1):
            a, b = norm(it), norm(sh)
            grams = [a[j:j + 2] for j in range(max(1, len(a) - 1))]
            if not b:
                bad.append(f'第{i}张没写')
            elif not (a in b or any(g in b for g in grams)):
                bad.append(f'第{i}张图序写「{it}」，逐张看图写「{sh[:16]}」')
        add(not bad, '图文对得上', '；'.join(bad[:3]) if bad else f'{n} 张的图序都能在逐张描述里找到')

    # 跨组撞原图
    if corpus_dir:
        import refs
        owner = {}
        cur = os.path.basename(sys.argv[1] if len(sys.argv) > 1 else '')
        # 递归找：spec 现在和各组成品放在一起（投稿/09_对折/C_对折.json），只扫一层会漏
        found = []
        for root, dirs, fnames in os.walk(corpus_dir):
            # 下划线开头的是归档/投稿包，不是活组：_归档 里放着上一版同一批原图，
            # 不剪掉的话每次重做都会自己撞自己
            dirs[:] = [d for d in dirs if not d.startswith('_') and '选片' not in d]
            for fn in sorted(fnames):
                if fn.endswith('.json') and fn != cur and 'inventory' not in fn:
                    found.append(os.path.join(root, fn))
        for path in sorted(found):
            try:
                other = json.load(open(path, encoding='utf-8'))
                refs.resolve_spec(other, refs.load_inventory(other, inv_path))
            except Exception:
                continue
            # 注意别用 gk 这个名字：外层「文稿与成品一致」那条要用它，会被循环覆写
            ok_ = other.get('group_key', os.path.basename(path))
            for im in other.get('images') or []:
                for src in src_list(im):
                    owner.setdefault(os.path.basename(src), set()).add(ok_)
        mine = set()
        for im in images:
            for s in src_list(im):
                mine.add(os.path.basename(s))
        gk = spec.get('group_key', '')
        clash = {f: sorted(g for g in gs if g != gk) for f, gs in owner.items() if f in mine and gs - {gk}}
        add(not clash, '跨组撞原图', str(clash) if clash else f'{len(mine)} 张原图，跨组零复用')

    # 产线 B：AI 可以用，但每一帧必须可追（基于哪张真照片）、可看（并排验收图）、可标（写清是生成的）
    import ai as _ai
    gk = spec.get('group_key', 'G')
    entries = _ai.ai_entries(spec)
    if entries:
        miss = []
        for i, im, blk in entries:
            for k in ('base', 'master', 'disclose'):
                if not blk.get(k):
                    miss.append(f'第{i}帧缺 ai.{k}')
            if blk.get('mode') and blk['mode'] not in _ai.MODES:
                miss.append(f'第{i}帧 mode={blk["mode"]} 未定义')
            if blk.get('mode') == 'restyle':
                miss.append(f'第{i}帧用了 restyle（整图转绘）——这一族学校已发过四篇')
            if blk.get('mode') == 'remove':
                rm = blk.get('removed')
                if not rm:
                    miss.append(f'第{i}帧 mode=remove 但没写 ai.removed——抹掉了什么必须逐条列出来')
                else:
                    txt = ' '.join(rm) if isinstance(rm, (list, tuple)) else str(rm)
                    hit = [w for w in _ai.HAZARD_WORDS if w in txt]
                    if hit:
                        miss.append(f'第{i}帧抹掉的东西里出现了隐患词（{"、".join(hit)}）'
                                    '——抹掉隐患等于替处里说"这儿没有事"')
        add(not miss, 'AI 可追溯可标注', '；'.join(miss) if miss
            else f'{len(entries)} 帧都写明了 base/master/disclose')
        add('AI' in (spec.get('note') or ''), 'AI 已写进交稿说明',
            '说明里要点明哪几张是生成的，处里拿到的是六张图，不看台账分不出来'
            if 'AI' not in (spec.get('note') or '') else '说明含 AI 声明')
        told = any('AI' in ln or '生成' in ln for ln in body)
        warn(told, '读者侧已标注',
             '正文没提这是生成的画面。这一组靠"假的"当钩子，写明反而更好卖；'
             '不写就要在发布时勾平台那个「可能含 AI 生成内容」' if not told
             else '正文里已经告诉读者哪几张是生成的')
        if out_dir:
            led = os.path.join(out_dir, gk, '_ai.json')
            png = os.path.join(out_dir, gk, '_aiproof.jpg')
            probs = []
            if not os.path.isfile(led):
                probs.append('没有 _ai.json——没跑 build_docx，或帧没写 ai 块')
            else:
                probs += _ai.check_ledger(led)
            if not os.path.isfile(png):
                probs.append('没有 _aiproof.jpg 验收图')
            add(not probs, 'AI 台账与验收图', '；'.join(probs[:3]) if probs
                else f'{len(entries)} 帧的生成文件与原图都在、md5 未变、体检通过')
            # 交付件里到底还有没有 AIGC 元数据，直接读文件，不信台账
            lost, noident = [], []
            for i, im, blk in entries:
                dv = os.path.join(out_dir, gk, f'{gk}_{i:02d}.jpg')
                if not os.path.isfile(dv):
                    continue
                ms = blk.get('master') or ''
                has_master = bool(os.path.isfile(ms) and _ai.read_label(ms))
                if not _ai.read_label(dv):
                    (lost if has_master else noident).append(i)
            add(not lost, 'AI 隐式标识未丢失',
                f'第 {lost} 帧的成品里没有 AIGC 元数据——母图有、交付件没有，等于把标识删了'
                if lost else '每帧成品都带着生图工具写入的隐式标识')
            if noident:
                warn(False, 'AI 隐式标识无从携带',
                     f'第 {noident} 帧的母图本身没有隐式标识（换了生图工具？），'
                     '只能靠发布时主动声明兜底')
        n_real = n - len(entries)
        over = len(entries) > AI_MAX_DEFAULT
        if over:
            add(bool(spec.get('ai_majority')) and n_real >= 1, 'AI 帧占比',
                f'{len(entries)}/{n} 帧是生成的（常规上限 {AI_MAX_DEFAULT}）——'
                '要么把生成帧压回上限内，要么在 spec 写 ai_majority 说明为什么必须这么多，'
                '并且至少留一张原片当证据帧'
                if not (spec.get('ai_majority') and n_real >= 1) else
                f'{len(entries)}/{n} 帧生成，已声明理由且留了 {n_real} 张原片')
        else:
            add(True, 'AI 帧占比', f'{len(entries)}/{n} 帧生成，在常规上限内')
        add(n_real >= 1, '一组里必须有原片',
            f'六张全是生成的。这个号的底子是"只有我们拍得到"，一组一张真照片都没有就别发'
            if n_real < 1 else f'留了 {n_real} 张原片')
        hits = []
        for i, im, blk in entries:
            for w in prompt_banned(blk.get('prompt') or ''):
                hits.append(f'第{i}帧提示词含「{w}」')
        add(not hits, 'AI 提示词边界', '；'.join(hits[:3]) if hits else
            '提示词没点名画风、IP、商标，也没有去水印/规避审核那类词')
        if any(re.search(AI_PROMPT_PERSON, blk.get('prompt') or '') for _i, _im, blk in entries):
            open_('AI 画面里的人', '提示词里出现了"人"：确认成品里没有被生成出来或改写的'
                                '可识别人脸（平台把"未经授权生成他人可识别肖像"列为 AI 侵权）')
        open_('评论区真人回复', '平台明令禁止"利用 AI 自动回复评论、私信或模拟真人互动"——'
                              '发布后那两小时的回复必须本人打，不能让 AI 代')
        open_('AI 画面复检', '逐对看 _aiproof.jpg：机位有没有被挪、建筑轮廓与雕塑形状有没有被改、'
                            '画面里的招牌/楼名/年份字有没有被改或凭空长出——边界布局那个数只保证不是另一张照片，'
                            '这几条它量不出来')
    elif spec.get('line') in ('AI', 'B'):
        add(False, 'AI 可追溯可标注', '声明了产线 B 却没有任何一帧带 ai 块——等于交不出溯源')

    # 选片必须走序号：手打文件名真出过拿错图的事
    if inv_path:
        add(typed == 0, '选片用序号',
            f'{typed} 处 src 是手打路径，inventory 里明明有序号可引用'
            if typed else f'全部走 "#序号"，由 {os.path.basename(inv_path)} 解析')

    # 文稿一致性：要和 spec 同源，缩略条要由这六张现拼
    if out_dir:
        gk = spec.get('group_key', 'G')
        gdir = os.path.join(out_dir, gk)
        dpath = docx_path or os.path.join(gdir, '文案.docx')
        jpgs = [os.path.join(gdir, f) for f in sorted(os.listdir(gdir))
                if f.endswith('.jpg') and not f.startswith('_')] if os.path.isdir(gdir) else []
        probs = docx_problems(dpath, jpgs, spec, slim=slim)
        add(not probs, '文稿与成品一致', '；'.join(probs[:3]) if probs else
            ('精简版文稿的标题/正文/标签与缩略条都同源' if slim else '文稿文字与缩略条都同源'))
        if slim:
            # 交付目录构成：六张图 + 一份文稿，别的一律不留（_strip.jpg 这类中间产物最容易被一起打包）
            extra = [f for f in sorted(os.listdir(gdir))
                     if not (f.endswith('.jpg') or f.endswith('.docx'))] if os.path.isdir(gdir) else []
            hidden = [f for f in sorted(os.listdir(gdir))
                      if f.startswith('_')] if os.path.isdir(gdir) else []
            warn(not extra and not hidden,
                 '交付目录构成',
                 (f'目录里多出 {extra + hidden}——交付只留 6 张图 + 1 份文案.docx，'
                  f'中间产物（下划线开头的 _strip.jpg、_index.jpg 之类）删掉再交'
                  if (extra or hidden) else '6 张图 + 1 份文案，没有多余文件'))

    # 机检不了的，明确挂 OPEN——它们不计入 PASS
    if any(b.get('mode') == 'remove' for _, _, b in entries):
        open_('消除边界', '每个被抹的位置放大两倍看：铺装缝、围栏、石球列、影子方向在补丁边界上接不接得上。'
                         '宿主这个生图工具实测会顺手重画整张（ai.MODES.remove 记了三种失败法），'
                         'layout 拿 0.964 也挡不住——只有看像素算过')
    open_('画面干净度', '画面里有没有该处理掉的路人/车牌/杂物：先靠取景躲开，躲不开走 fx.occlude 遮挡，'
                       '不走 AI 抹除（本批实测三种做法都有确定失败法）')
    open_('肖像授权', '画面若有人正脸需现场征得同意——脚本判不了')
    open_('事实口径', '作业内容/时间/价格等需处里确认，未确认的句子要删——脚本判不了')
    # 出口自校验：r 这个变量名被循环覆写过两次（一次 gk、一次抠图 rect），
    # 结果是把一串浮点当判据列表 return 出去，main() 才炸。判据本身要先是个判据。
    bad = [x for x in r if not (isinstance(x, tuple) and len(x) == 3 and x[0] in
                                ('PASS', 'FAIL', 'WARN', 'OPEN'))]
    if bad or not r:
        raise AssertionError(f'闸门结果被写坏了（{len(bad)} 项不是四态元组）：{bad[:3]}')
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('spec')
    ap.add_argument('--instance', default=None)
    ap.add_argument('--corpus', default=None, help='同批其他 spec 所在目录，用于查跨组撞图')
    ap.add_argument('--out', default=None, help='投稿包输出目录，用于核对文稿与成品是否同源')
    ap.add_argument('--library', default=None, help='形式库 CSV，默认取 instance 同目录的 形式库.csv')
    ap.add_argument('--schools', default=None, help='流派库 CSV，默认 assets/流派库.csv')
    ap.add_argument('--inventory', default=None, help='pick.py 的 inventory.json，用于解析 "#序号"')
    ap.add_argument('--docx', default=None, help='要核对的文稿路径，默认 <out>/<group_key>/文案.docx')
    ap.add_argument('--slim-docx', action='store_true',
                    help='交付目录里的文案.docx 是精简版（无图序/手法说明），按精简版口径核对')
    ap.add_argument('--recent', default=None,
                    help='最近已发清单 JSON（voice/angle/opening/closing），用于查跨篇撞口吻与切入角')
    a = ap.parse_args()
    spec = json.load(open(a.spec, encoding='utf-8'))
    inst = json.load(open(a.instance, encoding='utf-8')) if a.instance else spec.get('instance_config', {})
    if isinstance(inst, str):
        ip = inst
        inst = json.load(open(inst, encoding='utf-8'))
    else:
        ip = a.instance
    libp = a.library or (os.path.join(os.path.dirname(ip), '形式库.csv') if ip else None)
    if libp and not os.path.isfile(libp):
        print(f'[ FAIL ] 形式库可用: 找不到形式库 {libp}——用 --library 指定 CSV 路径')
    library = load_library(libp) if libp and os.path.isfile(libp) else {}
    if a.schools and not os.path.isfile(a.schools):
        print(f'[ FAIL ] 流派库可用: 找不到 {a.schools}——库外的流派没有配色与死法可查')
    import refs
    inv = refs.load_inventory(spec, a.inventory)
    typed = refs.resolve_spec(spec, inv) if inv else 0
    inv_path = a.inventory or spec.get('inventory')
    if spec.get('video'):
        # 视频专线：图像层检查全部不适用，走独立的视频闸门（references/video-copy.md）
        res = check_video(spec, inst, recent=load_recent(a.recent),
                          base_dir=os.path.dirname(os.path.abspath(a.spec)))
    else:
        res = check(spec, inst, a.corpus, a.out, library, typed, inv_path, a.docx, a.slim_docx,
                    schools=load_schools(a.schools), recent=load_recent(a.recent))
    fail = [x for x in res if x[0] == 'FAIL']
    openi = [x for x in res if x[0] == 'OPEN']
    warn = [x for x in res if x[0] == 'WARN']
    icon = {'PASS': '  ok  ', 'FAIL': ' FAIL ', 'OPEN': ' OPEN ', 'WARN': ' WARN '}
    for kind, name, msg in res:
        print(f'[{icon[kind]}] {name}: {msg}')
    npass = len([x for x in res if x[0] == 'PASS'])
    print(f'\n机检 {len(res) - len(openi)} 项：PASS {npass} / FAIL {len(fail)} / WARN {len(warn)}')
    print(f'另有 {len(openi)} 项需人工确认（不计入 PASS）')
    if fail:
        print('闸门未过，不要交稿。')
    if openi:
        print('OPEN 项必须人工确认后才能算过关。')
    return 1 if fail else 0


if __name__ == '__main__':
    sys.exit(main())
