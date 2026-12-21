#!/usr/bin/env python3
"""
render_pptx.py — 把 slidep 产出的 PPTX 渲染成逐页 PNG。

流程：复制到副本 -> 修 chExt -> soffice 转 PDF -> pymupdf 逐页导 PNG。
绝不修改传入的原始 pptx。

用法：
    python render_pptx.py <pptx路径> [-o <输出目录>] [--dpi 110]

默认输出目录：<pptx所在目录>/style_preview/
产出：
    <输出目录>/render_src.pptx     渲染副本（已修 chExt）
    <输出目录>/out/render_src.pdf  PDF
    <输出目录>/png/NN.png          逐页图片
    <输出目录>/contact_all.png     4 列联系表
"""
import argparse
import math
import os
import shutil
import subprocess
import sys

SOFFICE_CANDIDATES = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    r"D:\Program Files\LibreOffice\program\soffice.exe",
]

HERE = os.path.dirname(os.path.abspath(__file__))


def find_soffice() -> str:
    for p in SOFFICE_CANDIDATES:
        if os.path.exists(p):
            return p
    found = shutil.which("soffice") or shutil.which("soffice.exe")
    if found:
        return found
    raise SystemExit(
        "找不到 soffice。请安装 LibreOffice，或把路径加进 SOFFICE_CANDIDATES。"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pptx")
    ap.add_argument("-o", "--outdir", default=None)
    ap.add_argument("--dpi", type=int, default=110)
    args = ap.parse_args()

    src = os.path.abspath(args.pptx)
    if not os.path.exists(src):
        raise SystemExit(f"not found: {src}")

    outdir = args.outdir or os.path.join(os.path.dirname(src), "style_preview")
    outdir = os.path.abspath(outdir)
    pngdir = os.path.join(outdir, "png")
    pdfdir = os.path.join(outdir, "out")
    for d in (outdir, pngdir, pdfdir):
        os.makedirs(d, exist_ok=True)

    # 1) 副本 + 修 chExt
    copy = os.path.join(outdir, "render_src.pptx")
    shutil.copy2(src, copy)
    sys.path.insert(0, HERE)
    from fix_chext import fix  # noqa: E402

    print(f"[1/4] chExt patched on {fix(copy)} slide(s)")

    # 2) 转 PDF
    soffice = find_soffice()
    print(f"[2/4] converting with {soffice}")
    subprocess.run(
        [soffice, "--headless", "--norestore", "--convert-to", "pdf",
         "--outdir", pdfdir, copy],
        check=False,
    )
    pdf = os.path.join(pdfdir, "render_src.pdf")
    if not os.path.exists(pdf):
        raise SystemExit(
            "转换失败，未生成 PDF。检查 chExt 是否已修复，或 pptx 是否损坏。"
        )

    # 3) 逐页导 PNG
    import pymupdf

    doc = pymupdf.open(pdf)
    for i, page in enumerate(doc):
        page.get_pixmap(dpi=args.dpi).save(
            os.path.join(pngdir, f"{i + 1:02d}.png")
        )
    print(f"[3/4] rendered {doc.page_count} page(s) -> {pngdir}")

    # 4) 联系表
    from PIL import Image

    files = sorted(
        os.path.join(pngdir, f) for f in os.listdir(pngdir) if f.endswith(".png")
    )
    if files:
        W, H, P, COLS = 534, 300, 10, 4
        rows = math.ceil(len(files) / COLS)
        sheet = Image.new(
            "RGB", (COLS * W + (COLS + 1) * P, rows * H + (rows + 1) * P), "#1a1a1a"
        )
        for i, f in enumerate(files):
            im = Image.open(f).resize((W, H))
            r, c = divmod(i, COLS)
            sheet.paste(im, (P + c * (W + P), P + r * (H + P)))
        sheet.save(os.path.join(outdir, "contact_all.png"))
        print(f"[4/4] contact sheet -> {os.path.join(outdir, 'contact_all.png')}")

    print("\n下一步：用 Read 工具逐页查看 png/ 下的图片，重点排查")
    print("  - 绝对定位兄弟元素互相遮挡（lint 查不到）")
    print("  - 文字溢出卡片 / 卡片底部大片空块")
    print("  - 同组卡片基线是否对齐")


if __name__ == "__main__":
    main()
