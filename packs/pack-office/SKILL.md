---
name: pack-office
description: 办公文档一条龙：Word/Excel/PPT/PDF 与 WPS 四件套、OCR、演示稿 · 触发：办公文档、Word、Excel、表格、PPT、演示、PDF、WPS、OCR、排版、汇报
---

# 办公文档一条龙包（默认走 WPS）

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。

## 默认通路：WPS（用户长期约定，不可忽略）

**所有办公文档（Word/文字、Excel/表格、PowerPoint/演示，及 WPS 支持的其他格式）一律默认用 WPS**：
`/wps-word` / `/wps-excel` / `/wps-ppt` / `/wps-office` 四个技能 + `wps-office` MCP Server 操作真实 WPS 应用。

- 适用于 `.doc/.docx/.wps`、`.xls/.xlsx/.et/.csv`、`.ppt/.pptx/.dps` 的新建、改写、排版、格式调整、内容生成。
- 不限于"改文档/写文档"措辞：只要任务对象是办公文档这一类，就默认走 WPS。
- 只有 WPS 或 MCP 不可用、或用户明确指定其他工具时，才改用 `/docx` `/xlsx` `/pptx` 等备用通路，并在回复里说明原因。
- 产出仍需真实文件 + 校验（路径、结构，必要时视觉检查），不能只给文字描述。

## 按任务取用

| 你手里有什么 | 打这个 | 判据 |
|---|---|---|
| Word 文档（写/改/排版/批处理） | `/wps-word`（首选）；备选 `/docx` | 打开无缺字、页眉页码对、样式层级正确 |
| 表格（读写/公式/清洗/透视/图表） | `/wps-excel`（首选）；备选 `/xlsx` | 公式复算过、图表数据源正确 |
| 演示文稿（生成/改页/读理解） | `/wps-ppt`（首选）；备选 `/pptx` | 原生可编辑（矢量形状/文本/卡片），不加密不 DRM |
| 跨应用批量/统一操作 | `/wps-office` | 三应用状态一致，文件落盘 |
| 扫描件 / PDF 抽文字 | `/ocr-and-documents`（pymupdf 已装，marker 未装） | 抽出的字能与原图对上 |
| PDF 创建/合并/填表/改字 | `/pdf` | 页数、页码、文字可检索 |
| 论文/书/Beamer/海报的 LaTeX | `/latex-document-skill-main` 或 `/typst-author` | 编译成功、PDF 可预览 |
| HTML 演示稿（非 PPT 文件） | `/slides`（Chart.js + 设计令牌）或 `/ppt-master`（源文档→SVG→PPTX） | 演示可播、数据一致 |
| 长文经验沉淀 | `/long-doc-delivery` | 落盘并写明踩过的坑 |
| 从文档抽待办/义务/期限 | `/document-to-action-items` | 每条带出处 |
| 会议记录转决议 | `/meeting-action-items` | 带负责人与工单号 |
| 内部汇报稿 | `/internal-comms` | 状态/FAQ/事故说明口径一致 |
| 协作写文档 | `/doc-coauthoring`（注入背景→迭代收敛→校验成稿） | 校验过再定稿 |

## 软著 / 论文 / 演示的专门流程（不归本包主线）

- 软著材料四件套 + 60 页校验 → `/pack-ruanzhu`
- 论文从骨架到回复审稿人 → `/pack-paper`
- 论文转 Nature 风格组会 PPT → `/nature-paper2ppt`（在 pack-paper 内）
- PPT 生成后的 slidep 渲染验证 → `/slidep-pptx-render-verify`（绕过 LibreOffice"源文件无法加载"）

## 本机约定（实测，别按教程猜）

- **转 PDF 用 LibreOffice**：Windows 默认装在 `C:\Program Files\LibreOffice\program\`（常在 PATH 外），命令行写全路径；macOS 用 `/Applications/LibreOffice.app/Contents/MacOS/soffice`。
- **OCR 走 pymupdf**：`pymupdf` 已装、`marker` 未装，`/ocr-and-documents` 里凡写 marker 的命令先换 pymupdf。
- **60 页规则**（软著场景）：源程序文档按"前 30 + 后 30"裁剪后页码不连续是正常，别返工。
- **PPT 交付必须原生可编辑**：矢量形状/文本/卡片，不接受加密或 DRM。
- 演示文稿视觉走 Apple Design 取向，主题切换用分段控制器样式，不用独立按钮 + gap。
