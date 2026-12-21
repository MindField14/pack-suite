"""回归测试：LibreOffice 拒载的 docx 包结构缺陷。

用编辑器 SDK 写出的 docx（目录条目用 Windows 反斜杠）实测会被 LibreOffice
以 `source file could not be loaded` 拒载。本测试用固定样本验证：

1. `_normalize_zip_separators` 能识别并等长修正反斜杠；
2. 修复后样本可被 soffice 正常转为 PDF；
3. 修复是幂等的，且不误伤正常文件。

用法（需本机装有 LibreOffice）：
    python scripts/tests/test_repair_docx.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import convert_docx_to_pdf as C  # noqa: E402

FIXTURE = os.path.join(SCRIPTS, "fixtures", "editor_sdk_backslash_entry.docx")


def _has_backslash(path):
    """只统计 ZIP 条目名里的反斜杠（本地头链 + 中央目录链）。"""
    data = open(path, "rb").read()
    total = 0
    pos = 0
    while pos + 30 <= len(data) and data[pos:pos + 4] == b"PK\x03\x04":
        nlen = int.from_bytes(data[pos + 26:pos + 28], "little")
        elen = int.from_bytes(data[pos + 28:pos + 30], "little")
        csz = int.from_bytes(data[pos + 18:pos + 22], "little")
        total += data[pos + 30:pos + 30 + nlen].count(b"\\")
        pos += 30 + nlen + elen + csz
    eocd = data.rfind(b"PK\x05\x06")
    if eocd >= 0:
        p = int.from_bytes(data[eocd + 16:eocd + 20], "little")
        end = int.from_bytes(data[eocd + 12:eocd + 16], "little") + p
        while p + 46 <= end and data[p:p + 4] == b"PK\x01\x02":
            nlen = int.from_bytes(data[p + 28:p + 30], "little")
            elen = int.from_bytes(data[p + 30:p + 32], "little")
            clen = int.from_bytes(data[p + 32:p + 34], "little")
            total += data[p + 46:p + 46 + nlen].count(b"\\")
            p += 46 + nlen + elen + clen
    return total


def _converts(path, work, tag):
    lo = C.find_libreoffice()
    if not lo:
        return None  # 没装 LibreOffice 就跳过转换断言
    outdir = os.path.join(work, "out_" + tag)
    os.makedirs(outdir, exist_ok=True)
    prof = os.path.join(work, "prof_" + tag)
    subprocess.run(
        [lo, "--headless",
         "-env:UserInstallation=file:///" + prof.replace(os.sep, "/"),
         "--convert-to", "pdf", "--outdir", outdir, path],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    pdf = os.path.join(outdir, os.path.splitext(os.path.basename(path))[0] + ".pdf")
    return os.path.exists(pdf)


def main():
    work = tempfile.mkdtemp(prefix="repair_docx_test_")
    try:
        sample = os.path.join(work, "sample.docx")
        shutil.copyfile(FIXTURE, sample)

        before = _has_backslash(sample)
        assert before > 0, "样本应当含反斜杠条目名，实际为 0"
        print("[1/4] 样本反斜杠计数 =", before)

        conv_before = _converts(sample, work, "before")
        print("[2/4] 修复前可转换 =", conv_before, "(None 表示本机无 LibreOffice)")
        if conv_before is not None:
            assert conv_before is False, "该样本修复前应当无法转换"

        changed = C.repair_docx(sample)
        assert changed, "repair_docx 应当报告已修复"
        assert _has_backslash(sample) == 0, "修复后不应再有反斜杠条目名"
        print("[3/4] 修复后反斜杠计数 = 0")

        assert _converts(sample, work, "after") in (True, None), "修复后应当可转换"
        assert C.repair_docx(sample) is False, "repair_docx 必须幂等"
        print("[4/4] 修复后可转换，且二次调用无改动")

        print("\n全部通过")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
