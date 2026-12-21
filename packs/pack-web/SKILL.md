---
name: pack-web
description: 网站开发一条龙：需求→PRD/issue→架构→界面设计→编码→测试→部署 · 触发：网站、网页、Web应用、落地页、官网、前端、全栈、React、Vue、Next、Nuxt、改版、响应式
---

# 网站开发一条龙（从一句需求到可访问站点）

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。
6. **先出方向/静帧给我看再铺开**：跳过预览确认就是抽卡。定稿后写进样式约束，全站一套。

## 一、需求与架构（别急着写页面）

| 阶段 | 命令 | 产出 / 判据 |
|---|---|---|
| 需求还模糊 | `/grilling`（要沉淀决策用 `/grill-with-docs`，快速追问用 `/grill-me`） | 追问到没有含糊项 |
| 一句话变规格 | `/to-prd`（把当前对话综合成 PRD，不再访谈） | PRD 落盘，每条可验收 |
| 拆可认领的活 | `/to-issues`（tracer-bullet 纵切） | 每个 issue 独立可交付 |
| 架构与词汇 | `/codebase-design` + `/domain-modeling` + `/ubiquitous-language` | 深模块边界 + CONTEXT.md / UBIQUITOUS_LANGUAGE.md |
| 旧站先摸底 | `/codebase-audit-refactor`（只读审计）→ `/redesign-skill`（先审计再改） | 审计报告在前，改动清单在后 |
| 活太大 | `/wayfinder`（调查地图）或 `/request-refactor-plan`（小步重构） | 拆成可验证的小步 |

## 二、界面设计（网站方向，全在这里）

| 阶段 | 命令 | 产出 / 判据 |
|---|---|---|
| 只有一个模糊的界面需求 | `/frontend-design`（有辨识度、避 AI 味）或 `/impeccable`（评审/重设计/打磨总入口） | 定方向：3 个截然不同的方案，不套壳，先给我看 |
| 反模板、要高级感 | `/taste-skill` + `/soft-skill`（视觉细节）+ `/emil-design-eng`（动效决策） | 字体/间距/阴影/动效有出处 |
| 网页设计参考图 | `/imagegen-frontend-web`（每个板块一张横图）或 `/image-to-code-skill`（先出图再照图实现） | 每屏有图，能对照实现 |
| 出语义化设计说明 | `/stitch-skill`（出 DESIGN.md 防平庸 UI） | 板块语义清楚，后续不跑偏 |
| 选组件库 | `/pick-ui-library`（按任务从有立场的清单选）→ `/shadcn` + `/ui-styling` | 选型理由写明，不默认 Tailwind |
| 出页面 | `/frontend-page-generator`（React/Vue3/Next/Nuxt）或 `/design-prototyping`（HTML 备选稿） | 页面能跑，后端对接点明确 |
| 纯前端小工具/多组件 demo | `/web-artifacts-builder` | React + Tailwind + shadcn 的单页产物 |
| 定令牌与主题 | `/design-system`（三层令牌）+ `/theme-factory`（10 套预设或现造）+ `/brand` / `/brand-guidelines` | 令牌落盘，改一处全站生效 |
| 字体与排版 | `/cjk-web-typography`（中文 + Apple HIG）+ `/apple-design`（苹果风格与手势） | optical sizing / 行高 / 中文断行有据 |
| 子技能按需补 | `/ui-design`（配色间距）/ `/icons`（本地+Lucide+AI）/ `/api-client` / `/form-validation` | 只补缺的那块，别整族挂载 |
| 风格流派（点名才用） | `/minimalist-skill`（极简编辑部）/ `/brutalist-skill`（工业粗野）/ `/gpt-tasteskill`（GSAP 随机版式）/ `/pretext`（无 DOM 文字创意 demo） | 全站只用一种，色板固定 |
| 动效 | `/find-animation-opportunities`（只读找机会）→ `/animations`（实现）→ `/improve-animations`（优先级）→ `/review-animations`（高工艺评审） | 先方案后实现，评审带证据 |
| 响应式 | `/responsive-design`（container queries / fluid type / Grid） | 断点用容器查询，非纯宽度媒体查询 |
| 验证一个设计问题 | `/prototype` 或 `/design-an-interface`（同一模块多套接口方案） | 单一问题能被回答，原型一次性 |
| HTML 形态演示稿 | `/slides`（Chart.js + 设计令牌 + 文案公式） | 与站点令牌一致 |

## 三、编码与质量

| 阶段 | 命令 | 产出 / 判据 |
|---|---|---|
| 照清单实现 | `/implement` + `/karpathy-guidelines`（求简、外科手术式改动） | 按 PRD/issue 逐条完成，改动范围可解释 |
| 测试先行 | `/tdd`（红-绿-重构） | 先有失败的测试，再让它通过 |
| 修 bug | `/triage` 分诊 → `/diagnosing-bugs` 定位 → 修 | 复现成立、根因定位再动手 |
| 报 bug | `/qa`（查代码背景并开 issue） | issue 带复现与代码定位 |
| 提交前 | `/setup-pre-commit` + `/software-development-workflow` | 钩子拦 lint/类型/测试失败 |
| 审查 | `/code-review`（双轴：规范 + 需求） | 审固定点之后的改动，不是全仓 |
| 端到端验证 | `/webapp-testing`（Playwright 截图取日志）+ `/browser-cdp`（复用已登录会话） | 真实浏览器跑过，截图/日志在盘 |
| 提 PR / 管仓库 | `/github` + `/git-guardrails-claude-code` | 钩子拦 `push --force` / `reset --hard` / `clean` |
| 交接 | `/handoff` | 零记忆继任者能只靠磁盘接着做 |

## 四、上线

| 阶段 | 命令 / 动作 | 判据 |
|---|---|---|
| 本地预览 | `/cloudflare-tunnel-skill-main`（临时公网隧道） | 手机/外网能打开，链接可回滚 |
| 正式部署 | 用户指定平台（Vercel/Netlify/自建）；**对外发布必须先问我** | 构建产物与本地一致，环境变量齐全 |
| 上线自检 | 首页/关键页在桌面与移动各截一张图；控制台零报错 | 截图与日志在盘 |
| 发布后 | 记录版本、部署时间、回滚方式 | 出问题能一键回退 |

## 收尾五条判据

1. **一致性**：全站一套 theme/色板，屏上数字与数据源是同一个数；
2. **碰撞**：逐屏截图查跨轨道问题（字幕带纯色会削掉正文），从成品截图看底部条带；
3. **可访问**：颜色对比、焦点态、键盘路径过一遍；
4. **真机跑过**：`webapp-testing` 或 `browser-cdp` 有截图/日志，不是"应该没问题"；
5. **间距**：图标与文字、按钮内边距至少 6px（用户硬约定）。

## 本机约定（别按默认猜）

- 开发工具/IDE/SDK **不装 C 盘**，优先 D 盘；国内网络用阿里云镜像。
- 严禁 `taskkill /F /IM python.exe` / `node.exe`（会中断后端）；只按 PID 精确终止，终止前用 `Get-CimInstance Win32_Process` 核对 CommandLine。
- 判断进程用 PowerShell `Get-Process` / `Get-CimInstance`，别信 Git Bash 下的 `tasklist //FI`。
- 浏览器自动化优先 CDP 复用已登录会话，避免每次重登。
- UI 偏好参照：Apple 分段控制器（非独立按钮 + gap）、31px 细顶栏、74px 窄图标导航、14px 圆角、dark mode 支持。

## 与相邻包的分工

| 你真正要的 | 去哪个包 |
|---|---|
| 网页/Web 应用/官网/落地页 | 本包 `/pack-web` |
| 桌面客户端（Electron / PySide6） | `/pack-desktop` |
| 安卓 App | `/pack-android` |
| 单个组件/动画片/代码动画 | `/pack-animation` |
| 视频成片与时间线 | `/pack-cut` |
| 办公文档与演示稿导出 | `/pack-office`（默认 WPS） |
| 逆向已发布的站点/客户端 | `/pack-reverse` |
