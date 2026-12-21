# -*- coding: utf-8 -*-
"""序号引用：spec 里写 "#17"，由 pick.py 生成的 inventory.json 解析成绝对路径。

手打文件名在这个项目里真翻过一次车（写成 f3c59132 其实是 60 号黑花箱，
露台那张是 56 号），所以选片之后一律用序号。
"""
import json
import os


def load_inventory(spec, cli_path=None):
    p = cli_path or spec.get('inventory')
    if not p or not os.path.isfile(p):
        return None
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def resolve(src, inv):
    """支持 "#38" 和 "#38:<md5前8位>"。带指纹时序号一旦被目录变动挪位就会报错，不会静默换图。

    指纹取内容 md5 而不是文件名前缀：本批素材里「微信图片_2026…」那批文件名前 8 位完全相同，
    拿前缀当指纹等于没钉。
    """
    if inv and isinstance(src, str) and src.startswith('#'):
        want, _, pin = src[1:].partition(':')
        for r in inv.get('photos') or []:
            if str(r.get('i')) == want:
                name = os.path.basename(r['path'])
                if pin and not (r.get('md5') or '').startswith(pin):
                    raise KeyError(
                        f'{src} 已失效：序号 {want} 现在指向 {name}（内容 {r.get("md5", "")[:8]}），'
                        f'不是 {pin}…——素材目录增删过，序号整体挪位了，按 inventory 重新核对')
                return r['path']
        raise KeyError(f'inventory 里没有 {src}（共 {len(inv.get("photos") or [])} 条）')
    return src


def fingerprint(src, inv):
    """把 "#38" 补成 "#38:<md5前8位>"，供 spec 落盘时钉住。"""
    if not inv or not isinstance(src, str) or not src.startswith('#'):
        return src
    want, _, pin = src[1:].partition(':')
    if pin:
        return src
    for r in inv.get('photos') or []:
        if str(r.get('i')) == want:
            return f'#{want}:{(r.get("md5") or "")[:8]}'
    return src


def resolve_spec(spec, inv):
    """就地替换 spec 里所有 src / params.sources，返回未能解析的手打路径数。"""
    typed = 0
    for im in spec.get('images') or []:
        if im.get('src'):
            if inv and not str(im['src']).startswith('#'):
                typed += 1
            im['src'] = resolve(im['src'], inv)
        p = im.get('params') or {}
        if p.get('sources'):
            typed += sum(0 if str(s).startswith('#') else 1 for s in p['sources'])
            p['sources'] = [resolve(s, inv) for s in p['sources']]
        if p.get('gen'):
            # duo 的右半：真假同框时是 AI 帧（生成文件，没有序号可引用），
            # 远近同框时它就是同一张真照片——那种必须走序号，不然换素材会静默错位
            if str(p['gen']).startswith('#'):
                p['gen'] = resolve(p['gen'], inv)
        for k in ('b1', 'b2'):
            if p.get(k):
                p[k] = resolve(p[k], inv)
        for it in (p.get('items') or []):
            if isinstance(it, dict) and it.get('src'):
                typed += 0 if str(it['src']).startswith('#') else 1
                it['src'] = resolve(it['src'], inv)
        prep = im.get('prep') or {}
        if prep.get('ref'):
            typed += 0 if str(prep['ref']).startswith('#') else 1
            prep['ref'] = resolve(prep['ref'], inv)
        blk = im.get('ai') or {}
        if blk.get('base'):
            # AI 帧的 base 是真照片，照样走序号；原样字符串留在 base_ref 里给台账用
            typed += 0 if str(blk['base']).startswith('#') else 1
            blk.setdefault('base_ref', blk['base'])
            blk['base'] = resolve(blk['base'], inv)
    return typed
