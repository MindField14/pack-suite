---
name: pack-paper
description: 论文一条龙：搭骨架→润色→图表→引用→审稿自测→回复审稿人→组会 PPT · 触发：写论文、润色、审稿、回复审稿人、组会、文献汇报、做PPT、加引用
---

# 论文一条龙包

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。


用于：从一份草稿/一堆笔记，推到能投、能讲、能回审稿意见。

## 按阶段取用（不必全跑）

| 阶段 | 命令 | 干什么 |
|---|---|---|
| 找素材 | `/nature-academic-search` + `/research` | 检索文献、把事实钉在一手来源上 |
| 搭骨架 | `/nature-writing` | 摘要/引言/方法/结果/讨论按论证链起草 |
| 读别人论文 | `/nature-reader` | 全文中英对照 + 图表定位，做相关工作 |
| 出图 | `/nature-figure` | 投稿级多面板图，SVG/PDF/TIFF |
| 润色 | `/nature-polishing` | 英文改写、去 AI 味、中译英 |
| 加引用 | `/nature-citation` | 严格 CNS 引用并导出 bib/ris |
| 数据声明 | `/nature-data` | Data Availability、仓库选择、FAIR 元数据 |
| 投前自审 | `/nature-reviewer` | 审稿人视角报告：创新性/显著性/站不站得住 |
| 回复意见 | `/nature-response` | 逐条 rebuttal |
| 组会 | `/nature-paper2ppt` | 论文转 Nature 风格中文 PPTX |
| 排版 | `/latex-document-skill-main` 或 `/typst-author` | 编译 PDF、Beamer、海报 |
| 转专利 | `/nature-paper-to-patent` | 论文/源码转可追证据的中文专利草稿 |

## 关键事实（这一族的结构，别按默认理解）

- 四个写作向技能（polishing / writing / reader / paper2ppt）的 `manifest.yaml` 里
  `always_load` 指向**各自技能内部**的 static/shared/core/ 这一层（router-contract、
  terminology-ledger、ethics、paper-type-taxonomy、reader-workflow）——这是从正文里抽出
  重建的共享层，上游那份 `_shared/` 从来没随包发过。**每个投递副本各自带一份，
  技能目录之间不能 `../` 互相引用**（投递按目录复制，跨目录引用会断）。
- **共享规则改哪里**：直接改目标技能内部的 `static/shared/core/<对应文件>.md`，改完逐技能验证
  `manifest.yaml` 的每条 `always_load` 都能 `os.path.exists`。各技能副本即母本，不要找中央库同步脚本。
- 各客户端技能目录可能多副本并存（Claude `~/.claude/skills`、Codex `~/.codex/skills`、Qoder `~/.agents/skills`）。
  改哪一份只影响对应客户端；要多处一致就同步多处。
- `reader-workflow.md` 只有五个问题的名字（relevance/novelty/trust/reuse/meaning），
  上游展开缺失，文件里已明写"不代拟"，别指望它给出定义。
- 期刊硬数字（词数、图规格、强制声明）**不得凭记忆写**，须现查期刊作者指引。

## 顺序建议

骨架 → 图 → 润色 → 引用 → 数据声明 → 自审 → 回复/讲稿。先出图再润色，避免数字改一遍文字改两遍。
