#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 profile.yaml + Explanation.txt + 技术文档 生成机读的 application_form.json。

解决 2026-12 实测的三个硬伤：
1. 在线表单有 50 字上限（开发/运行环境、开发工具、支持环境、开发目的、面向领域），
   自由文本的旧《申请表栏目建议.txt》看不出来，提交时才被截断 → 每个字段带 max_chars
   与 compact（按分隔符安全截断的网页填报版）。
2. 「主要功能」要求 500–1300 字，以前每次现场组织文案 → 优先取 Explanation.txt 的
   「软件的主要功能」，不足则从技术文档「功能模块说明」章节拼装，再退到路由清单。
3. 「软件的技术特点」类别标签在线是必选项（材料旧口径写"不勾选"会卡住） →
   按领域给出建议标签 + 依据，并在 profile 里显式定稿。

用法：
    python gen_application_form.py <材料根目录> --profile profile.yaml [--write-txt]
"""
import argparse
import datetime
import json
import os
import re
import sys

ALLOWED_TAGS = [
    "APP", "游戏软件", "教育软件", "金融软件", "医疗软件", "地理信息软件",
    "云计算软件", "信息安全软件", "大数据软件", "人工智能软件", "VR软件",
    "5G软件", "小程序", "物联网软件", "智慧城市软件",
]

# (key, 表单标签, 最大字符数, 分组)
FIELDS = [
    ("dev_hardware", "开发的硬件环境", 50, "硬件环境"),
    ("run_hardware", "运行的硬件环境", 50, "硬件环境"),
    ("dev_os", "开发该软件的操作系统", 50, "软件环境"),
    ("dev_tools", "软件开发环境/开发工具", 50, "软件环境"),
    ("run_platform", "软件的运行平台/操作系统", 50, "软件环境"),
    ("support_env", "软件运行支撑环境/支持软件", 50, "软件环境"),
    ("purpose", "开发目的", 50, "其他"),
    ("domain", "面向领域/行业", 50, "其他"),
]

EXPL_LABELS = {
    "dev_hardware": ["开发的硬件环境"],
    "run_hardware": ["运行的硬件环境"],
    "dev_os": ["开发该软件的操作系统", "开发操作系统"],
    "dev_tools": ["软件开发环境/开发工具", "开发工具"],
    "run_platform": ["软件的运行平台/操作系统", "运行平台"],
    "support_env": ["软件运行支撑环境/支持软件", "运行支撑环境"],
    "purpose": ["开发目的"],
    "domain": ["面向领域/行业", "面向领域"],
    "main_features": ["软件的主要功能", "主要功能"],
    "tech_text": ["软件的技术特点", "技术特点"],
}

EXPL_HEAD_KEYS = ["软件全称", "版本号", "著作权人"]

# 合并版 Explanation.txt 的字段标签（与表单字段一一对应）
EXPL_RENDER_LABELS = {
    "dev_hardware": "开发的硬件环境",
    "run_hardware": "运行的硬件环境",
    "dev_os": "开发该软件的操作系统",
    "dev_tools": "软件开发环境/开发工具",
    "run_platform": "软件的运行平台/操作系统",
    "support_env": "软件运行支撑环境/支持软件",
    "purpose": "开发目的",
    "domain": "面向领域/行业",
}

# 领域关键词 → 推荐标签（按最保守、最有代码实体可寻的顺序）
TAG_RULES = [
    ("医疗", "医疗软件"),
    ("医学", "医疗软件"),
    ("教育", "教育软件"),
    ("课程", "教育软件"),
    ("学习", "教育软件"),
    ("车联网", "物联网软件"),
    ("传感器", "物联网软件"),
    ("设备接入", "物联网软件"),
    ("制造", "大数据软件"),
    ("数据治理", "大数据软件"),
    ("可视化分析", "大数据软件"),
    ("风控", "人工智能软件"),
    ("模型推理", "人工智能软件"),
    ("推理", "人工智能软件"),
    ("虚拟角色", "云计算软件"),
    ("渲染", "云计算软件"),
    ("云", "云计算软件"),
    ("政务", "智慧城市软件"),
    ("安全", "信息安全软件"),
]

# 截断时优先保留到这些分隔符
_CUT_SEPS = "；;。，,、 "


# ------------------------------------------------------------------ 基础工具
def fit_chars(text, max_chars):
    """把文本压进 max_chars：优先在分隔符处截断，不留省略号。返回 (结果, 是否被截)。"""
    text = re.sub(r"\s+", " ", (text or "").strip())
    if len(text) <= max_chars:
        return text, False
    head = text[:max_chars]
    idx = max(head.rfind(sep) for sep in _CUT_SEPS)
    if idx >= max_chars * 0.6:
        head = head[:idx]
    # 截断后若留下未闭合括号（如「SQLite 3（sqlite3」），回退到左括号前
    pairs = {"（": "）", "(": ")", "「": "」", "【": "】"}
    for op, cl in pairs.items():
        if head.count(op) > head.count(cl):
            pos = head.rfind(op)
            if pos > 0:
                head = head[:pos]
    return head.rstrip(_CUT_SEPS + " （("), True


def parse_explanation(path):
    """解析 Explanation.txt 的 「标签：值」 结构，支持多行值。"""
    if not path or not os.path.isfile(path):
        return {}
    raw = open(path, encoding="utf-8", errors="replace").read()
    lines = raw.splitlines()
    all_labels = set(EXPL_HEAD_KEYS)
    for group in EXPL_LABELS.values():
        all_labels.update(group)
    all_labels.update(["版本口径", "本次提交说明"])

    out, cur, buf = {}, None, []
    for ln in lines:
        s = ln.strip()
        # 合并版 Explanation.txt：字段区之后的「填报口径与自检」区不参与解析
        if s.startswith("====") or "填报口径与自检" in s:
            if cur:
                out[cur] = "\n".join(x for x in buf if x.strip()).strip()
            cur, buf = None, []
            break
        m = re.match(r"^([^：:]{2,30})[：:]\s*(.*)$", s)
        label = m.group(1).strip() if m else None
        if label in all_labels:
            if cur:
                out[cur] = "\n".join(x for x in buf if x.strip()).strip()
            cur, buf = label, [m.group(2).strip()]
        elif cur is not None:
            buf.append(ln.rstrip())
    if cur:
        out[cur] = "\n".join(x for x in buf if x.strip()).strip()
    return out


def get_expl_field(expl, key):
    for label in EXPL_LABELS.get(key, []):
        if expl.get(label):
            return expl[label].strip()
    return ""


def find_file(root, *candidates):
    for rel in candidates:
        p = os.path.join(root, rel)
        if os.path.isfile(p):
            return p
    # 目录内按后缀找
    for sub in ("01-交付件", "02-源件", "MD", ""):
        d = os.path.join(root, sub) if sub else root
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            low = f.lower()
            for c in candidates:
                if c.lower().startswith("by-suffix:"):
                    if low.endswith(c.split(":", 1)[1].lower()):
                        return os.path.join(d, f)
    return None


def find_explanation(root):
    return find_file(root, "01-交付件/Explanation.txt", "Explanation.txt",
                     "MD/Explanation.txt", "explanation.txt")


def find_tech_md(root):
    """找技术文档 markdown：兼容旧英文名与「{软件全称}——技术文档.md」中文名。"""
    exact = find_file(root,
                      "02-源件/technical-documentation.md",
                      "MD/technical-documentation.md",
                      "technical-documentation.md")
    if exact:
        return exact
    for sub in ("02-源件", "MD", "01-交付件", ""):
        d = os.path.join(root, sub) if sub else root
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if f.endswith("——技术文档.md") or f.lower().endswith("technical-documentation.md"):
                return os.path.join(d, f)
    return None


# ------------------------------------------------------------------ 主要功能组装
def extract_modules_from_md(md_path):
    """从技术文档「功能模块说明」章节抽取 [(模块名, 描述段落)]。"""
    if not md_path or not os.path.isfile(md_path):
        return []
    lines = open(md_path, encoding="utf-8", errors="replace").read().splitlines()
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^#\s+.*功能模块", ln.strip()):
            start = i + 1
            break
    if start is None:
        return []

    modules, title, buf = [], None, []
    def flush():
        nonlocal title, buf
        if title:
            paras = []
            for block in "\n".join(buf).split("\n\n"):
                t = " ".join(x.strip() for x in block.splitlines() if x.strip())
                t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
                t = re.sub(r"【图[^】]*】", "", t).strip()
                if t and not t.startswith("#"):
                    paras.append(t)
            if paras:
                modules.append((title, " ".join(paras)))
        title, buf = None, []

    for ln in lines[start:]:
        s = ln.strip()
        if re.match(r"^#\s+", s):      # 下一个一级标题 → 结束
            break
        m = re.match(r"^##\s+(.+)$", s)
        if m:
            flush()
            title = re.sub(r"^\d+(\.\d+)*\s*", "", m.group(1)).strip()
            continue
        if title is not None:
            buf.append(ln)
    flush()
    return modules


def extract_routes(source_root):
    """从源码抽取路由，按首段路径分组：[(分组名, 端点数)]。"""
    routes = []
    if not source_root or not os.path.isdir(source_root):
        return routes
    pat = re.compile(r"@[\w.]+\.(?:route|get|post|put|delete|patch)\(\s*['\"]([^'\"]+)['\"]")
    for dirpath, dirnames, filenames in os.walk(source_root):
        dirnames[:] = [d for d in dirnames if d not in
                       {"node_modules", "venv", ".venv", "__pycache__", ".git", "dist", "build"}]
        for fn in filenames:
            if not fn.endswith(".py"):
                continue
            try:
                text = open(os.path.join(dirpath, fn), encoding="utf-8", errors="replace").read()
            except Exception:
                continue
            routes.extend(pat.findall(text))
    groups = {}
    for r in routes:
        parts = [p for p in r.split("/") if p and not p.startswith("<")]
        if not parts:
            continue
        # 跳过 api / v1 / v2 之类前缀
        idx = 0
        while idx < len(parts) and parts[idx].lower() in ("api", "v1", "v2", "v3"):
            idx += 1
        key = parts[idx] if idx < len(parts) else parts[0]
        groups[key] = groups.get(key, 0) + 1
    return sorted(groups.items(), key=lambda kv: (-kv[1], kv[0]))


def compose_main_features(profile, expl, md_path, source_root):
    """拼出 500~1300 字的主要功能草稿，返回 (text, source_tag)。"""
    modules = extract_modules_from_md(md_path)
    proj = profile.get("project", {}) if profile else {}
    sw = profile.get("software", {}) if profile else {}
    domain = (proj.get("domain") or get_expl_field(expl, "domain") or "行业应用").strip()
    kind_cn = "纯后端处理平台" if proj.get("kind", "backend") == "backend" else "管理系统"
    stack = proj.get("stack") or "Python 3.12 与 Flask 3.1"
    db = proj.get("database") or "SQLite"

    intro = ("本系统为面向%s场景的%s，基于 %s 实现，采用 %s 存储，通过 RESTful 接口对外提供服务。"
             "主要功能包括：" % (domain, kind_cn, stack, db))

    parts = []
    if modules:
        # 每模块取前 1~2 句，控制在合适字数
        for i, (title, desc) in enumerate(modules, 1):
            body = desc
            if len(body) > 95:
                cut = body[:95]
                k = max(cut.rfind("。"), cut.rfind("；"))
                body = cut[:k + 1] if k > 30 else cut
            parts.append("（%d）%s：%s" % (i, title, body))
        text = intro + "".join(parts)
        tag = "auto:tech-md-modules"
    else:
        routes = extract_routes(source_root)
        if routes:
            seg = "；".join("%s 相关接口 %d 个" % (g, n) for g, n in routes[:12])
            text = (intro + "系统对外提供 %d 类接口：%s。"
                    % (len(routes), seg))
            tag = "auto:routes"
        else:
            return "", ""

    # 若仍不足 500，补充一句栈/接口规模说明（仍以事实为主）
    if len(text) < 500:
        extra = ("系统接口遵循统一的响应结构，提供健康检查与系统信息接口，便于部署监控与第三方集成。")
        text += extra
    # 若超过 1300，按句号回退
    if len(text) > 1300:
        cut = text[:1300]
        k = cut.rfind("。")
        text = cut[:k + 1] if k > 900 else cut
    return text.strip(), tag


def suggest_tag(profile, expl):
    tech = (profile or {}).get("tech", {})
    if tech.get("tag"):
        return tech["tag"], tech.get("tag_reason", "") or "profile 显式指定"
    blob = " ".join([
        (profile or {}).get("software", {}).get("full_name", ""),
        (profile or {}).get("project", {}).get("domain", ""),
        get_expl_field(expl, "domain"),
        get_expl_field(expl, "purpose"),
    ])
    for kw, tag in TAG_RULES:
        if kw in blob:
            return tag, "根据名称/领域「%s」匹配关键词「%s」；在线为必选项，须按代码实体复核" % (blob.strip()[:40], kw)
    return "大数据软件", "未命中规则，默认占位；请按代码实体复核后写入 profile.tech.tag"


# ------------------------------------------------------------------ 生成表单
def build_form(profile, root):
    expl_path = find_explanation(root)
    expl = parse_explanation(expl_path)
    md_path = find_tech_md(root)
    sw = profile.get("software", {}) or {}
    dates = profile.get("dates", {}) or {}
    proj = profile.get("project", {}) or {}
    fields_override = profile.get("fields", {}) or {}
    tech = profile.get("tech", {}) or {}

    full_name = sw.get("full_name") or expl.get("软件全称", "")
    version = sw.get("version") or expl.get("版本号", "V1.0")
    owner = sw.get("owner") or expl.get("著作权人", "")
    warnings = []

    # 1) 50 字字段
    out_fields = []
    for key, label, max_chars, group in FIELDS:
        val = (fields_override.get(key) or get_expl_field(expl, key) or "").strip()
        if not val:
            warnings.append("字段 %s（%s）为空：请在 Explanation.txt 或 profile.fields 中补齐" % (key, label))
        compact, truncated = fit_chars(val, max_chars)
        if len(val) > max_chars:
            warnings.append("字段 %s 原值 %d 字符，超过在线表单 %d 字上限；已生成 compact（%d 字符）"
                            % (key, len(val), max_chars, len(compact)))
        out_fields.append({
            "key": key,
            "label": label,
            "group": group,
            "value": compact,
            "full_value": val,
            "char_count": len(compact),
            "max_chars": max_chars,
            "within_limit": len(compact) <= max_chars,
            "truncated_from_full": truncated,
        })

    # 2) 主要功能 500-1300
    mf = (fields_override.get("main_features") or get_expl_field(expl, "main_features") or "").strip()
    mf_source = "Explanation.txt" if mf else ""
    if not mf:
        mf, mf_source = compose_main_features(profile, expl, md_path, proj.get("source_root") or root)
        if mf:
            warnings.append("主要功能非 Explanation 原文，由 %s 自动拼装，提交前请人工复核" % mf_source)
    if mf and len(mf) < 500:
        auto, tag = compose_main_features(profile, expl, md_path, proj.get("source_root") or root)
        if auto and len(auto) > len(mf):
            mf, mf_source = auto, tag
            warnings.append("主要功能原值 %d 字不足 500，已用 %s 补足，请复核" % (0, mf_source))
    if mf and len(mf) > 1300:
        mf = mf[:1300]
        k = mf.rfind("。")
        if k > 900:
            mf = mf[:k + 1]
        warnings.append("主要功能超过 1300 字，已按句号截断至 %d 字" % len(mf))
    if mf and len(mf) < 500:
        warnings.append("主要功能仅 %d 字，低于 500 字下限，需人工补写" % len(mf))
    out_fields.append({
        "key": "main_features",
        "label": "软件的主要功能",
        "group": "功能与特点",
        "value": mf,
        "char_count": len(mf),
        "min_chars": 500,
        "max_chars": 1300,
        "within_limit": 500 <= len(mf) <= 1300,
        "source": mf_source,
    })

    # 3) 技术特点
    tag, tag_reason = suggest_tag(profile, expl)
    if tag not in ALLOWED_TAGS:
        warnings.append("技术特点标签「%s」不在 15 个固定选项内，已回退为大数据软件" % tag)
        tag = "大数据软件"
    raw_text = (tech.get("text") or get_expl_field(expl, "tech_text") or "").strip()
    tech_text, truncated = fit_chars(raw_text, 100)
    if len(raw_text) > 100:
        warnings.append("技术特点文字栏原值 %d 字符，超过 100 字符上限，已截断为 %d 字符"
                        % (len(raw_text), len(tech_text)))
    terms = tech.get("terms_in_source") or []
    if isinstance(terms, str):
        terms = [x.strip() for x in terms.split(",") if x.strip()]

    form = {
        "schema": "ruanzhu.application_form.v1",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "software": {
            "full_name": full_name,
            "short_name": sw.get("short_name", ""),
            "version": version,
            "owner": owner,
        },
        "dates": {
            "completion_date": dates.get("completion_date", ""),
            "application_date": dates.get("application_date", ""),
            "publish_status": "未发表",
            "first_publication": dates.get("first_publication", ""),
        },
        "choices": {
            "right_acquisition": "原始取得",
            "right_scope": "全部权利",
            "category": "应用软件",
            "nature": "原创",
            "dev_mode": "单独开发",
            "publish_status": "未发表",
        },
        "languages": proj.get("languages") or ["Python"],
        "source_lines": int(proj.get("source_lines") or 0),
        "stack": proj.get("stack", ""),
        "fields": out_fields,
        "tech": {
            "tag": tag,
            "tag_required": True,
            "tag_reason": tag_reason,
            "text": tech_text,
            "char_count": len(tech_text),
            "max_chars": 100,
            "within_limit": len(tech_text) <= 100,
            "truncated": truncated,
            "terms_in_source": terms,
        },
        "warnings": warnings,
    }
    return form


def render_explanation(form, profile):
    """生成唯一的《Explanation.txt》：字段原文 + 填报口径与自检（原《申请表栏目建议》并入）。"""
    sw = form.get("software", {})
    dates = form.get("dates", {})
    tech = form.get("tech", {})
    proj = (profile or {}).get("project", {})
    by_key = {f["key"]: f for f in form.get("fields", [])}
    langs = "、".join(form.get("languages") or [])

    L = []
    L.append("软件全称：%s" % sw.get("full_name", ""))
    L.append("版本号：%s" % sw.get("version", ""))
    L.append("著作权人：%s" % sw.get("owner", ""))
    L.append("")
    for key, label in EXPL_RENDER_LABELS.items():
        f = by_key.get(key, {})
        val = f.get("full_value") or f.get("value") or ""
        L.append("%s：%s" % (label, val))
        L.append("")
    mf = by_key.get("main_features", {}).get("value", "")
    L.append("软件的主要功能：%s" % mf)
    L.append("")
    L.append("软件的技术特点：%s" % tech.get("text", ""))
    L.append("")
    L.append("=" * 56)
    L.append("填报口径与自检（原《申请表栏目建议.txt》并入，不再单独出文件）")
    L.append("=" * 56)
    L.append("")
    L.append("一、固定选项")
    L.append("提交口径：首次申请，未发表；权利取得方式：原始取得；权利范围：全部权利")
    L.append("软件分类：应用软件；软件说明：原创；开发方式：单独开发")
    L.append("编程语言：%s" % langs)
    L.append("编程语言依据：交存源程序为 %s 代码，可在源程序 PDF 中检索到语法特征；建表 SQL 写在"
             "代码字符串常量或模型类中，交存稿只收代码文件，SQL 不勾；无 .html/.js/.css 文件则"
             " HTML 与 JavaScript 不勾。" % langs)
    L.append("")
    L.append("二、日期栏")
    cd = dates.get("completion_date", "")
    L.append("开发完成日期：%s" % cd)
    L.append("首次发表日期：不填，选择「未发表」")
    L.append("口径说明：按开发实际完成时点填写，软件未向作者以外的人交付。完成日期早于申请日，"
             "也不存在晚于首发日的问题。")
    if dates.get("application_date"):
        L.append("申请日期：%s（完成日期须不晚于申请日）" % dates["application_date"])
    L.append("")
    L.append("三、源程序量")
    lines_n = form.get("source_lines", 0)
    pages = proj.get("source_pages", 0)
    kind = proj.get("kind", "backend")
    L.append("源程序量：%s 行（整套总量，非交存页行数）" % lines_n)
    if pages:
        if pages >= 60:
            how = "按前 30 页与后 30 页截取 60 页连续源码交存"
        else:
            how = "整本交存（%d 页）" % pages
        if kind == "backend" and pages < 60:
            how = "纯后端项目，源程序 PDF 共 %d 页，整本交存" % pages
        L.append("交存方式：%s，每页不少于 50 行；源程序量按整套 %s 行填报。" % (how, lines_n))
    L.append("")
    L.append("四、软件的技术特点")
    L.append("类别标签（在线必选其一）：%s" % tech.get("tag", ""))
    L.append("选择依据：%s" % tech.get("tag_reason", ""))
    L.append("文字栏（%d/100 字符）：%s" % (tech.get("char_count", len(tech.get("text", ""))),
                                       tech.get("text", "")))
    if tech.get("terms_in_source"):
        L.append("交存源程序须可搜实体：%s" % "、".join(tech["terms_in_source"]))
    L.append("")
    L.append("五、版本口径")
    L.append("材料、页眉、封面和申请表统一填写对外版本号 %s，不设内部构建号。" % sw.get("version", "V1.0"))
    L.append("")
    L.append("六、本次提交说明")
    L.append("本次为首次申请登记（版本 %s），无前次登记版本，不涉及与前次版本的差异。"
             % sw.get("version", "V1.0"))
    L.append("")
    L.append("七、提交前交叉自检")
    L.append("1. 软件全称在申请表、封面、页眉、Explanation 四处逐字一致。")
    L.append("2. 开发完成日期 %s 不晚于申请日期，首次发表日期选择未发表。" % cd)
    L.append("3. 编程语言 %s 能在交存 PDF 里搜到；交存件里没有 HTML、JavaScript、CSS 独立文件。" % langs)
    terms = tech.get("terms_in_source") or []
    if terms:
        L.append("4. 技术特点相关实体：%s，均能在交存源程序 PDF 内搜到。" % "、".join(terms))
    else:
        L.append("4. 技术特点点名的实体均能在交存源程序 PDF 内搜到。")
    L.append("5. 技术特点文字栏共 %d 字符，不超过 100 字符上限。" % tech.get("char_count", 0))
    L.append("6. 首次申请材料全文不出现前次登记类措辞与旧登记编号。")
    L.append("7. 软件名称说明随附，解释品牌词为臆造词，不是注册商标。")
    L.append("")
    return "\n".join(L)


def render_txt(form):
    """渲染成人类可读的《申请表栏目建议.txt》（--write-txt 时才覆盖原文件）。"""
    sw, dates = form["software"], form["dates"]
    L = []
    L.append("%s · 申请表栏目建议（机读版同步于 application_form.json）" % sw["full_name"])
    L.append("=" * 60)
    L.append("")
    L.append("一、名称与权利人")
    L.append("软件全称：%s" % sw["full_name"])
    L.append("软件简称：%s" % (sw.get("short_name") or "（留空）"))
    L.append("版本号：%s" % sw["version"])
    L.append("著作权人：%s" % sw["owner"])
    L.append("")
    L.append("二、日期栏")
    L.append("开发完成日期：%s" % dates.get("completion_date", ""))
    L.append("首次发表日期：不填，选择「未发表」")
    L.append("")
    L.append("三、固定选项")
    ch = form["choices"]
    L.append("权利取得方式：%s；权利范围：%s" % (ch["right_acquisition"], ch["right_scope"]))
    L.append("软件分类：%s；软件说明：%s；开发方式：%s" % (ch["category"], ch["nature"], ch["dev_mode"]))
    L.append("发表状态：%s；编程语言：%s；源程序量：%s 行" % (
        ch["publish_status"], "、".join(form["languages"]), form["source_lines"]))
    L.append("")
    L.append("四、50 字字段（网页填报请用 value，勿超字符数）")
    for f in form["fields"]:
        if f["key"] == "main_features":
            continue
        L.append("")
        L.append("%s（%d/%d）：%s" % (f["label"], f["char_count"], f["max_chars"], f["value"]))
    mf = next((f for f in form["fields"] if f["key"] == "main_features"), None)
    if mf:
        L.append("")
        L.append("五、软件的主要功能（%d 字，要求 500~1300）" % mf["char_count"])
        L.append(mf["value"])
    t = form["tech"]
    L.append("")
    L.append("六、软件的技术特点")
    L.append("类别标签（必选）：%s" % t["tag"])
    L.append("选择依据：%s" % t["tag_reason"])
    L.append("文字栏（%d/100）：%s" % (t["char_count"], t["text"]))
    if t["terms_in_source"]:
        L.append("交存源程序须可搜到：%s" % "、".join(t["terms_in_source"]))
    if form["warnings"]:
        L.append("")
        L.append("七、生成告警")
        for w in form["warnings"]:
            L.append("- %s" % w)
    L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成机读申请表 application_form.json")
    ap.add_argument("root", help="材料根目录（含 01-交付件）")
    ap.add_argument("--profile", default="", help="profile.yaml / .json 路径（缺省取 root/profile.yaml）")
    ap.add_argument("--write-txt", action="store_true",
                    help="同时把合并版 Explanation.txt 按表单口径重写（覆盖原文件，谨慎）")
    ap.add_argument("--out", default="", help="输出 JSON 路径（缺省 01-交付件/application_form.json）")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    prof_path = args.profile or os.path.join(root, "profile.yaml")
    if not os.path.isfile(prof_path):
        print("错误：找不到 profile：%s（先跑 ruanzhu_profile.py init %s）" % (prof_path, args.root),
              file=sys.stderr)
        return 2
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ruanzhu_profile import load_profile  # 延迟导入，避免循环
    profile = load_profile(prof_path)
    form = build_form(profile, root)

    out = args.out or os.path.join(root, "01-交付件", "application_form.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(form, fh, ensure_ascii=False, indent=2)

    print("已生成：%s" % out)
    bad = [f for f in form["fields"] if not f.get("within_limit", True)]
    print("字段校验：%s" % ("全部在限内" if not bad else
                        "超限 " + "、".join(f["key"] for f in bad)))
    for w in form["warnings"]:
        print("  WARN: %s" % w)

    if args.write_txt:
        txt = os.path.join(root, "01-交付件", "Explanation.txt")
        with open(txt, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_explanation(form, profile))
        print("已重写：%s" % txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
