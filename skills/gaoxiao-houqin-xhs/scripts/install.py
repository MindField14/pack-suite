#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gaoxiao-houqin-xhs 多 Agent 安装器。

把当前技能目录安装到下列客户端（默认用户级，--scope project 为项目级）：
  workbuddy    WorkBuddy     ~/.workbuddy/skills/     / .workbuddy/skills/
  claude-code  Claude Code   ~/.claude/skills/        / .claude/skills/
  codex        Codex          ~/.agents/skills/        / .agents/skills/
  qoder-cn     Qoder 中国版   ~/.qoder-cn/skills/      / .qoder/skills/
  qoder        Qoder 国际版   ~/.qoder/skills/         / .qoder/skills/
  zcode        ZCode         ~/.zcode/skills/         / .zcode/skills/

常用命令：
  python scripts/install.py --list
  python scripts/install.py --target workbuddy
  python scripts/install.py --target claude-code --scope project
  python scripts/install.py --target codex
  python scripts/install.py --target qoder-cn
  python scripts/install.py --target zcode
  python scripts/install.py --target all
  python scripts/install.py --target codex --uninstall
  python scripts/install.py --target zcode --dry-run

只使用标准库；默认复制目录（debug 时自动排除 .git / __pycache__），不建符号链接。
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SKILL_NAME = "gaoxiao-houqin-xhs"

TARGETS = {
    "workbuddy": {
        "label": "WorkBuddy",
        "user": (".workbuddy", "skills"),
        "project": (".workbuddy", "skills"),
        "trigger": "$gaoxiao-houqin-xhs 或描述匹配",
    },
    "claude-code": {
        "label": "Claude Code",
        "user": (".claude", "skills"),
        "project": (".claude", "skills"),
        "trigger": "/gaoxiao-houqin-xhs 或描述匹配",
    },
    "codex": {
        "label": "Codex",
        "user": (".agents", "skills"),
        "project": (".agents", "skills"),
        "trigger": "$gaoxiao-houqin-xhs",
    },
    "qoder-cn": {
        "label": "Qoder（中国版）",
        "user": (".qoder-cn", "skills"),
        "project": (".qoder", "skills"),
        "trigger": "/gaoxiao-houqin-xhs",
    },
    "qoder": {
        "label": "Qoder（国际版）",
        "user": (".qoder", "skills"),
        "project": (".qoder", "skills"),
        "trigger": "/gaoxiao-houqin-xhs",
    },
    "zcode": {
        "label": "ZCode",
        "user": (".zcode", "skills"),
        "project": (".zcode", "skills"),
        "trigger": "$gaoxiao-houqin-xhs",
    },
}
ALL_ORDER = ["workbuddy", "claude-code", "codex", "qoder-cn", "qoder", "zcode"]
ALIASES = {"claude": "claude-code"}

IGNORE_NAMES = {
    ".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".idea", ".vscode",
    ".venv", "venv", ".DS_Store", "Thumbs.db",
}


def _ignore(_dir, names):
    return {
        n for n in names
        if n in IGNORE_NAMES
        or n.endswith((".pyc", ".pyo", ".tmp"))
        or n.startswith("~$")
    }


def _is_ours(dest: Path) -> bool:
    p = dest / "SKILL.md"
    if not p.is_file():
        return False
    try:
        head = p.read_text(encoding="utf-8", errors="replace")[:800]
    except OSError:
        return False
    return re.search(r"^\s*name:\s*gaoxiao-houqin-xhs\s*$", head, re.M) is not None


def _base_dir(target: str, scope: str, home: Path, project: Path) -> Path:
    parts = TARGETS[target]["user" if scope == "user" else "project"]
    return (home if scope == "user" else project).joinpath(*parts)


def parse_targets(raw):
    if not raw:
        return []
    selected = []
    for group in raw:
        for tok in group.split(","):
            tok = tok.strip().lower().replace("_", "-")
            if not tok:
                continue
            if tok == "all":
                names = ALL_ORDER
            elif tok in ALIASES:
                names = [ALIASES[tok]]
            elif tok in TARGETS:
                names = [tok]
            else:
                raise SystemExit(
                    f"未知目标：{tok}（可选：{', '.join(ALL_ORDER)} 或 all）"
                )
            for n in names:
                if n not in selected:
                    selected.append(n)
    return selected


def cmd_list(targets, home, project):
    for t in (targets or ALL_ORDER):
        cfg = TARGETS[t]
        print(f"{cfg['label']} ({t}) — 触发：{cfg['trigger']}")
        for scope in ("user", "project"):
            dest = _base_dir(t, scope, home, project) / SKILL_NAME
            if _is_ours(dest):
                state = "installed"
            elif dest.exists():
                state = "exists (不是本技能)"
            else:
                state = "not installed"
            print(f"  {scope:7s} {dest}  [{state}]")


def cmd_install(t, scope, home, project, args):
    cfg = TARGETS[t]
    dest = _base_dir(t, scope, home, project) / SKILL_NAME
    try:
        if dest.resolve().is_relative_to(SKILL_ROOT.resolve()):
            print(f"[错误] 目标位于技能源目录内部，拒绝安装到自身：{dest}")
            return "error"
    except ValueError:
        pass

    if dest.exists():
        if not args.force:
            print(f"[已存在] {cfg['label']}（{scope}）：{dest}")
            print("         已跳过；要覆盖请加 --force。")
            return "skip"
        if not _is_ours(dest):
            print(f"[错误] 目标已存在且不是 {SKILL_NAME}，拒绝自动覆盖：{dest}")
            print("         请先手动确认并删除该目录。")
            return "error"
        if args.dry_run:
            print(f"[dry-run] 将覆盖 {cfg['label']}（{scope}）-> {dest}")
            return "ok"
        shutil.rmtree(dest)

    if args.dry_run:
        print(f"[dry-run] 将安装 {cfg['label']}（{scope}）-> {dest}")
        return "ok"

    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SKILL_ROOT, dest, ignore=_ignore)
    if not (dest / "SKILL.md").is_file():
        print(f"[错误] 安装后未找到 SKILL.md：{dest}")
        return "error"
    print(f"[OK] {cfg['label']}（{scope}）-> {dest}")
    return "ok"


def cmd_uninstall(t, scope, home, project, args):
    cfg = TARGETS[t]
    dest = _base_dir(t, scope, home, project) / SKILL_NAME
    if not dest.exists():
        print(f"[跳过] {cfg['label']}（{scope}）未安装：{dest}")
        return "skip"
    if not dest.is_dir() or not _is_ours(dest):
        print(f"[错误] {dest} 不存在 SKILL.md(name: {SKILL_NAME})，拒绝删除。")
        return "error"
    if args.dry_run:
        print(f"[dry-run] 将卸载 {cfg['label']}（{scope}）：{dest}")
        return "ok"
    shutil.rmtree(dest)
    print(f"[已卸载] {cfg['label']}（{scope}）：{dest}")
    return "ok"


def main(argv=None):
    p = argparse.ArgumentParser(
        description="把 gaoxiao-houqin-xhs 安装到 WorkBuddy / Claude Code / Codex / Qoder / ZCode",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例：\n"
               "  python scripts/install.py --list\n"
               "  python scripts/install.py --target workbuddy\n"
               "  python scripts/install.py --target claude-code --scope project\n"
               "  python scripts/install.py --target all\n"
               "  python scripts/install.py --target codex --uninstall",
    )
    p.add_argument("--target", action="append", metavar="NAME",
                   help="workbuddy | claude-code | codex | qoder-cn | qoder | zcode | all（可重复或用逗号）")
    p.add_argument("--scope", choices=["user", "project"], default="user",
                   help="user=用户级目录（默认），project=当前项目目录")
    p.add_argument("--project-dir", default=None, help="项目目录，配合 --scope project（默认当前目录）")
    p.add_argument("--home-dir", default=None, help="覆盖用户主目录（测试用）")
    p.add_argument("--list", action="store_true", help="列出各 Agent 目录的安装状态")
    p.add_argument("--uninstall", action="store_true", help="从所选目标卸载")
    p.add_argument("--force", action="store_true", help="目标已存在时覆盖（仅允许覆盖本技能目录）")
    p.add_argument("--dry-run", action="store_true", help="只打印将做什么，不写盘")
    args = p.parse_args(argv)

    home = Path(args.home_dir).expanduser() if args.home_dir else Path.home()
    project = Path(args.project_dir).expanduser().resolve() if args.project_dir else Path.cwd()
    targets = parse_targets(args.target)

    if args.list:
        cmd_list(targets, home, project)
        return 0
    if not targets:
        p.print_help()
        return 2

    results = []
    for t in targets:
        if args.uninstall:
            results.append(cmd_uninstall(t, args.scope, home, project, args))
        else:
            results.append(cmd_install(t, args.scope, home, project, args))
    return 1 if "error" in results else 0


if __name__ == "__main__":
    raise SystemExit(main())
