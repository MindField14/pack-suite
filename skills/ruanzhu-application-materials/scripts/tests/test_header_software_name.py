"""回归测试：页眉软件名的自动探测不能抓错源。

真实踩坑：软著材料目录里同时躺着 technical-documentation.md（正文从 `## 一、` 起，
**没有一级标题**）与 inventory.md（H1 = 「Verid 桌面端模块盘点（源码逐字核对）」）。
旧版 `find_software_name()` 直接遍历 *.md 取第一个一级标题，于是页眉被写成
「Verid 桌面端模块盘点（源码逐字核对） V1.0」——把内部工作笔记的标题当成了软件名。

本测试锁死修正后的优先级：
  1. 已生成的技术文档 docx 页眉；
  2. technical-documentation.md 的 H1；
  3. 其余 md（必须跳过内部工作笔记）；
  4. 兜底「软件」。

用法：
    python scripts/tests/test_header_software_name.py
"""
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import convert_txt_to_docx as C  # noqa: E402

HEADER_XML = (
    "<?xml version='1.0' encoding='UTF-8' standalone='yes'?>"
    '<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    "<w:p><w:r><w:t>{name} V1.0</w:t></w:r>"
    "<w:r><w:fldChar w:fldCharType=\"begin\"/></w:r>"
    "<w:r><w:instrText xml:space=\"preserve\"> PAGE </w:instrText></w:r>"
    "<w:r><w:fldChar w:fldCharType=\"separate\"/></w:r>"
    "<w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType=\"end\"/></w:r>"
    "</w:p></w:hdr>"
)


def _make_docx(path, name):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/header1.xml", HEADER_XML.format(name=name))


def main():
    work = tempfile.mkdtemp(prefix="header_name_test_")
    try:
        src = os.path.join(work, "source-code.txt")
        open(src, "w", encoding="utf-8").write("line\n")

        # 场景 1：只有一堆 md，其中 inventory.md 的一级标题像盘点标题
        open(os.path.join(work, "inventory.md"), "w", encoding="utf-8").write(
            "# Verid 桌面端模块盘点（源码逐字核对）\n")
        open(os.path.join(work, "technical-documentation.md"), "w", encoding="utf-8").write(
            "## 一、功能模块\n\n### 1.1 软件概貌\n")
        name = C.find_software_name(src)
        assert name == "软件", "无权威来源时应兜底为「软件」，实际为 %r" % name
        print("[1/3] 只有盘点 md + 无 H1 的技术文档 -> 兜底「软件」 ✓")

        # 场景 2：技术文档有 H1，应当优先于盘点 md
        open(os.path.join(work, "technical-documentation.md"), "w", encoding="utf-8").write(
            "# 《Verid数模流水线工作台软件》软件说明书\n")
        name = C.find_software_name(src)
        assert name == "Verid数模流水线工作台软件", "实际为 %r" % name
        print("[2/3] 技术文档 H1 优先于盘点 md，且剥掉书名号与「软件说明书」 ✓")

        # 场景 3：已生成的技术文档 docx 页眉优先级最高
        _make_docx(os.path.join(work, "technical-documentation.docx"),
                   "Verid数模流水线工作台软件")
        open(os.path.join(work, "technical-documentation.md"), "w", encoding="utf-8").write(
            "# 随便别的名字\n")
        name = C.find_software_name(src)
        assert name == "Verid数模流水线工作台软件", "实际为 %r" % name
        print("[3/3] 技术文档 docx 页眉优先级最高，且尾部 V1.0 与页码被切掉 ✓")

        print("\n全部通过")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
