#!/usr/bin/env python3
"""
fix_chext.py — 修复 slidep 产出的 PPTX 中「组形状 chExt 为 0」的问题。

背景：
slidep 生成的 <p:grpSpPr> 里含 <a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/>，
LibreOffice（及部分渲染器）会据此判定文件损坏，报
"source file could not be loaded"，导致无法转 PDF / 图片预览。
把 chExt 改成幻灯片实际尺寸（12192000 x 6858000 EMU）即可正常渲染。

重要：
只对「渲染副本」执行本脚本，绝不修改工作稿。
工作稿应保持 slidep 原样输出。

用法：
    python fix_chext.py <pptx路径>
"""
import os
import shutil
import sys
import zipfile

SLIDE_W = "12192000"
SLIDE_H = "6858000"

OLD_A = '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/>'
NEW_A = f'<a:chOff x="0" y="0"/><a:chExt cx="{SLIDE_W}" cy="{SLIDE_H}"/>'

# 兼容 chOff 非零但 chExt 为 0 的变体
import re
VARIANT = re.compile(r'<a:chExt cx="0" cy="0"/>')


def fix(path: str) -> int:
    if not os.path.exists(path):
        raise SystemExit(f"not found: {path}")

    tmp = path + ".fixing"
    zin = zipfile.ZipFile(path)
    zo = zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED)
    patched = 0

    for item in zin.infolist():
        data = zin.read(item.filename)
        name = item.filename

        if name.startswith("ppt/slides/slide") and name.endswith(".xml"):
            s = data.decode("utf-8")
            if OLD_A in s:
                s = s.replace(OLD_A, NEW_A)
                patched += 1
            elif '<a:chExt cx="0" cy="0"/>' in s:
                s = VARIANT.sub(f'<a:chExt cx="{SLIDE_W}" cy="{SLIDE_H}"/>', s)
                patched += 1
            data = s.encode("utf-8")

        zo.writestr(item, data)

    zo.close()
    zin.close()
    shutil.move(tmp, path)
    return patched


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    n = fix(sys.argv[1])
    print(f"patched {n} slide(s): {sys.argv[1]}")
