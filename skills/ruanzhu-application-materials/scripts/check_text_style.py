#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""技术文档「AI 味」体检 —— 软著材料交付前的自检脚本。

为什么需要它：
    软著技术文档/说明书多由大模型起草，交到审查端时可能被跑 AIGC 检测。
    实测发现，被判「AI 生成」的文档**往往没有套话词**（"综上所述""值得注意的是"
    一个都没有），真正的机器味藏在三个地方：

      1. 句子太长且均匀 —— 通篇是「参数表流水句」：一句话把界面上所有元素
         一口气说完，平均句长 60+ 字，几乎没有短句。
      2. 列举靠符号堆叠 —— 顿号、斜杠、箭头被当成组织手段，
         「通过 / 带警告通过 / 打回 / 未运行」「构思 → 文献 → 假设 → 实验」。
      3. 括号里塞参数 —— 「思考强度（默认 / 关 / 低 / 高 / 极高五档）」。

    这三样合起来，读感是"信息密度均匀、节奏单一"，正是检测模型最敏感的模式。

判定阈值取自人写中文技术文档的常见分布（本脚本随附实测基线，可自行调）。

用法：
    python check_text_style.py technical-documentation.md
    python check_text_style.py source.txt --quiet     # 只输出结论行

退出码：0 全部达标；1 有未达标项（方便接进 CI 或批处理）。
"""

from __future__ import annotations

import argparse
import re
import statistics
import sys

# ---------------------------------------------------------------- 判定阈值
LIMITS = {
    "avg_len": (40.0, "低于此值", "句子平均长度（汉字数）"),
    "short_ratio": (15.0, "高于此值", "短句（<15 字）占比 %"),
    "long_ratio": (15.0, "低于此值", "超长句（>60 字）占比 %"),
    "slash": (8.0, "低于此值", "斜杠密度（个/千汉字）"),
    "arrow": (3.0, "低于此值", "箭头密度（个/千汉字）"),
    "paren": (10.0, "低于此值", "括号密度（个/千汉字）"),
    "boilerplate": (0, "等于此值", "AI 套话词个数"),
}

# 起手就是这些词的句子，基本可以断定是套话腔
BOILERPLATE = (
    "综上所述", "总而言之", "总的来说", "值得注意", "需要指出", "由此可见",
    "换言之", "换句话说", "首先", "其次", "再次", "此外", "因此", "从而",
    "进而", "不仅", "而且", "一方面", "另一方面", "旨在", "致力于",
    "极大地", "有效地", "显著地", "全面地", "充分地", "赋能", "助力", "打造",
)


def strip_markup(text: str) -> str:
    """去掉 Markdown 的结构行，只留正文叙述，避免表格/图片干扰统计。"""
    text = re.sub(r"^!\[.*?\]\(.*?\)$", "", text, flags=re.M)   # 图片行
    text = re.sub(r"^\|.*\|$", "", text, flags=re.M)            # 表格行
    text = re.sub(r"^#+ .*$", "", text, flags=re.M)             # 标题行
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.M)        # 列表符号
    text = re.sub(r"`[^`]*`", "", text)                         # 行内代码
    return text


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"[。！？；]", text)
    # 归一化内部空白：段落折行会留下 \n，不处理的话最长句打印出来是碎的
    cleaned = [re.sub(r"\s+", "", p) for p in parts]
    return [p for p in cleaned if len(re.findall(r"[\u4e00-\u9fff]", p)) > 2]


def profile(raw: str) -> dict:
    body = strip_markup(raw)
    zh = len(re.findall(r"[\u4e00-\u9fff]", body))
    if zh == 0:
        return {}
    sents = split_sentences(body)
    lens = [len(s) for s in sents]
    return {
        "zh": zh,
        "sent_cnt": len(sents),
        "avg_len": statistics.mean(lens),
        "cv": statistics.pstdev(lens) / statistics.mean(lens),
        "short_ratio": 100 * sum(1 for x in lens if x < 15) / len(lens),
        "long_ratio": 100 * sum(1 for x in lens if x > 60) / len(lens),
        "slash": 1000 * body.count("/") / zh,
        "arrow": 1000 * (body.count("→") + body.count("->")) / zh,
        "paren": 1000 * (body.count("（") + body.count("(")) / zh,
        "boilerplate": sum(body.count(w) for w in BOILERPLATE),
        "longest": sorted(sents, key=len, reverse=True)[:5],
    }


def check(p: dict) -> list[tuple[str, str, str, bool]]:
    """返回 [(指标, 实测, 判定, 是否达标)]"""
    rows = []
    for key, (threshold, how, label) in LIMITS.items():
        val = p[key]
        if key == "boilerplate":
            ok = val == threshold
        elif how.startswith("低于"):
            ok = val < threshold
        else:
            ok = val > threshold
        rows.append((label, f"{val:.1f}", how.replace("此值", f"{threshold}"), ok))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="技术文档 AI 味体检")
    ap.add_argument("path", help="待检文件（.md 或 .txt）")
    ap.add_argument("--quiet", action="store_true", help="只输出结论行")
    args = ap.parse_args()

    raw = open(args.path, encoding="utf-8").read()
    p = profile(raw)
    if not p:
        print("错误：文件里没有中文正文", file=sys.stderr)
        return 1

    rows = check(p)
    passed = sum(1 for *_, ok in rows if ok)

    if not args.quiet:
        print(f"文件：{args.path}")
        print(f"汉字 {p['zh']} ／ 句 {p['sent_cnt']} ／ 句长变异系数 CV {p['cv']:.3f}")
        print()
        print(f"{'检查项':<26}{'实测':>8}   {'要求':<16}判定")
        print("-" * 68)
        for label, val, req, ok in rows:
            print(f"{label:<26}{val:>8}   {req:<16}{'✅' if ok else '⚠️'}")
        print()
        if len(p["longest"]) and not rows[2][3]:
            print("最长的几句（建议拆开，或改成短句收束）：")
            for s in p["longest"]:
                print(f"  [{len(s):3d}] {s[:110]}")
            print()
        print("提示：句长不必追求 CV 越高越好。人写文档的 CV 通常在 0.6~0.9，"
              "关键是既要有 15% 以上的短句，也要允许少量长句存在。")

    verdict = "达标" if passed == len(rows) else f"{len(rows) - passed} 项未达标"
    print(f"[AI味体检] {args.path} -> {verdict}（{passed}/{len(rows)}）")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
