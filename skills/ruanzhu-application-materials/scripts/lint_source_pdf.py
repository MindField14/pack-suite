#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""源程序鉴别材料 PDF 体检：每页行密度 / 末页填充率 / 技术特点关键词是否在交存切片内。

为什么单独拆出来（2026-12 实测教训）：
- 玄禾一套按「前 39 页 + 后 11 页」重排后，`SPC` 被切出了交存窗口，
  只看页数（50 页）根本发现不了；
- 部分套源程序末页只剩十几行，虽不违规但显得单薄；
- 每页行数 < 50 只靠 WARN 提示，容易被忽略。

退出码：0 无 FAIL，1 有 FAIL。既可作为独立 CLI，也被 verify_deliverables.py 复用。
"""
import argparse
import os
import sys

PASS, FAIL, WARN, INFO, SKIP = "PASS", "FAIL", "WARN", "INFO", "SKIP"


# ------------------------------------------------------------------ PDF 读取
def _read_pages(path):
    """返回每页文本列表；优先 pymupdf，其次 pypdf / PyPDF2；都不可用返回 None。"""
    try:
        import pymupdf  # type: ignore
        doc = pymupdf.open(path)
        out = [page.get_text("text") for page in doc]
        doc.close()
        return out
    except Exception:
        pass
    for mod in ("pypdf", "PyPDF2"):
        try:
            m = __import__(mod)
            reader = m.PdfReader(path)
            return [(p.extract_text() or "") for p in reader.pages]
        except Exception:
            continue
    return None


def _count_lines(page_text):
    return sum(1 for ln in (page_text or "").splitlines() if ln.strip())


def _term_count(pages, term):
    low = term.lower()
    return sum((p or "").lower().count(low) for p in pages)


# ------------------------------------------------------------------ 检查项
def lint_source_pdf_rows(pdf_path, terms=None, min_lines=50, last_fill_min=0.6,
                         full_pdf=None):
    """返回 [(label, value, status), ...]。"""
    rows = []
    pages = _read_pages(pdf_path)
    if pages is None:
        rows.append(("源程序 PDF 体检", "无法读取 PDF 文本（缺 pymupdf/pypdf）", SKIP))
        return rows
    if not pages:
        rows.append(("源程序 PDF 体检", "PDF 无页面", FAIL))
        return rows

    counts = [_count_lines(p) for p in pages]

    # 1) 每页非空行数 ≥ min_lines
    thin = [(i + 1, c) for i, c in enumerate(counts) if c < min_lines]
    if thin:
        sample = "、".join("P%d=%d行" % (pg, c) for pg, c in thin[:6])
        more = "…" if len(thin) > 6 else ""
        rows.append(("每页非空行数 ≥ %d" % min_lines,
                     "%d/%d 页不足：%s%s" % (len(thin), len(pages), sample, more),
                     FAIL))
    else:
        rows.append(("每页非空行数 ≥ %d" % min_lines,
                     "全部 %d 页达标（min=%d）" % (len(pages), min(counts)), PASS))

    # 2) 末页填充率（末页行数 / min_lines）——只告警，不判 FAIL
    last = counts[-1]
    ratio = last / float(min_lines) if min_lines else 0
    if ratio >= last_fill_min:
        rows.append(("末页行数填充率 ≥ %.0f%%" % (last_fill_min * 100),
                     "%d 行（%.0f%%）" % (last, ratio * 100), PASS))
    else:
        rows.append(("末页行数填充率 ≥ %.0f%%" % (last_fill_min * 100),
                     "%d 行（%.0f%%，偏薄）" % (last, ratio * 100), WARN))

    # 3) 关键词必须出现在交存切片内
    if terms:
        missing, present = [], []
        for t in terms:
            c = _term_count(pages, t)
            if c > 0:
                present.append("%s×%d" % (t, c))
            else:
                missing.append(t)
        if missing:
            detail = "缺失：%s" % "、".join(missing)
            # 有完整版时，区分「本来就少」还是「被切片裁掉」
            if full_pdf and os.path.exists(full_pdf):
                fpages = _read_pages(full_pdf)
                if fpages:
                    cut = [t for t in missing if _term_count(fpages, t) > 0]
                    if cut:
                        detail += "（完整版存在、交存切片被裁掉：%s）" % "、".join(cut)
            rows.append(("技术实体在交存切片内可搜", detail, FAIL))
        else:
            rows.append(("技术实体在交存切片内可搜",
                         "%d/%d：%s" % (len(present), len(terms), "、".join(present[:6])),
                         PASS))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="源程序 PDF 体检（行密度/末页/关键词）")
    ap.add_argument("pdf", help="源程序鉴别材料 PDF")
    ap.add_argument("--terms", default="",
                    help="技术特点中的技术实体，逗号分隔；逐个断言在交存 PDF 内可搜到")
    ap.add_argument("--min-lines", type=int, default=50, help="每页最少非空行数（默认 50）")
    ap.add_argument("--last-fill-min", type=float, default=0.6,
                    help="末页行数 / min-lines 的最低比例（默认 0.6）")
    ap.add_argument("--full-pdf", default="", help="完整版源程序 PDF（用于判断关键词是否被切片裁掉）")
    args = ap.parse_args(argv)

    if not os.path.isfile(args.pdf):
        print("错误：找不到文件 %s" % args.pdf, file=sys.stderr)
        return 2
    terms = [t.strip() for t in args.terms.split(",") if t.strip()]
    rows = lint_source_pdf_rows(args.pdf, terms, args.min_lines, args.last_fill_min,
                                args.full_pdf or None)
    print("=" * 78)
    for label, val, st in rows:
        print("[%s] %s：%s" % (st, label, val))
    failed = sum(1 for *_, st in rows if st == FAIL)
    print("结果：%s" % ("全部通过" if failed == 0 else "%d 项 FAIL" % failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
