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

PASS, FAIL, WARN, SKIP, INFO = "PASS", "FAIL", "WARN", "SKIP", "INFO"

# 中文交付件命名（{软件全称}——源码.pdf 等）→ 上游原生支持，不再需要本地 wrapper。
# key 是旧英文名（小写），value 是文件名后缀。
CN_SUFFIX = {
    "source-code.txt": "——源码.txt",
    "source-code.docx": "——源码.docx",
    "source-code.pdf": "——源码.pdf",
    "technical-documentation.md": "——技术文档.md",
    "technical-documentation.docx": "——技术文档.docx",
    "technical-documentation.pdf": "——技术文档.pdf",
}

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
    """材料目录既可能是根，也可能是 MD/。返回 (md_dir, root_dir)。

    整理过的布局（01-交付件 / 02-源件）直接视为材料根——否则 root 会被误判成
    父目录，pick() 搜不到任何交付件，体检整片报缺失。
    """
    if os.path.isdir(os.path.join(root, "MD")):
        return os.path.join(root, "MD"), root
    if (os.path.isdir(os.path.join(root, "01-交付件"))
            or os.path.isdir(os.path.join(root, "02-源件"))):
        return root, root
    return root, os.path.dirname(os.path.abspath(root))


def pick(md_dir, root_dir, *names):
    """按候选名依次在 MD/、材料根、01-交付件、02-源件 里找第一个存在的文件。

    后两个是约定好的整理布局（交付件与源件分开存放）。不认它们的话，
    目录一整理，体检就整片报缺失。
    """
    dirs = [md_dir, root_dir]
    for sub in ("01-交付件", "02-源件", "MD"):
        d = os.path.join(root_dir, sub)
        if os.path.isdir(d) and d not in dirs:
            dirs.append(d)
    for name in names:
        for d in dirs:
            p = os.path.join(d, name)
            if os.path.exists(p):
                return p
    # 中文交付件命名：source-code.pdf → 「{软件全称}——源码.pdf」（按后缀匹配）
    for name in names:
        suf = CN_SUFFIX.get(name.lower())
        if not suf:
            continue
        for d in dirs:
            if not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d)):
                if f.startswith("~$"):
                    continue
                low = f.lower()
                if low.endswith(suf.lower()):
                    return os.path.join(d, f)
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
    if expect and not name:
        rows.append(("名称与 --name 一致", "无 name.txt，以 --name 为准", WARN))
    elif expect:
        rows.append(("名称与 --name 一致", name, PASS if name == expect else FAIL))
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


def check_source_pdf(path, threshold=60, min_pages=0):
    rows = []
    n, how = pdf_page_count(path)
    if not n:
        rows.append(("源程序页数", "无法统计（无 PyMuPDF/pypdf）", SKIP))
        return rows, None
    if n <= threshold:
        rows.append(("源程序页数 ≤ %d" % threshold, "%d 页（%s）" % (n, how), PASS))
    else:
        rows.append(("源程序页数 == %d" % threshold, "%d 页（%s，超限）" % (n, how), FAIL))
    if min_pages:
        rows.append(("源程序页数 ≥ %d" % min_pages, "%d 页" % n,
                     PASS if n >= min_pages else FAIL))
    return rows, n


def check_doc_pages(pdf_path, min_pages=60):
    """技术文档页数下限（默认 60 页）。此前只被口头提醒，从未进过机器判据。"""
    n, how = pdf_page_count(pdf_path)
    if not n:
        return [("技术文档页数 ≥ %d" % min_pages, "无法统计", SKIP)]
    return [("技术文档页数 ≥ %d" % min_pages, "%d 页（%s）" % (n, how),
             PASS if n >= min_pages else FAIL)]


def check_header(docx_path, name, version="V1.0"):
    rows = []
    head = docx_header_text(docx_path)
    if not head:
        rows.append(("页眉存在", "无 header 部件", FAIL))
        return rows
    expect = (name or "") + " " + version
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


def _relax(s):
    """去掉符号类字形（✓ ✗ ⤼ ↩ · × ★ 等）后的比较串。

    这些字符常由回退字体绘制，PDF 抽取时会被挪到行尾另起一段，
    逐字比对必然对不上；去掉它们仍能守住"句子有没有进 PDF"。
    """
    import unicodedata
    out = []
    for c in norm(s):
        if c in "✓✗✔✘⤼↩↪·×":
            continue
        if unicodedata.category(c) in ("So", "Sm", "Sk", "Sc"):
            continue
        out.append(c)
    return "".join(out)


def _strip_running(pages, name="", version=""):
    """去掉每页的页眉（软件名+版本）与纯页码行。

    表格/段落跨页时，页眉会被夹进两段之间，导致拼接后逐字比对假失败。
    """
    key = norm(name or "") + norm(version or "")
    out = []
    for t in pages:
        kept = []
        for i, line in enumerate((t or "").splitlines()):
            ln = norm(line)
            if not ln:
                continue
            if i < 2 and key and key in ln:
                continue
            if ln.isdigit():
                continue
            kept.append(line)
        out.append("\n".join(kept))
    return out


def check_docx_pdf_consistency(docx_path, pdf_path, min_len=12, floor=0.95,
                               name="", version=""):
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
    blob = norm("".join(_strip_running(pages, name, version)))
    strict_miss = [p for p in paras if p not in blob]
    relaxed = 0
    miss = []
    if strict_miss:
        rblob = _relax(blob)
        for p in strict_miss:
            rp = _relax(p)
            if rp and rp in rblob:
                relaxed += 1
            else:
                miss.append(p)
    ratio = 1 - len(miss) / len(paras)
    detail = "%d/%d 段落命中（%.0f%%）" % (len(paras) - len(miss), len(paras), ratio * 100)
    if relaxed:
        detail += " · %d 段按符号字形宽松匹配" % relaxed
    if excluded:
        detail += " · 排除目录占位 %d 段" % excluded
    rows.append(("docx↔pdf 一致性", detail, PASS if ratio >= floor else FAIL))
    if miss:
        # 跨页断行/换行段落比对常出现这种残留，只作提示（INFO），不拉低信号
        rows.append(("  首个缺失段落（多为跨页断行）", miss[0][:40], INFO))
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


def check_every_page_header(pdf_path, name, version):
    """逐页断言页眉里同时有软件名与版本号。

    只查 docx header 部件是不够的：源程序 60 页是从 300+ 页里裁出来的，
    裁剪/合并工具很容易只给第一段贴页眉，后面全是白页眉——不报错，但审查员一眼看到。
    """
    rows = []
    pages = pdf_pages_text(pdf_path)
    if pages is None:
        rows.append(("逐页页眉（名称+版本）", "无法读取 PDF 文本", SKIP))
        return rows
    expect = norm(name or "") + norm(version or "")
    if not expect:
        rows.append(("逐页页眉（名称+版本）", "未提供名称/版本", SKIP))
        return rows
    bad = []
    for i, t in enumerate(pages, 1):
        head = norm("\n".join((t or "").splitlines()[:2]))
        if expect not in head and expect not in norm((t or "")[:200]):
            bad.append(i)
    detail = "缺 %d/%d 页%s" % (len(bad), len(pages),
                              ("：" + str(bad[:5])) if bad else "")
    rows.append(("逐页页眉（名称+版本）", detail, PASS if not bad else FAIL))
    return rows


def check_page_density(pdf_path, minimum=50):
    """源程序每页行数下限体检（防裁剪后出现大面积白页）。"""
    rows = []
    pages = pdf_pages_text(pdf_path)
    if pages is None:
        rows.append(("每页行数 ≥ %d" % minimum, "无法读取 PDF 文本", SKIP))
        return rows
    counts = [len([l for l in (t or "").splitlines() if l.strip()]) for t in pages]
    if not counts:
        rows.append(("每页行数 ≥ %d" % minimum, "无页面", SKIP))
        return rows
    thin = [(i + 1, c) for i, c in enumerate(counts) if c < minimum]
    detail = ("%d 页偏薄 %s" % (len(thin), thin[:5])) if thin else "最少 %d 行" % min(counts)
    # 末页天然可能较短，因此偏薄只报警不判死
    rows.append(("每页行数 ≥ %d" % minimum, detail, PASS if not thin else WARN))
    return rows


def check_tech_text(text, max_chars=100):
    n = len(text or "")
    return [("技术特点文字栏 ≤ %d 字符" % max_chars, "%d 字符" % n,
             PASS if n <= max_chars else FAIL)]


# 技术栈取证：用源码里真实出现的技术符号反查文档有没有"跨栈"描述。
STACK_SIGNS = {
    "Flask": [r"\bfrom\s+flask\b", r"\bimport\s+flask\b"],
    "Django": [r"\bfrom\s+django\b", r"\bimport\s+django\b", r"\bdjango\.(?:db|urls|http)\b"],
    "FastAPI": [r"\bfrom\s+fastapi\b", r"\bimport\s+fastapi\b"],
    "SQLAlchemy": [r"\bfrom\s+sqlalchemy\b", r"\bimport\s+sqlalchemy\b", r"\bflask_sqlalchemy\b"],
    "SQLite": [r"\bimport\s+sqlite3\b", r"\bfrom\s+sqlite3\b", r"sqlite3\.connect"],
    "MySQL": [r"\bpymysql\b", r"\bmysqlclient\b", r"\bMySQLdb\b", r"mysql\+pymysql",
              r"db\.backends\.mysql", r"['\"]ENGINE['\"]\s*:\s*['\"][^'\"]*mysql"],
    "PostgreSQL": [r"\bpsycopg2?\b", r"\bpostgresql://", r"db\.backends\.postgresql"],
    "Redis": [r"\bimport\s+redis\b", r"\bfrom\s+redis\b", r"redis\.Redis", r"\bioredis\b"],
    "MongoDB": [r"\bpymongo\b", r"\bmongoose\b"],
    "SpringBoot": [r"spring-boot", r"org\.springframework"],
}
# 文档里若出现这些词，源码必须能取证到；否则 = 跨栈虚写（4 套旧文档的返工原因）
DOC_FORBIDDEN = ["Django", "FastAPI", "MySQL", "Redis", "MongoDB", "Spring Boot", "PostgreSQL"]
DOC_TOKEN_TO_STACK = {
    "Django": "Django", "FastAPI": "FastAPI", "MySQL": "MySQL", "Redis": "Redis",
    "MongoDB": "MongoDB", "Spring Boot": "SpringBoot", "PostgreSQL": "PostgreSQL",
}


def detect_stack(source_root):
    """扫描源码目录，返回取证到的技术名集合。"""
    found = set()
    exts = (".py", ".js", ".ts", ".java", ".go", ".kt", ".sql", ".txt", ".toml", ".cfg")
    skip_dirs = {"node_modules", "venv", ".venv", "__pycache__", ".git", "dist", "build",
                 "target", "04-备份", "01-交付件", "02-源件", "03-取证"}
    for dp, dns, fns in os.walk(source_root):
        dns[:] = [d for d in dns if d not in skip_dirs]
        for fn in fns:
            if not fn.lower().endswith(exts):
                continue
            p = os.path.join(dp, fn)
            try:
                if os.path.getsize(p) > 2 * 1024 * 1024:
                    continue
                text = open(p, encoding="utf-8", errors="replace").read()
            except Exception:
                continue
            for tech, pats in STACK_SIGNS.items():
                if tech in found:
                    continue
                for pat in pats:
                    if re.search(pat, text):
                        found.add(tech)
                        break
    return found


NEG_MARKERS = ("不选", "而非", "不是", "不用", "未使用", "不采用", "不依赖", "不基于",
               "放弃", "并非", "不涉及", "无需", "没有使用", "而不是", "替代", "代替",
               "instead of", "rather than",
               # 假设/演进口吻（"再往上走，需要换 PostgreSQL 或 MySQL"）不算宣称当前技术栈
               "再往上", "需要换", "换成", "迁移到", "如果", "未来", "扩展时", "可换",
               "挪到", "迁到", "改用", "引入")


def _positive_mention(text, token):
    """token 在文本中是否存在「非否定/非假设语境」的出现。

    文档里常有「选 Flask 不选 Django」「再往上走可换 MySQL」这类对比或演进说明，
    不能一见到词就判定跨栈虚写。
    """
    start = 0
    while True:
        i = text.find(token, start)
        if i < 0:
            return False
        window = text[max(0, i - 24):i]
        if not any(m in window for m in NEG_MARKERS):
            return True
        start = i + len(token)


def check_stack_consistency(source_root, doc_text=""):
    """文档声明 vs 源码取证：防止文档写了一整套不存在的技术栈。"""
    rows = []
    found = detect_stack(source_root)
    if not found:
        rows.append(("技术栈取证", "源码中未识别到已知技术符号", WARN))
        return rows
    rows.append(("技术栈取证（源码）", "、".join(sorted(found)), PASS))
    if not doc_text:
        return rows
    bad = [t for t in DOC_FORBIDDEN
           if _positive_mention(doc_text, t) and DOC_TOKEN_TO_STACK[t] not in found]
    if bad:
        rows.append(("文档技术栈与源码一致", "文档出现但源码无取证：" + "、".join(bad), FAIL))
    else:
        rows.append(("文档技术栈与源码一致", "无跨栈描述", PASS))
    major = [t for t in ("Flask", "Django", "FastAPI", "SpringBoot") if t in found]
    miss = [t for t in major if t not in doc_text]
    if miss:
        rows.append(("文档提及已取证框架", "未提及：" + "、".join(miss), WARN))
    return rows


def check_profile_form(profile_path, root_dir, found=None, tech_text_override=""):
    """profile.yaml + application_form.json 的交叉校验（日期 / 标签 / 限长 / 一致性）。"""
    rows = []
    try:
        import ruanzhu_profile as RP
        from gen_application_form import ALLOWED_TAGS, FIELDS
    except Exception as e:
        rows.append(("profile 校验", "无法导入脚本：%s" % str(e)[:40], SKIP))
        return rows
    prof = RP.load_profile(profile_path)
    sw = prof.get("software", {})
    dates = prof.get("dates", {})
    tech = prof.get("tech", {})

    cd = (dates.get("completion_date") or "").strip()
    ad = (dates.get("application_date") or "").strip()
    today = __import__("datetime").date.today().isoformat()
    ok_fmt = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", cd))
    rows.append(("完成日期格式（profile）", cd or "缺失", PASS if ok_fmt else FAIL))
    if ok_fmt:
        rows.append(("完成日期 ≤ 今天", cd, PASS if cd <= today else FAIL))
        if ad:
            rows.append(("完成日期 ≤ 申请日", "%s ≤ %s" % (cd, ad), PASS if cd <= ad else FAIL))

    tag = tech.get("tag", "")
    rows.append(("技术特点标签（必选其一）", tag or "缺失",
                 PASS if tag in ALLOWED_TAGS else FAIL))
    tt = tech_text_override or tech.get("text", "") or ""
    n = len(tt)
    rows.append(("技术特点文字栏 ≤ 100 字符", "%d 字符" % n, PASS if n <= 100 else FAIL))

    # application_form.json 存在且与 profile 一致
    form_path = None
    for cand in (os.path.join(root_dir, "01-交付件", "application_form.json"),
                 os.path.join(root_dir, "MD", "application_form.json")):
        if os.path.isfile(cand):
            form_path = cand
            break
    if not form_path:
        rows.append(("application_form.json", "缺失（跑 ruanzhu_profile.py apply 生成）", WARN))
        return rows
    try:
        form = json.load(open(form_path, encoding="utf-8"))
    except Exception as e:
        rows.append(("application_form.json 可解析", str(e)[:40], FAIL))
        return rows
    fsw = form.get("software", {})
    same = (fsw.get("full_name") == sw.get("full_name")
            and fsw.get("version") == sw.get("version"))
    rows.append(("表单↔profile 名称/版本一致", "一致" if same else "不一致",
                 PASS if same else FAIL))
    fdate = form.get("dates", {}).get("completion_date", "")
    rows.append(("表单↔profile 完成日期一致", fdate or "空",
                 PASS if fdate and fdate == cd else FAIL))

    # 50 字字段限长
    over = []
    for f in form.get("fields", []):
        if f.get("key") == "main_features":
            continue
        if not f.get("within_limit", True):
            over.append(f.get("key", "?"))
    rows.append(("表单 50 字字段均在限内", "超限：" + "、".join(over) if over else "全部达标",
                 FAIL if over else PASS))

    # 主要功能 500-1300
    mf = next((f for f in form.get("fields", []) if f.get("key") == "main_features"), None)
    if mf:
        L = len(mf.get("value", ""))
        rows.append(("主要功能 500–1300 字", "%d 字" % L, PASS if 500 <= L <= 1300 else FAIL))
    else:
        rows.append(("主要功能 500–1300 字", "表单缺该字段", FAIL))

    # 合并版 Explanation.txt：应含完成日期、无过时口径；旧的《申请表栏目建议》应已归档
    expl = None
    for cand in (os.path.join(root_dir, "01-交付件", "Explanation.txt"),
                 os.path.join(root_dir, "MD", "Explanation.txt"),
                 os.path.join(root_dir, "Explanation.txt")):
        if os.path.isfile(cand):
            expl = cand
            break
    if expl and cd:
        try:
            body = open(expl, encoding="utf-8", errors="replace").read()
            rows.append(("Explanation 含完成日期", "有" if cd in body else "未见 %s" % cd,
                         PASS if cd in body else WARN))
            stale = "不勾选任何一项" in body
            rows.append(("Explanation 无过时标签口径", "发现「不勾选任何一项」" if stale else "无",
                         WARN if stale else PASS))
            legacy = os.path.join(root_dir, "01-交付件", "申请表栏目建议.txt")
            if os.path.exists(legacy):
                rows.append(("旧《申请表栏目建议》已归档", "仍存在，与 Explanation 双份口径", WARN))
        except Exception:
            pass
    warn_n = len(form.get("warnings") or [])
    if warn_n:
        rows.append(("表单生成告警", "%d 条（见 application_form.json.warnings）" % warn_n, INFO))
    return rows


def check_cover_meta(docx_path, pairs):
    """封面信息块：全称 / 版本号 / 著作权人 / 运行平台 / 运行环境。

    这些字段曾经只在 docx 阶段手插（md 里没有），从 md 重建一次就整块消失，
    而且生成的 docx 与 pdf 都"看着像那么回事"。写成判据才守得住。
    """
    rows = []
    paras = docx_paragraphs(docx_path)
    if not paras:
        rows.append(("封面信息块", "docx 无段落", SKIP))
        return rows
    head = norm("".join(paras[:14]))
    for label, val in pairs:
        ok = label in head and (not val or norm(val) in head)
        rows.append(("封面「%s」" % label, "有" if ok else "缺", PASS if ok else FAIL))
    return rows


def check_images(docx_path, pdf_path, md_path):
    """插图三方对账：md 引用数 / docx 内嵌媒体 / pdf 实绘。

    python-docx 会对同字节图片去重（docx 媒体数可能少于引用数是正常的），
    但 PDF 实绘数少于 md 引用数就一定是图丢了。
    """
    rows = []
    if not md_path or not os.path.exists(md_path):
        rows.append(("插图对账", "无 md，跳过", SKIP))
        return rows
    try:
        md = open(md_path, encoding="utf-8", errors="replace").read()
    except Exception as e:
        rows.append(("插图对账", str(e)[:40], SKIP))
        return rows
    refs = len(re.findall(r"!\[[^\]]*\]\(([^)]+)\)", md))
    media = None
    try:
        with zipfile.ZipFile(docx_path) as z:
            media = len([n for n in z.namelist() if n.startswith("word/media/")])
    except Exception:
        pass
    drawn = None
    try:
        import pymupdf
        count = 0
        with pymupdf.open(pdf_path) as d:
            for p in d:
                # get_image_info 按"绘制次数"返回：同字节图被引用两次会算两次，
                # 正好对上 md 的引用数；unique xref 会把重复引用并掉，导致误报丢图。
                try:
                    count += len(p.get_image_info())
                except Exception:
                    count += len(p.get_images(full=True))
        drawn = count
    except Exception:
        pass

    rows.append(("md 图片引用", "%d 张" % refs, PASS if refs else WARN))
    if media is not None:
        rows.append(("docx 内嵌媒体", "%d 个%s" % (media, "（同字节去重属正常）" if media < refs else ""),
                     PASS if media >= refs else WARN))
    if drawn is not None:
        rows.append(("PDF 实绘插图", "%d 张" % drawn, PASS if drawn >= refs else FAIL))
    return rows


def check_version_consistency(source_root, declared):
    """声明版本号（材料/表单）与构建版本号（package.json）是否一致。"""
    rows = []
    pkg = None
    for cand in ("package.json", os.path.join("packages", "desktop", "package.json")):
        p = os.path.join(source_root, cand)
        if os.path.exists(p):
            pkg = p
            break
    if not pkg:
        rows.append(("版本号一致性", "未找到 package.json", SKIP))
        return rows
    try:
        with open(pkg, encoding="utf-8") as f:
            v = json.load(f).get("version", "")
    except Exception:
        rows.append(("版本号一致性", "package.json 读取失败", SKIP))
        return rows
    want = re.sub(r"^[vV]", "", declared or "")
    ok = bool(v) and v == want
    rows.append(("版本号一致（声明 %s / 构建 %s）" % (declared, v),
                 "一致" if ok else "不一致：对外版本号与构建号需统一，或在材料里写明口径",
                 PASS if ok else WARN))
    return rows


def check_order_audit(order_file, source_root, excludes=()):
    """ORDER 清单 vs 实际产品源文件集。

    显式清单最大的病是漏收：同目录里后加的文件不会被顺手带进来。
    2026-12 实测漏过两次（src/lib 6 个、web UI 5 个），都是人工差集才发现的。
    excludes：有意的例外（如只被开发启动器引用的工具文件），按相对路径整名比对。
    """
    rows = []
    try:
        text = open(order_file, encoding="utf-8", errors="replace").read()
    except Exception as e:
        rows.append(("ORDER 清单可读", str(e)[:40], FAIL))
        return rows
    order = re.findall(r"['\"](packages/[^'\"]+)['\"]", text)
    order_set = set(order)
    if not order_set:
        rows.append(("ORDER 清单", "未解析到 packages/ 条目", WARN))
        return rows

    excl_dirs = {".git", "node_modules", "dist", "build", "release", "vendor",
                 ".pack-src", "out", "coverage"}
    actual = set()
    base = os.path.join(source_root, "packages")
    for dp, dns, fns in os.walk(base):
        dns[:] = [d for d in dns if d not in excl_dirs and not d.startswith("release-")]
        for f in fns:
            if not f.endswith((".ts", ".tsx", ".js", ".mjs", ".cjs", ".css")):
                continue
            rel = os.path.relpath(os.path.join(dp, f), source_root).replace(os.sep, "/")
            if "/test/" in "/" + rel or "/scripts/" in "/" + rel:
                continue
            actual.add(rel)

    planned = set(order_set) | set(excludes or ())
    missing = sorted(actual - planned)
    extra = sorted(order_set - actual)
    rows.append(("ORDER 覆盖产品源文件", "%d 个文件，漏收 %d" % (len(actual), len(missing)),
                 PASS if not missing else FAIL))
    if missing:
        rows.append(("  漏收示例", "、".join(missing[:3]), WARN))
    rows.append(("ORDER 条目都真实存在", "多出 %d 条" % len(extra),
                 PASS if not extra else FAIL))
    if extra:
        rows.append(("  多余示例", "、".join(extra[:3]), WARN))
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
    ap.add_argument("--version", default="V1.0", help="声明版本号（页眉/封面/一致性检查用）")
    ap.add_argument("--owner", default="", help="著作权人（配合 --cover-meta 检查封面信息块）")
    ap.add_argument("--cover-meta", action="store_true",
                    help="检查说明书封面是否写明 全称/版本号/著作权人")
    ap.add_argument("--density-min", type=int, default=50,
                    help="源程序每页最少非空行数（默认 50，低于只告警）")
    ap.add_argument("--source-root", default="",
                    help="项目源码根；给出后追加版本号一致性检查")
    ap.add_argument("--order", default="",
                    help="汇编脚本路径（含 ORDER 清单），配合 --source-root 做漏收审计")
    ap.add_argument("--order-exclude", default="",
                    help="ORDER 审计的例外文件，逗号分隔（相对源码根的路径）")
    ap.add_argument("--tech-terms", default="",
                    help="技术特点里点名的技术实体，逗号分隔；逐个断言出现在交存 60 页内")
    ap.add_argument("--threshold", type=int, default=60, help="源程序页数上限（默认 60）")
    ap.add_argument("--check-order", action="store_true", help="追加顺序校验（function.md 先行）")
    ap.add_argument("--only-contract", action="store_true",
                    help="只查名称/清单/顺序，跳过交付件与 PDF 检查（批量模式快检）")
    ap.add_argument("--quiet", action="store_true", help="只输出结论行")
    ap.add_argument("--profile", default="",
                    help="profile.yaml 路径：自动补名称/版本/著作权人/技术实体，并做档案与表单交叉校验")
    ap.add_argument("--doc-min-pages", type=int, default=60,
                    help="技术文档页数下限（默认 60；传 0 关闭）")
    ap.add_argument("--min-source-pages", type=int, default=0,
                    help="源程序页数下限（默认 0；前后端项目传 60，纯后端传 45）")
    ap.add_argument("--no-stack-check", action="store_true",
                    help="关闭文档技术栈与源码取证的交叉校验")
    args = ap.parse_args()

    if not os.path.isdir(args.dir):
        print("错误：目录不存在 %s" % args.dir, file=sys.stderr)
        return 2
    md_dir, root_dir = find_material_dir(args.dir)

    profile = None
    if args.profile:
        if not os.path.isfile(args.profile):
            print("错误：找不到 profile：%s" % args.profile, file=sys.stderr)
            return 2
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import ruanzhu_profile as _RP
        profile = _RP.load_profile(args.profile)
        if not args.name:
            args.name = profile.get("software", {}).get("full_name", "")
        if not args.owner:
            args.owner = profile.get("software", {}).get("owner", "")
        pv = profile.get("software", {}).get("version", "")
        if pv and args.version == "V1.0":
            args.version = pv
        if not args.tech_terms and profile.get("tech", {}).get("terms_in_source"):
            terms = profile["tech"]["terms_in_source"]
            if isinstance(terms, str):
                terms = [t.strip() for t in terms.split(",") if t.strip()]
            args.tech_terms = ",".join(terms)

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
            rp, _ = check_source_pdf(found["源程序 pdf"], args.threshold, args.min_source_pages)
            rows += rp
        for label in ("技术文档 docx", "源程序 docx"):
            if found.get(label):
                rows += check_header(found[label], name, args.version)
                break
        if found.get("源程序 pdf"):
            rows += check_every_page_header(found["源程序 pdf"], name, args.version)
            try:
                from lint_source_pdf import lint_source_pdf_rows
                rows += lint_source_pdf_rows(found["源程序 pdf"], None, args.density_min)
            except Exception:
                rows += check_page_density(found["源程序 pdf"], args.density_min)
        if found.get("技术文档 pdf"):
            rows += check_every_page_header(found["技术文档 pdf"], name, args.version)
            if args.doc_min_pages:
                rows += check_doc_pages(found["技术文档 pdf"], args.doc_min_pages)
        if args.cover_meta and found.get("技术文档 docx"):
            pairs = [("软件全称", name), ("版本号", args.version)]
            if args.owner:
                pairs.append(("著作权人", args.owner))
            rows += check_cover_meta(found["技术文档 docx"], pairs)
        if (found.get("技术文档 md") and found.get("技术文档 docx")
                and found.get("技术文档 pdf")):
            rows += check_images(found["技术文档 docx"], found["技术文档 pdf"],
                                 found["技术文档 md"])
        if args.source_root:
            rows += check_version_consistency(args.source_root, args.version)
            if not args.no_stack_check:
                doc_text = ""
                if found.get("技术文档 pdf"):
                    pgs = pdf_pages_text(found["技术文档 pdf"])
                    if pgs:
                        doc_text = "".join(pgs)
                elif found.get("技术文档 md"):
                    try:
                        doc_text = open(found["技术文档 md"], encoding="utf-8",
                                        errors="replace").read()
                    except Exception:
                        doc_text = ""
                rows += check_stack_consistency(args.source_root, doc_text)
        if args.order and args.source_root:
            ex = [x.strip() for x in args.order_exclude.split(",") if x.strip()]
            rows += check_order_audit(args.order, args.source_root, ex)
        if found.get("技术文档 docx") and found.get("技术文档 pdf"):
            rows += check_toc(found["技术文档 docx"], found["技术文档 pdf"])
            rows += check_docx_pdf_consistency(found["技术文档 docx"], found["技术文档 pdf"],
                                               name=name, version=args.version)
        if args.tech_terms and found.get("源程序 pdf"):
            terms = [t.strip() for t in args.tech_terms.split(",") if t.strip()]
            rows += check_tech_terms(found["源程序 pdf"], terms)
        if profile:
            rows += check_profile_form(args.profile, root_dir, found)
        if args.check_order:
            rows += check_order(root_dir, md_dir)
        rows += check_manifest(root_dir, md_dir)

    passed = sum(1 for *_, st in rows if st == PASS)
    failed = sum(1 for *_, st in rows if st == FAIL)
    skipped = sum(1 for *_, st in rows if st == SKIP)
    info_n = sum(1 for *_, st in rows if st == INFO)

    if not args.quiet:
        print("材料目录：%s" % os.path.abspath(args.dir))
        print("软件名称：%s" % (name or "(未取到，建议显式 -n)"))
        print()
        print(pad("检查项", 34) + pad("实测", 30) + "判定")
        print("-" * 76)
        for label, val, st in rows:
            mark = {PASS: "✅", FAIL: "❌", WARN: "⚠️", SKIP: "⏭", INFO: "ℹ️"}[st]
            print(pad(label, 34) + pad(val, 30) + mark)
        print()

    verdict = "全部通过" if failed == 0 else "%d 项不通过" % failed
    extra = ""
    if skipped:
        extra += "，%d 项跳过" % skipped
    if info_n:
        extra += "，%d 条提示" % info_n
    print("[交付体检] %s -> %s（%d/%d 通过%s）"
          % (os.path.abspath(args.dir), verdict, passed, len(rows), extra))
    if failed:
        print("提示：FAIL 项不得交付。源程序页数/目录/docx↔pdf 三项属于「不报错但会出事」，"
              "必须逐项清零。")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
