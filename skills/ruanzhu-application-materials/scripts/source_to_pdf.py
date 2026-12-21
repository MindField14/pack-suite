#!/usr/bin/env python3
"""source-code.docx → PDF + 页数判定 + 前/后各30页裁剪。

硬性规则（不可跳过）：
  * 转换后 PDF 页数 N <= 60 页  → 全部保留，source-code.pdf 即完整版
  * 转换后 PDF 页数 N >  60 页  → 只保留前 30 页 + 后 30 页，共 60 页；
    完整版另存为 source-code-full.pdf

用法：
    python source_to_pdf.py MD/source-code.docx
    python source_to_pdf.py MD/source-code.docx --outdir MD
    python source_to_pdf.py MD/source-code.docx --threshold 60 --head 30 --tail 30
    python source_to_pdf.py MD/source-code.docx --engine wps      # 指定出口

转换引擎（--engine，默认 auto）：
    auto      SOFFICE 环境变量 → soffice → WPS(COM) → Word(COM)
    soffice   LibreOffice 命令行（跨平台，默认路径）
    wps       WPS Writer COM（KWps.Application，仅 Windows，需 comtypes）
    word      Microsoft Word COM（Word.Application，仅 Windows，需 comtypes）

⚠️ 一套材料内不要中途换引擎：不同排版引擎的分页不同（实测同一份 docx：
   LibreOffice 4 页 / WPS 3 页），页数一变，60 页裁剪落点与目录页码全部失效。

依赖：
    - 任一转换出口（见上）
    - PDF 统计/裁剪优先 PyMuPDF（pymupdf/fitz），其次 pypdf / PyPDF2 / pikepdf；
      全部缺失时自动尝试 pip 安装 pypdf
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

DEFAULT_THRESHOLD = 60
DEFAULT_KEEP = 30


def find_soffice():
    candidates = []
    env = os.environ.get("SOFFICE") or os.environ.get("LIBREOFFICE")
    if env:
        candidates.append(env)
    which = shutil.which("soffice")
    if which:
        candidates.append(which)
    if os.name == "nt":
        candidates += [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ]
    else:
        candidates += [
            "/Applications/LibreOffice.app/Contents/MacOS/soffice",
            "/usr/bin/soffice",
            "/usr/lib/libreoffice/program/soffice",
            "/opt/libreoffice/program/soffice",
        ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def has_com(progid):
    """Windows 下探测 COM ProgID 是否已注册（不启动进程）。"""
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid):
            return True
    except Exception:
        return False


COM_PROGID = {"wps": "KWps.Application", "word": "Word.Application"}
COM_LABEL = {"wps": "WPS Writer", "word": "Microsoft Word"}


def convert_via_com(docx_path, out_pdf, engine):
    """用 WPS / Word 的 COM 接口另存为 PDF（FileFormat=17）。

    适用于没装 LibreOffice 但装了 WPS 的 Windows 机器——中文环境下这是常态。
    只用 comtypes（Word 分支本来就要它），不引入 pywin32。
    """
    try:
        import comtypes.client
    except ImportError:
        sys.exit("错误：engine=%s 需要 comtypes。先 pip install comtypes，"
                 "或改用 --engine soffice。" % engine)
    progid = COM_PROGID[engine]
    label = COM_LABEL[engine]
    if not has_com(progid):
        sys.exit("错误：%s 未注册（ProgID %s）。请确认已安装，或改用 --engine soffice。"
                 % (label, progid))
    if os.path.exists(out_pdf):
        os.remove(out_pdf)          # 否则转换失败时会误拿上一次的旧 PDF
    print("[INFO] 使用 %s COM 转换（首次启动较慢，可能 20–40 秒）..." % label)
    app = None
    doc = None
    try:
        # dynamic=True（IDispatch 晚绑定）：WPS 的 typelib 常没进 comtypes 缓存，
        # 静态绑定会拿到裸 IUnknown，连 .Documents 都取不到。
        app = comtypes.client.CreateObject(progid, dynamic=True)
        for attr, val in (("Visible", False), ("DisplayAlerts", 0)):
            try:
                setattr(app, attr, val)
            except Exception:
                pass
        doc = app.Documents.Open(os.path.abspath(docx_path))
        # 显式更新目录域：实测 WPS 导出 PDF 时不会自动刷新 TOC，必须在导出前手动 Update
        try:
            coll = doc.TablesOfContents
            for i in range(1, int(coll.Count) + 1):
                try:
                    coll.Item(i).Update()
                except Exception:
                    pass
        except Exception:
            pass
        # 晚绑定不能按关键字传参：SaveAs(FileName, FileFormat=17)
        doc.SaveAs(os.path.abspath(out_pdf), 17)              # wdFormatPDF
    except Exception as e:
        sys.exit("错误：%s 转换失败：%s" % (label, e))
    finally:
        try:
            if doc is not None:
                doc.Close(0)         # wdDoNotSaveChanges
        except Exception:
            pass
        try:
            if app is not None:
                app.Quit()
        except Exception:
            pass
    if not os.path.exists(out_pdf) or os.path.getsize(out_pdf) == 0:
        sys.exit("错误：%s 未产出 PDF（%s）" % (label, out_pdf))
    return out_pdf


def pick_engine(requested="auto"):
    """决定用哪个转换出口。auto 顺序：soffice → WPS → Word。"""
    requested = (requested or "auto").lower()
    if requested != "auto":
        if requested == "soffice" and not find_soffice():
            sys.exit("错误：指定了 --engine soffice，但找不到 soffice"
                     "（可用环境变量 SOFFICE 指定路径）。")
        if requested in COM_PROGID and not has_com(COM_PROGID[requested]):
            sys.exit("错误：指定了 --engine %s，但 %s 未注册。"
                     % (requested, COM_LABEL[requested]))
        return requested
    if find_soffice():
        return "soffice"
    if has_com(COM_PROGID["wps"]):
        print("[INFO] 未找到 LibreOffice，回退 WPS COM。")
        return "wps"
    if has_com(COM_PROGID["word"]):
        print("[INFO] 未找到 LibreOffice 与 WPS，回退 Word COM。")
        return "word"
    return None


def make_workdir(prefix):
    """在可写位置创建临时目录：优先当前工作目录（沙箱环境系统临时目录常不可写）。

    注意：不使用 tempfile.mkdtemp —— 部分沙箱环境对 mkdtemp 创建的目录拒绝写入，
    改用 os.makedirs 创建并写入探针文件验证可写性。
    """
    for base in (os.getcwd(), tempfile.gettempdir()):
        d = os.path.join(base, "%s%d_%d" % (prefix, os.getpid(), int(time.time() * 1000) % 100000))
        try:
            os.makedirs(d, exist_ok=False)
            probe = os.path.join(d, "probe")
            with open(probe, "wb") as f:
                f.write(b"x")
            os.remove(probe)
            return d
        except Exception:
            continue
    return None


def convert_docx_to_pdf(docx_path, out_dir, soffice, engine="soffice"):
    """将 docx 转为 PDF，返回生成的 PDF 路径。engine 决定走哪个出口。"""
    if engine in COM_PROGID:
        return convert_via_com(
            docx_path,
            os.path.join(out_dir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"),
            engine)
    tmp_profile = make_workdir("lo_profile_")
    if not tmp_profile:
        sys.exit("错误：无法创建临时目录（当前目录与系统临时目录均不可写）")
    try:
        profile_url = "file:///" + quote(tmp_profile.replace("\\", "/"), safe="/:")
        cmd = [soffice, "--headless",
               "-env:UserInstallation=" + profile_url,
               "--convert-to", "pdf",
               "--outdir", out_dir,
               docx_path]
        print("[INFO] 执行: %s" % " ".join(cmd))
        # 输出重定向到文件而非管道：沙箱环境禁止子进程创建命名管道
        stdout_log = os.path.join(tmp_profile, "soffice_stdout.log")
        stderr_log = os.path.join(tmp_profile, "soffice_stderr.log")
        with open(stdout_log, "wb") as so, open(stderr_log, "wb") as se:
            try:
                proc = subprocess.run(cmd, stdout=so, stderr=se, timeout=300)
            except subprocess.TimeoutExpired:
                sys.exit("错误：LibreOffice 转换超时（300 秒）")

        expected = os.path.join(
            out_dir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
        deadline = time.time() + 60
        while (not os.path.exists(expected)
               or os.path.getsize(expected) == 0) and time.time() < deadline:
            time.sleep(1)
        if not os.path.exists(expected) or os.path.getsize(expected) == 0:
            def tail(path):
                try:
                    with open(path, "rb") as f:
                        return f.read()[-2000:].decode("utf-8", "replace")
                except Exception:
                    return ""
            sys.exit("错误：LibreOffice 转换失败（退出码 %s），未生成 PDF。\n"
                     "stdout: %s\nstderr: %s"
                     % (getattr(proc, "returncode", "?"),
                        tail(stdout_log), tail(stderr_log)))
        return expected
    finally:
        try:
            shutil.rmtree(tmp_profile, ignore_errors=True)
        except Exception:
            pass


def count_pages_regex(path):
    """零依赖的页数兜底：统计 PDF 中叶子页面对象 /Type /Page（排除 /Pages）。

    同时解析页面树 /Count 值，取两者较小者作为页数：
    - PyMuPDF 以 garbage=2 保存的裁剪结果可能残留未引用的 /Type /Page 对象，
      而页面树根 /Count 是权威值（如 /Count=60 但残留 91 个页面对象）；
    - 普通 PDF（LibreOffice、qpdf、pypdf 输出）两者一致。
    """
    with open(path, "rb") as f:
        data = f.read()
    leaf = len(re.findall(rb"/Type\s*/Page(?![s\w])", data))
    counts = [int(c) for c in re.findall(rb"/Count\s+(\d+)", data)]
    root_count = max(counts) if counts else 0
    if leaf and root_count:
        return min(leaf, root_count)
    return leaf or root_count


def count_pdf_pages(path):
    """返回 (页数, 统计方式)；无法统计时返回 (None, None)。"""
    try:
        import pymupdf
        with pymupdf.open(path) as doc:
            return len(doc), "PyMuPDF"
    except Exception:
        pass
    try:
        import fitz
        with fitz.open(path) as doc:
            return len(doc), "PyMuPDF(fitz)"
    except Exception:
        pass
    try:
        from pypdf import PdfReader
        return len(PdfReader(path).pages), "pypdf"
    except Exception:
        pass
    try:
        from PyPDF2 import PdfReader
        return len(PdfReader(path).pages), "PyPDF2"
    except Exception:
        pass
    try:
        import pikepdf
        with pikepdf.open(path) as pdf:
            return len(pdf.pages), "pikepdf"
    except Exception:
        pass
    n = count_pages_regex(path)
    if n:
        return n, "内置解析"
    return None, None


def ensure_pypdf():
    try:
        import pypdf  # noqa: F401
        return True
    except ImportError:
        pass
    print("[INFO] 未检测到 PDF 处理库（pymupdf/pypdf），尝试自动安装 pypdf ...")
    attempts = [
        [sys.executable, "-m", "pip", "install", "--quiet",
         "--disable-pip-version-check", "pypdf"],
        # 系统 Python 常因权限写不进 site-packages，退到 user 目录
        [sys.executable, "-m", "pip", "install", "--quiet", "--user",
         "--disable-pip-version-check", "pypdf"],
        # 国内网络：默认源超时是最常见的失败原因
        [sys.executable, "-m", "pip", "install", "--quiet", "--user",
         "-i", "https://pypi.tuna.tsinghua.edu.cn/simple",
         "--disable-pip-version-check", "pypdf"],
        ["python", "-m", "pip", "install", "--quiet",
         "--disable-pip-version-check", "pypdf"],
        ["python3", "-m", "pip", "install", "--quiet",
         "--disable-pip-version-check", "pypdf"],
        ["py", "-3", "-m", "pip", "install", "--quiet",
         "--disable-pip-version-check", "pypdf"],
    ]
    tmp = make_workdir("pip_log_")
    if not tmp:
        return False
    try:
        last_reason = ""
        for cmd in attempts:
            try:
                # 输出重定向到文件而非管道（沙箱环境禁止创建命名管道）
                with open(os.path.join(tmp, "pip_stdout.log"), "wb") as so, \
                        open(os.path.join(tmp, "pip_stderr.log"), "wb") as se:
                    r = subprocess.run(cmd, stdout=so, stderr=se, timeout=300)
                if r.returncode == 0:
                    try:
                        import pypdf  # noqa: F401
                        return True
                    except ImportError:
                        last_reason = "pip 安装成功但当前解释器仍 import 不到（可能装到了别的 Python）"
                        continue
                try:
                    tail = open(os.path.join(tmp, "pip_stderr.log"),
                                encoding="utf-8", errors="replace").read().strip().splitlines()
                    last_reason = " / ".join(tail[-2:])[:300] or ("退出码 %d" % r.returncode)
                except Exception:
                    last_reason = "退出码 %d" % r.returncode
            except Exception as e:
                last_reason = str(e)[:200]
                continue
        # 不再静默失败：把最后一次 pip 的原因打出来，否则用户只看到「裁剪失败」
        print("[ERROR] 自动安装 pypdf 失败：%s" % (last_reason or "未知原因"), file=sys.stderr)
        print("[HINT] 手动装一个即可：pip install pypdf       "
              "（或 pip install pymupdf；国内网络加 "
              "-i https://pypi.tuna.tsinghua.edu.cn/simple）", file=sys.stderr)
        return False
    finally:
        try:
            shutil.rmtree(tmp, ignore_errors=True)
        except Exception:
            pass


def trim_pdf(src_path, keep_pages, out_path):
    """按 1 起始页号列表裁剪 PDF，返回使用的工具名；失败返回 None。"""
    pages = [p - 1 for p in keep_pages]
    # PyMuPDF
    try:
        import pymupdf
        doc = pymupdf.open(src_path)
        doc.select(pages)
        # 注意：garbage=2 足够清理未引用对象；garbage=4 会重建整份 PDF，大文件极慢
        doc.save(out_path, garbage=2)
        doc.close()
        return "PyMuPDF"
    except Exception:
        pass
    try:
        import fitz
        doc = fitz.open(src_path)
        doc.select(pages)
        doc.save(out_path, garbage=2)
        doc.close()
        return "PyMuPDF(fitz)"
    except Exception:
        pass
    # pypdf
    try:
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(src_path)
        writer = PdfWriter()
        for p in pages:
            writer.add_page(reader.pages[p])
        with open(out_path, "wb") as f:
            writer.write(f)
        return "pypdf"
    except Exception:
        pass
    # PyPDF2
    try:
        from PyPDF2 import PdfReader, PdfWriter
        reader = PdfReader(src_path)
        writer = PdfWriter()
        for p in pages:
            writer.add_page(reader.pages[p])
        with open(out_path, "wb") as f:
            writer.write(f)
        return "PyPDF2"
    except Exception:
        pass
    # pikepdf
    try:
        import pikepdf
        src = pikepdf.open(src_path)
        dst = pikepdf.Pdf.new()
        for p in pages:
            dst.pages.append(src.pages[p])
        dst.save(out_path)
        src.close()
        dst.close()
        return "pikepdf"
    except Exception:
        pass
    # qpdf 命令行
    qpdf = shutil.which("qpdf")
    if qpdf:
        spec = ",".join(str(p) for p in keep_pages)
        tmp = make_workdir("qpdf_log_")
        if tmp:
            try:
                with open(os.path.join(tmp, "qpdf_out.log"), "wb") as so, \
                        open(os.path.join(tmp, "qpdf_err.log"), "wb") as se:
                    r = subprocess.run([qpdf, "--pages", src_path, spec, "--", out_path],
                                       stdout=so, stderr=se, timeout=120)
                if r.returncode == 0 and os.path.exists(out_path) \
                        and os.path.getsize(out_path) > 0:
                    return "qpdf"
            except Exception:
                pass
            finally:
                try:
                    shutil.rmtree(tmp, ignore_errors=True)
                except Exception:
                    pass
    # 自动安装 pypdf 后重试一次
    if ensure_pypdf():
        return trim_pdf(src_path, keep_pages, out_path)
    return None


def main():
    ap = argparse.ArgumentParser(
        description="source-code.docx → PDF（LibreOffice），并按页数规则裁剪")
    ap.add_argument("input", help="输入 .docx 路径（如 MD/source-code.docx）")
    ap.add_argument("--outdir", "-o", default=None,
                    help="输出目录（默认与输入文件同目录）")
    ap.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD,
                    help="页数阈值，超过则裁剪（默认 %d）" % DEFAULT_THRESHOLD)
    ap.add_argument("--head", type=int, default=DEFAULT_KEEP,
                    help="超过阈值时保留的前部页数（默认 %d）" % DEFAULT_KEEP)
    ap.add_argument("--tail", type=int, default=DEFAULT_KEEP,
                    help="超过阈值时保留的后部页数（默认 %d）" % DEFAULT_KEEP)
    ap.add_argument("--no-keep-full", action="store_true",
                    help="超过阈值时不保留完整版 PDF（默认保留为 <名>-full.pdf）")
    ap.add_argument("--engine", default="auto",
                    choices=["auto", "soffice", "wps", "word"],
                    help="转换出口：auto（默认，soffice→wps→word）/ soffice / wps / word")
    args = ap.parse_args()

    if not os.path.exists(args.input):
        sys.exit("错误：输入文件不存在 %s" % args.input)
    if os.path.splitext(args.input)[1].lower() != ".docx":
        sys.exit("错误：输入必须是 .docx 文件")

    base = os.path.splitext(os.path.basename(args.input))[0]
    outdir = args.outdir or os.path.dirname(os.path.abspath(args.input))
    os.makedirs(outdir, exist_ok=True)
    final_pdf = os.path.join(outdir, base + ".pdf")

    soffice = find_soffice()
    if args.engine in ("auto", "soffice") and not soffice:
        if args.engine == "soffice":
            sys.exit("错误：未找到 LibreOffice（soffice）。请安装 LibreOffice、"
                     "设置环境变量 SOFFICE 指向 soffice，或改用 --engine wps。")
    engine = pick_engine(args.engine)
    if not engine:
        sys.exit("错误：没有可用的 PDF 转换出口。请任选其一：\n"
                 "  - 安装 LibreOffice 并设置 SOFFICE 环境变量；\n"
                 "  - 安装 WPS（Windows，脚本会自动走 COM）；\n"
                 "  - 安装 Microsoft Word（Windows，脚本会自动走 COM）。")
    print("[INFO] 转换引擎: %s" % engine)
    if engine == "soffice":
        print("[INFO] 使用 LibreOffice: %s" % soffice)
    print("[INFO] 转换 %s -> PDF ..." % args.input)
    full_pdf = convert_docx_to_pdf(args.input, outdir, soffice, engine)

    n, method = count_pdf_pages(full_pdf)
    if not n:
        sys.exit("错误：无法统计 PDF 页数（未安装 PyMuPDF/pypdf 且内置解析失败）")
    print("[INFO] 源程序 PDF 共 %d 页（统计方式: %s）" % (n, method))
    print("[INFO] 页数阈值: %d（超过则保留前 %d 页 + 后 %d 页）"
          % (args.threshold, args.head, args.tail))

    if n <= args.threshold:
        if os.path.abspath(full_pdf) != os.path.abspath(final_pdf):
            if os.path.exists(final_pdf):
                os.remove(final_pdf)
            os.replace(full_pdf, final_pdf)
        m, _ = count_pdf_pages(final_pdf)
        print("[OK] 页数 %d <= %d，全部保留" % (n, args.threshold))
        print("[OK] 最终文件: %s（%d 页）" % (final_pdf, m))
        return

    keep = list(range(1, args.head + 1)) + list(range(n - args.tail + 1, n + 1))
    keep = [p for p in keep if 1 <= p <= n]  # 防止自定义参数越界
    print("[INFO] 页数 %d > %d，保留前 %d 页 + 后 %d 页，共 %d 页"
          % (n, args.threshold, args.head, args.tail, len(keep)))

    if args.no_keep_full:
        trim_src = full_pdf
    else:
        full_keep = os.path.join(outdir, base + "-full.pdf")
        if os.path.exists(full_keep):
            os.remove(full_keep)
        os.replace(full_pdf, full_keep)
        trim_src = full_keep

    tool = trim_pdf(trim_src, keep, final_pdf)
    if not tool:
        sys.exit("错误：PDF 裁剪失败（无可用 PDF 库且自动安装 pypdf 失败）")

    m, _ = count_pdf_pages(final_pdf)
    expected = len(keep)
    print("[OK] 裁剪完成（工具: %s）" % tool)
    print("[OK] 原始 %d 页 -> 提交 %d 页（前 %d + 后 %d）"
          % (n, m, args.head, args.tail))
    if m != expected:
        print("[WARN] 复核页数 %d 与预期 %d 不一致，请人工检查 %s"
              % (m, expected, final_pdf))
    else:
        print("[OK] 复核通过：%s 共 %d 页" % (final_pdf, m))
    if not args.no_keep_full:
        print("[INFO] 完整版保留在: %s（%d 页）" % (full_keep, n))
    print("[DONE] 交付文件: %s" % final_pdf)


if __name__ == "__main__":
    main()
