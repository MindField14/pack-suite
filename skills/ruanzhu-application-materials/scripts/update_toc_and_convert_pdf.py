#!/usr/bin/env python3
"""Update TOC in DOCX and convert to PDF.

Supports two modes:
1. Word COM automation (requires Microsoft Word)
2. LibreOffice command line (requires LibreOffice installed)
"""

import argparse
import os
import shutil
import subprocess
import sys
import time


def update_toc_via_com(input_docx, output_pdf, progid, label):
    """用 COM（Word / WPS Writer）打开 docx，刷新目录域后另存为 PDF。

    两个宿主用同一套 API（Documents.Open / TablesOfContents.Update / SaveAs 17），
    差异只在 ProgID 与个别集合可能不存在，所以这里统一 try/except 逐个刷新。
    """
    try:
        import comtypes.client
    except ImportError:
        print("Error: comtypes not installed. Run: pip install comtypes", file=sys.stderr)
        return False

    abs_input = os.path.abspath(input_docx)
    abs_output = os.path.abspath(output_pdf)
    if os.path.exists(abs_output):
        os.remove(abs_output)      # 避免失败时误拿旧 PDF

    app = None
    doc = None

    try:
        # dynamic=True 走 IDispatch 晚绑定：WPS 的 typelib 常常没注册到 comtypes 缓存，
        # 静态绑定会拿到裸 IUnknown（'POINTER(IUnknown)' has no attribute 'Documents'）。
        app = comtypes.client.CreateObject(progid, dynamic=True)
        try:
            app.Visible = False
        except Exception:
            pass
        try:
            app.DisplayAlerts = 0
        except Exception:
            pass

        doc = app.Documents.Open(abs_input)

        # 目录（含图表目录）。晚绑定集合只能用 Count + Item(i) 逐项取，
        # 且 WPS 的 TablesOfFigures 可能不存在，逐项容错。
        updated = 0
        for coll_name in ("TablesOfContents", "TablesOfFigures"):
            try:
                coll = getattr(doc, coll_name)
                n = int(coll.Count)
                for i in range(1, n + 1):
                    try:
                        coll.Item(i).Update()
                        updated += 1
                    except Exception:
                        pass
            except Exception:
                pass
        if updated == 0:
            print("[WARN] %s：文档里没找到可更新的目录域" % label, file=sys.stderr)

        time.sleep(1)

        # 晚绑定不能按关键字传参，只能按位置：SaveAs(FileName, FileFormat=17)
        doc.SaveAs(abs_output, 17)

        print("[OK] PDF generated: %s" % abs_output)
        return True

    except Exception as e:
        print("%s COM error: %s" % (label, e), file=sys.stderr)
        return False
    finally:
        try:
            if doc:
                doc.Close(False)
        except Exception:
            pass
        try:
            if app:
                app.Quit()
        except Exception:
            pass


def update_toc_with_word(input_docx, output_pdf):
    """Update TOC using Word COM automation and convert to PDF."""
    return update_toc_via_com(input_docx, output_pdf, "Word.Application", "Word")


def update_toc_with_wps(input_docx, output_pdf):
    """Update TOC using WPS Writer COM (KWps.Application) and convert to PDF.

    没装 MS Word 时用这个：中文 Windows 上 WPS 覆盖率远高于 LibreOffice，
    而且它同样能刷新 TOC 域——LibreOffice 的 --convert-to 做不到这件事。
    """
    return update_toc_via_com(input_docx, output_pdf, "KWps.Application", "WPS")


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


def update_toc_with_libreoffice(input_docx, output_pdf):
    """Update TOC and convert to PDF using LibreOffice."""
    lo_path = find_libreoffice()

    if not lo_path:
        print("Error: LibreOffice not found. Install LibreOffice or use --mode word", file=sys.stderr)
        return False

    abs_input = os.path.abspath(input_docx)
    abs_output = os.path.abspath(output_pdf)
    output_dir = os.path.dirname(abs_output)

    try:
        print("[INFO] Converting DOCX to PDF using LibreOffice...")

        clean_env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PYTHONSTARTUP", "PYTHONUSERBASE")}
        result = subprocess.run(
            [lo_path, "--headless", "--convert-to", "pdf", "--outdir", output_dir, abs_input],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            env=clean_env
        )

        if result.returncode != 0:
            print(f"LibreOffice error: {result.stderr}", file=sys.stderr)
            return False

        generated_pdf = os.path.join(output_dir, os.path.splitext(os.path.basename(input_docx))[0] + ".pdf")

        if os.path.exists(generated_pdf) and generated_pdf != abs_output:
            if os.path.exists(abs_output):
                os.remove(abs_output)
            os.rename(generated_pdf, abs_output)

        if os.path.exists(abs_output):
            print(f"[OK] PDF generated: {abs_output}")
            return True
        else:
            print("Error: PDF file not generated", file=sys.stderr)
            return False

    except subprocess.TimeoutExpired:
        print("Error: LibreOffice conversion timed out", file=sys.stderr)
        return False
    except Exception as e:
        print(f"LibreOffice error: {e}", file=sys.stderr)
        return False


def update_toc_and_convert_pdf(input_docx, output_pdf=None, mode="auto"):
    """Update TOC in DOCX file and convert to PDF."""
    if not os.path.exists(input_docx):
        print(f"Error: {input_docx} not found", file=sys.stderr)
        sys.exit(1)

    if output_pdf is None:
        output_pdf = os.path.splitext(input_docx)[0] + ".pdf"

    if mode == "auto":
        mode = "com"          # 依次尝试 Word → WPS → LibreOffice

    print(f"[INFO] Using mode: {mode}")

    if mode == "com":
        success = update_toc_with_word(input_docx, output_pdf)
        if not success:
            print("[INFO] Word 不可用，尝试 WPS COM...")
            success = update_toc_with_wps(input_docx, output_pdf)
        if not success:
            print("[INFO] WPS 不可用，回退 LibreOffice"
                  "（注意：LibreOffice 不会刷新目录域）...")
            success = update_toc_with_libreoffice(input_docx, output_pdf)
    elif mode == "word":
        success = update_toc_with_word(input_docx, output_pdf)
        if not success:
            print("[INFO] Word mode failed, trying WPS...")
            success = update_toc_with_wps(input_docx, output_pdf)
        if not success:
            print("[INFO] WPS mode failed, trying LibreOffice...")
            success = update_toc_with_libreoffice(input_docx, output_pdf)
    elif mode == "wps":
        success = update_toc_with_wps(input_docx, output_pdf)
        if not success:
            print("[INFO] WPS mode failed, trying Word...")
            success = update_toc_with_word(input_docx, output_pdf)
        if not success:
            print("[INFO] WPS/Word 均失败，回退 LibreOffice...")
            success = update_toc_with_libreoffice(input_docx, output_pdf)
    elif mode == "libreoffice":
        success = update_toc_with_libreoffice(input_docx, output_pdf)
        if not success:
            print("[INFO] LibreOffice mode failed, trying Word...")
            success = update_toc_with_word(input_docx, output_pdf)
        if not success:
            print("[INFO] LibreOffice mode failed, trying WPS...")
            success = update_toc_with_wps(input_docx, output_pdf)
    else:
        print(f"Error: Unknown mode '{mode}'. Use 'auto', 'word', 'wps', or 'libreoffice'",
              file=sys.stderr)
        sys.exit(1)

    if not success:
        print("Error: Failed to generate PDF with all available methods", file=sys.stderr)
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Update TOC in DOCX and convert to PDF")
    parser.add_argument("input", help="Input .docx file path")
    parser.add_argument("--output", "-o", help="Output .pdf file path (default: same name as input)")
    parser.add_argument("--mode", "-m", choices=["auto", "word", "wps", "libreoffice"],
                        default="auto",
                        help="目录刷新+导出方式：auto（Word→WPS→LibreOffice）/ word / wps / "
                             "libreoffice（LibreOffice 不刷新目录域，仅应急）")
    args = parser.parse_args()

    if not args.input.lower().endswith(".docx"):
        print("Error: input must be .docx file", file=sys.stderr)
        sys.exit(1)

    update_toc_and_convert_pdf(args.input, args.output, args.mode)


if __name__ == "__main__":
    main()
