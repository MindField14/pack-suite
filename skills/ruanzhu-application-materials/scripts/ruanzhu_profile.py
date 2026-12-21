#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""软著申报档案 profile.yaml：单一配置驱动 + 幂等 apply。

背景（2026-12 实测）：8 套材料每改一次口径（中文文件名、去封面、日期、重排源程序），
都要写一次性脚本在 8 套 × 多份文件间同步。本脚本把口径收敛为每套一份 profile.yaml：

    python ruanzhu_profile.py init   <材料根> [--name .. --owner .. --completion-date .. --tag ..]
    python ruanzhu_profile.py validate <profile.yaml>
    python ruanzhu_profile.py apply  <profile.yaml> [--verify]   # 中文改名 + manifest + application_form.json
    python ruanzhu_profile.py apply-all <套根目录> [--verify]

profile 只存「口径」，不存正文文案：50 字字段与主要功能仍以 Explanation.txt / 技术文档为准，
apply 时由 gen_application_form.py 汇总进 01-交付件/application_form.json。
不依赖 PyYAML：自带一个只支持本项目用到的 YAML 子集（嵌套映射 + 标量 + 内联列表）的解析器。
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ALLOWED_TAGS = [
    "APP", "游戏软件", "教育软件", "金融软件", "医疗软件", "地理信息软件",
    "云计算软件", "信息安全软件", "大数据软件", "人工智能软件", "VR软件",
    "5G软件", "小程序", "物联网软件", "智慧城市软件",
]
NAME_SUFFIX = ("系统", "平台", "软件", "工具", "程序", "助手")
BAD_NAME_WORDS = ["中国", "中华", "全国", "国家", "第一", "最强", "最全"]

DEFAULTS = {
    "software": {"full_name": "", "short_name": "", "version": "V1.0", "owner": ""},
    "dates": {"completion_date": "", "application_date": "", "first_publication": ""},
    "project": {
        "kind": "backend",             # backend | fullstack
        "stack": "Python 3.12 + Flask 3.1 + SQLite 3",
        "database": "SQLite",
        "languages": ["Python"],
        "source_lines": 0,
        "source_pages": 0,
        "min_source_pages": 45,        # 纯后端可 49/50；fullstack 设 60
        "domain": "",
        "source_root": "",
    },
    "tech": {"tag": "", "tag_reason": "", "text": "", "terms_in_source": []},
    "naming": {
        "source_template": "{name}——源码.{ext}",
        "doc_template": "{name}——技术文档.{ext}",
    },
    "online": {"submission_mode": "first", "tech_tag_required": True},
}


# ------------------------------------------------------------------ YAML 子集
def _parse_scalar(s):
    s = s.strip()
    if not s:
        return ""
    if (len(s) >= 2) and s[0] == s[-1] and s[0] in "'\"":
        inner = s[1:-1]
        if s[0] == '"':
            inner = inner.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")
        return inner
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(x) for x in inner.split(",")]
    low = s.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


def yaml_load(text):
    """最小 YAML 子集解析：嵌套映射 + 标量 + 内联/短横线列表。"""
    root = {}
    stack = [(-1, root)]  # (indent, container)

    def new_container(parent, key, is_list):
        cont = [] if is_list else {}
        parent[key] = cont
        return cont

    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()

        # 短横线列表项：- value
        if line.startswith("- ") or line == "-":
            val = line[2:].strip() if line.startswith("- ") else ""
            while len(stack) > 1 and stack[-1][0] >= indent:
                stack.pop()
            parent = stack[-1][1]
            if isinstance(parent, list):
                parent.append(_parse_scalar(val))
            continue

        if ":" not in line:
            continue
        key, _, rest = line.partition(":")
        key = key.strip()
        rest = rest.strip()

        while len(stack) > 1 and stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if not isinstance(parent, dict):
            continue

        if rest == "":
            # 看下一行是否是列表项
            nxt = None
            for j in range(i, len(lines)):
                if lines[j].strip() and not lines[j].lstrip().startswith("#"):
                    nxt = lines[j]
                    break
            if nxt is not None and nxt.strip().startswith("- "):
                cont = new_container(parent, key, True)
                stack.append((indent, cont))
            else:
                cont = new_container(parent, key, False)
                stack.append((indent, cont))
        else:
            parent[key] = _parse_scalar(rest)
    return root


def _scalar_out(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if s == "":
        return '""'
    if s in ("true", "false", "yes", "no"):
        return '"%s"' % s
    if re.search(r"[:#\[\]{},&*?|>\-<>=!%@`\"']", s) or s != s.strip():
        return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return s


def yaml_dump(data, indent=0):
    lines = []
    pad = " " * indent
    for k, v in data.items():
        if isinstance(v, dict):
            lines.append("%s%s:" % (pad, k))
            lines.extend(yaml_dump(v, indent + 2))
        elif isinstance(v, list):
            if not v:
                lines.append("%s%s: []" % (pad, k))
            else:
                lines.append("%s%s: [%s]" % (pad, k, ", ".join(_scalar_out(x) for x in v)))
        else:
            lines.append("%s%s: %s" % (pad, k, _scalar_out(v)))
    return lines


def _deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_profile(path):
    """读取 profile.yaml（或 .json），补默认值后返回 dict。"""
    raw = open(path, encoding="utf-8").read()
    if path.lower().endswith(".json"):
        data = json.loads(raw)
    else:
        try:
            import yaml  # type: ignore
            data = yaml.safe_load(raw) or {}
        except Exception:
            data = yaml_load(raw)
    return _deep_merge(DEFAULTS, data)


def save_profile(profile, path):
    if path.lower().endswith(".json"):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(profile, fh, ensure_ascii=False, indent=2)
    else:
        header = "# 软著申报档案（单一配置，ruanzhu_profile.py apply 会按它生成 application_form.json）\n"
        text = header + "\n".join(yaml_dump(profile)) + "\n"
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)


def profile_hash(profile):
    canon = json.dumps(_deep_merge(DEFAULTS, profile), ensure_ascii=False, sort_keys=True,
                       separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()[:16]


# ------------------------------------------------------------------ 校验
def validate_profile(profile, root=None):
    """返回 [(级别, 项, 说明)]，级别 ∈ PASS/WARN/FAIL。"""
    rows = []
    sw = profile.get("software", {})
    name = (sw.get("full_name") or "").strip()
    if not name:
        rows.append(("FAIL", "软件全称", "为空"))
    else:
        ok_len = 5 <= len(name) <= 30
        rows.append(("PASS" if ok_len else "WARN", "全称长度 5–30", "%d 字" % len(name)))
        rows.append(("PASS" if name.endswith(NAME_SUFFIX) else "WARN",
                     "名称后缀合法", name[-2:]))
        bad = [w for w in BAD_NAME_WORDS if w in name]
        rows.append(("FAIL" if bad else "PASS", "名称无违禁词",
                     "、".join(bad) if bad else "无"))
    rows.append(("PASS" if sw.get("version") else "FAIL", "版本号", sw.get("version", "")))
    rows.append(("PASS" if sw.get("owner") else "FAIL", "著作权人", sw.get("owner", "")))

    dates = profile.get("dates", {})
    cd = (dates.get("completion_date") or "").strip()
    ad = (dates.get("application_date") or "").strip()
    today = datetime.date.today().isoformat()
    ok_fmt = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", cd))
    rows.append(("PASS" if ok_fmt else "FAIL", "开发完成日期格式",
                 cd or "缺失（YYYY-MM-DD）"))
    if ok_fmt:
        rows.append(("PASS" if cd <= today else "FAIL", "完成日期不晚于今天", cd))
        if ad:
            rows.append(("PASS" if cd <= ad else "FAIL",
                         "完成日期不晚于申请日", "%s ≤ %s" % (cd, ad)))

    tech = profile.get("tech", {})
    tag = tech.get("tag", "")
    rows.append(("PASS" if tag in ALLOWED_TAGS else "FAIL",
                 "技术特点标签（在线必选）", tag or "缺失"))
    tt = tech.get("text", "") or ""
    rows.append(("PASS" if len(tt) <= 100 else "FAIL",
                 "技术特点文字 ≤100 字符", "%d 字符" % len(tt)))

    proj = profile.get("project", {})
    langs = proj.get("languages") or []
    rows.append(("PASS" if langs else "WARN", "编程语言", "、".join(langs) or "缺失"))
    kind = proj.get("kind", "backend")
    rows.append(("PASS" if kind in ("backend", "fullstack") else "WARN", "项目形态", kind))

    if root and os.path.isdir(root):
        exp = os.path.join(root, "01-交付件", "Explanation.txt")
        if not os.path.exists(exp):
            exp = os.path.join(root, "Explanation.txt")
        rows.append(("PASS" if os.path.isfile(exp) else "FAIL",
                     "Explanation.txt", "存在" if os.path.isfile(exp) else "缺失"))
    return rows


# ------------------------------------------------------------------ apply
def _find_in_dirs(root, filename):
    for sub in ("01-交付件", "02-源件", "MD", ""):
        d = os.path.join(root, sub) if sub else root
        p = os.path.join(d, filename)
        if os.path.isfile(p):
            return p
    return None


def rename_deliverables(profile, root):
    """把 source-code.* / technical-documentation.* 幂等改成中文交付件名。"""
    name = profile["software"]["full_name"]
    naming = profile.get("naming", {})
    mapping = {
        "source-code.txt": naming.get("source_template", "{name}——源码.{ext}"),
        "source-code.docx": naming.get("source_template", "{name}——源码.{ext}"),
        "source-code.pdf": naming.get("source_template", "{name}——源码.{ext}"),
        "technical-documentation.md": naming.get("doc_template", "{name}——技术文档.{ext}"),
        "technical-documentation.docx": naming.get("doc_template", "{name}——技术文档.{ext}"),
        "technical-documentation.pdf": naming.get("doc_template", "{name}——技术文档.{ext}"),
    }
    results = []
    for sub in ("01-交付件", "02-源件", "MD"):
        d = os.path.join(root, sub)
        if not os.path.isdir(d):
            continue
        for old, tpl in mapping.items():
            src = os.path.join(d, old)
            if not os.path.isfile(src):
                continue
            ext = old.rsplit(".", 1)[1]
            dst = os.path.join(d, tpl.format(name=name, ext=ext))
            if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(dst)):
                continue
            if os.path.exists(dst) and os.path.normcase(src) != os.path.normcase(dst):
                results.append(("skip", src, dst, "目标已存在"))
                continue
            os.rename(src, dst)
            results.append(("renamed", os.path.basename(src), os.path.basename(dst), ""))
    return results


def rebuild_manifest(profile, root, form=None):
    """按实际目录重扫 manifest.json，并写入 profile_hash / tech_tag。"""
    mpath = os.path.join(root, "manifest.json")
    manifest = {}
    if os.path.isfile(mpath):
        try:
            manifest = json.load(open(mpath, encoding="utf-8"))
        except Exception:
            manifest = {}
    sw = profile["software"]
    proj = profile.get("project", {})
    tech = profile.get("tech", {})

    files = []
    for sub in ("01-交付件", "02-源件"):
        d = os.path.join(root, sub)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if f.startswith("~$") or f.startswith("."):
                continue
            p = os.path.join(d, f)
            if os.path.isfile(p):
                files.append("%s/%s" % (sub, f))
    md = os.path.join(root, "MD")
    if os.path.isdir(md):
        for f in sorted(os.listdir(md)):
            if f.lower().endswith((".md", ".txt")) and not f.startswith("~$"):
                p = os.path.join(md, f)
                if os.path.isfile(p) and f not in ("Function.md", "function.md"):
                    files.append("MD/%s" % f)
    if os.path.isfile(os.path.join(root, "03-取证", "verify.txt")):
        files.append("03-取证/verify.txt")

    manifest.update({
        "name": sw.get("full_name", ""),
        "version": sw.get("version", "V1.0"),
        "owner": sw.get("owner", ""),
        "mode": "首次申请" if profile.get("online", {}).get("submission_mode", "first") == "first"
                else profile.get("online", {}).get("submission_mode"),
        "domain": proj.get("domain", ""),
        "language": "、".join(proj.get("languages") or []),
        "stack": proj.get("stack", ""),
        "source_lines": proj.get("source_lines", 0),
        "source_pages": proj.get("source_pages", 0),
        "tech_tag": tech.get("tag", ""),
        "profile_hash": profile_hash(profile),
        "application_form": "01-交付件/application_form.json",
        "files": sorted(set(files)),
    })
    with open(mpath, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
    return manifest


def archive_legacy_advice(root):
    """《申请表栏目建议.txt》已并入 Explanation.txt：归档旧文件，避免两份口径打架。"""
    moved = []
    bak_dir = os.path.join(root, "04-备份")
    pairs = [
        (os.path.join(root, "01-交付件", "申请表栏目建议.txt"),
         os.path.join(bak_dir, "已合并-申请表栏目建议.txt")),
        (os.path.join(root, "MD", "申请表栏目建议.txt"),
         os.path.join(bak_dir, "已合并-MD-申请表栏目建议.txt")),
    ]
    for src, dst in pairs:
        if not os.path.isfile(src):
            continue
        os.makedirs(bak_dir, exist_ok=True)
        if os.path.exists(dst):
            os.remove(src)          # 备份已在，旧位置不再保留
        else:
            shutil.move(src, dst)
        moved.append((os.path.relpath(src, root), os.path.relpath(dst, root)))
    return moved


def apply_profile(profile_path, verify=False, quiet=False):
    profile = load_profile(profile_path)
    root = os.path.dirname(os.path.abspath(profile_path))

    # 1) 中文命名（幂等）
    renames = rename_deliverables(profile, root)

    # 2) 机读申请表 + 合并版 Explanation.txt
    from gen_application_form import build_form, render_explanation  # 延迟导入
    form = build_form(profile, root)
    out_dir = os.path.join(root, "01-交付件")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "application_form.json")
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(form, fh, ensure_ascii=False, indent=2)
    md_dir = os.path.join(root, "MD")
    if os.path.isdir(md_dir):
        with open(os.path.join(md_dir, "application_form.json"), "w",
                  encoding="utf-8", newline="\n") as fh:
            json.dump(form, fh, ensure_ascii=False, indent=2)

    expl_text = render_explanation(form, profile)
    with open(os.path.join(out_dir, "Explanation.txt"), "w",
              encoding="utf-8", newline="\n") as fh:
        fh.write(expl_text)
    if os.path.isdir(md_dir):
        with open(os.path.join(md_dir, "Explanation.txt"), "w",
                  encoding="utf-8", newline="\n") as fh:
            fh.write(expl_text)
    archived = archive_legacy_advice(root)

    # 3) manifest
    manifest = rebuild_manifest(profile, root, form)

    if not quiet:
        print("apply: %s" % root)
        for action, a, b, note in renames:
            print("  %s: %s -> %s%s" % (action, a, b, ("（%s）" % note) if note else ""))
        if not renames:
            print("  命名：已是目标命名，无改动")
        print("  Explanation.txt：已重写（字段原文 + 填报口径与自检，合并版）")
        for a, b in archived:
            print("  归档：%s -> %s" % (a, b))
        print("  application_form.json：%s 字段，warnings=%d"
              % (len(form["fields"]) + 1, len(form["warnings"])))
        print("  manifest：%d 个文件，profile_hash=%s"
              % (len(manifest["files"]), manifest["profile_hash"]))
        for w in form["warnings"]:
            print("  WARN: %s" % w)

    rc = 0
    if verify:
        vscript = os.path.join(HERE, "verify_deliverables.py")
        cmd = [sys.executable, vscript, root, "--profile", os.path.abspath(profile_path),
               "--cover-meta"]
        sr = profile.get("project", {}).get("source_root") or ""
        sr_abs = sr if os.path.isabs(sr) else os.path.join(root, sr)
        if not os.path.isdir(sr_abs):
            for cand in ("backend", "app"):
                if os.path.isdir(os.path.join(root, cand)):
                    sr_abs = os.path.join(root, cand)
                    break
        if os.path.isdir(sr_abs):
            cmd += ["--source-root", sr_abs]
        r = subprocess.run(cmd)
        rc = r.returncode
    return rc


# ------------------------------------------------------------------ init
def init_profile(root, args):
    root = os.path.abspath(root)
    profile = copy.deepcopy(DEFAULTS)

    manifest = {}
    mp = os.path.join(root, "manifest.json")
    if os.path.isfile(mp):
        try:
            manifest = json.load(open(mp, encoding="utf-8"))
        except Exception:
            manifest = {}

    name = args.name or manifest.get("name") or ""
    if not name:
        for cand in (os.path.join(root, "02-源件", "name.txt"), os.path.join(root, "MD", "name.txt"),
                     os.path.join(root, "name.txt")):
            if os.path.isfile(cand):
                name = open(cand, encoding="utf-8").read().strip().splitlines()[0].strip()
                break
    profile["software"]["full_name"] = name
    profile["software"]["version"] = args.version or manifest.get("version") or "V1.0"
    profile["software"]["owner"] = args.owner or manifest.get("owner") or ""

    profile["project"]["domain"] = args.domain or manifest.get("domain") or ""
    profile["project"]["stack"] = args.stack or manifest.get("stack") or profile["project"]["stack"]
    profile["project"]["database"] = args.database or profile["project"]["database"]
    profile["project"]["source_lines"] = int(args.source_lines or manifest.get("source_lines") or 0)
    profile["project"]["source_pages"] = int(args.source_pages or manifest.get("source_pages") or 0)
    profile["project"]["kind"] = args.kind or "backend"
    profile["project"]["min_source_pages"] = 60 if profile["project"]["kind"] == "fullstack" else 45
    if args.language:
        profile["project"]["languages"] = [x.strip() for x in args.language.split(",") if x.strip()]
    if args.source_root:
        profile["project"]["source_root"] = args.source_root

    # 从 Explanation.txt 借默认值
    expl_path = _find_in_root(root, "Explanation.txt")
    expl = {}
    if expl_path:
        from gen_application_form import parse_explanation, get_expl_field
        expl = parse_explanation(expl_path)
        if not profile["software"]["full_name"]:
            profile["software"]["full_name"] = expl.get("软件全称", "")
        if not profile["software"]["owner"]:
            profile["software"]["owner"] = expl.get("著作权人", "")
        if not profile["project"]["domain"]:
            profile["project"]["domain"] = get_expl_field(expl, "domain")
        if not args.tech_text:
            profile["tech"]["text"] = get_expl_field(expl, "tech_text")[:100]
        # 源程序量兜底：从源码 txt 数非空行
        if not profile["project"]["source_lines"]:
            txt = _find_in_root(root, "——源码.txt") or _find_in_root(root, "source-code.txt")
            if txt:
                try:
                    raw = open(txt, encoding="utf-8", errors="replace").read()
                    profile["project"]["source_lines"] = sum(1 for x in raw.splitlines() if x.strip())
                except Exception:
                    pass

    if args.tech_text:
        profile["tech"]["text"] = args.tech_text
    if args.completion_date:
        profile["dates"]["completion_date"] = args.completion_date
    if args.application_date:
        profile["dates"]["application_date"] = args.application_date

    # 标签：显式指定或按领域/名称推荐
    if args.tag:
        profile["tech"]["tag"] = args.tag
        profile["tech"]["tag_reason"] = args.tag_reason or "profile 显式指定"
    else:
        from gen_application_form import suggest_tag
        tag, reason = suggest_tag(profile, expl)
        profile["tech"]["tag"] = tag
        profile["tech"]["tag_reason"] = args.tag_reason or reason

    if args.terms:
        profile["tech"]["terms_in_source"] = [x.strip() for x in args.terms.split(",") if x.strip()]

    out = os.path.join(root, "profile.yaml")
    save_profile(profile, out)
    print("已写入：%s" % out)
    return out


def _find_in_root(root, filename):
    for sub in ("01-交付件", "02-源件", "MD", ""):
        d = os.path.join(root, sub) if sub else root
        p = os.path.join(d, filename)
        if os.path.isfile(p):
            return p
        if os.path.isdir(d):
            for f in os.listdir(d):
                if f.endswith(filename):
                    return os.path.join(d, f)
    return None


# ------------------------------------------------------------------ CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description="软著申报档案 profile.yaml 管理")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="在材料根目录生成 profile.yaml")
    p_init.add_argument("root")
    p_init.add_argument("--name", default="")
    p_init.add_argument("--version", default="")
    p_init.add_argument("--owner", default="")
    p_init.add_argument("--completion-date", default="")
    p_init.add_argument("--application-date", default="")
    p_init.add_argument("--tag", default="")
    p_init.add_argument("--tag-reason", default="")
    p_init.add_argument("--tech-text", default="")
    p_init.add_argument("--terms", default="", help="交存源程序须可搜到的技术实体，逗号分隔")
    p_init.add_argument("--kind", default="backend", choices=["backend", "fullstack"])
    p_init.add_argument("--stack", default="")
    p_init.add_argument("--database", default="")
    p_init.add_argument("--language", default="")
    p_init.add_argument("--domain", default="")
    p_init.add_argument("--source-lines", type=int, default=0)
    p_init.add_argument("--source-pages", type=int, default=0)
    p_init.add_argument("--source-root", default="")

    p_val = sub.add_parser("validate", help="校验 profile.yaml")
    p_val.add_argument("profile")

    p_apply = sub.add_parser("apply", help="改名 + manifest + application_form.json（幂等）")
    p_apply.add_argument("profile")
    p_apply.add_argument("--verify", action="store_true", help="apply 完直接跑 verify_deliverables")

    p_all = sub.add_parser("apply-all", help="对套根目录下所有 profile.yaml 依次 apply")
    p_all.add_argument("sets_root")
    p_all.add_argument("--verify", action="store_true")

    args = ap.parse_args(argv)

    if args.cmd == "init":
        if not os.path.isdir(args.root):
            print("错误：目录不存在 %s" % args.root, file=sys.stderr)
            return 2
        init_profile(args.root, args)
        return 0

    if args.cmd == "validate":
        if not os.path.isfile(args.profile):
            print("错误：找不到 %s" % args.profile, file=sys.stderr)
            return 2
        prof = load_profile(args.profile)
        root = os.path.dirname(os.path.abspath(args.profile))
        rows = validate_profile(prof, root)
        failed = 0
        for st, k, v in rows:
            print("[%s] %s：%s" % (st, k, v))
            failed += (st == "FAIL")
        print("结果：%s" % ("通过" if failed == 0 else "%d 项 FAIL" % failed))
        return 0 if failed == 0 else 1

    if args.cmd == "apply":
        if not os.path.isfile(args.profile):
            print("错误：找不到 %s" % args.profile, file=sys.stderr)
            return 2
        return apply_profile(args.profile, verify=args.verify)

    if args.cmd == "apply-all":
        base = os.path.abspath(args.sets_root)
        if not os.path.isdir(base):
            print("错误：目录不存在 %s" % base, file=sys.stderr)
            return 2
        rc = 0
        n = 0
        for d in sorted(os.listdir(base)):
            p = os.path.join(base, d, "profile.yaml")
            if os.path.isfile(p):
                n += 1
                rc |= apply_profile(p, verify=args.verify)
        print("apply-all：处理 %d 套，exit=%d" % (n, rc))
        return rc

    return 0


if __name__ == "__main__":
    sys.exit(main())
