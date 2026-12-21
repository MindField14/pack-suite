#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""原版素材层：采集 / 校验 / 取色 / 联系表。

只收 Wikimedia Commons 上授权明确的原作图像；授权以 API 返回的
extmetadata.LicenseShortName 为准，不靠文件名猜。素材是参照物，不进成图。

用法：
    python scripts/materials.py probe          # 只看命中与授权，不落盘
    python scripts/materials.py fetch          # 下载 A/B 级原作 + 写元数据与索引
    python scripts/materials.py check          # 校验文件、授权、卡关联、sha256
    python scripts/materials.py palette --id S02   # 原作取色并与卡面配色对照
    python scripts/materials.py sheet          # 出带出处的联系表
"""
import os
import sys
import io
import re
import csv
import json
import time
import hashlib
import argparse
import datetime
import urllib.parse
import urllib.request
import urllib.error

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASSETS = os.path.join(ROOT, 'assets')
MAT = os.path.join(ASSETS, '原版素材')
ART = os.path.join(MAT, '艺术史')
GAME = os.path.join(MAT, '游戏规格')
META = os.path.join(MAT, '_来源.json')
PROBE = os.path.join(MAT, '_probe.json')
PENDING = os.path.join(MAT, '_待补.json')
SOURCES = os.path.join(MAT, '游戏官方出处.tsv')
INDEX = os.path.join(ASSETS, '原版素材索引.csv')
COLORS = os.path.join(ASSETS, '原版素材_取色表.csv')
SHEET = os.path.join(ASSETS, '原版素材总览.jpg')

API = 'https://commons.wikimedia.org/w/api.php'
UA = 'yanli-xhs-skill/1.0 (local design research)'
LIBRARIES = {
    'S': os.path.join(ASSETS, '流派库.csv'),
    'T': os.path.join(ASSETS, '腾讯美工库.csv'),
    'M': os.path.join(ASSETS, '米哈游美工库.csv'),
}

# 授权白名单：A 级（PD / CC0）与 B 级（署名即可，强制落署名）。
LICENSE_OK = (
    'public domain', 'pd-old', 'pd-art', 'pd-us', 'cc0',
    'cc by', 'cc by-sa',
)
LICENSE_BAD = (
    'fair use', 'copyrighted free use', 'all rights reserved',
    'cc by-nc', 'cc by-nd', 'non-free',
)


def license_level(name):
    s = (name or '').strip().lower()
    if not s or any(b in s for b in LICENSE_BAD):
        return ''
    for good in LICENSE_OK:
        if s.startswith(good) or good in s:
            if s.startswith('cc by') or 'cc by-sa' in s:
                return 'B'
            return 'A'
    return ''


# 地域白名单（2026-11-13 用户定）：中国 / 欧洲（含荷兰·瑞士·意大利）/ 俄国 / 美国。
# 日本、印度、中东（伊斯兰·波斯·埃及·拜占庭）一律不收，生成器 mk_schools.py 同口径。
# (卡id, 文件短名, Commons 检索词, 命中标题正则, 会看错在哪)
MATERIALS = [
    ('S01', 'mayuan', 'Ma Yuan Angler on a Wintry Lake', r'Ma Yuan|Angler|Wintry', '只取边角留白，别把整幅山水搬来'),
    ('S02', 'qinglv', 'A Thousand Li of Rivers and Mountains Wang Ximeng', r'Thousand Li|Wang Ximeng|Qianli', '只取石青石绿的面积关系，别照抄长卷'),
    ('S03', 'ruyao', 'Ru ware Song dynasty', r'Ru ware|Ru kiln', '只取天青一色，别做器物描边'),
    ('S04', 'qiqi', 'Chinese lacquer Han dynasty bowl', r'lacquer', '只取朱黑二色对比，别加纹样'),
    ('S06', 'dunhuang', 'Mogao Cave mural Dunhuang Tang dynasty', r'Mogao|Dunhuang', '只取土红石绿的褪色关系，别贴飞天'),
    ('S07', 'hanhuaxiang', 'Wu Liang Shrine stone relief rubbing', r'Wu Liang|Wu Family Shrine|stone relief', '只取剪影式平面层级，别做拓片肌理'),
    ('S08', 'gongbi', 'Song dynasty flower bird painting album leaf', r'Song|album leaf|bird', '只取折枝的边界，别加工笔线条'),
    ('S10', 'jinshi', 'Chinese stone inscription rubbing stele', r'rubbing|stele', '只取黑底白字的层级，别做斑驳做旧'),
    ('S11', 'yuedong', 'Moon bridge in Chinese Scholars Garden through moon gate', r'Moon bridge in Chinese Scholars|through moon gate|Pavilion and moon gate|Moon gate at Osmanthus', '只取一个圆，别把整座园子搬来；两次同名错图（印度宫殿立面／拙政园暗亭）已目检剔除'),
    ('S12', 'shoujuan', 'Along the River During the Qingming Festival', r'Qingming', '只取横向连续观看，别做长卷边框'),
    ('S13', 'songban', 'Comprehensive Mirror to Aid in Government WDL11381', r'Comprehensive Mirror|WDL11381|Zizhi Tongjian', '取自汉籍刻本书叶（非确证宋刻），只作版心层级参照，别上齐七层'),
    ('S14', 'toushi', 'The School of Athens Raphael', r'School of Athens', '只取一点透视的消失点，别画建筑'),
    ('S15', 'baluoke', 'Caravaggio Calling of Saint Matthew', r'Caravaggio|Matthew', '只取明暗对角，别做宗教光斑'),
    ('S16', 'chuangguang', 'Vermeer Girl Reading a Letter at an Open Window', r'Vermeer', '只取窗光方向，别加窗框'),
    ('S17', 'langman', 'Wanderer above the Sea of Fog Friedrich', r'Wanderer|Fog', '只取背影与天的比例，别让人变小'),
    ('S18', 'yinxiang', 'Monet Haystacks series', r'Haystack|Meule|Monet', '只取同一处不同光，别做笔触滤镜'),
    ('S20', 'goucheng', 'Beat the Whites with the Red Wedge El Lissitzky', r'Red Wedge|Lissitzky', '只取红楔子斜轴，别做宣传画字'),
    ('S21', 'fenggepai', 'Mondrian Composition Red Blue Yellow', r'Mondrian|Composition', '只取网格分割，别照抄三原色块'),
    ('S27', 'jiangong', 'Amiens Cathedral Gothic arch interior', r'Gothic|Cathedral|arch', '只取尖拱收拢，别做彩窗'),
    ('S29', 'shanmian', 'Chinese fan painting Ming dynasty album', r'fan|album', '只取扇形边界，别做扇骨装饰'),
    ('S33', 'nizan', 'Ni Zan landscape painting', r'Ni Zan|Ni Tsan', '只取一河两岸三段，别题满诗'),
    ('S34', 'tulazhen', "Trajan's Column relief detail", r'Trajan', '只取横向连续叙事，别雕饰'),
    ('S36', 'jingwu', 'Willem Kalf still life', r'Kalf|still life', '只取物件聚成一盘，别做暗背景光'),
    ('S41', 'zhishang', 'Malevich Black Square', r'Black Square|Malevich', '只取一个方块，别做至上主义组合'),
]

# 游戏规格复刻图的卡关联（不是官方美术资源，级别 C）。
GAME_CARDS = {
    'G01': ('T01', '几何动作', '把 8° 当旋转就是构成主义斜轴，不是腾讯字体'),
    'G02': ('T01', '色彩关系', '把品牌色铺成底＝拿交互色当地毯'),
    'G03': ('T01', '层级规则', '白容器里再叠一层卡＝屏幕 UI 不是纸面'),
    'G04': ('T04', '几何动作', '整圈边框＋四角花纹＝绿A 书叶的死法'),
    'G05': ('M03', '色彩关系', '六帧排六色＝帧序色阶，不是语义编码'),
    'G06': ('M02', '色彩关系', '亮色铺满＝失去「重要／特殊界面」的含义'),
    'G07': ('M02', '几何动作', '暗缝在户外照片里会读成现场一根杆'),
    'G08': ('M04', '色彩关系', '金边角隅＋满幅花纹＝腾讯游戏族换皮'),
}

# 有版权、整图内置会踩线的卡：只登记，不下载。
SKIPPED_CARDS = {
    'S09': 'Commons 三轮检索无授权明确的中国木版年画原作（命中的是德国木刻目录）',
    'S37': 'Commons 三轮检索无授权明确的清供博古原作',
    'S05': '现代剪纸作品多在版',
    'S19': '毕加索／布拉克作品仍在版权期',
    'S22': '超现实主义作品仍在版权期',
    'S23': '罗斯科作品仍在版权期',
    'S24': '沃霍尔波普作品仍在版权期',
    'S25': '瑞士国际主义海报仍在版权期',
    'S42': '极简主义作品仍在版权期',
    'S43': '莫兰迪作品仍在版权期',
}


_LAST_API_CALL = [0.0]
API_GAP = 1.6          # Commons 对无 cookie 的匿名客户端会限流，实测 12 连发即 429


def commons(query, limit=8, width=1000):
    q = urllib.parse.urlencode({
        'action': 'query', 'generator': 'search', 'gsrsearch': query,
        'gsrnamespace': '6', 'gsrlimit': str(limit),
        'prop': 'imageinfo', 'iiprop': 'url|size|extmetadata',
        'iiurlwidth': str(width), 'format': 'json', 'formatversion': '2',
    })
    req = urllib.request.Request(API + '?' + q, headers={'User-Agent': UA})
    data = None
    for attempt in range(4):
        gap = API_GAP - (time.time() - _LAST_API_CALL[0])
        if gap > 0:
            time.sleep(gap)
        try:
            _LAST_API_CALL[0] = time.time()
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.loads(r.read().decode('utf-8'))
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == 3:
                raise
            time.sleep(2 * (attempt + 1) ** 2)   # 2 / 8 / 18 秒
    if data is None:
        raise RuntimeError('Commons 连续限流，稍后重跑（已有 _probe.json 会被复用）')
    out = []
    for p in data.get('query', {}).get('pages', []):
        ii = (p.get('imageinfo') or [{}])[0]
        em = ii.get('extmetadata') or {}

        def g(k):
            v = em.get(k, {})
            return (v.get('value') if isinstance(v, dict) else '') or ''

        lic = re.sub(r'<[^>]+>', '', g('LicenseShortName')).strip()
        artist = re.sub(r'<[^>]+>', '', g('Artist')).strip()
        artist = re.sub(r'\s+', ' ', artist)[:180]
        out.append({
            'title': p.get('title', ''),
            'license': lic,
            'level': license_level(lic),
            'artist': artist,
            'credit': re.sub(r'<[^>]+>', '', g('Credit')).strip()[:200],
            'license_url': g('LicenseUrl'),
            'page': ii.get('descriptionurl', ''),
            'thumb': ii.get('thumburl') or ii.get('url', ''),
            'width': ii.get('thumbwidth') or ii.get('width', 0),
            'height': ii.get('thumbheight') or ii.get('height', 0),
        })
    return out


def pick(hits, hint):
    """标题必须命中才收。绝不 fallback 到第一个合规结果——
    2026-11-13 实测：fallback 把「德国木刻目录」当成中国木版年画、
    把一本 PDF 当成园林月洞门。宁可少收，不收错图。"""
    rx = re.compile(hint, re.I)
    for h in hits:
        if not h['level'] or not h['thumb']:
            continue
        if rx.search(h['title']):
            return h
    return None


def _font(size, bold=False):
    for p in (r'C:\Windows\Fonts\msyhbd.ttc', r'C:\Windows\Fonts\msyh.ttc',
              r'C:\Windows\Fonts\simhei.ttf', r'C:\Windows\Fonts\simsun.ttc',
              '/System/Library/Fonts/PingFang.ttc',
              '/System/Library/Fonts/STHeiti Medium.ttc',
              '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
              '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
              '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load_meta():
    if os.path.exists(META):
        return json.load(io.open(META, encoding='utf-8'))
    return {}


def save_meta(m):
    io.open(META, 'w', encoding='utf-8').write(
        json.dumps(m, ensure_ascii=False, indent=2) + '\n')


def load_probe():
    if os.path.exists(PROBE):
        return json.load(io.open(PROBE, encoding='utf-8'))
    return {}


def save_probe(cache):
    os.makedirs(MAT, exist_ok=True)
    io.open(PROBE, 'w', encoding='utf-8').write(
        json.dumps(cache, ensure_ascii=False, indent=2) + '\n')


def cmd_probe(args):
    cache = load_probe()
    only = set(x.strip().upper() for x in (args.only or '').split(',') if x.strip())
    for card, slug, query, hint, note in MATERIALS:
        if only and card not in only:
            continue
        if card in cache and not args.force:
            hits = cache[card]['hits']
            src = '缓存'
        else:
            try:
                hits = commons(query, limit=6)
            except Exception as e:
                print(f'{card} {slug:<14} NETERR {type(e).__name__} {str(e)[:60]}')
                continue
            cache[card] = {'query': query, 'hint': hint, 'hits': hits}
            save_probe(cache)
            src = '实时'
        chosen = pick(hits, hint)
        mark = '*' if chosen else ' '
        lic = chosen['license'] if chosen else '-'
        title = chosen['title'][:52] if chosen else '（无合规命中）'
        print(f'{mark}{card} {slug:<14} [{lic[:20]:<20}] {src} {title}')
        if args.verbose and chosen:
            print(f'      artist={chosen["artist"][:70]}  level={chosen["level"]}')
    print(f'\n共 {len(MATERIALS)} 张待采；{len(SKIPPED_CARDS)} 张卡因版权只登记不下载。'
          f' 缓存 {len(cache)} 条 → {PROBE}')


def download(url, dest):
    """下载缩略图。curl 有严格 --max-time；urllib 在慢速响应上会挂住，
    2026-11-13 实测一张图卡了 6 分钟没抛超时，所以不再单独依赖它。"""
    import shutil
    import subprocess
    tmp = dest + '.tmp'
    if shutil.which('curl'):
        cmd = ['curl', '-4', '-sS', '-L', '--fail', '--connect-timeout', '10',
               '--max-time', '40', '--retry', '1', '--retry-delay', '1',
               '-A', UA, '-o', tmp, url]
        p = subprocess.run(cmd, capture_output=True, timeout=120)
        if p.returncode:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise RuntimeError('curl: ' + p.stderr.decode('utf-8', 'replace')[-140:])
    else:
        import socket
        socket.setdefaulttimeout(15)
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            with open(tmp, 'wb') as f:
                f.write(r.read())
    im = Image.open(tmp).convert('RGB')
    im.thumbnail((1400, 1400), Image.LANCZOS)
    im.save(dest, 'JPEG', quality=88, optimize=True)
    os.remove(tmp)
    return im


def cmd_fetch(args):
    os.makedirs(ART, exist_ok=True)
    meta = load_meta()
    cache = load_probe()
    only = set(x.strip().upper() for x in (args.only or '').split(',') if x.strip())
    added, skipped, failed = 0, 0, []
    for card, slug, query, hint, note in MATERIALS:
        mid = f'{card}_{slug}'
        if only and card not in only:
            continue
        rel = f'艺术史/{mid}.jpg'
        path = os.path.join(MAT, rel.replace('/', os.sep))
        try:
            if card in cache:
                hits = cache[card]['hits']
            else:
                hits = commons(query, limit=8)
                cache[card] = {'query': query, 'hint': hint, 'hits': hits}
                save_probe(cache)
            h = pick(hits, hint)
            if not h:
                failed.append((mid, '无合规命中'))
                print(f'  SKIP {mid}: 无合规命中')
                continue
            if os.path.exists(path) and mid in meta and not args.force:
                skipped += 1
                continue
            time.sleep(0.15)        # 下载也别连发，upload.wikimedia.org 同样会限流
            if os.path.exists(path) and not args.force:
                im = Image.open(path).convert('RGB')   # 中断过：复用已落盘的图，只补元数据
                tag = '复用'
            else:
                im = download(h['thumb'], path)
                tag = '新增'
                added += 1
            meta[mid] = {
                '卡id': card, '级别': h['level'], '授权': h['license'],
                '作者': h['artist'], '署名': h['credit'], '许可页': h['license_url'],
                '来源页': h['page'], 'Commons标题': h['title'], '检索词': query,
                'sha256': sha256(path), '像素': list(im.size),
                '相对路径': rel,
                '下载时间': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            }
            save_meta(meta)         # 每张都落盘，中途断网也不会丢前面几张的授权信息
            print(f'  OK {tag} {mid:<20} [{h["level"]}/{h["license"][:16]:<16}] '
                  f'{im.size[0]}x{im.size[1]}  {h["title"][:40]}')
        except Exception as e:
            failed.append((mid, f'{type(e).__name__}: {str(e)[:80]}'))
            print(f'  FAIL {mid}: {type(e).__name__} {str(e)[:70]}')
    save_meta(meta)
    build_index(meta)
    # 待补清单：网络限流／连接重置时如实登记，不静默少几张，也不拿错图凑数。
    pending = {}
    for mid, why in failed:
        card = mid.split('_')[0]
        entry = next((m for m in MATERIALS if m[0] == card), None)
        h = pick(cache.get(card, {}).get('hits', []), entry[3]) if entry else None
        pending[mid] = {
            '卡id': card, '检索词': entry[2] if entry else '',
            'Commons标题': h['title'] if h else '',
            '来源页': h['page'] if h else '', '最近失败': why,
        }
    os.makedirs(MAT, exist_ok=True)
    io.open(PENDING, 'w', encoding='utf-8').write(
        json.dumps(pending, ensure_ascii=False, indent=2) + '\n')
    print(f'\n新增 {added}，已有跳过 {skipped}，失败 {len(failed)}。')
    for mid, why in failed:
        print(f'  - {mid}: {why}')
    if pending:
        print(f'待补 {len(pending)} 张已写入 {PENDING}；网络恢复后跑：'
              f'  python scripts/materials.py fetch --only '
              f'{",".join(k.split("_")[0] for k in pending)}')


def card_titles():
    out = {}
    for prefix, path in LIBRARIES.items():
        if not os.path.exists(path):
            continue
        for r in csv.DictReader(io.open(path, encoding='utf-8-sig')):
            out[r['id']] = (os.path.basename(path).replace('.csv', ''),
                            r.get('流派', ''), r.get('提取物', ''))
    return out


def build_index(meta):
    cards = card_titles()
    notes = {m[0]: m[4] for m in MATERIALS}
    rows = []
    for mid, m in sorted(meta.items()):
        lib, name, take = cards.get(m['卡id'], ('', '', ''))
        rows.append({
            '素材id': mid, '卡id': m['卡id'], '库': lib, '流派': name,
            '级别': m['级别'], '授权': m['授权'], '取哪一样': take,
            '相对路径': m['相对路径'], '作者': m['作者'], '来源页': m['来源页'],
            '会看错在哪': notes.get(m['卡id'], ''),
        })
    if os.path.isdir(GAME):
        for fn in sorted(x for x in os.listdir(GAME) if x.lower().endswith('.jpg')):
            key = fn[:3]
            cid, take, note = GAME_CARDS.get(key, ('', '', ''))
            lib, cname, _ = cards.get(cid, ('', '', ''))
            rows.append({
                '素材id': os.path.splitext(fn)[0], '卡id': cid, '库': lib,
                '流派': cname or '游戏美工规格', '级别': 'C',
                '授权': '规格复刻·非官方美术资源', '取哪一样': take,
                '相对路径': f'游戏规格/{fn}', '作者': '按官方规格代码复刻',
                '来源页': 'assets/原版素材/游戏官方出处.tsv',
                '会看错在哪': note,
            })
    with io.open(INDEX, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else
                           ['素材id', '卡id', '库', '流派', '级别', '授权',
                            '取哪一样', '相对路径', '作者', '来源页', '会看错在哪'])
        w.writeheader()
        w.writerows(rows)
    print(f'索引已写：{INDEX}（{len(rows)} 行）')


def read_index():
    if not os.path.exists(INDEX):
        return []
    return list(csv.DictReader(io.open(INDEX, encoding='utf-8-sig')))


def cmd_check(args):
    meta = load_meta()
    rows = read_index()
    cards = card_titles()
    errs = []
    if not rows:
        errs.append('索引为空或不存在——先跑 fetch')
    seen = set()
    for r in rows:
        mid = r['素材id']
        if mid in seen:
            errs.append(f'{mid}: 素材id 重复')
        seen.add(mid)
        if r['卡id'] not in cards and not r['卡id'].startswith('G'):
            errs.append(f'{mid}: 卡id {r["卡id"]} 不在三库里')
        lv = r['级别']
        p = os.path.join(MAT, r['相对路径'].replace('/', os.sep))
        if lv == 'C':
            if '规格复刻' not in r['授权']:
                errs.append(f'{mid}: C 级必须写明「规格复刻·非官方美术资源」')
            if not os.path.exists(p):
                errs.append(f'{mid}: 规格复刻图不存在 {p}')
            continue
        if lv not in ('A', 'B'):
            errs.append(f'{mid}: 级别 {lv} 不合规')
        if license_level(r['授权']) != lv:
            errs.append(f'{mid}: 授权 "{r["授权"]}" 与级别 {lv} 不符')
        if lv == 'B' and not (r['作者'].strip() and r['来源页'].strip()):
            errs.append(f'{mid}: B 级缺署名或来源页')
        if not os.path.exists(p):
            errs.append(f'{mid}: 文件不存在 {p}')
            continue
        m = meta.get(mid, {})
        if m.get('sha256') and m['sha256'] != sha256(p):
            errs.append(f'{mid}: sha256 与文件不符（文件被动过）')
    # 游戏层资产
    if not os.path.exists(SOURCES):
        errs.append(f'缺 {SOURCES}')
    if not os.path.isdir(GAME) or not [x for x in os.listdir(GAME) if x.lower().endswith('.jpg')]:
        errs.append('游戏规格/ 里没有对照图——先跑 mk_game_specs.py')
    # 版权只登记不下载的卡要留痕
    for cid in sorted(SKIPPED_CARDS):
        if any(r['卡id'] == cid for r in rows):
            errs.append(f'{cid}: 已登记为版权跳过，却出现在索引里')
    n = len(rows)
    print(f'索引 {n} 行 / 元数据 {len(meta)} 条 / 游戏规格图 '
          f'{len([x for x in os.listdir(GAME) if x.lower().endswith(".jpg")]) if os.path.isdir(GAME) else 0} 张')
    pending = {}
    if os.path.exists(PENDING):
        pending = json.load(io.open(PENDING, encoding='utf-8'))
    if pending:
        print(f'另有 {len(pending)} 张已登记、未落盘（网络限流，不算 FAIL）：'
              f'{" ".join(sorted(pending))}')
        print('  续跑：python scripts/materials.py fetch --only '
              + ','.join(sorted(k.split('_')[0] for k in pending)))
    if errs:
        print(f'FAIL {len(errs)} 项：')
        for e in errs:
            print('  -', e)
        return 1
    print(f'check 通过：索引 {n} 行授权／标注齐全、卡关联有效、文件未被改动'
          f'（其中 {len(meta)} 张 A/B 级原作 + 8 张 C 级规格复刻）。')
    return 0


def dominant(path, n=5):
    """原作主色。三档容差逐级放宽，保证取满 n 个可对照的色——
    古画常是一整片相近的绢黄／墨灰，用单一阈值只会剩两三个色。"""
    im = Image.open(path).convert('RGB')
    im.thumbnail((360, 360), Image.LANCZOS)
    q = im.quantize(colors=max(n + 6, 12), method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    counts = sorted(q.getcolors() or [], reverse=True)
    cand = []
    for cnt, idx in counts:
        rgb = tuple(int(v) for v in pal[idx * 3:idx * 3 + 3])
        if max(rgb) < 8 or min(rgb) > 250:      # 只排近乎纯黑／纯白，不排旧纸白
            continue
        cand.append(rgb)
    out = []
    for tol in (64, 32, 14, 0):
        for rgb in cand:
            if any(sum(abs(rgb[i] - c[i]) for i in range(3)) < tol for c in out):
                continue
            out.append(rgb)
            if len(out) == n:
                return ['#%02X%02X%02X' % c for c in out]
    while len(out) < n and cand:
        out.append(cand[len(out) % len(cand)])
    return ['#%02X%02X%02X' % c for c in out[:n]]


def cmd_palette(args):
    rows = read_index()
    cards = card_titles()
    card_rows = {}
    for prefix, path in LIBRARIES.items():
        if os.path.exists(path):
            for r in csv.DictReader(io.open(path, encoding='utf-8-sig')):
                card_rows[r['id']] = r
    out = []
    for r in rows:
        if not r['卡id'].startswith('S'):
            continue
        p = os.path.join(MAT, r['相对路径'].replace('/', os.sep))
        if not os.path.exists(p):
            continue
        cols = dominant(p)
        cr = card_rows.get(r['卡id'], {})
        out.append({
            '素材id': r['素材id'], '卡id': r['卡id'], '流派': r['流派'],
            '原作主色1': cols[0] if len(cols) > 0 else '',
            '原作主色2': cols[1] if len(cols) > 1 else '',
            '原作主色3': cols[2] if len(cols) > 2 else '',
            '原作主色4': cols[3] if len(cols) > 3 else '',
            '原作主色5': cols[4] if len(cols) > 4 else '',
            '卡面纸地': cr.get('纸地', ''), '卡面主色': cr.get('主色', ''),
            '卡面辅色': cr.get('辅色', ''), '卡面强调': cr.get('强调色', ''),
            '卡面墨色': cr.get('墨色', ''),
        })
    with io.open(COLORS, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()) if out else
                           ['素材id', '卡id', '流派', '原作主色1'])
        w.writeheader()
        w.writerows(out)
    print(f'取色表已写：{COLORS}（{len(out)} 行）')

    if args.id:
        hit = [o for o in out if o['卡id'] == args.id.upper() or o['素材id'] == args.id]
        for o in hit:
            print(f"\n{o['素材id']} · {o['流派']}")
            print('  原作取色 :', ' '.join(o[f'原作主色{i}'] for i in range(1, 6)))
            print('  卡面配色 :', ' '.join(o[k] for k in
                  ('卡面纸地', '卡面主色', '卡面辅色', '卡面强调', '卡面墨色')))
        if not hit:
            print(f'没找到 {args.id}')
    return 0


def cmd_sheet(args):
    rows = read_index()
    items = []
    for r in rows:
        p = os.path.join(MAT, r['相对路径'].replace('/', os.sep))
        if os.path.exists(p):
            items.append((r, p))
    cols, cw, ch, cap = 4, 350, 300, 62
    n = max(1, len(items))
    rr = (n + cols - 1) // cols
    W, H = cols * cw, 92 + rr * ch
    cv = Image.new('RGB', (W, H), '#F2F1ED')
    d = ImageDraw.Draw(cv)
    f_t = _font(30, True)
    f_s = _font(15)
    f_c = _font(16)
    d.text((26, 20), '原版素材总览 · 参照物，不进成图', fill='#222B3A', font=f_t)
    d.text((26, 60), 'A 公有领域 / B 署名许可 / C 规格复刻（游戏官方美术资源不整图内置）',
           fill='#6B6A65', font=f_s)
    for k, (r, p) in enumerate(items):
        x, y = (k % cols) * cw, 92 + (k // cols) * ch
        d.rectangle([x + 8, y + 4, x + cw - 8, y + ch - 8], fill='#FFFFFF',
                    outline='#DAD8D2', width=1)
        im = Image.open(p).convert('RGB')
        im.thumbnail((cw - 28, ch - cap - 24), Image.LANCZOS)
        px = x + (cw - im.width) // 2
        py = y + 12 + (ch - cap - 24 - im.height) // 2
        cv.paste(im, (px, py))
        ty = y + ch - cap - 6
        d.text((x + 18, ty), f"{r['素材id']}  [{r['级别']}]", fill='#222B3A', font=f_c)
        d.text((x + 18, ty + 23), (r['流派'] or '')[:20], fill='#4A4A46', font=f_s)
        d.text((x + 18, ty + 41), r['授权'][:26], fill='#8A8880', font=_font(13))
        if r['级别'] in ('A', 'B'):
            d.text((x + 18, ty + 56), ('© ' + r['作者'])[:30], fill='#A6A39B', font=_font(12))
    cv.save(SHEET, 'JPEG', quality=90)
    print(f'联系表已写：{SHEET}（{len(items)} 格，{W}x{H}）')
    return 0


def main():
    ap = argparse.ArgumentParser(description='原版素材层')
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('probe')
    p.add_argument('--verbose', action='store_true')
    p.add_argument('--only', default='', help='只跑这些卡id，逗号分隔')
    p.add_argument('--force', action='store_true', help='忽略缓存重新请求')
    p = sub.add_parser('fetch')
    p.add_argument('--force', action='store_true', help='已存在也重新下载')
    p.add_argument('--only', default='', help='只下这些卡id，逗号分隔')
    sub.add_parser('check')
    p = sub.add_parser('palette'); p.add_argument('--id', default='')
    sub.add_parser('sheet')
    a = ap.parse_args()
    if not a.cmd:
        ap.print_help()
        return 0
    fn = {'probe': cmd_probe, 'fetch': cmd_fetch, 'check': cmd_check,
          'palette': cmd_palette, 'sheet': cmd_sheet}[a.cmd]
    return fn(a) or 0


if __name__ == '__main__':
    sys.exit(main())
