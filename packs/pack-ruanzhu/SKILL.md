---
name: pack-ruanzhu
description: 软著交付一条龙：材料清单→申报档案→四份文档→页数/体检→出 docx/pdf→在线填报数据包 · 触发：软著、软件著作权、申请材料、补正、60页、源程序文档
---

# 软著交付包（一条命令跑完整条线）

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。

用于：给一个项目做中国版权保护中心的软著登记材料，或对已有材料做补正。

**跨包分工**：本包专注软著交付件、申报档案与在线填报数据包；通用办公文档（Word/Excel/PPT/PDF 的排版与批量操作）走 `/pack-office`（默认 WPS）；论文材料走 `/pack-paper`。

## 交付件与口径（2026-12 修正）

| 交付件 | 默认命名 | 要求 |
|---|---|---|
| 源程序 | `{软件全称}——源码.{docx,pdf,txt}` | 前后端项目 60 页（前 30 + 后 30）；**纯后端可整本交存**（49/50/53 页均可，每页 ≥50 行有效代码、末页不空、技术实体可搜）；>60 页才裁剪 |
| 技术文档 | `{软件全称}——技术文档.{md,docx,pdf}` | **≥60 页**（verify 默认 `--doc-min-pages 60`，不足 FAIL） |
| Explanation.txt | 固定名 | 唯一人类可读申报单：字段原文 + 填报口径与自检（原《申请表栏目建议》已并入）；主要功能 500–1300 字；含软件全称/版本号/著作权人 |
| 软件名称说明 | `软件名称说明.{docx,pdf}` | 名称含臆造品牌词时随附；正文标题居中、申请人与日期留空手写、不要封面页 |
| application_form.json | `01-交付件/application_form.json` | **机读申请表**：50 字字段的 `value`/`full_value`、`char_count`、`within_limit`，技术特点标签（必选）+ 文字，`warnings` |
| profile.yaml | `<材料根>/profile.yaml` | **单一配置**：全称/版本/著作权人/完成日期/形态/源程序量/标签/技术实体/命名模板 |

> 「60 页」是**上限裁剪规则，不是最低要求**：纯后端项目不足 60 页就整本交存，关键是每页 ≥50 行有效代码；
> 技术文档则是**下限 ≥60 页**。两个方向别记反。

## 步骤（按顺序，每步做完给一句结论再走下一步）

| # | 用哪个技能/脚本 | 这一步要产出什么 | 完成判据 |
|---|---|---|---|
| 1 | `/ruanzhu-application-materials` | 四件套骨架：技术文档、源程序、Explanation.txt（含填报口径与自检）（名称非常规时出《软件名称说明》） | 四份文件都在，技术文档写清版本与运行环境 |
| 2 | `/ruanzhu-application-materials`（补正分支） | 源码整理：去空行、扩展名白名单收敛、按模块分节；源程序 PDF | 对得上项目实际目录树（ORDER 漏收审计 = 0）；每页 ≥50 行 |
| 3 | `/docx`（默认走 WPS，见下） | 文档定稿与样式（标题层级、页眉页码、表格、封面信息块） | docx 打开无缺字、页眉含软件全称与版本号、封面有全称/版本/著作权人 |
| 4 | `md_to_docx_images.py` + `uno_toc_pdf.py` | 导 PDF（目录用 UNO 更新带页码） | 技术文档 ≥60 页；源程序 ≤60 页；逐页页眉齐全 |
| 5 | `ruanzhu_profile.py init/apply` | `profile.yaml` + `application_form.json` + 中文命名 + manifest | `validate` 全过；`apply` 无意外改名；`warnings` 已看 |
| 6 | `verify_deliverables.py <材料根> --profile profile.yaml --cover-meta --source-root <源码根>` | 交付体检 + 档案校验 + 技术栈取证 | 退出码 0（FAIL 清零；WARN/INFO 逐条说明） |
| 7 | `/research` | 官方口径存疑时查 CPCC 一手页面 | 每条结论带出处链接 |

**填表前必读**（都在 ruanzhu 技能的 references 里，别凭印象写）：

- `form-fields.md` — 编程语言 21 个固定选项（**没有 TypeScript/CSS**，TS/TSX 勾 JavaScript）；
  技术特点 15 个标签（**在线为必选项，没有「其他」，材料旧口径"不勾选"会卡住**）；
  开发完成日期/首次发表日期口径、版本号一致性、50 字字段预算表
- `r11-online-filling.md` — **R11 在线登记填报参考**：6 步流程、默认值、laydate 日期控件、
  高频坑（50 字截断、计数延迟、著作权人国家栏灰显、自动保存超时、文件对话框需人工上传、最终提交本人）
- `submission-modes.md` — 首次申请 / 补正 / 版本升级三种口径；首次申请材料里
  **不得出现「补正通知书」「登记流水号」**

## 本机限制（实测，别按教程猜）

- **转 PDF 用 LibreOffice**：`soffice.exe` 在 `C:\Program Files\LibreOffice\program\`，**不在 PATH**；目录页码必须走 `uno_toc_pdf.py`，不能只靠 `--convert-to pdf`。
- **办公文档默认走 WPS**：若用户没有明确要求 LaTeX/PDF 特定排版，Word/docx 定稿优先 `/wps-word`（见 `pack-office` 的长期约定），`/docx` 是备用通路。
- **60 页**：源程序 ">60 页取前 30 + 后 30" 裁剪后页码不连续是**正常**，不是缺陷；纯后端项目 ≤60 页整本交存也合规（≥45–49 页有效代码）；技术文档要 ≥60 页。
- **OCR 走 pymupdf**：`pymupdf` 已装，`marker` 未装，`/ocr-and-documents` 里凡写 marker 的命令先换 pymupdf。
- **Windows 大小写不敏感**：中间产物别与 `01-交付件` / `02-源件` 混放；交付件用中文名天然避开同名覆盖。

## 收尾自检

先跑机器体检：

```bash
python <ruanzhu 技能>/scripts/verify_deliverables.py <材料根> \
  --profile <材料根>/profile.yaml --cover-meta --source-root <源码根>
```

没有 profile 时退回显式参数：`-n "<软件名>" --version V1.0 --owner "<著作权人>" --tech-terms "<技术实体>"`。
退出码非 0 不得交付。然后人工确认：

1. 软件全称、版本号、著作权人三处在四份文档里完全一致；
2. 技术文档插图数量与功能模块数对得上，使用方法/系统特色写清楚；
3. 源程序首页含项目名，每页 ≥50 非空行、末页不空；
4. Explanation.txt 写清开发/运行环境、开发目的、主要功能、技术特点；首次申请写「无前次版本」；
5. `application_form.json` 的 `warnings` 逐条看过（50 字字段截断没丢关键信息），技术特点标签 ∈ 15 选项；
6. 完成日期 ≤ 今天（若填申请日则 ≤ 申请日），各材料一致；
7. 在线填报按 `r11-online-filling.md`：只填 `value` 不填 `full_value`；上传两个 PDF；
   最终提交由申请人本人完成。

## 配套脚本（都在 `ruanzhu-application-materials/scripts/`）

| 脚本 | 用途 |
|---|---|
| `ruanzhu_profile.py` | `init` / `validate` / `apply` / `apply-all`：单一配置驱动，中文改名 + manifest + application_form.json |
| `gen_application_form.py` | 生成 `application_form.json`（50 字 compact、主要功能 500–1300 自动拼装、标签建议） |
| `lint_source_pdf.py` | 源程序 PDF 体检：每页行数、末页填充率、技术实体在交存切片内可搜 |
| `verify_deliverables.py` | 完整体检：中文命名原生识别、技术文档 ≥60 页、技术栈取证、profile 交叉校验、FAIL/WARN/INFO 分级 |
