# -*- coding: utf-8 -*-
"""回归测试：源程序文档"不得有空行"这条硬规则。

2026-10-07 实测背景：
  Verid 交存稿（19,150 行）里带了 1,250 个空行，占 6.5%，转成 PDF 后每隔几行就是一段空白。
  两处修：
    1. `remove_empty_lines.py` 旧实现用 `rstrip("\\n\\r")` 判空，"   " 这类
       **只含空格/Tab 的伪空行**会被漏掉；
    2. `convert_txt_to_docx.py` 之前对输入里的空行完全无感，静默照抄成空段落。

跑法：
    python scripts/tests/test_strip_blank_lines.py
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import convert_txt_to_docx as C  # noqa: E402
import remove_empty_lines as R  # noqa: E402

SAMPLE = (
    "const a = 1;\n"
    "\n"                 # 真空行
    "const b = 2;\n"
    "   \n"              # 伪空行（只含空格）
    "\t\n"               # 伪空行（只含 Tab）
    "const c = 3;\n"
    "\n"
    "\n"                 # 连续空行
    "const d = 4;\n"
)


def test_remove_all():
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in.txt")
        out = os.path.join(d, "out.txt")
        with open(src, "w", encoding="utf-8") as f:
            f.write(SAMPLE)
        R.remove_empty_lines(src, out, remove_all=True)
        text = open(out, encoding="utf-8").read()
        lines = text.split("\n")
        blanks = [i for i, l in enumerate(lines) if l.strip() == ""]
        assert lines[:4] == ["const a = 1;", "const b = 2;", "const c = 3;", "const d = 4;"], lines[:5]
        # 只允许结尾那一个换行制造的空串
        assert blanks in ([4],), f"残留空行 {blanks}"
    print("  [PASS] remove_empty_lines --all：真空行与伪空行一并删除")


def test_collapse():
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in.txt")
        out = os.path.join(d, "out.txt")
        with open(src, "w", encoding="utf-8") as f:
            f.write(SAMPLE)
        R.remove_empty_lines(src, out, remove_all=False)
        lines = open(out, encoding="utf-8").read().split("\n")
        # 末尾那个空串是文件结尾换行造成的，不是空行
        body = lines[:-1] if lines and lines[-1] == "" else lines
        blanks = [i for i, l in enumerate(body) if l.strip() == ""]
        # 三处空行区间（含伪空行）应各留 1 行：位置 1、3、5
        assert blanks == [1, 3, 5], f"空行未合并干净: {blanks}"
        assert body[0].strip() != "" and body[-1].strip() != "", "首尾不应残留空行"
    print("  [PASS] remove_empty_lines（默认）：连续空行合并为一行，首尾不残留")


def test_strip_blank_in_docx():
    """--strip-blank / strip_blank=True 时，docx 里不应出现空段落。"""
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in.txt")
        out = os.path.join(d, "out.docx")
        with open(src, "w", encoding="utf-8") as f:
            f.write(SAMPLE + SAMPLE)  # 保证够"页"
        C.convert_text(src, out, software_name="测试软件", strip_blank=True)
        import zipfile
        xml = zipfile.ZipFile(out).read("word/document.xml").decode("utf-8")
        paras = re.findall(r"<w:p\b.*?</w:p>|<w:p\b[^>]*/>", xml, re.S)
        empty = [p for p in paras if not re.search(r"<w:t[^>]*>[^<]", p)]
        assert empty == [], f"docx 里仍有 {len(empty)} 个空段落"
        assert len(paras) == 8, f"段落数应为 8（两段样例各 4 行），实为 {len(paras)}"
    print("  [PASS] convert_txt_to_docx --strip-blank：产出 docx 无空段落")


def test_warn_when_blank_present():
    """不加 --strip-blank 时必须出声告警，不能静默带空行交上去。"""
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in.txt")
        out = os.path.join(d, "out.docx")
        with open(src, "w", encoding="utf-8") as f:
            f.write(SAMPLE)
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            C.convert_text(src, out, software_name="测试软件", strip_blank=False)
        log = buf.getvalue()
        assert "[WARN]" in log and "空行" in log, log
    print("  [PASS] 未加 --strip-blank 时输出 [WARN] 空行告警")


if __name__ == "__main__":
    print("跑：源程序文档空行规则回归测试")
    test_remove_all()
    test_collapse()
    test_strip_blank_in_docx()
    test_warn_when_blank_present()
    print("全部通过")
