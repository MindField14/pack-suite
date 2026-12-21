#!/usr/bin/env python3
"""Convert plain text (.txt) to .docx with header (software name + page number)."""

import argparse
import os
import re
import sys
import zipfile
from xml.etree.ElementTree import Element, SubElement, tostring

XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

WML = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
RML = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

def make_content_types():
    return (
        XML_DECL + '\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
        '</Types>'
    )

def make_rels():
    return (
        XML_DECL + '\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="word/styles.xml"/>'
        '</Relationships>'
    )

def make_doc_rels():
    return (
        XML_DECL + '\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>'
        '</Relationships>'
    )

STYLES_XML = XML_DECL + '''
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:style w:type="paragraph" w:default="1" w:styleId="Normal">
  <w:name w:val="Normal"/>
  <w:rPr><w:rFonts w:eastAsia="SimSun"/><w:sz w:val="24"/></w:rPr>
</w:style>
<w:style w:type="paragraph" w:styleId="Heading1">
  <w:name w:val="heading 1"/>
  <w:basedOn w:val="Normal"/>
  <w:rPr><w:rFonts w:eastAsia="SimHei"/><w:b/><w:sz w:val="36"/></w:rPr>
</w:style>
<w:style w:type="paragraph" w:styleId="Heading2">
  <w:name w:val="heading 2"/>
  <w:basedOn w:val="Normal"/>
  <w:rPr><w:rFonts w:eastAsia="SimHei"/><w:b/><w:sz w:val="30"/></w:rPr>
</w:style>
<w:style w:type="paragraph" w:styleId="Heading3">
  <w:name w:val="heading 3"/>
  <w:basedOn w:val="Normal"/>
  <w:rPr><w:rFonts w:eastAsia="SimHei"/><w:b/><w:sz w:val="26"/></w:rPr>
</w:style>
<w:style w:type="paragraph" w:styleId="CodeBlock">
  <w:name w:val="Code Block"/>
  <w:basedOn w:val="Normal"/>
  <w:rPr><w:rFonts w:eastAsia="SimSun" w:ascii="Courier New" w:hAnsi="Courier New"/><w:sz w:val="18"/></w:rPr>
</w:style>
<w:style w:type="paragraph" w:styleId="Header">
  <w:name w:val="header"/>
  <w:basedOn w:val="Normal"/>
  <w:pPr>
    <w:tabs>
      <w:tab w:val="center" w:pos="4680"/>
      <w:tab w:val="right" w:pos="9360"/>
    </w:tabs>
    <w:jc w:val="both"/>
  </w:pPr>
  <w:rPr><w:rFonts w:eastAsia="SimSun"/><w:sz w:val="18"/></w:rPr>
</w:style>
</w:styles>'''

def make_header_xml(software_name, software_version="V1.0"):
    return (
        XML_DECL + '\n'
        '<w:hdr xmlns:wpc="http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas" '
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
        'xmlns:o="urn:schemas-microsoft-com:office:office" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
        'xmlns:v="urn:schemas-microsoft-com:vml" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:w10="urn:schemas-microsoft-com:office:word" '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:wpg="http://schemas.microsoft.com/office/word/2010/wordprocessingGroup" '
        'xmlns:wpi="http://schemas.microsoft.com/office/word/2010/wordprocessingInk" '
        'xmlns:wne="http://schemas.microsoft.com/office/word/2006/wordml" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        '<w:p>'
        '<w:pPr>'
        '<w:pStyle w:val="Header"/>'
        '<w:tabs>'
        '<w:tab w:val="center" w:pos="4680"/>'
        '<w:tab w:val="right" w:pos="9360"/>'
        '</w:tabs>'
        '<w:jc w:val="both"/>'
        '</w:pPr>'
        '<w:r>'
        '<w:rPr>'
        '<w:rFonts w:eastAsia="SimSun"/>'
        '<w:sz w:val="18"/>'
        '</w:rPr>'
        f'<w:t xml:space="preserve">{software_name} {software_version}</w:t>'
        '</w:r>'
        '<w:r>'
        '<w:rPr>'
        '<w:rFonts w:eastAsia="SimSun"/>'
        '<w:sz w:val="18"/>'
        '</w:rPr>'
        '<w:tab/>'
        '</w:r>'
        '<w:r>'
        '<w:rPr>'
        '<w:rFonts w:eastAsia="SimSun"/>'
        '<w:sz w:val="18"/>'
        '</w:rPr>'
        '<w:tab/>'
        '</w:r>'
        '<w:r>'
        '<w:rPr>'
        '<w:rFonts w:eastAsia="SimSun"/>'
        '<w:sz w:val="18"/>'
        '</w:rPr>'
        '<w:fldChar w:fldCharType="begin"/>'
        '</w:r>'
        '<w:r>'
        '<w:rPr>'
        '<w:rFonts w:eastAsia="SimSun"/>'
        '<w:sz w:val="18"/>'
        '</w:rPr>'
        '<w:instrText xml:space="preserve">PAGE</w:instrText>'
        '</w:r>'
        '<w:r>'
        '<w:rPr>'
        '<w:rFonts w:eastAsia="SimSun"/>'
        '<w:sz w:val="18"/>'
        '</w:rPr>'
        '<w:fldChar w:fldCharType="end"/>'
        '</w:r>'
        '</w:p>'
        '</w:hdr>'
    )

def wml_elem(tag):
    return Element(f"{{{WML}}}{tag}")

def body():
    return wml_elem("body")

def estimate_pages(lines, lines_per_page=58):
    return (len(lines) + lines_per_page - 1) // lines_per_page

def find_module_boundary(lines, max_lines):
    if max_lines >= len(lines):
        return len(lines)
    
    for i in range(max_lines, max(0, max_lines - 100), -1):
        line = lines[i].strip()
        if not line:
            continue
        if line.startswith('def ') or line.startswith('class '):
            return i
        if line.startswith('import ') or line.startswith('from '):
            continue
        if line.startswith('#') or line.startswith('//'):
            continue
        if line.startswith('@'):
            continue
        if line == '' and i > 0 and lines[i-1].strip() == '':
            continue
    
    for i in range(max_lines, max(0, max_lines - 50), -1):
        line = lines[i].strip()
        if not line:
            return i + 1
    
    return max_lines

# 内部工作笔记：H1 往往写的是「××盘点 / 源码逐字核对」这类标题，不是软件名，
# 绝不能拿来当页眉。自动探测时一律跳过。
_INTERNAL_MD_HINTS = ("盘点", "逐字核对", "清单", "索引", "inventory", "工作记录", "替换段落")


def _name_from_docx_header(docx_path):
    """从已生成的技术文档 docx 页眉里取软件名（最权威的现成来源）。

    页眉形如 `<软件名> V1.0` + 右对齐 PAGE 域，域结果会被一起提取出来，
    因此按 " V1.0" 切掉尾巴。
    """
    import zipfile
    if not os.path.exists(docx_path):
        return None
    try:
        with zipfile.ZipFile(docx_path) as z:
            for n in z.namelist():
                if re.match(r"word/header\d*\.xml$", n):
                    d = z.read(n).decode("utf-8", "replace")
                    joined = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", d))
                    m = re.match(r"^(.*?)\s*V1\.0", joined)
                    if m and m.group(1).strip():
                        return m.group(1).strip()
    except Exception:
        return None
    return None


def extract_software_name_from_md(md_path):
    if not os.path.exists(md_path):
        return None
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()
    for line in content.split("\n"):
        if line.startswith("# "):
            name = line[2:].strip()
            # 交替剥壳：书名号/引号与文档类别后缀可能层层相套，
            # 如「《Verid数模流水线工作台软件》软件说明书」——只剥一轮会漏掉书名号。
            quotes = (("《", "》"), ("「", "」"), ("“", "”"), ('"', '"'), ("'", "'"))
            suffixes = ("使用说明书", "使用手册", "操作手册", "软件说明书",
                        "说明书", "技术文档", "用户手册")
            changed = True
            while changed:
                changed = False
                for lq, rq in quotes:
                    if len(name) > 1 and name.startswith(lq) and name.endswith(rq):
                        name = name[1:-1].strip()
                        changed = True
                        break
                if changed:
                    continue
                for suffix in suffixes:
                    if name.endswith(suffix):
                        name = name[:-len(suffix)].strip()
                        changed = True
                        break
            return name or None
    return None


def find_software_name(input_path):
    """推导页眉里的软件名称。

    ⚠️ 顺序是有讲究的：输入目录里往往同时躺着技术文档、源码盘点、名称说明等
    多份 .md。**早期版本直接遍历 *.md 取第一个一级标题**，结果抓到了
    `inventory.md` 的「Verid 桌面端模块盘点（源码逐字核对）」，
    页眉就带上了盘点标题这种非软件名。故收紧为四层：

      1. 已成稿的 `technical-documentation.docx` 页眉（最权威）；
      2. 大小写不敏感地找 technical-documentation.md 的一级标题；
      3. 其他 .md，但**跳过内部工作笔记**（盘点 / 逐字核对 / 清单 / 索引 …），
         按文件名排序保证结果稳定，不随 os.listdir 抖动；
      4. 兜底「软件」。

    仍建议调用方显式传 --name，自动探测只作兜底。
    """
    input_dir = os.path.dirname(os.path.abspath(input_path))

    for docx_name in ("technical-documentation.docx", "Technical-documentation.docx"):
        name = _name_from_docx_header(os.path.join(input_dir, docx_name))
        if name:
            return name

    entries = sorted(os.listdir(input_dir))
    lowered = {e.lower(): e for e in entries}

    candidates = []
    for canonical in ("technical-documentation.md", "technical-document.md"):
        if canonical in lowered:
            candidates.append(lowered[canonical])
    for e in entries:
        if e.endswith(".md") and e not in candidates and (
                "technical" in e.lower() or "技术文档" in e):
            candidates.append(e)
    for e in entries:
        if (e.endswith(".md") and e not in candidates
                and not any(h in e for h in _INTERNAL_MD_HINTS)):
            candidates.append(e)

    for name_md in candidates:
        name = extract_software_name_from_md(os.path.join(input_dir, name_md))
        # 内部工作笔记的 H1 即便是候选也要丢弃
        if name and any(h in name for h in _INTERNAL_MD_HINTS):
            continue
        if name:
            return name

    return "软件"

def convert_text(input_path, output_path, software_name=None, max_pages=0,
                 strip_blank=False, software_version="V1.0"):
    if not software_name:
        software_name = find_software_name(input_path)
        print(f"[INFO] 页眉软件名自动探测为「{software_name} {software_version}」"
              f"（若不对请显式传 --name）")
    else:
        print(f"[INFO] 页眉软件名 = {software_name} {software_version}")

    with open(input_path, "r", encoding="utf-8") as f:
        content = f.read()

    lines = content.split("\n")

    # 软著源程序文档惯例：正文须连续、不得留空行（空行既不算行数也浪费版面）。
    # 这里默认不擅自改动输入，但会大声提示，避免"悄悄带空行交上去"。
    blank_idx = [i for i, ln in enumerate(lines) if ln.strip() == ""]
    if blank_idx:
        if strip_blank:
            lines = [ln for ln in lines if ln.strip() != ""]
            print(f"[INFO] 已删除空行 {len(blank_idx)} 行"
                  f"（{len(blank_idx) + len(lines)} -> {len(lines)} 行）")
        else:
            print(f"[WARN] 检出 {len(blank_idx)} 个空行（占 "
                  f"{100 * len(blank_idx) / max(1, len(lines)):.1f}%）。"
                  f"软著源程序文档通常要求**不得有空行**，加 --strip-blank 即可删除。")
    
    if max_pages > 0:
        total_pages = estimate_pages(lines)
        if total_pages > max_pages:
            lines_per_page = 58
            max_lines = max_pages * lines_per_page
            cut_point = find_module_boundary(lines, max_lines)
            lines = lines[:cut_point]
            print(f"[INFO] 内容超过{max_pages}页，已截断至{cut_point}行（约{max_pages}页）")

    b = body()
    for line in lines:
        para = SubElement(b, f"{{{WML}}}p")
        pPr = SubElement(para, f"{{{WML}}}pPr")
        spacing = SubElement(pPr, f"{{{WML}}}spacing")
        spacing.set(f"{{{WML}}}line", "240")
        spacing.set(f"{{{WML}}}lineRule", "auto")
        spacing.set(f"{{{WML}}}before", "0")
        spacing.set(f"{{{WML}}}after", "0")
        run = SubElement(para, f"{{{WML}}}r")
        rpr = SubElement(run, f"{{{WML}}}rPr")
        rFonts = SubElement(rpr, f"{{{WML}}}rFonts")
        rFonts.set(f"{{{WML}}}eastAsia", "SimSun")
        rFonts.set(f"{{{WML}}}ascii", "Courier New")
        rFonts.set(f"{{{WML}}}hAnsi", "Courier New")
        sz = SubElement(rpr, f"{{{WML}}}sz")
        sz.set(f"{{{WML}}}val", "16")
        t = SubElement(run, f"{{{WML}}}t")
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        t.text = line

    doc = wml_elem("document")
    doc.append(b)
    
    sectPr = SubElement(b, f"{{{WML}}}sectPr")
    
    pgMar = SubElement(sectPr, f"{{{WML}}}pgMar")
    pgMar.set(f"{{{WML}}}top", "1440")
    pgMar.set(f"{{{WML}}}right", "1800")
    pgMar.set(f"{{{WML}}}bottom", "1440")
    pgMar.set(f"{{{WML}}}left", "1800")
    pgMar.set(f"{{{WML}}}header", "851")
    pgMar.set(f"{{{WML}}}footer", "992")
    pgMar.set(f"{{{WML}}}gutter", "0")
    
    pgSz = SubElement(sectPr, f"{{{WML}}}pgSz")
    pgSz.set(f"{{{WML}}}w", "11906")
    pgSz.set(f"{{{WML}}}h", "16838")
    
    headerRef = SubElement(sectPr, f"{{{WML}}}headerReference")
    headerRef.set(f"{{{WML}}}type", "default")
    headerRef.set(f"{{{RML}}}id", "rId3")
    
    doc_xml = (
        XML_DECL + '\n' +
        tostring(doc, encoding="unicode")
        .replace("<ns0:document", '<w:document xmlns:wpc="http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:w10="urn:schemas-microsoft-com:office:word" xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:wpg="http://schemas.microsoft.com/office/word/2010/wordprocessingGroup" xmlns:wpi="http://schemas.microsoft.com/office/word/2010/wordprocessingInk" xmlns:wne="http://schemas.microsoft.com/office/word/2006/wordml" xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"')
        .replace("ns0:", "w:")
        .replace("ns1:", "r:")
    )

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", make_content_types())
        zf.writestr("_rels/.rels", make_rels())
        zf.writestr("word/document.xml", doc_xml)
        zf.writestr("word/styles.xml", STYLES_XML)
        zf.writestr("word/_rels/document.xml.rels", make_doc_rels())
        zf.writestr("word/header1.xml", make_header_xml(software_name, software_version))
    print(f"[OK] {output_path}")

def main():
    parser = argparse.ArgumentParser(description="Convert text file to DOCX with header")
    parser.add_argument("input", help="Input .txt file path")
    parser.add_argument("--output", "-o", help="Output .docx file path")
    parser.add_argument("--name", "-n", help="Software name for header")
    parser.add_argument("--max-pages", "-m", type=int, default=0, help="Maximum pages (0 = no limit, default: 0)")
    parser.add_argument("--version", "-V", default="V1.0", help="Software version for header, e.g. V1.1")
    parser.add_argument("--strip-blank", action="store_true",
                        help="删除所有空行（软著源程序文档惯例：正文不得有空行）")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: {args.input} not found", file=sys.stderr)
        sys.exit(1)

    ext = os.path.splitext(args.input)[1].lower()
    if ext != ".txt":
        print(f"Error: input must be .txt file, got {ext}", file=sys.stderr)
        sys.exit(1)

    output = args.output or os.path.splitext(args.input)[0] + ".docx"
    convert_text(args.input, output, args.name, args.max_pages, args.strip_blank, args.version)

if __name__ == "__main__":
    main()