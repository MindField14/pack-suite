#!/usr/bin/env python3
"""docx → PDF（LibreOffice），可选"截断前 N 页"。

⚠️ 交付请用 source_to_pdf.py，不要用本脚本裁剪源程序文档。
   软著 60 页规则是「前 30 页 + 后 30 页」，本脚本的 --max-pages 是「只留前 N 页」，
   取前 60 页会把结尾的 main()／启动脚本／授权链整段丢掉（补正高发点）。

本脚本现在的定位：
  1) 把任意 docx 转 PDF（不裁剪，--max-pages 默认 0）；
  2) 传给 --max-pages 时按"前 N 页"裁剪，仅用于调试/预览，并会打印醒目警告；
  3) 裁剪依赖 python-docx，缺依赖时不再静默转全文（旧行为会产出几百页交存稿），
     而是直接失败；确需转全文请显式加 --allow-no-truncate。
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile


# A4（210×297mm）节属性：pgSz/pgMar 齐备，LibreOffice 与 Word 均认。
_A4_SECTPR = (
    '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
    '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
    'w:header="851" w:footer="992" w:gutter="0"/>'
    '<w:cols w:space="425"/><w:docGrid w:type="lines" w:linePitch="312"/></w:sectPr>'
)

# 兜底样式：部分生成器给出的 styles.xml 是空壳（只有根节点），
# Word 会回落到不可控默认字体，这里补一套标准 docDefaults。
_DOC_DEFAULTS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    '<w:docDefaults><w:rPrDefault><w:rPr>'
    '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" '
    'w:eastAsia="\u5b8b\u4f53" w:cs="Times New Roman"/>'
    '<w:sz w:val="24"/><w:szCs w:val="24"/>'
    '</w:rPr></w:rPrDefault>'
    '<w:pPrDefault><w:pPr><w:spacing w:line="360" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
    '</w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
    '<w:name w:val="Normal"/><w:qFormat/></w:style>'
    '</w:styles>'
)


def _rewrite_zip(src, replacements):
    """按原条目顺序重写 zip，替换其中若干条目内容。"""
    tmp = src + ".repairtmp"
    with zipfile.ZipFile(src) as zin:
        items = [(i, zin.read(i.filename)) for i in zin.infolist()]
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for info, data in items:
            if info.filename in replacements:
                data = replacements[info.filename]
            zout.writestr(info, data)
    try:
        os.replace(tmp, src)
    except PermissionError:
        # 目标被索引器/杀软短暂占用时，rename 会失败，退化为覆盖写入。
        shutil.copyfile(tmp, src)
        os.remove(tmp)


def _normalize_zip_separators(path):
    """把 ZIP 条目名里的反斜杠换成正斜杠（等长原地改写）。

    OPC（ISO/IEC 29500-2）要求包内部件名使用 `/` 分隔，**不允许 `\\`**。
    实测：某些编辑器 SDK 写 docx 时，目录条目会写成 `word\\theme/`、`word\\_rels/`
    （本地头 + 中央目录各一处），其余条目正常。这种包在 zipfile / python-docx
    下看起来完全正常，但 LibreOffice 一律报
    `Error: source file could not be loaded`，且 stderr 里还会夹一句无害的
    `Could not find platform independent libraries <prefix>`，极易把排查带偏。

    字节级验证：把原文件原样复制一份仍拒载；只做上述 4 处反斜杠→正斜杠的
    等长替换（其余字节分毫不动、所有偏移量保持不变）即恢复正常。

    写法上按 ZIP 结构顺序遍历（本地头链 + 中央目录链），而不是全文搜索
    `PK\x03\x04`——后者会在 deflate 压缩数据里产生误命中。
    """
    data = bytearray(open(path, "rb").read())
    fixed = 0

    def _fix_name(off, name_len):
        """把 [off, off+name_len) 区间的反斜杠换成正斜杠。"""
        nonlocal fixed
        n = 0
        for i in range(off, off + name_len):
            if data[i] == 0x5C:  # '\\'
                data[i] = 0x2F  # '/'
                n += 1
        fixed += n

    # 1) 本地文件头链：从偏移 0 起逐条走，遇到非本地头签名即停。
    pos = 0
    while pos + 30 <= len(data) and data[pos:pos + 4] == b"PK\x03\x04":
        name_len = int.from_bytes(data[pos + 26:pos + 28], "little")
        extra_len = int.from_bytes(data[pos + 28:pos + 30], "little")
        comp_size = int.from_bytes(data[pos + 18:pos + 22], "little")
        _fix_name(pos + 30, name_len)
        nxt = pos + 30 + name_len + extra_len + comp_size
        if nxt <= pos:  # 防御：避免死循环
            break
        pos = nxt

    # 2) 中央目录链：从 EOCD 记录的起始偏移开始逐条走。
    eocd = data.rfind(b"PK\x05\x06")
    if eocd >= 0:
        cd_off = int.from_bytes(data[eocd + 16:eocd + 20], "little")
        cd_end = int.from_bytes(data[eocd + 12:eocd + 16], "little") + cd_off
        p = cd_off
        while p + 46 <= cd_end and data[p:p + 4] == b"PK\x01\x02":
            name_len = int.from_bytes(data[p + 28:p + 30], "little")
            extra_len = int.from_bytes(data[p + 30:p + 32], "little")
            cmt_len = int.from_bytes(data[p + 32:p + 34], "little")
            _fix_name(p + 46, name_len)
            p += 46 + name_len + extra_len + cmt_len

    if fixed:
        tmp = path + ".repapertmp"
        with open(tmp, "wb") as f:
            f.write(bytes(data))
        try:
            os.replace(tmp, path)
        except PermissionError:
            # 目标被索引器/杀软短暂占用时 rename 会失败，退化为覆盖写入。
            shutil.copyfile(tmp, path)
            os.remove(tmp)
    return fixed


def repair_docx(input_docx):
    """就地修复会让 LibreOffice 拒载的 docx 包结构。

    主症状：`soffice --convert-to pdf` 报 `Error: source file could not be loaded`，
    而同一个 soffice 转其它 docx 完全正常。根因见 `_normalize_zip_separators`
    ——包内目录条目用了 Windows 反斜杠。

    同时做两处 OOXML 卫生修复（不是拒载原因，但确实是非法/退化结构，
    Word 侧可能报错或回落成不可控默认字体）：
      * 正文尾部空 `<w:sectPr/>`（无 w:pgSz / w:pgMar）→ 补成 A4；
      * `styles.xml` 只剩空根节点 → 补一套标准 docDefaults。

    幂等：已合规的文件不会被改动。
    """
    changed = []
    try:
        n = _normalize_zip_separators(input_docx)
        if n:
            changed.append("ZIP 条目名反斜杠→正斜杠 %d 处" % n)

        replacements = {}
        with zipfile.ZipFile(input_docx) as z:
            names = set(z.namelist())
            if "word/document.xml" not in names:
                return bool(changed)
            doc = z.read("word/document.xml").decode("utf-8", "replace")
            styles = (z.read("word/styles.xml").decode("utf-8", "replace")
                      if "word/styles.xml" in names else "")

        if "<w:sectPr/>" in doc:
            doc = doc.replace("<w:sectPr/>", _A4_SECTPR)
            replacements["word/document.xml"] = doc.encode("utf-8")
            changed.append("补全 A4 节属性")
        elif "<w:sectPr>" in doc and "w:pgSz" not in doc:
            doc = re.sub(r"<w:sectPr>", _A4_SECTPR[:-len("</w:sectPr>")], doc, count=1)
            replacements["word/document.xml"] = doc.encode("utf-8")
            changed.append("补全 A4 节属性")

        if "word/styles.xml" in names and "docDefaults" not in styles and len(styles) < 400:
            replacements["word/styles.xml"] = _DOC_DEFAULTS.encode("utf-8")
            changed.append("补全 docDefaults")

        if replacements:
            _rewrite_zip(input_docx, replacements)

        if changed:
            print("[FIX] docx 包结构修复：" + "；".join(changed))
        return bool(changed)
    except Exception as e:  # 修复失败不应阻断转换
        print(f"[WARN] docx 结构检查/修复失败：{e}")
        return False


def find_libreoffice():
    """跨平台定位 LibreOffice 可执行文件。

    顺序：SOFFICE / LIBREOFFICE 环境变量 → 各平台常见安装路径 → PATH 查找。
    用 shutil.which 而非 which/where 子进程：三平台行为一致，不依赖 shell，
    也不会在中文系统上因 GBK 输出抛 UnicodeDecodeError。
    """
    candidates = []
    env = os.environ.get("SOFFICE") or os.environ.get("LIBREOFFICE")
    if env:
        candidates.append(env)

    if sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            if base:
                candidates.append(os.path.join(base, "LibreOffice", "program", "soffice.exe"))
    elif sys.platform == "darwin":
        candidates += [
            "/Applications/LibreOffice.app/Contents/MacOS/soffice",
            os.path.expanduser("~/Applications/LibreOffice.app/Contents/MacOS/soffice"),
        ]
    else:
        candidates += [
            "/usr/bin/soffice",
            "/usr/local/bin/soffice",
            "/usr/bin/libreoffice",
            "/usr/local/bin/libreoffice",
            "/snap/bin/libreoffice",
            "/usr/lib/libreoffice/program/soffice",
            "/opt/libreoffice/program/soffice",
            "/var/lib/flatpak/exports/bin/org.libreoffice.LibreOffice",
        ]

    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            candidates.append(found)

    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def truncate_docx_to_pages(input_docx, output_docx, max_pages=60):
    """Truncate DOCX to specified number of pages using python-docx."""
    try:
        from docx import Document
        from docx.shared import Pt
        import copy
    except ImportError:
        print("Error: python-docx not installed. Run: pip install python-docx", file=sys.stderr)
        return False

    try:
        doc = Document(input_docx)

        lines_per_page = 58
        max_lines = max_pages * lines_per_page

        body = doc.element.body
        all_elements = list(body)

        sect_pr = None
        if all_elements and all_elements[-1].tag.endswith('}sectPr'):
            sect_pr = all_elements[-1]
            all_elements = all_elements[:-1]

        total_elements = len(all_elements)

        if total_elements <= max_lines:
            print(f"[INFO] Document has {total_elements} elements, no truncation needed")
            return True

        keep_elements = all_elements[:max_lines]

        for elem in all_elements:
            body.remove(elem)

        for elem in keep_elements:
            body.append(elem)

        if sect_pr is not None:
            body.append(sect_pr)

        doc.save(output_docx)
        print(f"[OK] Truncated to {max_pages} pages: {output_docx}")
        return True

    except Exception as e:
        print(f"Error truncating DOCX: {e}", file=sys.stderr)
        return False


def convert_docx_to_pdf(input_docx, output_pdf, max_pages=0, allow_no_truncate=False):
    """Convert DOCX to PDF. max_pages>0 时只保留前 max_pages 页（仅调试用）。"""
    if not os.path.exists(input_docx):
        print(f"Error: {input_docx} not found", file=sys.stderr)
        sys.exit(1)

    abs_input = os.path.abspath(input_docx)
    abs_output = os.path.abspath(output_pdf)

    # 先修 OOXML：编辑器 SDK 产出的 docx 常带空 <w:sectPr/>，LibreOffice 直接拒载。
    repair_docx(abs_input)

    temp_docx = None
    if max_pages > 0:
        print("[WARN] --max-pages 是「只留前 %d 页」，不是软著 60 页规则（前 30 + 后 30）。"
              "交付材料请改用 source_to_pdf.py。" % max_pages, file=sys.stderr)
        temp_docx = os.path.splitext(abs_input)[0] + "_truncated.docx"
        if not truncate_docx_to_pages(abs_input, temp_docx, max_pages):
            # 旧行为：只打一行 WARN 就转全文 —— 交付场景下等于静默产出不合规材料
            if not allow_no_truncate:
                print("Error: 截断失败（多为缺少 python-docx，或 docx 结构异常）。"
                      "已中止，避免转出未裁剪的全文。\n"
                      "  修法 A：pip install python-docx 后重跑；\n"
                      "  修法 B：改用 source_to_pdf.py（PDF 层裁剪，只依赖 PyMuPDF/pypdf）；\n"
                      "  仅调试想强转全文时加 --allow-no-truncate。", file=sys.stderr)
                sys.exit(2)
            print("[WARN] 截断失败，按 --allow-no-truncate 转全文（交付前请人工确认页数）",
                  file=sys.stderr)
            temp_docx = None

    # 修复：truncate 可能返回 True 但未实际创建截断文件（元素数不足时不写文件）
    source_docx = temp_docx if (temp_docx and os.path.exists(temp_docx)) else abs_input

    lo_path = find_libreoffice()
    if not lo_path:
        print("Error: LibreOffice not found. Install LibreOffice from https://www.libreoffice.org/", file=sys.stderr)
        sys.exit(1)

    output_dir = os.path.dirname(abs_output)

    try:
        print(f"[INFO] Converting DOCX to PDF using LibreOffice...")

        clean_env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PYTHONSTARTUP", "PYTHONUSERBASE")}
        result = subprocess.run(
            [lo_path, "--headless", "--convert-to", "pdf", "--outdir", output_dir, source_docx],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            env=clean_env
        )

        if result.returncode != 0:
            print(f"LibreOffice error: {result.stderr}", file=sys.stderr)
            sys.exit(1)

        generated_pdf = os.path.join(output_dir, os.path.splitext(os.path.basename(source_docx))[0] + ".pdf")

        if os.path.exists(generated_pdf) and generated_pdf != abs_output:
            if os.path.exists(abs_output):
                os.remove(abs_output)
            os.rename(generated_pdf, abs_output)

        if os.path.exists(abs_output):
            print(f"[OK] PDF generated: {abs_output}")
        else:
            print("Error: PDF file not generated", file=sys.stderr)
            sys.exit(1)

    except subprocess.TimeoutExpired:
        print("Error: LibreOffice conversion timed out", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if temp_docx and os.path.exists(temp_docx):
            os.remove(temp_docx)


def main():
    parser = argparse.ArgumentParser(
        description="docx → PDF（LibreOffice）。交付裁剪请用 source_to_pdf.py，本脚本的 "
                    "--max-pages 只取前 N 页，仅调试用")
    parser.add_argument("input", help="Input .docx file path")
    parser.add_argument("--output", "-o", help="Output .pdf file path (default: same name as input)")
    parser.add_argument("--max-pages", "-m", type=int, default=0,
                        help="只保留前 N 页（调试用；0 = 不裁剪，默认 0）。"
                             "软著 60 页规则请用 source_to_pdf.py")
    parser.add_argument("--allow-no-truncate", action="store_true",
                        help="截断失败时仍转全文（默认失败退出，避免静默产出不合规材料）")
    args = parser.parse_args()

    if not args.input.lower().endswith(".docx"):
        print("Error: input must be .docx file", file=sys.stderr)
        sys.exit(1)

    output = args.output or os.path.splitext(args.input)[0] + ".pdf"
    convert_docx_to_pdf(args.input, output, args.max_pages, args.allow_no_truncate)


if __name__ == "__main__":
    main()
