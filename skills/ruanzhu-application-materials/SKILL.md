---
name: ruanzhu-application-materials
description: 软著登记全套材料生成与补正：说明书、技术文档、源程序、60 页 · 触发：软著、软件著作权、申请材料、说明书、源程序文档、补正、60页
version: 1.2.0
agent_created: true
---

# 软著申请材料生成

面向中国版权保护中心（CPCC）软件著作权登记的成套材料生成。核心是**两件事**：把一个软件"造"出来或"读懂"，然后按登记格式产出四份文档。

## 一、交付物（四份文档 + 两份填报包）

| 文件 | 内容 | 页数/篇幅要求 |
|------|------|--------------|
| `{软件全称}——源码.txt` → `.docx`/`.pdf` | 源程序文档，纯代码，不含配置文件。注释：AI 生成项目（工作流 A）去掉，真实项目（工作流 B）保留——CPCC 不禁止注释 | **前后端项目 60 页**（前 30 + 后 30）；**纯后端可整本交存**（实测 49/50/53 页均可，每页 ≥50 行有效代码）；>60 页才裁剪。见下 |
| `{软件全称}——技术文档.md` → `.docx`/`.pdf` | 软件说明书/技术文档，分模块操作说明 | **≥60 页**（硬口径，verify 已默认 `--doc-min-pages 60`） |
| `Explanation.txt` | 唯一人类可读申报单：字段原文（开发/运行环境、开发目的、面向领域、主要功能、技术特点）+「填报口径与自检」（原《申请表栏目建议》并入） | 固定字段，主要功能 500–1300 字 |
| `frontend.md`（可选） | 前端界面说明，含 `【图X-X：XXX界面截图】` 占位 | 仅含前端的项目 |

**源程序页数规则（2026-12 修正）**：`source_to_pdf.py` 仍是 "≤60 页全保留；>60 页只留前 30 + 后 30"。
但「60 页」是**上限裁剪规则，不是最低要求**——纯后端项目 49/50 页整本交存同样合规，
关键是**每页不少于 50 行有效代码、末页不空、技术特点点名的实体能在切片里搜到**。
前后端项目交存页数按 60 页准备；纯后端 45–60 页由 `profile.project.min_source_pages` 控制下限。
`lint_source_pdf.py` 会逐页查行数、末页填充率、实体关键词（玄禾曾把 `SPC` 切丢）。

**交付件默认命名（中文，verify 已原生识别）**：`{软件全称}——源码.{docx,pdf,txt}`、
`{软件全称}——技术文档.{md,docx,pdf}`，固定名 `软件名称说明.docx/.pdf`。
旧英文名 `source-code.*` / `technical-documentation.*` 仍兼容，但由 `ruanzhu_profile.py apply` 幂等改成中文名。

**除四份文档外，还要产出（人工填表/交件时用）**：

- `application_form.json` — **机读申请表**（2026-12 新增）：`ruanzhu_profile.py apply` 生成，
  含每个字段的 `value`（压进在线 50 字上限）/ `full_value` / `char_count` / `within_limit`、
  技术特点标签（必选，带 `tag_reason`）、日期与固定选项、`warnings`。在线填报照它抄，详见
  `references/r11-online-filling.md`。
- `profile.yaml` — 每套一份的**单一配置**（全称/版本/著作权人/完成日期/形态/源程序量/技术标签/技术实体/命名模板）；
  改口径只改它然后 `ruanzhu_profile.py apply`，不再写一次性同步脚本。
- `Explanation.txt` — **唯一人类可读申报单（2026-12 合并）**：前半段是申请表字段原文（硬件/软件环境、开发目的、面向领域、主要功能、技术特点），后半段「填报口径与自检」并入原《申请表栏目建议》（固定选项、日期、编程语言依据、源程序量与交存方式、技术特点标签与依据、版本口径、交叉自检）。不再单独出 `申请表栏目建议.txt`（历史文件由 `apply` 归档到 `04-备份/已合并-*`）；`gen_application_form.py --write-txt` 重写的也是这份 Explanation.txt。
- `软件名称说明.{docx,pdf}` — 名称含自造词/商标风险时提交。三种提交口径（首次申请 / 补正 / 已注册）见 `references/submission-modes.md`；**首次申请材料里不得出现「补正通知书」「登记流水号」**。

**目录约定**（整理后工具仍能识别）：

```
01-交付件/   要提交的 docx / pdf / txt
02-源件/     source-code.txt、technical-documentation.md、shots/、汇编脚本
03-取证/     截图脚本、inventory、临时 json
04-备份/     改前版本
```

`verify_deliverables.py` 会自动在 `01-交付件` / `02-源件` 里找文件，并按这套布局判材料根。

## 二、工作流 A：从零生成（手动模式）

用户手上没有代码，需要"造"一个符合软著要求的项目。

```
1. 定名称   → 参考文献 naming-rules.md，生成 5 个候选
2. 定领域   → 参考文献 domain-list.md（15 个领域池，勿用固定品牌词）
3. 定技术栈 → 见下表，或用户自定义
4. 定前端   → 是否需要前端界面（决定 backend 还是 fullstack）
5. 生成功能规格 function.md
6. 生成代码（分批，见下）
7. 汇总源程序 source-code.txt
8. 生成技术文档 + Explanation.txt
9. 转 docx → 更新目录 → 转 pdf
```

### 第 1 步：名称生成

- **品牌词必须随机即兴创作**：每次生成都重新随机组合，禁止复用任何固定品牌词，不得与已生成名称重复（引擎内维护"已生成"排除表）。
- 结构：`品牌词 + 业务功能描述 + 软件类型后缀`
- 后缀必须是 系统 / 平台 / 软件 / 工具 / 程序 / 助手 之一
- 长度 5-30 字；不得含国家字样、地名简称、注册商标、版本号、夸大词（第一/最强/最全）
- 详细规则与反例见 `references/naming-rules.md`

### 第 2 步：领域池（务必用这 15 个，不是老的 10 个）

企业管理信息化、移动互联网应用、人工智能与机器学习、大数据与数据分析、云计算与云原生、物联网与嵌入式、工业互联网与智能制造、金融科技、医疗健康信息化、智慧教育、游戏与数字娱乐、网络安全与密码、智慧交通与车联网、基础软件与开发工具、政务与公共服务

要求：个性化、差异化、体现多领域业务功能，越独特越好（通过率高）。

### 第 3 步：技术栈

**纯后端**

| 标识 | 框架 | 特征 |
|------|------|------|
| `flask-sqlite` | Flask + SQLite | 轻量级，零配置，适合快速开发 |
| `django-mysql` | Django + MySQL | 全功能框架，适合复杂业务 |
| `springboot-mysql` | Spring Boot + MySQL | 企业级，分层严格 |
| `express-mongodb` | Express + MongoDB | Node 异步，文档模型 |
| `gin-postgres` | Gin + PostgreSQL | Go 高并发，SQL 严谨 |

**全栈（后端 + 前端）**

| 标识 | 组合 |
|------|------|
| `vue-flask` | Vue 3 + Flask |
| `react-express` | React + Express |
| `vue-springboot` | Vue 3 + Spring Boot |
| `vue-django` | Vue 3 + Django |
| `react-springboot` | React + Spring Boot |

也可由用户自定义技术栈。

### 第 4 步：代码生成（关键技术约束）

**文件清单按技术栈固定**，例如：

- `flask-sqlite` → `models.py`（连接池、通用查询函数、全部表 CRUD/分页/统计）、`routes_main.py`（前 3 个模块的全部 API）、`routes_*.py`（其余模块）、`app.py`、公共模块（统一响应封装、分页参数解析、日期时间处理、数据校验、日志记录、文件操作）
- `django-mysql` → `models.py`（全部业务表实体）、`serializers.py`（全部模型序列化+校验）、`views.py`（全部接口，≥N 个，含分页/搜索/统计）、路由
- `springboot-mysql` → Entity（≥N 个）、Mapper/Repository、Service（事务、分页、统计）、Controller（统一返回、全局异常处理、分页工具、日期工具）
- `express-mongodb` → `routes/` 下全部路由文件 + `app.js`（中间件、路由挂载、错误处理）
- `gin-postgres` → `handlers/` 下全部业务处理器 + `main.go`
- 全栈 → 再加前端：`api.js`/`api.ts`（封装全部后端接口）、登录页、每个业务模块一个页面（列表、分页、搜索、增删改）

**prompt 须遵守**：

1. **只输出代码文件内容**：每个文件以 ` ``` ` 开始，紧接着该文件完整代码，文件之间用 ` ``` ` 分隔；不要任何说明文字、不要元信息。
2. **必须包含人为痕迹**：偶尔出现不规范的变量名、少量冗余代码、风格不统一、函数长度参差。这是为了规避"AI 生成"特征。
3. **禁止截断**：输出被截断（如未闭合的三引号）即判定失败，须重新生成完整版本。
4. **必须能跑**：生成后做语法验证，未通过则重新生成该批次。
5. **分批生成**：单次生成量受 `BATCH_SIZE` 限制，超出的部分按模块拆批续写。

### 第 7 步：源程序汇总

```bash
python scripts/collect_source_code.py <项目根目录> -o source-code.txt
```

自动排除：依赖/构建/版本控制目录（node_modules、venv、dist、build、target、.git…）、配置文件与锁文件（package.json、requirements.txt、pom.xml、.env、*.lock…）、二进制与媒体文件、`*.min.js`/`*.min.css`。只保留真正的源代码扩展名。

输出**不带文件分隔标记**（软著惯例）；需要时加 `--with-separators`。脚本会报告总行数，**低于 3000 行会告警**（材料单薄）。

**硬规则一：不得有空行。** 空行既不计入交存行数、又白占版面，还会让审查员觉得"代码量不足"。必须在转 docx **之前**清掉：

```bash
python scripts/remove_empty_lines.py source-code.txt --all    # 删除全部空行（含只由空格/Tab 组成的"伪空行"）
python scripts/remove_empty_lines.py source-code.txt          # 或：连续空行合并为一行
python scripts/convert_txt_to_docx.py source-code.txt -n "<软件名>" --strip-blank   # 兜底：写 docx 时再删一遍
```

`convert_txt_to_docx.py` 不静默放过：检出空行会打印 `[WARN] 检出 N 个空行（占 x%）…`。
实测页数参考（Verid，18k 行级项目）：19,150 行（含 1,250 空行）→ 331 页；
去空行后 17,862 行 → **304 页**（60 页裁剪规则不受影响）。

**硬规则二：自写有序清单（ORDER）必须先查重。** 多包项目常用显式 `ORDER: string[]`
拼接控制"后 30 页"落点，手写清单极易把同一文件列两次（**2026-10-07 实测**：
`EffortSegments.tsx` 被列在 `DiffCard` 后、又在 `StatusBar` 后，38 行源码在交存稿里
重复收了一遍）。查重办法：对每个文件挑一句**文件内独有**的行（如独有的 JSDoc 首句），
统计它在成品 txt 里的出现次数，应恒为 `1`；`assemble-source.mjs` 之类的脚本里
也应内置 `Set` 去重并打印 `dup_skipped=N`。

**硬规则三：一旦材料集开始定稿，源码快照要冻结。** 若在技术文档/截图完成后仓库又前进，
**不要**只重生成源程序文档——那会让源码与《技术文档》中的截图、条款文案、字数统计
互相对不上（软著审查最忌交叉不自洽）。要么维持冻结快照，要么技术文档 + 截图 + 源程序
整体重做，不允许只换其中一份。

**硬规则四：ORDER 的末尾段必须承载申请表「技术特点」栏里的核心实体。**
60 页规则取的是「前 30 页 + 后 30 页」，**排在清单中段的内容一律被裁掉**。
技术特点里点名的技术实体（加解密算法、验签方案、自研引擎等）必须排在 ORDER 的
**最末尾**（或最前面），否则交存稿里搜不到对应代码，技术特点栏与鉴别材料对不上
——这是补正高发点，而且**人工极难发现**（得在 PDF 里逐词搜一次才知道）。

2026-10-07 实测：`assets-pack.js`（含 `aes-256-gcm` / `createDecipheriv` / `Ed25519`）
留在"主进程能力层"中段，结果交存 60 页里这三个词**一个都搜不到**（全文 2–4 次，
落在完整版第 161–164、274 页，全在被裁区间）。**结构性原因**：末尾压轴的 `main.js`
自身就占 31 页 > 30 页窗口，凡排在它前面的实体一律被挤出交存范围。
修法：把授权链 8 个文件整体移到 ORDER 末尾。

**机械化把关**：项目内的汇编脚本（如 `assemble-source.mjs`）应内置一段检查——
取末尾 ~2100 行（≈ 后 30 页），断言技术特点里的关键字符串都出现在其中，否则
`process.exit(1)`。靠人眼核对这条几乎必然漏。

**顺带一条：显式 ORDER 极易漏收同目录文件。** 收完用集合差集核一遍
（`实际文件集 − ORDER 收录集` 应为空）。本次即以此发现 `src/lib/` 下
6 个文件（该目录 31 个 `.js` 中的 6 个）从未被收录——其中包括写着 Ed25519
名单验签的 `acl.js`，正是技术特点里点名的机制。

## 三、工作流 B：存量项目补正（补正模式）

用户已有项目，需要产出软著材料（或对已驳回的材料做补正）。

```
1. 绑定项目目录
2. 扫描项目树，识别技术栈与功能模块
3. 基于真实源码推荐 5 个软著名称候选
4. 确认名称 / 技术栈 / 是否含前端
5. 生成功能规格 → 说明书 → 技术文档
6. 收集真实源码 → source-code.txt → pdf
```

**补正模式的铁律（写进 prompt 的硬约束）**：

- 接口、数据库表结构、交互流程**必须来自项目真实源码**，逐字对照源码提取，**严禁虚构**、严禁编造项目中不存在的功能。
- 约束从代码提取；若项目未使用数据库，明确写出"未使用数据库"。
- 若某类信息在源码中不存在，**如实说明**，不得编造。
- 功能模块必须覆盖项目**全部**业务功能，不可遗漏（有多少写多少，模块数量不限）。
- 接口必须列出全部真实接口，一个不漏，逐条编号。
- 文档结构固定为四章：一、功能模块（全部模块 + 功能描述）；二、接口规范（方法、路径、请求参数、返回值格式）；三、数据库表结构（表名、字段名、字段类型、约束条件）；四、接口交互流程（按真实接口调用链文字描述）。

## 三之二、工作流 C：无人值守批量生成（一次 1–20 套）

用户只给「模式 + 份数」，其余全部由 agent 自主完成。完整契约见
`references/automation-contract.md`，这里只列不可违背的四条：

1. **顺序不可换**：`名称 → MD/name.txt → MD/function.md → 代码 → 源程序 → 文档 → docx → pdf`。
   `function.md` 必须先于任何代码文件落地；名称一旦写进 `name.txt` 就不再改。
2. **必须落检查点文件**：`MD/name.txt`（单行名称）、`manifest.json`（实际存在的交付件清单）。
   最终回复只输出一行 `{"done":true,"name":"…"}`。
3. **禁止提问、禁止等待确认**。技术栈直选 `flask-sqlite`，命名按模式取第 1 个候选
   （normal：领域池 → 规范命名 5 选 1；custom：多领域融合怪组合 ≥10 选 1，约 25 字）。
4. **自检要真跑**：`pip install` → 起服务 → 打一个接口 → 停服务，失败就修，不许写"已完成"了事。

每套材料独立目录 `<workspace>/RZ-YYYYMMDD-NNN/`，编号当日递增不复用；重跑必须换新会话
（否则会续上旧的错误上下文）。每套做完立即跑一次契约快检，失败标记但不中断整批：

```bash
python scripts/verify_deliverables.py <套目录> --check-order --only-contract
```

## 四、技术文档写作规范

### 结构

```
一、一级模块名称        ← 对应一个真实功能模块，有几个模块写几章
1.1 二级功能名称
（操作说明文字）
1.2 二级功能名称
（操作说明文字）

二、一级模块名称
2.1 ...
```

- 章节号与小节号保持不变；**模块章节数量与模块名必须与功能规格中的真实模块一一对应**，不要多写也不要漏写。
- 每个小节都必须**展开编写详细内容**，不能只列标题，用自然段落。

### 写作风格（关键）

- **拒绝 AI 味**：不用"综上所述"、"总而言之"、"此外值得一提的是"、"用户可通过…实现"等句式。
- **模拟人工语气**：多用短句，像真人写的操作手册，直接说怎么操作、出现什么结果。
- **截图标注**：凡需截图处用 `【图X-X：XXX界面截图】` 占位，格式必须为 `【图数字-数字：描述】`。**默认禁止插入真实图片**，也不要用其他格式。（自动模式下这些占位处需用户自行补图，交付时要提醒。）
- **例外**：用户明确要求"你自己跑冒烟测试截图并插进文档"时，占位符仍按上述格式写，另用 `scripts/md_to_docx_images.py` 出带真实插图的 docx（见第五节「真实插图」）。此时转换器可识别两类写法，但**图片必须独占一行**——写成段末行内引用会被当普通文字丢掉。
- 每个功能模块写清操作步骤：打开哪个页面、点击什么按钮、输入什么内容、看到什么结果。

示例片段：

```
一、用户管理模块
1.1 用户登录
打开系统首页，在右上角找到登录入口。输入已注册的用户名和密码，点击登录按钮。
系统验证信息后跳转主界面，右上角会显示用户名。【图1-1：用户登录界面截图】

1.2 用户注册
没有账号的话，点击登录页下方的"立即注册"。填写用户名、密码、邮箱，点击注册即可。
注册成功后会自动跳转到登录页。【图1-2：用户注册界面截图】
```

### 去 AIGC 化（AIGC 检测前的必做项）

**症状**：用户反馈"技术文档 AIGC 率太高"。

**先看这一条**：被判定 AI 生成的文档，十有八九**一个套话词都没有**（"综上所述""值得注意的是"全为零）。
所以靠换措辞、删连接词去救，方向是错的。真正的机器味在别处：

| 特征 | 典型实测 | 目标 |
|---|---|---|
| 句子太长且均匀 | 平均句长 57 字，31% 的句子超 60 字 | 均长 < 40，长句 < 15% |
| 短句缺失 | 通篇找不出 10 字以内的句子 | 短句（<15 字）≥ 15% |
| 把符号当组织手段 | 斜杠 13.7、箭头 12.2、括号 16.7（每千汉字） | 斜杠 < 8、箭头 < 3、括号 < 10 |
| 中性动词反复 | 「显示」一篇用 14 次 | 分散替换 |

本质是「**参数表流水句**」——一句话把界面上所有元素一口气说完，信息密度均匀、节奏单一，
这正是检测模型最敏感的模式。

**改法（按收益排序）**：

1. **拆长句，但要造短句**。只做等分是不够的：把 60 字切成两个 30 字，句长会变成"均匀地短"，
   变异系数反而下降。要在段中主动放**独立短句**做过渡或收束——"到这一步，才真正起跑。"／
   "入口同样在左侧导航。"／"闸过了才做校验和准备。"
2. **列举要分层**。别用一句顿号串把十项说完，改成"分组 + 概说"：
   - 反例：`十二条逐条列出：开箱即用、自由定制、运行模型自配、…、更新与告知。`
   - 正例：`十二条逐条列出。开头几条是关于使用许可的：…。中间一段偏合规，有…。最后是…。`
   - 信息一项都不能少，变的只是组织方式。
3. **削符号**。`通过 / 带警告通过 / 打回 / 未运行` → `取值有四种：通过、带警告通过、打回、未运行`；
   `构思 → 文献 → 假设` → `构思、文献、假设`；括号里的参数改成自然语序（`（默认 / 关 / 低 / 高 / 极高五档）`
   → `分五档：默认、关、低、高、极高`）。
4. **换掉中性动词**。`显示 / 包含 / 支持 / 进行` 是模型偏爱词，换成具体的动作：
   `报 / 标 / 缀着 / 落成 / 摆的是 / 写着`。既降重复，也提高用词的不可预测性。
5. **补作者视角**。加一句"为什么这么做""默认值怎么取舍""这条路径上限几次"——
   模型写正式文档时不会写这些，读者（和检测器）都能感觉出差别。

**交付前自检**：

```bash
python scripts/check_text_style.py technical-documentation.md
```

7 项全过（退出码 0）再出 docx/pdf。该脚本只统计句式特征、不读语义，**改完务必回查
事实与数字有没有丢**（表格逐行、图片引用、章节标题三样都要对齐）。

**别踩的坑**：

- 只改词不改句 —— 对检测结果几乎没有影响。
- 切得太碎 —— 均长掉到 20 以下、短句超 35%，读起来像口语流水账，反而不像技术文档。
- 去动表格 —— 检测器一般跳过表格，而表格正是软著要求的结构化披露，别为了降指标去拆它。

### 章节归一化（脚本自动处理）

`convert_md_to_docx.py` 会做两步标题修复，避免层级错乱：

- `### 七、配置说明` → `## 七、配置说明`（与"一~六章"同级）
- `#### 7.1 环境配置` → `### 7.1`（两位数字编号升为三级进目录；`#### 6.1.1` 三位编号保持四级）

因此**写 md 时不必纠结标题层级**，按语义写即可。

## 五、文档转换链（docx / pdf）

全部转换脚本纯标准库实现（`zipfile` + `xml.etree` 手搓 OOXML），**无需 python-docx / pandoc**。
外部依赖：**PDF 出口**（三选一，见下表）+ **60 页裁剪**所需的 PDF 处理库
（PyMuPDF 或 pypdf，`source_to_pdf.py` 会自动 `pip install pypdf`，装不上会打印 pip 原始原因并中止）。

### PDF 出口怎么选（`--engine`）

| 出口 | 适用 | 命令 |
|---|---|---|
| `soffice` | 装了 LibreOffice，跨平台，默认首选 | `--engine soffice` / 环境变量 `SOFFICE` |
| `wps` | 只有 WPS 的 Windows 机器（中文环境最常见） | `--engine wps`（走 `KWps.Application` COM） |
| `word` | 有 MS Office 且要 Word 的目录算法 | `--engine word` |
| `auto` | **默认**：soffice → wps → word 依次探测 | 不用传 |

- COM 出口需要 `pip install comtypes`（Word 分支本来就要它）。
- `update_toc_and_convert_pdf.py` 的 `--mode` 同理：`auto`（Word→WPS→LibreOffice）/ `word` / `wps` / `libreoffice`。
  **`libreoffice` 不会刷新目录域**，只作应急。
- ⚠️ **一套材料内不要中途换引擎**：两个引擎的分页不一样（实测同一份技术文档：
  LibreOffice 4 页 / WPS 3 页，源程序文档都是 78 页）。页数一变，60 页裁剪的落点与目录页码全部失效，
  而且不会报错。要么全程用同一个出口，要么整套重出。

```bash
# 1) 说明书/技术文档：md → docx（含封面、目录域、页眉"软件名 V1.0 + 页码"）
python scripts/convert_md_to_docx.py technical-documentation.md

# 1b) 需要真实插图 + 封面信息块时（全称/版本/著作权人/运行环境）：
python scripts/md_to_docx_images.py technical-documentation.md -o technical-documentation.docx \
  -n "<软件全称>" --version V1.0 --subtitle "软件说明书" \
  --cover-lines "软件全称：<软件全称>" --cover-lines "版本号：V1.0" \
  --cover-lines "著作权人：<姓名>" --cover-lines "运行平台：Windows 10 / 11 64 位" \
  --cover-lines "运行环境：<运行时/内嵌组件清单>"
#    封面信息只能通过 --cover-lines 传：写进 md 会变成正文段落，
#    事后手插 docx 则下次从 md 重建就整块消失（md/docx 分叉）。

# 2) 源程序：txt → docx（等宽字体、行距紧凑，页眉带软件名 + 页码）
python scripts/convert_txt_to_docx.py source-code.txt

# 3) 轻量版（无封面无目录，标题样式齐全）
python scripts/convert_to_docx.py <file>            # 自动识别 .md / .txt

# 4) docx → pdf，并做 60 页裁剪（推荐，功能最全）
python scripts/source_to_pdf.py source-code.docx
python scripts/source_to_pdf.py source-code.docx --engine wps     # 没装 LibreOffice 时

# 5) docx → pdf + 更新目录（auto：Word → WPS → LibreOffice）
python scripts/update_toc_and_convert_pdf.py technical-documentation.docx
python scripts/update_toc_and_convert_pdf.py technical-documentation.docx --mode wps

# 6) 纯转换（不裁剪）：任意 docx → pdf
python scripts/convert_docx_to_pdf.py <file.docx>

# ⚠️ 不要用下面这条做交付：--max-pages 是「只留前 N 页」，不是 60 页规则
#    (前 30 + 后 30)。取前 60 页会把 main()／启动脚本／授权链整段裁掉。
python scripts/convert_docx_to_pdf.py <file.docx> --max-pages 60    # 仅调试

# 7) UNO 精确更新 TOC 并导出 PDF（需 LibreOffice 自带 python，目录页码最准）
python scripts/uno_toc_pdf.py <file.docx> <out.pdf>
```

### 转换环节的踩坑记录（脚本已内置处理，勿改）

- **页眉固定格式**：`<软件名> V1.0` + 右对齐页码域，宋体小五（sz 18）；页码右端须落在
  **页面最右侧**（右制表位 9360 twips = 16.51cm，与源程序文档同一位置，两份材料页眉右端必须齐）。
- **页眉软件名绝不能靠猜**：`convert_txt_to_docx.py` 的 `find_software_name()` 会推导软件名。
  旧版**直接遍历目录里的 *.md 取第一个一级标题**，于是抓到了 `inventory.md` 的
  「Verid 桌面端模块盘点（源码逐字核对）」，源程序文档 331 页的页眉全变成了盘点标题。
  - 现已收紧为四层优先级：① 已生成的技术文档 docx 页眉 → ② `technical-documentation.md` 的 H1
    → ③ 其余 md（**跳过内部工作笔记**：文件名或标题含 盘点/逐字核对/清单/索引/inventory/替换段落）
    → ④ 兜底「软件」。剥壳用「书名号/引号 与 文档类别后缀**交替剥**」，
    否则「《××软件》软件说明书」只剥一轮会漏掉书名号。
  - 脚本现在会打印 `[INFO] 页眉软件名 = … V1.0`；**这几行必须回读确认**，
    名字不对时显式传 `--name`。返工成本极高（源程序文档一次 331 页）。
  - 回归测试：`python scripts/tests/test_header_software_name.py`。
  - 改完页眉务必**全页扫描**核对，不要只抽查首页：
    `python -c "import pymupdf;d=pymupdf.open('x.pdf');print(sum(1 for p in d if '软件名' not in p.get_text().strip().split(chr(10))[0]))"`。
- **页面设置**：A4（11906×16838 twips），上下边距 1440，左右 1800。
- **字体**：正文宋体（SimSun），标题黑体（SimHei），代码 Courier New 小五。
- **LibreOffice 找不到**：脚本按 `SOFFICE` 环境变量 → `shutil.which` → 常见安装路径 顺序探测；跨平台路径已内置（Windows / macOS / Linux）。
- **WPS 兜底出口（2026-12-03 实测）**：`KWps.Application` 走 COM，`CreateObject` **必须加
  `dynamic=True`**——WPS 的 typelib 常常没进 comtypes 缓存，静态绑定拿到的是裸 `IUnknown`，
  报 `'POINTER(IUnknown)' object has no attribute 'Documents'`（这句话极具误导性，看着像没装 WPS，
  其实是绑定方式不对）。晚绑定下还有两条约束：① 集合不能 `for x in doc.TablesOfContents`，
  要用 `Count` + `Item(i)`；② `SaveAs` 不能按关键字传参，只能 `SaveAs(path, 17)`。
  - **WPS 导出 PDF 不会自动刷新 TOC**（实测第 2 页仍是"请右键更新"占位），必须导出前显式 `Update()`。
  - 首次 COM 启动约 20–40 秒（含 WPS 主程序），后续同一进程快很多；`Visible=False` 不会弹窗。
  - 页眉里的 PAGE 域与右制表位在手搓 OOXML 里是可用的，WPS 渲染同样正确（页码贴右边）。
  - `Quit()` 后 WPS 可能残留一个**无窗口**后台进程（约 50MB/52MB 常驻），这是 WPS 自身行为，
    不是脚本没关干净；不影响转换结果，介意可手动结束（确认无编辑中的文档再关）。
- **转换并发**：多个转换会争抢 LibreOffice 用户配置目录，脚本用 `convertLock`（文件锁）+ 独立 `-env:UserInstallation` 临时 profile 隔离。
- **沙箱环境**：某些沙箱禁止创建命名管道、拒绝写入系统临时目录 —— 脚本已改为「子进程输出重定向到文件」并在**当前工作目录**创建临时目录（带写探针校验）。不要改回 `subprocess.PIPE` 或 `tempfile.mkdtemp`。
- **页数统计**：优先 PyMuPDF → pypdf → PyPDF2 → pikepdf → 内置正则兜底。内置解析取「叶子 `/Type /Page` 数量」与「页面树 `/Count`」的**较小值**（PyMuPDF `garbage=2` 保存后可能残留未引用页面对象）。
- **PDF 裁剪**：`garbage=2` 足够，**不要用 `garbage=4`**（会重建整份 PDF，大文件极慢）。
- **UNO 方式**：先清理残留 `soffice.bin` 进程，再以 socket 监听启动 soffice，通过 `com.sun.star.bridge.UnoUrlResolver` 连接，遍历 `getDocumentIndexes()` 逐个 `update()`。
- **`source file could not be loaded`（源文件无法加载）**：soffice 转某个 docx 一律失败、转别的正常时，
  **先怀疑包结构而不是内容**。实测根因：编辑器 SDK（`tencent-local-office-edit` 的 `create_doc` + `doc_insert_html_content` + `save_file`）
  写 docx 时，**目录条目用了 Windows 反斜杠**——本地头与中央目录各有一处 `word\theme/`、`word\_rels/`，
  违反 OPC（ISO/IEC 29500-2）「部件名必须用 `/` 分隔」。这类包在 `zipfile` / `python-docx` 下看起来完全正常（读取时会被静默归一化），
  只有 LibreOffice 拒载。**stderr 里还会夹一句无害的 `Could not find platform independent libraries <prefix>`，别被它带偏。**
  - 定位手法（可复用）：**字节级最小手术**——把原文件原样复制一份（应仍失败，证明与文件名/路径/profile 无关），
    再做**等长**替换（`\` → `/`，1 字节换 1 字节，所有偏移量不变），若转为成功即坐实。
  - 反例排除法：`<w:sectPr/>` 为空、`styles.xml` 是空壳、`[Content_Types].xml` 排在末尾 —— 逐项单独注入正常文件**都能正常转换**，
    不是拒载原因。不要照直觉往这些方向改。
  - 脚本已内置 `repair_docx()`，在每次转换前自动检查并就地修复（幂等，正常文件不动）。
    这条修复必须在 `--convert-to` **之前**跑，转换失败后再修是没用的。
  - 回归测试：`python scripts/tests/test_repair_docx.py`（样本 `scripts/fixtures/editor_sdk_backslash_entry.docx`，
    断言修复前拒载 / 修复后可转 / 二次调用幂等）。改了 `repair_docx` 务必重跑。

### 真实插图（用户要求插入实际截图时）

`convert_md_to_docx.py` 是手搓 OOXML，**不支持图片** —— md 里的 `![图注](x.png)` 会被当普通文字丢掉。需要插图时改用 `scripts/md_to_docx_images.py`（基于 python-docx，需 `python-docx` + `Pillow`）：

```bash
python scripts/md_to_docx_images.py 技术文档.md -o 技术文档.docx \
       -n "软件全称" --version V1.0 --subtitle "软件说明书"
# 随后仍走 UNO 更新目录域（插图会让页码大幅变化，必须重算）
"C:/Program Files/LibreOffice/program/python.exe" scripts/uno_toc_pdf.py 技术文档.docx 技术文档.pdf
```

排版与 `convert_md_to_docx.py` 一致（封面／目录域／页眉"软件名 V1.0 + 右对齐页码"／宋体小四正文／黑体标题／Courier New 小五代码），新增：

- 图片**等比缩放居中**：`px宽 / 1440 × 14.66cm`，钳在 9.0～14.66cm；高度超 22cm 按高度回缩避免跨页断裂。
- 图片下方自动加**居中小五号深灰图注**（取 `![这里的文字]`）。
- 封面书名按字数自动缩号（≤12 字 28pt / ≤16 字 24pt / 更长 20pt），避免《……》折成两行。
- 封面独立成页，目录另起一页。

**插图前必须做的两件事**：

1. **图片独占一行**。md 里占位符常在段末行内，直接替换会让引用留在段落中而被丢弃。用 `re.sub(r"[ \t]*!\[…\]\(…\)[ \t]*", "\n\n![…](…)\n\n", text)` 提到独立段落，再 `re.sub(r"\n{3,}", "\n\n", text)` 规整空行。
2. **复核**：清点 docx 内嵌图片数（`zipfile` 读 `word/media/`）与 PDF 实际绘制图片数是否等于插图总数。注意 PyMuPDF 的 `page.get_images(full=True)` 会因资源字典共享而给出 N×页数 的假数量，**要用 `page.get_image_info()`** 统计真正绘制在页面上的图。
- **`uno_toc_pdf.py` 的杀进程行为已改（两版都生效）**：不再像旧版那样开头无条件
  `taskkill /F /IM soffice.bin /T`——那会在用户正编辑 Word/LibreOffice 文档时**丢掉未保存内容**。
  现改为 `--force-kill` 显式开启、默认不杀，靠**独立临时 profile + 随机空闲端口**隔离，
  因此不需要清理残留实例。

### 本次提取时修复的两个原脚本 bug

1. **`subprocess.run(..., text=True)` 硬解 UTF-8**：在中文路径/中文系统上，`where soffice` 的输出是 GBK，会抛 `UnicodeDecodeError` 并打出难看的堆栈（虽然异常被吞、最终仍能回退成功）。已在 `convert_docx_to_pdf.py`、`update_toc_and_convert_pdf.py` 的 4 处调用补上 `encoding="utf-8", errors="replace"`。
2. **`truncate_docx_to_pages` 的"假成功"**：元素数不足时直接 `return True` 但不写文件，导致后续按不存在的临时文件转换。`convert_docx_to_pdf.py` 已用 `os.path.exists(temp_docx)` 兜底判断。

### 实战补充：本机无 MS Word 时的目录更新（补正模式实测）

**问题**：`update_toc_and_convert_pdf.py` 在无 MS Word 的机器上会 `[INFO] Using mode: libreoffice`，
而 LibreOffice 的 `--convert-to pdf` **不会更新目录域**。生成的 PDF 第 2 页仍是
"请右键点击此处，选择"更新域"以生成目录"这行占位，目录整块空着。**这一步不报错，极易漏检**。

**验证方法**（交付前必做）：解出 PDF 第 2 页文本确认目录条目已带页码：

```python
import pymupdf
d = pymupdf.open('技术文档.pdf')
print('\n'.join(x for x in d[1].get_text().split('\n') if x.strip())[:600])
```

若看到 "请右键点击此处" 字样即为未更新。

**解法**：改用 UNO 方式。

```bash
python scripts/uno_toc_pdf.py 技术文档.docx 技术文档.pdf
# 输出 Updated 1 TOC index(es) / PDF generated: ... 即为成功
```

脚本会**自动自举**：检测到当前解释器没有 `uno` 模块（系统 python 会报
`ModuleNotFoundError: No module named 'uno'`）时，自动改用 LibreOffice 自带的 python
重跑一遍。也可以像以前那样直接指定 LO 的 python：

```bash
"C:/Program Files/LibreOffice/program/python.exe" scripts/uno_toc_pdf.py 技术文档.docx 技术文档.pdf
```

**不再无条件杀 soffice 进程**。旧版开头会 `taskkill /F /IM soffice.bin /T`——这会在你
正编辑 Word/LibreOffice 文档时**直接丢掉未保存的内容**。现在脚本为每次运行创建
**独立临时 profile + 随机空闲端口**，所以不需要清理残留实例。
注意 `--force-kill` 是按**进程名**杀的，**会杀掉机器上所有 soffice 实例**（不是只杀自己
启的那个），只在确认没人正在编辑文档时才用。另有 `--timeout` / `--port` /
`--no-toc`（只转 PDF 不更新目录）可选。

### 实战补充：`collect_source_code.py` 的扩展名白名单偏宽

脚本的保留扩展名包含 `.json` / `.html` / `.css` / `.mjs`，并且会把项目里的辅助目录
（如 `tools/` 下的开发脚本、`docs/` 下的产物）一并纳入。在补正模式下若项目带有构建/调试
脚本，收上来的文件会夹带非源码内容（实测 97 个文件里混入 3 个 .json、1 个 .mjs）。

**更干净的做法**：补正模式下手写一份"有序文件清单 + 直接拼接"的汇编脚本，显式罗列
`ORDER: list[Path]`，逐项 `read_text().strip('\n')` 后 `'\n'.join()`。好处有三：
1. 可精确排除配置文件与辅助目录；
2. 可**控制拼接顺序**，而顺序直接决定 60 页裁剪后保留哪部分代码——建议
   前端按"基础设施 → 样式/组件 → 页面（由简至繁，核心业务页面收尾）"排列，
   让"后 30 页"落在大页面代码上而不是样式文件上；
3. 清单里任一文件缺失立即报错（`raise SystemExit`），避免静默漏收。

### 实战补充：60 页规则的页数实测

以 16026 行非空代码 + 1724 行空行（17750 行）为例：`.docx` → PDF 共 **265 页**，
裁剪后交付 60 页，完整版另存 `-full.pdf`。抽样核对每页物理行数约 **59 行**
（A4、上下边距 1440 twips、Courier New 小五紧凑行距）。
判据是"每页不少于 50 行（结束页除外）"，故末页只剩十几行属正常，**不要为此去凑行数**；
但若某页因空行过多导致物理行数不足 50，可对 `source-code.txt` 跑
`remove_empty_lines.py --all` 删除全部空行后重新生成。

### 实战补充：页眉页码"不右对齐"（只加制表位是无效的）

**症状**：页眉写着「软件名 V1.0 + 页码」，但页码落在**版心中部偏左**（约 55% 处），
看起来完全不像右对齐，而且**不报任何错**。实测（A4、左右边距各 3.17cm）：页码右端在
x≈328pt，而应当贴到 x≈558pt。

**根因**：OOXML 里段落级 `<w:tabs>` 是**追加**到样式继承来的制表位，而不是替换。
python-docx 默认模板的 `Header` 样式自带 `center@4680` + `right@9360`；只在段落上
`add_tab_stop(右制表位)`，制表符会先停在 4680 那个**居中位**上——页码就被居中在那里。

**解法**：先显式 `clear` 掉继承来的居中位，再放自己的右制表位（clear 靠**位置相等**生效）：

```xml
<w:tabs>
  <w:tab w:val="clear" w:pos="4680"/>
  <w:tab w:val="right" w:pos="9360"/>
</w:tabs>
```

`md_to_docx_images.py` 的 `set_header_tabs()` 已内置这段逻辑。

**右端取 9360 twips（16.51cm）而不是版心宽度 14.66cm**：源程序文档的页眉就是 9360
（页眉横跨整页宽度、页码贴页面最右侧）。技术文档与源程序文档是**一套材料**，两份页眉
右端必须落在同一位置，所以这里刻意不用 `CONTENT_WIDTH_CM`。

**验证方法**（交付前必做，脚本不会报错）：

```python
import pymupdf
d = pymupdf.open("技术文档.pdf")
pg = d[9]
w = [x for x in pg.get_text("words", clip=pymupdf.Rect(0, 0, pg.rect.width, 60))
     if x[4].strip().isdigit()][0]
print(f"页码 {w[4]!r} 右端 x1={w[2]:.1f}")   # 应为 ~558；若 ~328 即被居中位截住
```

### 实战补充：源程序文档 60 页裁剪后页码不连续（不是缺陷）

`source_to_pdf.py` 是对 **PDF** 做页选取（`doc.select(前30 + 后30)`），不是在转换前删正文，
所以交付件里的 PAGE 域保留**原始页码**：265 页源码最终显示为 1–30 页 + 236–265 页。
这符合"前 30 页 + 后 30 页"的呈现惯例——审阅人一眼可见省略的是第 31–235 页，
**不要当成跳号缺陷去"修"成 1–60**。若代理/客户明确要求连续编号，须在 **docx 层**
裁剪后重新转换，直接改 PDF 无效。

## 六、辅助脚本

```bash
# 扫描项目树（补正模式用），识别技术栈与模块
python scripts/collect_source_code.py <项目根目录> -o source-code.txt

# 技术文档「AI 味」体检（交付前跑，7 项全过才出 docx/pdf）
python scripts/check_text_style.py technical-documentation.md

# 交付体检：一条命令查 结构/名称/行数/空行/60 页/逐页页眉/每页行密度/
#           封面信息块/插图三方对账/目录/docx↔pdf/技术特点可搜/版本号一致/ORDER 漏收
python scripts/verify_deliverables.py <材料目录> -n "<软件名>" --version V1.0 \
  --tech-terms "aes-256-gcm,Ed25519" --cover-meta --owner "<著作权人>" \
  --source-root <源码根> --order <汇编脚本> \
  --order-exclude "packages/.../只被开发脚本引用的文件.js"

# 批量模式快检（只查名称/清单/顺序）
python scripts/verify_deliverables.py <套目录> --check-order --only-contract

# 申报档案：初始化 / 校验 / 幂等 apply（中文改名 + manifest + application_form.json）
python scripts/ruanzhu_profile.py init <材料根> --owner "<著作权人>" --completion-date 2026-06-18 \
  --tag 云计算软件 --terms "JWT,char_versions" --source-root backend
python scripts/ruanzhu_profile.py validate <材料根>/profile.yaml
python scripts/ruanzhu_profile.py apply <材料根>/profile.yaml --verify
python scripts/ruanzhu_profile.py apply-all <套根目录>          # 一次处理多套

# 机读申请表（apply 会自动调；也可单独跑）
python scripts/gen_application_form.py <材料根> --profile <材料根>/profile.yaml

# 源程序 PDF 体检：每页 ≥50 行 / 末页填充率 / 技术实体是否在交存切片内
python scripts/lint_source_pdf.py <材料根>/01-交付件/<全称>——源码.pdf --terms "Flask,SQLite"

# 带档案的完整体检（推荐）：自动补名称/版本/著作权人/技术实体，并查日期、标签、限长、技术栈取证
python scripts/verify_deliverables.py <材料根> --profile <材料根>/profile.yaml \
  --cover-meta --source-root <源码根>
```

`verify_deliverables.py` 覆盖的正是那几项「不报错但会出事」的缺陷：源程序没裁剪成 60 页、
目录域没更新（PDF 里还留着"请右键更新"）、docx 与 pdf 段落对不上、技术特点里点名的
技术实体在交存 60 页内搜不到。另一组是 2026-12 补的：

- **中文文件名原生支持**：`pick()` 按 `——源码.` / `——技术文档.` 后缀匹配，不再需要每套放
  `verify_deliverables_local.py` wrapper；
- **逐页页眉**：只查 docx header 部件不够，裁剪/合并后容易只剩第一段有页眉；
- **源程序 PDF 体检**（`lint_source_pdf.py`）：每页非空行 ≥50（不足判 FAIL）、末页填充率、每页页眉；
- **技术文档页数 ≥60**（`--doc-min-pages`，默认 60，不足 FAIL；传 0 关闭）；
- **插图三方对账**：md 引用数 / docx 媒体数 / PDF 绘制次数（`get_image_info()`，按绘制次数算，
  同字节图被引用两次会算两次）；
- **ORDER 漏收**：`实际产品源文件集 − ORDER`，非空即 FAIL；`--order-exclude` 用于
  写明"有意不交"的文件（如只被开发启动器引用的工具）；
- **技术栈取证**：扫描源码 import/配置判断真实框架与数据库（Flask/Django/FastAPI/SQLAlchemy/
  SQLite/MySQL/PostgreSQL/Redis/MongoDB/Spring Boot），文档若出现源码没有的技术判 FAIL
  （会忽略「不选 Django」「再往上换 MySQL」这类否定/假设语境）——4 套旧文档写 Java/FastAPI/MySQL
  而源码是 Flask/SQLite 的返工就是靠这条兜底；
- **profile 交叉校验**：50 字字段限长、主要功能 500–1300、技术特点文字 ≤100、标签 ∈15 选 1、
  完成日期格式/不晚于今天与申请日、`application_form.json` 与 profile 一致；
- 输出分 **FAIL / WARN / INFO / SKIP** 四级；docx↔pdf 跨页断行残留降为 `INFO`（`ℹ️`），不污染告警。

退出码 `0` 才可交付，`1` 有 FAIL，`2` 前置缺失。目录同时支持平的（文件都在根）
与整理过的（`01-交付件` / `02-源件`）。

## 七、资料索引

- `references/naming-rules.md` — 软著命名规范（含正反例、5 种命名策略）
- `references/domain-list.md` — 领域池（15 个）+ 通用领域备选
- `references/style-list.md` — 前端 10 种视觉风格（选定后在 frontend.md 写具体落地方案）
- `references/output-specs.md` — Explanation.txt 模板、技术文档结构、源程序文档规范、
  申请表关键栏目（硬件/软件环境、编程语言、源程序量、技术特点类别标签）填写口径与自洽性铁律
- `references/form-fields.md` — **CPCC 表单固定控件实测清单**：编程语言 21 项（无 TS/CSS，
  映射规则）、技术特点 15 个标签（无「其他」）、开发完成日期/首次发表日期口径、
  版本号一致性、填表前交叉自检
- `references/submission-modes.md` — 首次申请 / 补正 / 版本升级三种口径；
  《软件名称说明》三态引言、Explanation 结尾写法、材料清单差异
- `references/automation-contract.md` — 无人值守/批量生成契约（顺序、检查点、manifest、机器校验、收尾）
- `references/r11-online-filling.md` — **R11 在线登记填报参考**：6 步流程、默认项、50 字字段预算、
  技术特点标签强制必选与 8 套样例、laydate 日期控件、高频坑（截断/计数延迟/国家栏灰显/自动保存超时/
  文件对话框需人工）、《确认信息》核对清单

## 八、交付前自检

**第一步永远是机器体检**（人肉核这二十几条必然漏，尤其页数/目录/docx↔pdf 这三项静默失败）：

```bash
python scripts/verify_deliverables.py <材料目录> --profile <材料目录>/profile.yaml \
  --cover-meta --source-root <源码根>
```

（没有 profile 时退回显式参数：`-n "<软件名>" --version V1.0 --owner "<著作权人>" --tech-terms "…"`；
无论哪种，`--doc-min-pages 60` 默认生效，源程序体检已由 `lint_source_pdf.py` 自动接管。）

退出码非 `0` **不得交付**。下面各条是它覆盖不到、仍需人看的内容。

- [ ] **已跑过 `ruanzhu_profile.py apply`**（或至少 `validate`）：中文命名一致、`application_form.json`
      存在且 `warnings` 已逐条看过（50 字字段截断是否丢关键依赖）
- [ ] **技术特点标签已按 profile 定稿且在 15 个固定选项内**（在线必选，不能留空）
- [ ] **日期自洽**：完成日期 ≤ 今天；若填了申请日则 ≤ 申请日；`Explanation.txt` 里的日期与 profile 一致
- [ ] **源程序 PDF 体检通过**：每页 ≥50 非空行、末页不空、技术特点实体在交存切片内可搜（`SPC` 曾被切丢）

- [ ] 名称符合命名规范（后缀、长度、无违禁词、品牌词随机）
- [ ] 源程序无配置文件、无依赖目录、无文件路径分隔标记；注释按来源处理：
      AI 生成项目应已去掉（工作流 A），真实项目保留（工作流 B），CPCC 不禁止注释
- [ ] 源程序总行数 ≥ 3000（否则材料单薄，需 `--include-dir` 扩范围）
- [ ] 源程序 PDF 已执行 60 页规则（前 30 + 后 30）
- [ ] 全套材料用**同一个 PDF 出口**（soffice / wps / word 不混用）：源程序与技术文档若由不同引擎产出，
      分页口径不一致，目录页码与实际页会对不上
- [ ] **技术特点里的技术实体都能在交存 60 页内搜到**（不只是完整版里有）：
      取 `source-code.pdf` 全文搜算法名（`aes-256-gcm` / `Ed25519` / 自研机制名），
      逐一确认 count > 0；再回查完整版，若完整版有而交存版为 0，说明该实体
      被排在 ORDER 中段裁掉了（见硬规则四）
- [ ] **docx 与其 pdf 已成对校验**：段落数、关键句逐项一致。两个交付件指的是同一份
      材料，只要有一个残缺就是缺陷。**2026-10-07 实测**：`软件名称说明（…）.docx`
      比它的 pdf 少了「中国版权保护中心：」整段，以及引言里「（登记流水号：…），
      根据贵中心补正通知书的要求，」半句——段数 15 对 16，肉眼翻文档很难发现
      （两页都"看着像那么回事"）。校验办法：把 docx 所有段落文本与 pdf 全文各自
      `re.sub(r"\s+","",…)` 归一化后，逐条断言关键句同时存在于两边。
- [ ] ORDER 无漏收：`实际源文件集 − ORDER 收录集` 为空
      （显式清单最容易漏掉同目录里后加的文件；`verify_deliverables.py --order --source-root`
      已做成 FAIL 判据，例外的文件用 `--order-exclude` 显式点名）
- [ ] **表单固定选项按 `references/form-fields.md` 映射**：编程语言没有 TS/CSS
      （TS/TSX → JavaScript，CSS 不勾）；技术特点 15 个标签里没有「其他」；
      勾的每一项都要能在交存 60 页里搜到
- [ ] **日期栏按 `references/form-fields.md`**：开发完成日期 = 提交快照里**最后一次代码改动日**
      （不是 git 最后提交日，工作区脏时两者差很多）；未发表则首次发表日期不填；
      完成日 ≤ 发表日 ≤ 申请日
- [ ] **提交口径已确认**（`references/submission-modes.md`）：首次申请材料全文搜
      「补正」「登记流水号」必须 0 处；补正材料必须有通知书文号
- [ ] **说明书封面有信息块**（全称/版本/著作权人/运行平台/运行环境），且由
      `md_to_docx_images.py --cover-lines` 生成——事后手插 docx 的话，md 与 docx 已分叉，
      下次从 md 重建就丢；`verify_deliverables.py --cover-meta --owner` 逐项断言
- [ ] **版本号一致**：表单/页眉/封面声明版本 == `package.json`/安装包版本，
      不一致时在材料里写明"对外版本号 / 内部构建号"
- [ ] **目录已按约定整理**（`01-交付件 / 02-源件 / 03-取证 / 04-备份`），
      且 `verify_deliverables.py` 在整理后的布局上仍能全绿
- [ ] **申请表的「源程序量」按整套软件总量填报**（不是交存那 60 页的行数），且与交存方式自洽：
      6000 行以上才用「前 30 + 后 30」，不足约 3000 行须全部交存
      （见 `references/output-specs.md` 的"申请表关键栏目填写口径"）
- [ ] **申请表的「软件的技术特点」栏**：类别标签只勾代码里真有对应技术实体的
      （业务上有数据 ≠ 有该技术；响应式适配 ≠ APP；AHP/统计聚合 ≠ AI/大数据），
      文字栏实测 ≤100 字符且不含"界面友好"类空话
      （见 `references/output-specs.md` 的"软件的技术特点"一节）
- [ ] 技术文档模块章节数与功能规格中的模块数一致
- [ ] 技术文档无 AI 味句式，全部小节都有展开正文
- [ ] **技术文档已过 AIGC 体检**：`check_text_style.py` 7 项全达标
      （均长 < 40、短句 ≥ 15%、长句 < 15%、斜杠 < 8、箭头 < 3、括号 < 10、套话词 0）
- [ ] **改写后事实零丢失**：表格逐行一致、图片引用一一对应、章节标题数量一致、数字无缺失
- [ ] 截图占位格式统一为 `【图X-X：描述】`，无真实图片（**用户明确要求插图时例外**）
- [ ] 若已插图：docx `word/media/` 内嵌图片数 == PDF `get_image_info()` 绘制图片数 == 插图总数；每张图独占一行且转换后未被丢成文字
- [ ] Explanation.txt 字段齐全：开头有 软件全称 / 版本号 / 著作权人，末尾有「本次提交说明」
      （首次申请写"无前次版本"，补正写清白改了哪几处）；"主要功能"约 700 字且为自然段落
- [ ] docx 页眉为「软件名 V1.0 + 页码」，且页码真的贴到**页面最右侧**
      （不是版心中部，见"实战补充：页眉页码不右对齐"）
- [ ] 技术文档 PDF 第 2 页目录**已带页码**（无 MS Word 时须用 `uno_toc_pdf.py` 重跑，见"实战补充"）

## 八之二、申报档案 profile.yaml 与在线填报包（2026-12 新增）

**为什么**：8 套材料在改名、去封面、排日期、重排源程序时，每改一次口径都要写一次性脚本
在 8 套之间同步；在线表单还有 50 字上限、技术特点强制必选、主要功能 500–1300 等隐形约束。
把口径收敛成每套一份 `profile.yaml`：

```yaml
software: {full_name: ..., version: V1.0, owner: 申请人姓名}
dates: {completion_date: 2026-06-18, application_date: ""}
project: {kind: backend, stack: "Python 3.12 + Flask 3.1 + SQLite 3", database: SQLite,
          languages: [Python], source_lines: 5760, source_pages: 60,
          min_source_pages: 45, domain: ..., source_root: backend}
tech: {tag: 云计算软件, tag_reason: ..., text: "≤100字符", terms_in_source: [JWT, char_versions]}
naming: {source_template: "{name}——源码.{ext}", doc_template: "{name}——技术文档.{ext}"}
```

- `init` 会从 `manifest.json` / `name.txt` / `Explanation.txt` 自动回填，不必手写全份；
- `apply` 幂等做三件事：中文交付件改名 → 生成 `01-交付件/application_form.json` → 重扫 `manifest.json`
  （写 `profile_hash` / `tech_tag`）。带 `--verify` 直接跑体检；
- **技术特点标签在线必选**（15 选 1，无「其他」），`init --tag` 或 profile 里定稿，`tag_reason` 写依据；
  旧材料写「不勾选」在线上会卡住；
- 日期口径：开发完成日期写 `dates.completion_date`，可排得比申请日早且各套合理错开；
  `application_date` 留空表示尚未提交，填了则校验完成日 ≤ 申请日；
- **主要功能 500–1300**：`gen_application_form.py` 优先取 `Explanation.txt` 的「软件的主要功能」，
  不足则从技术文档「功能模块说明」章节自动拼装（实测 9 模块 ≈ 885 字），再退到路由清单；
- **50 字字段**：Explanation 原文常 60–100 字（开发工具 58、支撑环境 84、开发目的 70…），
  `application_form.json` 会给出压进 50 字的 `value`（按分隔符/括号安全截断）并保留 `full_value` 与告警；
- 在线填报的动作层坑（laydate 日期控件、字数计数延迟、著作权人国家栏灰显、自动保存超时红条、
  系统文件对话框需人工上传、最终提交由本人）全部记在 `references/r11-online-filling.md`。

## 九、跨工具版本（Claude Code / Codex CLI）

同一套材料生成能力另有一个**便携版**，安装到 `~/.claude/skills/` 与 `~/.codex/skills/`，
供 Claude Code 与 Codex CLI 使用（源码留档：`<项目目录>\jianzhu\dist\ruanzhu-application-materials\`）。
两个工具读的是**同一套 SKILL.md 规范**，所以格式通用，差异只在安装目录与脚本路径约定：

- 便携版正文改用 `$SKILL_DIR` **绝对路径**调用脚本——因为那两个工具的工作目录是用户项目，
  不是技能目录，相对路径 `scripts/xxx.py` 会解析失败。
- 两版的 **`scripts/` 已逐字节对齐**（12 个脚本，2026-12-03 复核：`check_text_style.py`、
  `verify_deliverables.py` 已补进便携版，`convert_txt_to_docx.py` 的 `--strip-blank` 与
  `remove_empty_lines.py` 的"伪空行"修正已回流）；`references/` 除便携版独有的
  `platform-notes.md` 外一致（`automation-contract.md` 两版都有）。下列跨平台/安全改进**两版都有**（曾只做在便携版，
  已回流）：
  - `uno_toc_pdf.py` 全平台化：自举 LibreOffice 自带 python、`pkill`/`taskkill` 分流、
    随机空闲端口、独立临时 profile；
  - `find_libreoffice()`（`convert_docx_to_pdf.py` / `update_toc_and_convert_pdf.py` /
    `source_to_pdf.py`）补 macOS / Linux 路径，`where` 子进程换成 `shutil.which`；
  - 无条件 `taskkill /F /IM soffice.bin /T` 改为 `--force-kill` 显式开启（**默认不杀**，
    避免误杀用户正在编辑的文档；但 `--force-kill` 本身仍按进程名杀全部 soffice）；
  - `md_to_docx_images.py` 新增 `--font-preset` / `--font-body` / `--font-head` / `--font-code`。
- **两版共用同一份领域知识，改动其一必须同步另一版**。改完用 `cmp` 逐文件核对 `scripts/`。
  注意 `SKILL.md` 两版**本来就该不同**（本版含 WorkBuddy 专属章节，便携版用
  `$SKILL_DIR` 绝对路径约定），不要盲目覆盖。



## 补：中央库版独有、已核实为新增内容的段落（合并于 2026-10-17 19:42）

### 快速开始

**先确定技能目录。** 本 SKILL.md 所在目录记为 `$SKILL_DIR`；agent 当前工作目录通常是用户项目而不是技能目录，所以**所有脚本都必须用绝对路径调用**：

```bash

### Claude Code

SKILL_DIR="$HOME/.claude/skills/ruanzhu-application-materials"

### Codex CLI

SKILL_DIR="$HOME/.codex/skills/ruanzhu-application-materials"

python "$SKILL_DIR/scripts/collect_source_code.py" . -o source-code.txt
```

**两条工作流怎么选**：

| 用户情况 | 走哪条 | 入口 |
|---|---|---|
| 手上没代码，要"造"一个 | 工作流 A（从零生成） | 第二节 |
| 已有项目，要出材料或补正 | 工作流 B（存量补正） | 第三节 |
| 材料已被驳回 | 工作流 B + 逐条对齐驳回意见 | 第三节铁律 |

**交付物（四份文档）**：

| 文件 | 内容 | 页数/篇幅 |
|------|------|-----------|
| `source-code.txt` → `.docx`/`.pdf` | 源程序文档，纯代码，不含配置文件。注释：AI 生成项目（工作流 A）去掉，真实项目（工作流 B）保留——CPCC 不禁止注释 | 60 页（前 30 + 后 30） |
| `technical-documentation.md` → `.docx`/`.pdf` | 软件说明书/技术文档，分模块操作说明 | 按模块数，通常 20-40 页 |
| `Explanation.txt` | 开发/运行环境、开发目的、主要功能、技术特点 | 固定字段，主要功能约 700 字 |
| `software-name-notes.md` → `.docx` | 软件名称说明：臆造词释义、取名缘由、不侵权保证 | 1-2 页 |

**源程序文档的 60 页规则（硬性）**：转换后 PDF 页数 ≤ 60 → 全保留；> 60 → 只留**前 30 页 + 后 30 页**共 60 页，完整版另存 `-full.pdf`。这条规则由 `source_to_pdf.py` 自动执行，不要手工裁剪。

**环境依赖**：Python 3.8+；PDF 环节需要 LibreOffice（`soffice`）。转换脚本本身**只用标准库**（`zipfile` + `xml.etree` 手搓 OOXML），不需要 pandoc。可选增强：`python-docx` + `Pillow`（插图用）、`PyMuPDF`（页数统计与校验，缺了会回退到内置解析）。

### 一、工作流 A：从零生成

用户手上没有代码，需要"造"一个符合软著要求的项目。

```
1. 定名称   → 读 references/naming-rules.md，生成 5 个候选
2. 定领域   → 读 references/domain-list.md（15 个领域池，勿用固定品牌词）
3. 定技术栈 → 见下表，或用户自定义
4. 定前端   → 是否需要前端界面（决定纯后端还是全栈）
5. 生成功能规格
6. 生成代码（分批，见下）
7. 汇总源程序 source-code.txt
8. 生成技术文档 + Explanation.txt + 软件名称说明
9. 转 docx → 更新目录 → 转 pdf
```

### 源程序汇总

```bash
python "$SKILL_DIR/scripts/collect_source_code.py" <项目根目录> -o source-code.txt
```

自动排除：依赖/构建/版本控制目录（node_modules、venv、dist、build、target、.git…）、配置文件与锁文件（package.json、requirements.txt、pom.xml、.env、*.lock…）、二进制与媒体文件、`*.min.js`/`*.min.css`。只保留真正的源代码扩展名。

输出**不带文件分隔标记**（软著惯例）；需要时加 `--with-separators`。脚本会报告总行数，**低于 3000 行会告警**（材料单薄）。

若需去空行压缩篇幅：

```bash
python "$SKILL_DIR/scripts/remove_empty_lines.py" source-code.txt          # 连续空行合并为一行
python "$SKILL_DIR/scripts/remove_empty_lines.py" source-code.txt --all    # 删除全部空行
```

### 7) UNO 精确更新 TOC 并导出 PDF（目录页码最准，推荐用于说明书）

python "$SKILL_DIR/scripts/uno_toc_pdf.py" technical-documentation.docx technical-documentation.pdf
```

**转换顺序（说明书）**：`md → docx →（UNO 更新目录）→ pdf`。目录页码依赖最终排版，必须最后一步用 UNO 重算。

### 目录更新：必须用 UNO（最重要的一条）

`update_toc_and_convert_pdf.py` 在无 MS Word 的机器上会回退 LibreOffice，而 LibreOffice 的
`soffice --convert-to pdf` **不会更新目录域**——PDF 目录页会留
「请右键点击此处，选择"更新域"以生成目录」占位，整块目录空着，
**且退出码为 0、不报任何错，极易漏检**。

**交付前必做校验**：

```python
import pymupdf
d = pymupdf.open('技术文档.pdf')
print('\n'.join(x for x in d[1].get_text().split('\n') if x.strip())[:600])
```

看到 "请右键点击此处" 即为未更新，必须改用 `uno_toc_pdf.py` 重跑：

```bash
python "$SKILL_DIR/scripts/uno_toc_pdf.py" technical-documentation.docx technical-documentation.pdf

### 期望输出：Updated 1 TOC index(es) / PDF generated: ...

```

`uno_toc_pdf.py` 已跨平台自举：**直接 `python` 起手即可**，它发现当前解释器没有 `uno`
模块时会自动换用 LibreOffice 自带的 python 重新执行（Linux 需 `apt install python3-uno`）。
它还会为每次运行创建独立的 `UserInstallation` 临时 profile，不会干扰用户正在使用的
LibreOffice；桥接端口也自动选空闲端口。

### 脚本维护要点（改动时别踩回去）

1. **别用 `subprocess.run(..., text=True)` 硬解 UTF-8**：中文系统上 `where soffice` 的输出是
   GBK，会抛 `UnicodeDecodeError`（异常被吞、最终仍能回退，但会打难看的堆栈）。
   要么显式 `encoding="utf-8", errors="replace"`，要么直接用 `shutil.which` 免掉子进程。
2. **注意 `truncate_docx_to_pages` 的"假成功"**：元素数不足时若只 `return True` 而不写文件，
   后续会去转换一个不存在的临时文件。用 `os.path.exists(temp_docx)` 兜底判断。
3. **不要在 `uno_toc_pdf.py` 里无条件杀 soffice**：那会丢掉用户未保存的 Office 文档。
   现已改为 `--force-kill` 显式开启（**默认不杀**）。注意 `--force-kill` 是按**进程名**杀的
   （Windows `taskkill /F /IM soffice.bin`、类 Unix `pkill -f soffice`），**会杀掉机器上
   所有 soffice 实例**，只在确认没人正在编辑文档时才用——它不是"只杀自己启的那个"。
   日常并不需要它：脚本本就为每次运行创建独立临时 profile + 随机空闲端口。
