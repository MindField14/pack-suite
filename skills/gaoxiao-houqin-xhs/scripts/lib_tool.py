#!/usr/bin/env python
"""形式库的扩容工具：体检（audit）、进候选池（add）、候选晋级（promote）。

扩容不是往表里加行。一张卡要从"想法"变成"能选的形式"，必须走完三步：

  ① 静态合规   —— 本脚本能管：17 列填满、载体不重名、族没被学校占、recipe 真的存在
  ② 单帧盲测   —— 本脚本只能登记结论：一张源图出一帧，陌生人 0.3 秒说不出这是什么就否决
  ③ 六帧对表   —— 本脚本管不了：排完六帧拿「会烂在哪」逐条对，命中一条就退回候选

所以 add 只写候选池，promote 才进库，且要求盲测结论非空。
这一步是防止库重新膨胀成 1440 条的唯一闸门——那次膨胀就是"想到就写进去"。

用法：
    python lib_tool.py audit                       # 库体检 + 覆盖空洞
    python lib_tool.py audit --corpus <spec目录>    # 再加一项：每张卡被用过几次
    python lib_tool.py add --json card.json         # 追加到候选池（不校验盲测）
    python lib_tool.py promote --id C0001           # 候选 → 库（要求进程=盲测通过）
"""
import argparse
import csv
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASSETS = os.path.join(ROOT, 'assets')
LIB = os.path.join(ASSETS, '形式库.csv')
CAND = os.path.join(ASSETS, '形式库_候选.csv')
SCHOOLS = os.path.join(ASSETS, '流派库.csv')
TENCENT = os.path.join(ASSETS, '腾讯美工库.csv')
MIHOYO = os.path.join(ASSETS, '米哈游美工库.csv')
CINEMA = os.path.join(ASSETS, '电影海报库.csv')
INST = os.path.join(ASSETS, 'instance.yanli.json')
TX_FAMILIES = {'企业美工', '游戏美工'}
MH_FAMILIES = {'原神·界面', '原神·元素', '米哈游·品牌'}
CINEMA_FAMILIES = {'电影海报'}

COLS = ['id', '载体', '状态', '族', '主体', '结构', '节点', '互动', '一句话', '载体说明',
        '档', '关系', '关系型', '六帧', '会烂在哪', '证据', 'recipe']
CAND_COLS = COLS + ['来源', '盲测', '进程']

# 关系型是闭集，和 references/design-method.md 第二节的"五种关系"对齐。多出来的两种
# （连续／部分整体）是长卷与全景→特写那条线，它们确实不是前五种里的任何一种。
TYPES = ['量', '向', '同构', '动作', '对照', '连续', '部分整体']
STAGES = ['待盲测', '盲测中', '盲测通过', '已入库', '否决']
STATUS = ['已实现', '需补拍', '无实现']
GRADES = ['A', 'B', 'C']

BASE_RECIPES = {'plain', 'stamp', 'colorcard', 'magnifier', 'halfsketch', 'face', 'fold',
                'sheet', 'upright', 'clean', 'pano', 'torn_collage', 'roll', 'reveal',
                'duo', 'vsplit', 'split_field', 'tilt_field'}


def recipes():
    """fx 真正认识的手法名。poster.py 那 11 套按需导入，导不进就用内置名单。"""
    names = set(BASE_RECIPES)
    try:
        import poster
        names |= set(poster.RECIPES)
    except Exception:
        pass
    return names


def norm_recipe(s):
    """库里允许写 `reveal（full_first）` 这种带参数的展示名，比对前先剥掉括号。"""
    return (s or '').split('（')[0].split('(')[0].strip()


def load(path, key='载体'):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8-sig') as f:
        return [r for r in csv.DictReader(f) if (r.get(key) or '').strip()]


def save(path, rows, cols):
    with io.open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, '') for k in cols})


def hard_families():
    try:
        inst = json.load(open(INST, encoding='utf-8'))
    except Exception:
        return set()
    return {k for k, v in inst.get('family_blocked', {}).items() if v.get('severity') == 'hard'}


def validate(card, lib_rows, cand_rows, for_promote=False):
    """返回问题列表。空列表＝这一关过了。盲测与六帧测试管不了。"""
    bad = []
    for k in COLS:
        if k == '证据' and not for_promote:
            continue
        if not (card.get(k) or '').strip():
            bad.append(f'列「{k}」空着')
    name = (card.get('载体') or '').strip()
    if name and name in {r['载体'] for r in lib_rows}:
        bad.append(f'载体「{name}」已经在库里')
    if name and name in {r['载体'] for r in cand_rows}:
        bad.append(f'载体「{name}」已经在候选池里')
    fam = (card.get('族') or '').strip()
    if fam in hard_families():
        bad.append(f'族「{fam}」被学校 hard block，闸门本来就拒，收进来只是假选项')
    rc = norm_recipe(card.get('recipe'))
    if rc and rc not in recipes():
        bad.append(f'recipe「{rc}」fx 里没有，这张卡做不出来')
    rel = (card.get('关系型') or '').strip()
    if rel and rel not in TYPES:
        bad.append(f'关系型「{rel}」不在闭集里：{"／".join(TYPES)}')
    st = (card.get('状态') or '').strip()
    if st and st not in STATUS:
        bad.append(f'状态「{st}」只能是 {"／".join(STATUS)}')
    g = (card.get('档') or '').strip()
    if g and g not in GRADES:
        bad.append(f'档「{g}」只能是 A／B／C')
    ev = (card.get('证据') or '').strip()
    if g == 'A' and '过审' not in ev:
        bad.append('档写 A 但证据里没有过审记录——A 只发给真过审的机制')
    if for_promote and not ev:
        bad.append('证据空着：空着的不叫大师级，叫没想过')
    fail = (card.get('会烂在哪') or '').strip()
    if fail and '；' not in fail:
        bad.append('「会烂在哪」至少要写两种死法（用；隔开）——只写一种说明还没见过它失败')
    return bad


def audit_schools(lib_rows):
    """流派库体检：机制必须落在形式库里，配色必须过四条硬指标。"""
    rows = load(SCHOOLS, key='流派')
    if not rows:
        return [], [], '流派库是空的'
    probs, notes = [], []
    mech = {r['载体'] for r in lib_rows}
    for r in rows:
        name = r.get('流派', '?')
        m = (r.get('机制') or '').strip()
        if m not in mech:
            probs.append(f'{name}：机制「{m}」不在形式库里——这张卡没有可执行的版式')
        if (r.get('提取物') or '') not in ('几何动作', '色彩关系', '层级规则'):
            probs.append(f'{name}：提取物只能是 几何动作／色彩关系／层级规则')
        if norm_recipe(r.get('recipe')) not in recipes():
            probs.append(f'{name}：recipe「{r.get("recipe")}」fx 里没有')
        if (r.get('档') or '') == 'A' and '过审' not in (r.get('证据') or ''):
            probs.append(f'{name}：档写 A 但证据里没有过审记录')
    try:
        import palette
        for r in rows:
            probs += palette.check(r)
        msg = f'{len(rows)} 张，配色全部达标'
    except Exception as e:
        probs.append(f'配色校验跑不起来：{e}')
        msg = f'{len(rows)} 张'

    # 四色卡必须有多色版面：shape_window 只有一整块地，红会铺到 47%（实测）
    try:
        import palette as _pal
        for r in rows:
            if (r.get('recipe') or '') != 'shape_window':
                continue
            try:
                vals = _pal.parse_ratios(r.get('面积比'))
            except Exception:
                continue
            if len(vals) == 4 and min(vals) >= 5:
                notes.append(f'{r.get("流派")}：面积比四色都 ≥5%，但 recipe 是 shape_window（只有一块地）'
                             f'——要么改用 split_field，要么把面积比改成"一块地＋一个边"能表达的两种色')
    except Exception:
        pass

    # 同质化：流派再多，如果都挤在同一个机制上，改的只是形状和颜色。
    # 2026-11-12 打样实证：圆窗／拱窗／三角窗并排，读起来是"同一个做法换壳"。
    # 三成提醒、四成算错——「形窗」天然是流派最常用的表达（一片色地＋一个形），
    # 所以 30% 上下是它的常态，不该一有就判死；超过四成才说明真的退化了。
    cnt = {}
    for r in rows:
        cnt[r.get('机制', '')] = cnt.get(r.get('机制', ''), 0) + 1
    for m, k in cnt.items():
        share = k / len(rows)
        if share > 0.40:
            probs.append(f'机制「{m}」占 {k}/{len(rows)} = {share:.0%}，超过四成——'
                         f'这些流派在版面上是同一个动作，靠换形状和颜色区分不开')
        elif share > 0.30:
            notes.append(f'机制「{m}」占 {k}/{len(rows)} = {share:.0%}。这些卡的几何动作必须真的不同'
                         f'（圆／斜切／截断／网格），只是换形状和颜色的话，六张会像一套模板')
    return probs, notes, msg


def _audit_visual(rows, lib_rows, families, geom_recipes, fam_label, label):
    """美工层（腾讯／米哈游）共用体检：机制／配方／提取物／族／配色／死法。

    这两层都是 2026-11-13 加的，全部 C 档（在燕理一次都没做过）。
    最容易出的错是把它做成「贴牌色板」：卡里没有 recipe、品牌色被写到纸地、
    或者几何动作卡却挂了出不来构法的配方。
    """
    if not rows:
        return [], [], f'{label}是空的'
    probs, notes = [], []
    mech = {r['载体'] for r in lib_rows}
    for r in rows:
        name = r.get('流派', '?')
        m = (r.get('机制') or '').strip()
        if m not in mech:
            probs.append(f'{name}：机制「{m}」不在形式库里')
        if (r.get('提取物') or '') not in ('几何动作', '色彩关系', '层级规则'):
            probs.append(f'{name}：提取物只能是三选一')
        if (r.get('族') or '') not in families:
            probs.append(f'{name}：族只能是 {fam_label}')
        rc = norm_recipe(r.get('recipe'))
        if rc not in recipes():
            probs.append(f'{name}：recipe「{rc}」fx 里没有')
        elif (r.get('提取物') or '') == '几何动作' and rc not in geom_recipes:
            probs.append(f'{name}：几何动作卡挂了「{rc}」——构法出不来，卡是空的')
        if (r.get('档') or '') == 'A' and '过审' not in (r.get('证据') or ''):
            probs.append(f'{name}：档写 A 但没有过审记录')
        if '；' not in (r.get('会烂在哪') or ''):
            probs.append(f'{name}：会烂在哪至少写两种死法')
        if not (r.get('禁用') or '').strip():
            probs.append(f'{name}：禁用清单空着，贴牌没人拦')
    try:
        import palette
        for r in rows:
            probs += palette.check(r) + palette.check_brand(r)
        msg = f'{len(rows)} 张，配色与品牌色全部达标'
    except Exception as e:
        probs.append(f'配色校验跑不起来：{e}')
        msg = f'{len(rows)} 张'
    fam = {}
    for r in rows:
        fam[r.get('族', '')] = fam.get(r.get('族', ''), 0) + 1
    notes.append('族：' + '　'.join(f'{k}{v}' for k, v in sorted(fam.items())))
    return probs, notes, msg


def audit_tencent(lib_rows):
    return _audit_visual(load(TENCENT, key='流派'), lib_rows, TX_FAMILIES,
                         {'tx_card', 'tx_hud'}, '企业美工／游戏美工', '腾讯美工库')


def audit_mihoyo(lib_rows):
    return _audit_visual(load(MIHOYO, key='流派'), lib_rows, MH_FAMILIES,
                         {'mh_wish'}, '原神·界面／原神·元素／米哈游·品牌', '米哈游美工库')


def audit_cinema(lib_rows):
    return _audit_visual(load(CINEMA, key='流派'), lib_rows, CINEMA_FAMILIES,
                         {'cinema_poster'}, '电影海报', '电影海报库')


def cmd_audit(args):
    lib_rows = load(LIB)
    cand_rows = load(CAND) if (args.candidates and os.path.exists(args.candidates)) else load(CAND)
    print(f'形式库　{len(lib_rows)} 张卡')
    probs = []
    for r in lib_rows:
        p = validate(dict(r, **{'证据': r.get('证据', '')}), [], [], for_promote=True)
        probs += [f'{r["载体"]}：{x}' for x in p]
    dup = len(lib_rows) - len({r['载体'] for r in lib_rows})
    if dup:
        probs.append(f'库里重名 {dup} 条')

    def dist(col):
        out = {}
        for r in lib_rows:
            out[r.get(col, '')] = out.get(r.get(col, ''), 0) + 1
        return out

    print('  档　' + '　'.join(f'{k}{v}' for k, v in sorted(dist('档').items())))
    print('  族　' + '　'.join(f'{k}{v}' for k, v in sorted(dist('族').items(), key=lambda x: -x[1])))
    print('  关系型　' + '　'.join(f'{k}{v}' for k, v in sorted(dist('关系型').items(), key=lambda x: -x[1])))
    used = {norm_recipe(r['recipe']) for r in lib_rows}
    print(f'  recipe 用了 {len(used)} 个：' + '　'.join(sorted(used)))
    spare = sorted(recipes() - used)
    print(f'  还没用的 recipe {len(spare)} 个：' + '　'.join(spare))

    print()
    print('覆盖空洞（关系型 × 族）')
    holes = [t for t in TYPES if t not in dist('关系型')]
    print('  没有一张卡的关系型：' + ('　'.join(holes) if holes else '无'))
    fams = sorted(dist('族'), key=lambda x: -dist('族')[x])
    print('  族：' + '　'.join(f'{f}{dist("族")[f]}' for f in fams))

    if args.corpus:
        seen = {}
        n = 0
        for base, _, files in os.walk(args.corpus):
            for fn in files:
                if not fn.endswith('.json') or '闸门' in fn:
                    continue
                try:
                    d = json.load(open(os.path.join(base, fn), encoding='utf-8'))
                except Exception:
                    continue
                fmt = (d.get('format') or '').strip()
                if fmt:
                    seen[fmt] = seen.get(fmt, 0) + 1
                    n += 1
        print()
        print(f'使用情况（扫了 {n} 份 spec）')
        for r in lib_rows:
            k = seen.get(r['载体'], 0)
            mark = '用过' if k else '没用过'
            print(f'  {r["载体"]:8s} {r["档"]}  {k} 次  {mark}')
        outside = {k: v for k, v in seen.items() if k not in {r['载体'] for r in lib_rows}}
        if outside:
            print('  库外的 format（旧 spec 或自己编的）：' + '　'.join(f'{k}×{v}' for k, v in outside.items()))

    print()
    if cand_rows:
        stage = {}
        for r in cand_rows:
            stage[r.get('进程', '')] = stage.get(r.get('进程', ''), 0) + 1
        print(f'候选池　{len(cand_rows)} 张　' + '　'.join(f'{k}{v}' for k, v in stage.items()))
        need = [r['载体'] for r in cand_rows if r.get('状态') == '需补拍']
        if need:
            print('  欠素材：' + '　'.join(need))
        for r in cand_rows:
            # 已入库的候选留在池里是履历，不参与结构校验——它的名字本来就在库里
            if r.get('进程') == '已入库':
                continue
            p = validate(r, lib_rows, [x for x in cand_rows if x is not r])
            for x in p:
                print(f'  ! {r.get("id", "?")} {x}')
                probs.append(f'{r.get("id", "?")} {x}')

    print()
    s_prob, s_notes, s_msg = audit_schools(lib_rows)
    s_rows = load(SCHOOLS, key='流派')
    print(f'流派库　{s_msg}')
    if s_rows:
        def sdist(col):
            out = {}
            for r in s_rows:
                out[r.get(col, '')] = out.get(r.get(col, ''), 0) + 1
            return out
        one = sum(1 for r in s_rows if r.get('档') == 'A')
        print('  档　' + '　'.join(f'{k}{v}' for k, v in sorted(sdist('档').items()))
              + f'　（A 只有 {one} 张，其余都是没在燕理试过的）')
        print('  地域　' + '　'.join(f'{k}{v}' for k, v in sorted(sdist('地域').items(), key=lambda x: -x[1])))
        print('  提取物　' + '　'.join(f'{k}{v}' for k, v in sorted(sdist('提取物').items(), key=lambda x: -x[1])))
        print('  机制　' + '　'.join(f'{k}{v}' for k, v in sorted(sdist('机制').items(), key=lambda x: -x[1])))
    for x in s_notes:
        print('  ·', x)
    for x in s_prob:
        print('  -', x)
    probs += s_prob

    print()
    for label, path, audit in (('腾讯美工库', TENCENT, audit_tencent),
                               ('米哈游美工库', MIHOYO, audit_mihoyo),
                               ('电影海报库', CINEMA, audit_cinema)):
        v_prob, v_notes, v_msg = audit(lib_rows)
        print(f'{label}　{v_msg}')
        for x in v_notes:
            print('  ·', x)
        v_rows = load(path, key='流派')
        if v_rows:
            print('  档　' + '　'.join(f'{k}{sum(1 for r in v_rows if r.get("档") == k)}'
                                    for k in ('A', 'B', 'C')))
            print('  提取物　' + '　'.join(
                f'{k}{sum(1 for r in v_rows if r.get("提取物") == k)}'
                for k in ('几何动作', '色彩关系', '层级规则')))
        for x in v_prob:
            print('  -', x)
        probs += v_prob

    if probs:
        print()
        print(f'结构问题 {len(probs)} 条：')
        for x in probs:
            print('  -', x)
        return 1
    print()
    print('结构合规。记住这只是第①关：盲测与六帧对表还没做，卡还不是"能选的形式"。')
    return 0


def cmd_add(args):
    card = json.load(open(args.json, encoding='utf-8'))
    card.setdefault('状态', '需补拍')
    card.setdefault('档', 'C')
    card.setdefault('进程', '待盲测')
    lib_rows, cand_rows = load(LIB), load(CAND)
    bad = validate(card, lib_rows, cand_rows)
    if bad:
        print('没有收进候选池：')
        for x in bad:
            print('  -', x)
        return 1
    if not card.get('id'):
        nums = [int(r['id'][1:]) for r in cand_rows if (r.get('id') or '').startswith('C') and r['id'][1:].isdigit()]
        card['id'] = f'C{(max(nums) + 1) if nums else 1:04d}'
    cand_rows.append({k: card.get(k, '') for k in CAND_COLS})
    save(CAND, cand_rows, CAND_COLS)
    print(f'收进候选池：{card["id"]} {card["载体"]}（{len(cand_rows)} 张）')
    print('下一步：出一帧盲测，把结论写进「盲测」列，再 promote。')
    return 0


def cmd_promote(args):
    lib_rows, cand_rows = load(LIB), load(CAND)
    hit = [r for r in cand_rows if r.get('id') == args.id or r.get('载体') == args.id]
    if not hit:
        print(f'候选池里没有 {args.id}')
        return 1
    card = hit[0]
    if card.get('进程') != '盲测通过':
        print(f'{card["载体"]} 的进程是「{card.get("进程")}」，不是「盲测通过」。')
        print('先出单帧盲测：陌生人 0.3 秒说不出这是什么，就写「否决」；说得出，写清是谁看的、怎么问的。')
        return 1
    bad = validate(card, lib_rows, [x for x in cand_rows if x is not card], for_promote=True)
    if bad:
        print('没晋级：')
        for x in bad:
            print('  -', x)
        return 1
    lib_rows.append({k: card.get(k, '') for k in COLS})
    save(LIB, lib_rows, COLS)
    card['进程'] = '已入库'
    save(CAND, cand_rows, CAND_COLS)
    print(f'入库：{card["载体"]}（库 {len(lib_rows)} 张）')
    print('别忘了跑 python _selftest.py —— 它会拿新库跑一遍闸门。')
    return 0


def main():
    ap = argparse.ArgumentParser(description='形式库扩容工具')
    sub = ap.add_subparsers(dest='cmd')
    a = sub.add_parser('audit', help='库体检 + 覆盖空洞')
    a.add_argument('--corpus', help='spec 目录，用来统计每张卡被用过几次')
    a.add_argument('--candidates', help='候选池路径（默认 assets/形式库_候选.csv）')
    a.set_defaults(func=cmd_audit)
    b = sub.add_parser('add', help='把一张卡收进候选池')
    b.add_argument('--json', required=True)
    b.set_defaults(func=cmd_add)
    c = sub.add_parser('promote', help='候选晋级进库（要求盲测通过）')
    c.add_argument('--id', required=True)
    c.set_defaults(func=cmd_promote)
    args = ap.parse_args()
    if not getattr(args, 'func', None):
        ap.print_help()
        return 0
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
