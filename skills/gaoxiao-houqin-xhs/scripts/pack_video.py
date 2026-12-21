# -*- coding: utf-8 -*-
"""投稿打包（图文组 / 视频篇统一一套规则，2026-12-07 整合）。

目录定式（与六图组完全一致）：
    {笔记标题}-{部门}-{平台}/
        文案.docx             ← 固定名，精简版（抬头「学校 · 部门」+ 笔记标题/正文/标签）
        六图组另加：6 张 G*_0*.jpg
        视频篇另加：{笔记标题}.mp4（与笔记标题同名）

输出：与目录同级的 {目录名}.zip，包内顶层目录名＝目录名＝zip 文件名去后缀，
zip 内容与交付目录逐字节一致（不含锁文件与多余物）。

硬规则：
- 排除 WPS 锁文件（~$ 开头）、.tmp、Thumbs.db、desktop.ini。
- 目录名、文稿名不符合定式时报错不打包；改名责任在人，脚本不擅自改。
"""
import argparse
import re
import sys
import zipfile
from pathlib import Path

EXCLUDE = ("~$",)
EXCLUDE_NAMES = {"Thumbs.db", "desktop.ini", ".DS_Store"}
BRAND_SUFFIX = re.compile(r"-.+-[^-]+$")  # -部门-平台 后缀


def visible(folder: Path):
    return [p for p in folder.iterdir()
            if not p.name.startswith(EXCLUDE) and p.name not in EXCLUDE_NAMES]


def check(folder: Path):
    """校验目录定式，返回内容文件列表。"""
    if not folder.is_dir():
        sys.exit(f"✗ 目录不存在：{folder}")
    title = folder.name
    stem = BRAND_SUFFIX.sub("", title)
    if stem == title:
        sys.exit(f"✗ 目录名缺「-部门-平台」后缀：{title}（先改名成 {title}-后勤资产处-小红书）")
    files = visible(folder)
    docx = [p for p in files if p.suffix.lower() == ".docx"]
    jpgs = sorted(p for p in files if p.suffix.lower() in (".jpg", ".jpeg"))
    mp4s = [p for p in files if p.suffix.lower() == ".mp4"]
    if len(docx) != 1 or docx[0].name != "文案.docx":
        got = "、".join(d.name for d in docx) or "无"
        sys.exit(f"✗ 文稿必须且只有一个「文案.docx」，现在有：{got}")
    if jpgs:
        if len(jpgs) != 6:
            sys.exit(f"✗ 图文组应 6 张 jpg，找到 {len(jpgs)} 张")
        mode, payload = "图文六图组", jpgs
    elif mp4s:
        if len(mp4s) != 1:
            sys.exit(f"✗ 视频篇应 1 个 mp4，找到 {len(mp4s)} 个")
        v = mp4s[0]
        if v.stem != stem:
            sys.exit(f"✗ 视频名与笔记标题不一致：{v.name} ≠ {stem}.mp4，先改名再打包")
        mode, payload = "视频篇", [v]
    else:
        sys.exit("✗ 目录里既没有 6 张 jpg 也没有 mp4，无法判断是图文组还是视频篇")
    extra = [p.name for p in files if p not in payload and p != docx[0]]
    if extra:
        print(f"⚠ 多余文件不进 zip：{extra}")
    print(f"模式：{mode}｜笔记标题：{stem}")
    return payload + [docx[0]]


def pack(folder: Path) -> Path:
    payload = check(folder)
    out = folder.parent / f"{folder.name}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in payload:
            z.write(p, f"{folder.name}/{p.name}")
            print(f"  + {folder.name}/{p.name}  ({p.stat().st_size:,} B)")
    print(f"✓ {out}")
    return out


def main():
    ap = argparse.ArgumentParser(description="投稿打包（图文/视频统一规则，排除锁文件）")
    ap.add_argument("folder", help="交付目录，如 投稿/标题-后勤资产处-小红书")
    a = ap.parse_args()
    pack(Path(a.folder))


if __name__ == "__main__":
    main()
