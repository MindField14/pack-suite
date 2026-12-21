#!/usr/bin/env python3
"""软著材料交付前机器体检：结构 / 名称 / 源程序 / 60 页 / 页眉 / 目录 / docx↔pdf 一致性。

一条命令跑完那些"不报错但会出事"的项。退出码：0 全 PASS，1 有 FAIL，2 前置缺失。

用法：
    # 完整体检（交付前）
    python verify_deliverables.py <材料目录> -n "<软件名>" --tech-terms "aes-256-gcm,Ed25519"

    # 只要顺序与清单（批量模式逐套快检）
    python verify_deliverables.py <材料目录> --check-order --only-contract

    # 材料目录既可以是根目录（自动找 MD/），也可以直接是 MD/ 目录
"""

import argparse
import html
import json
import os
import re
import sys
import zipfile

PASS, FAIL, WARN, SKIP = "PASS", "FAIL", "WARN", "SKIP"

CONFIG_MARKERS = [
    ('"dependencies"', "package.json"),
    ("<artifactId>", "pom.xml"),
    ("[tool.poetry]", "pyproject.toml"),
    ("flask==2", "requirements.txt"),
    ("INSERT INTO sqlite_sequence", "SQLite 内建表"),
]

BAD_NAME_WORDS = ["中国", "中华", "全国", "国家", "第一", "最强", "最全", "V1", "V2"]

NAME_SUFFIX = ("系统", "平台", "软件", "工具", "程序", "助手")


# ---------------------------------------------------------------- 基础工具

def find_material_dir(root):
    """材料目录既可能是根，也可能是 MD/。返回 (md_dir, root_dir)。"""
    if os.path.isdir(os.path.join(root, "MD")):
        return os.path.join(root, "MD"), root
    return root, os.path.dirname(os.path.abspath(root))


def pick(md_dir, root_dir, *names):
    """按候选名在 md_dir / root_dir 里找第一个存在的文件。"""
    for name in names:
        for d in (md_dir, root_dir):
            p = os.path.join(d, name)
            if os.path.exists(p):
                return p
    return None


# ---------------------------------------------------------------- PDF

def _pdf_open(path):
    try:
        import pymupdf  # noqa
        return "pymupdf"
    except Exception:
        pass
    try:
        import pypdf  # noqa
        return "pypdf"
    except Exception:
        pass
    try:
        import PyPDF2  # noqa
        return "PyPDF2"
    except Exception:
        return None


def pdf_page_count(path):
    """返回 (页数, 统计方式)；无法统计返回 (None, None)。"""
    engine = _pdf_open(path)
    try:
        if engine == "pymupdf":
            import pymupdf
            with pymupdf.open(path) as d:
                return d.page_count, "pymupdf"
        if engine == "pypdf":
            from pypdf import PdfReader
            return len(PdfReader(path).pages), "pypdf"
        if engine == "PyPDF2":
            from PyPDF2 import PdfReader
            return len(PdfReader(path).pages), "PyPDF2"
    except Exception:
        pass
    # 内置正则兜底：取 /Type /Page 叶子数与 /Count 的较小值
    try:
        raw = open(path, "rb").read()
        leaves = len(re.findall(rb"/Type\s*/Page[^s]", raw))
        counts = [int(x) for x in re.findall(rb"/Count\s+(\d+)", raw)]
        if leaves or counts:
            n = leaves if not counts else min(leaves or 10 ** 9, min(counts))
            if n:
                return n, "regex"
    except Exception:
        pass
    return None, None


def pdf_pages_text(path, limit=None):
    """返回每页文本列表；无可用库时返回 None。"""
    engine = _pdf_open(path)
    try:
        if engine == "pymupdf":
            import pymupdf
            with pymupdf.open(path) as d:
                pages = [p.get_text() for p in d]
                return pages if limit is None else pages[:limit]
        if engine == "pypdf":
            from pypdf import PdfReader
            pages = [(p.extract_text() or "") for p in PdfReader(path).pages]
            return pages if limit is None else pages[:limit]
        if engine == "PyPDF2":
            from PyPDF2 import PdfReader
            pages = [(p.extract_text() or "") for p in PdfReader(path).pages]
            return pages if limit is None else pages[:limit]
    except Exception:
        return None
    return None


def norm(s):
    return re.sub(r"\s+", "", s or "")


# ---------------------------------------------------------------- DOCX（纯 zip 读）

def _docx_part(path, part):
    try:
        with zipfile.ZipFile(path) as z:
            return z.read(part).decode("utf-8", "replace")
    except Exception:
        return None


def docx_paragraphs(path):
    xml = _docx_part(path, "word/document.xml")
    if not xml:
        return []
    out = []
    for p in re.findall(r"<w:p[ >].*?</w:p>|<w:p/>", xml, re.S):
        texts = extract_wt(p)
        if texts:
            out.append(texts)
    return out


def extract_wt(xml):
    """取出片段里所有 <w:t> 的文字并拼接。

    必须写成 <w:t(?:\\s[^>]*)?>：旧式 <w:t[^>]*> 会把 <w:tabs>/<w:tab> 一起匹配掉，
    结果"页眉文本"里混进 OOXML 标签。
    """
    texts = re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", xml or "", re.S)
    return html.unescape("".join(texts))


def docx_header_text(path):
    for part in ("word/header1.xml", "word/header2.xml", "word/header3.xml"):
        xml = _docx_part(path, part)
        if xml:
            text = extract_wt(xml)
            if text.strip():
                return text
    return ""


def docx_has_toc_field(path):
    xml = _docx_part(path, "word/document.xml") or ""
    return bool(re.search(r"TOC\s*\\\\?o", xml)) or "TOC \\o" in xml


# ---------------------------------------------------------------- 检查项

def check_structure(md_dir, root_dir):
    rows = []
    required = [
        ("源程序 txt", pick(md_dir, root_dir, "source-code.txt")),
        ("源程序 docx", pick(md_dir, root_dir, "source-code.docx")),
        ("源程序 pdf", pick(md_dir, root_dir, "source-code.pdf")),
        ("技术文档 md", pick(md_dir, root_dir, "technical-documentation.md", "Technical-documentation.md")),
        ("技术文档 docx", pick(md_dir, root_dir, "technical-documentation.docx", "Technical-documentation.docx")),
        ("技术文档 pdf", pick(md_dir, root_dir, "technical-documentation.pdf", "Technical-documentation.pdf")),
        ("项目说明", pick(md_dir, root_dir, "explanation.txt", "Explanation.txt")),
    ]
    missing = [name for name, p in required if not p]
    rows.append(("交付件齐全", "缺 " + "、".join(missing) if missing else "7/7",
                 PASS if not missing else FAIL))
    found = {name: p for name, p in required if p}
    return rows, found


def check_name(md_dir, root_dir, expect):
    name = ""
    p = pick(md_dir, root_dir, "name.txt")
    if p:
        try:
            lines = [x.strip() for x in open(p, encoding="utf-8").read().splitlines() if x.strip()]
            name = lines[0] if lines else ""
        except Exception:
            name = ""
    rows = []
    if expect:
        rows.append(("名称与 --name 一致", name or "(无 name.txt)", PASS if name == expect else FAIL))
    if not name:
        rows.append(("名称检查点 name.txt", "缺失", WARN))
        return rows, expect or ""
    rows.append(("名称单行", "%d 行" % len(lines), PASS if len(lines) == 1 else WARN))
    rows.append(("名称长度 5–30", "%d 字" % len(name), PASS if 5 <= len(name) <= 30 else WARN))
    rows.append(("名称后缀合法", name[-2:], PASS if name.endswith(NAME_SUFFIX) else WARN))
    bad = [w for w in BAD_NAME_WORDS if w in name]
    rows.append(("名称无违禁词", "、".join(bad) if bad else "无", PASS if not bad else FAIL))
    return rows, name


def check_source_txt(path):
    rows = []
    try:
        raw = open(path, encoding="utf-8", errors="replace").read()
    except Exception as e:
        return [(("源程序可读"), str(e), FAIL)]
    lines = raw.splitlines()
    non_blank = [x for x in lines if x.strip()]
    blank = len(lines) - len(non_blank)

    rows.append(("源程序行数 ≥ 3000", "%d 行" % len(non_blank),
                 PASS if len(non_blank) >= 3000 else WARN))
    rows.append(("无空行", "空行 %d 行" % blank, PASS if blank == 0 else FAIL))

    hits = []
    for marker, label in CONFIG_MARKERS:
        if marker in raw:
            hits.append(label)
    rows.append(("无配置文件内容", "、".join(hits) if hits else "无", PASS if not hits else FAIL))
    return rows


def check_source_pdf(path, threshold=60):
    rows = []
    n, how = pdf_page_count(path)
    if not n:
        rows.append(("源程序页数", "无法统计（无 PyMuPDF/pypdf）", SKIP))
        return rows, None
    if n <= threshold:
        rows.append(("源程序页数 ≤ %d" % threshold, "%d 页（%s）" % (n, how), PASS))
    else:
        rows.append(("源程序页数 == %d" % threshold, "%d 页（%s，超限）" % (n, how), FAIL))
    return rows, n


def check_header(docx_path, name):
    rows = []
    head = docx_header_text(docx_path)
    if not head:
        rows.append(("页眉存在", "无 header 部件", FAIL))
        return rows
    expect = (name or "") + " V1.0"
    ok = expect in norm(head).replace(" ", "") or norm(expect) in norm(head)
    rows.append(("页眉为「%s」" % expect, norm(head)[:40] or "(空)", PASS if ok else FAIL))
    has_page = "PAGE" in (_docx_part(docx_path, "word/header1.xml") or "")
    rows.append(("页眉含页码域", "有" if has_page else "无", PASS if has_page else FAIL))
    return rows


def check_toc(docx_path, pdf_path):
    rows = []
    rows.append(("技术文档含 TOC 域", "有" if docx_has_toc_field(docx_path) else "无",
                 PASS if docx_has_toc_field(docx_path) else FAIL))
    pages = pdf_pages_text(pdf_path, limit=3)
    if pages is None:
        rows.append(("目录已更新", "无法读取 PDF 文本", SKIP))
        return rows
    blob = norm("".join(pages))
    stale = "请右键点击此处" in blob
    rows.append(("目录已更新（无占位）", "残留占位" if stale else "已更新", FAIL if stale else PASS))
    return rows


def check_docx_pdf_consistency(docx_path, pdf_path, min_len=12, floor=0.95):
    rows = []
    # TOC 域的"请右键更新"占位在 PDF 里会被展开成真实目录，逐字比对必然对不上，
    # 这是唯一允许排除的段落，且必须显式计数说明（否则就是掩盖残缺）。
    raw = docx_paragraphs(docx_path)
    paras = [norm(p) for p in raw if len(norm(p)) >= min_len and "请右键点击此处" not in p]
    excluded = sum(1 for p in raw if "请右键点击此处" in p)
    pages = pdf_pages_text(pdf_path)
    if pages is None:
        rows.append(("docx↔pdf 一致性", "无法读取 PDF 文本", SKIP))
        return rows
    if not paras:
        rows.append(("docx↔pdf 一致性", "docx 无可比对段落", WARN))
        return rows
    blob = norm("".join(pages))
    miss = [p for p in paras if p not in blob]
    ratio = 1 - len(miss) / len(paras)
    detail = "%d/%d 段落命中（%.0f%%）" % (len(paras) - len(miss), len(paras), ratio * 100)
    if excluded:
        detail += " · 排除目录占位 %d 段" % excluded
    rows.append(("docx↔pdf 一致性", detail, PASS if ratio >= floor else FAIL))
    if miss:
        rows.append(("  首个缺失段落", miss[0][:40], WARN))
    return rows


def check_tech_terms(pdf_path, terms):
    rows = []
    pages = pdf_pages_text(pdf_path)
    if pages is None:
        rows.append(("技术特点实体可搜", "无法读取 PDF 文本", SKIP))
        return rows
    blob = norm("".join(pages))
    for t in terms:
        cnt = blob.count(norm(t))
        rows.append(("技术特点「%s」在交存 60 页内" % t, "%d 次" % cnt, PASS if cnt else FAIL))
    return rows


def check_manifest(root_dir, md_dir):
    rows = []
    p = pick(md_dir, root_dir, "manifest.json")
    if not p:
        rows.append(("manifest.json", "缺失（不阻塞，但批量模式要求）", WARN))
        return rows
    try:
        obj = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        rows.append(("manifest.json 可解析", str(e)[:40], FAIL))
        return rows
    files = obj.get("files") or []
    base = os.path.dirname(p)
    missing = [f for f in files if not os.path.exists(os.path.join(base, f.replace("/", os.sep)))]
    rows.append(("manifest 名称", obj.get("name", "") or "(空)", PASS if obj.get("name") else WARN))
    rows.append(("manifest 文件 %d 项" % len(files),
                 "缺 " + "、".join(missing[:3]) if missing else "全部存在",
                 PASS if files and not missing else FAIL))
    return rows


def check_order(root_dir, md_dir):
    """function.md 的创建时间必须不晚于该套材料里任何非 MD 文件。"""
    rows = []
    fn = pick(md_dir, root_dir, "function.md", "Function.md")
    if not fn:
        rows.append(("顺序：function.md 存在", "缺失", WARN))
        return rows
    try:
        fn_t = os.stat(fn).st_ctime
    except Exception:
        rows.append(("顺序校验", "取不到时间戳", SKIP))
        return rows
    earliest, who = None, ""
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "node_modules", ".git")]
        if os.path.abspath(dirpath) == os.path.abspath(os.path.dirname(fn)):
            continue  # 跳过 MD/ 自身
        for f in filenames:
            p = os.path.join(dirpath, f)
            try:
                t = os.stat(p).st_ctime
            except Exception:
                continue
            if earliest is None or t < earliest:
                earliest, who = t, os.path.relpath(p, root_dir)
    if earliest is None:
        rows.append(("顺序：function.md 先于代码", "未发现代码文件", SKIP))
        return rows
    ok = fn_t <= earliest
    rows.append(("顺序：function.md 先于代码", "违例（%s 更早）" % who if not ok else "合规",
                 PASS if ok else FAIL))
    return rows


# ---------------------------------------------------------------- 主流程

def disp_width(s):
    """按终端显示宽度计数：中文/全角算 2。"""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def pad(s, width):
    s = str(s)
    w = disp_width(s)
    if w <= width:
        return s + " " * (width - w)
    out, acc = "", 0
    for c in s:
        cw = 2 if __import__("unicodedata").east_asian_width(c) in "WF" else 1
        if acc + cw > width - 1:
            break
        out += c
        acc += cw
    return out + "…" + " " * max(0, width - acc - 1)


def main():
    ap = argparse.ArgumentParser(description="软著材料交付前机器体检")
    ap.add_argument("dir", help="材料目录（根目录或 MD/）")
    ap.add_argument("-n", "--name", default="", help="期望的软件名称（核对 name.txt 与页眉）")
    ap.add_argument("--tech-terms", default="",
                    help="技术特点里点名的技术实体，逗号分隔；逐个断言出现在交存 60 页内")
    ap.add_argument("--threshold", type=int, default=60, help="源程序页数上限（默认 60）")
    ap.add_argument("--check-order", action="store_true", help="追加顺序校验（function.md 先行）")
    ap.add_argument("--only-contract", action="store_true",
                    help="只查名称/清单/顺序，跳过交付件与 PDF 检查（批量模式快检）")
    ap.add_argument("--quiet", action="store_true", help="只输出结论行")
    args = ap.parse_args()

    if not os.path.isdir(args.dir):
        print("错误：目录不存在 %s" % args.dir, file=sys.stderr)
        return 2
    md_dir, root_dir = find_material_dir(args.dir)

    rows = []
    found = {}

    if args.only_contract:
        r, name = check_name(md_dir, root_dir, args.name)
        rows += r
        rows += check_manifest(root_dir, md_dir)
        if args.check_order:
            rows += check_order(root_dir, md_dir)
        name = args.name or name
    else:
        r, found = check_structure(md_dir, root_dir)
        rows += r
        rn, name = check_name(md_dir, root_dir, args.name)
        rows += rn
        name = args.name or name

        if found.get("源程序 txt"):
            rows += check_source_txt(found["源程序 txt"])
        if found.get("源程序 pdf"):
            rp, _ = check_source_pdf(found["源程序 pdf"], args.threshold)
            rows += rp
        for label in ("技术文档 docx", "源程序 docx"):
            if found.get(label):
                rows += check_header(found[label], name)
                break
        if found.get("技术文档 docx") and found.get("技术文档 pdf"):
            rows += check_toc(found["技术文档 docx"], found["技术文档 pdf"])
            rows += check_docx_pdf_consistency(found["技术文档 docx"], found["技术文档 pdf"])
        if args.tech_terms and found.get("源程序 pdf"):
            terms = [t.strip() for t in args.tech_terms.split(",") if t.strip()]
            rows += check_tech_terms(found["源程序 pdf"], terms)
        if args.check_order:
            rows += check_order(root_dir, md_dir)
        rows += check_manifest(root_dir, md_dir)

    passed = sum(1 for *_, st in rows if st == PASS)
    failed = sum(1 for *_, st in rows if st == FAIL)
    skipped = sum(1 for *_, st in rows if st == SKIP)

    if not args.quiet:
        print("材料目录：%s" % os.path.abspath(args.dir))
        print("软件名称：%s" % (name or "(未取到，建议显式 -n)"))
        print()
        print(pad("检查项", 34) + pad("实测", 30) + "判定")
        print("-" * 76)
        for label, val, st in rows:
            mark = {PASS: "✅", FAIL: "❌", WARN: "⚠️", SKIP: "⏭"}[st]
            print(pad(label, 34) + pad(val, 30) + mark)
        print()

    verdict = "全部通过" if failed == 0 else "%d 项不通过" % failed
    extra = "，%d 项跳过" % skipped if skipped else ""
    print("[交付体检] %s -> %s（%d/%d 通过%s）"
          % (os.path.abspath(args.dir), verdict, passed, len(rows), extra))
    if failed:
        print("提示：FAIL 项不得交付。源程序页数/目录/docx↔pdf 三项属于「不报错但会出事」，"
              "必须逐项清零。")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
