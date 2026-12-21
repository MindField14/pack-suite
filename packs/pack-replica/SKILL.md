---
name: pack-replica
description: 软件复刻一条龙：用 Craft Anything MCP 做 Study→Build→Check→Ready，证据驱动地研究网站/桌面应用/游戏并让 coding agent 重建、比对、迭代 · 触发：复刻、照着做一个、重建网站、重做客户端、游戏玩法复刻、clean-room、craft anything、像原版一样
---

# 复刻包（Craft Anything MCP 为主干）

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。
6. **结论必须有证据**：每个判断挂到 `ev_…` 证据 id，不接受"看起来像"。

## 零、授权边界（每次开工先确认）

- 只对**自有软件、用户明确授权、或公开允许安全研究**的目标动手。
- 默认是 **Clean room**：不读目标内部代码/文件/源码，只用截图、可见文本、布局、颜色、字体、间距和可观察行为。
- 需要 Deep mode（读目标代码、文件、JS、asar、APK 内部）时，先说明为什么必要并拿到我明确同意；再用 `settings_set deep_mode true` 或 `--deep`。不要为了"看得更全"自己偷偷开。
- 不绕过 DRM、登录、反作弊；不复制原版 logo、图片、文案，除非我确认有版权或授权。
- 不启用 fal.ai 图片/3D 生成等付费能力，除非我明确授权。本包默认零付费。

## 一、先给目标分类（路由表）

| 目标形态 | 入口 |
|---|---|
| 网站 / Web App | `web_site_open` → `web_site_capture` → `web_page_states_capture`（点击需同意）|
| 已打开的页面 / Electron 窗口 | `web_pages_list` → `web_page_show` → `web_page_js_analyze` / `web_page_screenshot_take` |
| 原生 exe / 动态库 | `core_target_open` → native 工具集（Deep 模式） |
| APK / DEX / iOS 包 | `core_target_open` → android / apple 工具集（Deep 模式） |
| .NET / Java 程序 | `core_target_open` → managed / java 工具集（Deep 模式） |
| 固件 / 抓包 / 游戏文件 | `core_target_open` → formats 工具集 |
| 已有两份产物要找差异 | `core_archives_compare` / `app_graphs_compare` / `web_snapshots_compare` / `web_pixels_compare` |
| 只想知道"怎么做的"、不重建 | 转 `/pack-reverse`；本包负责"照着做一个能跑的" |

## 二、主线（Study → Build → Check → Ready）

| 步骤 | 动作 | 产出 / 判据 |
|---|---|---|
| 1 立项 | `core_investigation_show` 续接；新任务先 `core_brief_write` 写清目标、约束、完成标准 | 问题可被"是/否 + 证据"回答 |
| 2 计划 | `core_plan_update` 写编号步骤，状态 `todo/doing/done/blocked` | 每步都有状态，blocked 写原因 |
| 3 观察 | 按上表采集：截图、DOM 摘要、design tokens、布局、资源清单、网络轮廓 | `capture/` 下有原始证据，每条有 `ev_` id |
| 4 建账 | `app_ledger_build` 把"必须满足什么"列成 expectation，每条挂证据 | ledger 状态 `ready` 或明确 `open/unclear` |
| 5 重建 | `rebuild_start` 交给 coding agent；用 `rebuild_status` / `rebuild_activity_show` 跟，`project_inbox_answer` 答问 | `app/` 下生成可运行项目 |
| 6 比对 | `rebuild_check`；网站比三种宽度，应用/游戏比截图与自检；`web_pixels_compare` 做像素差 | 列出不匹配项 + 证据 id，不许"差不多" |
| 7 迭代 | 用 `rebuild_note` 把差异喂回构建；必要时 `rebuild_stop` 后继续 | 每轮只改一个变量，差异收敛 |
| 8 验收 | `app_rebuild_claim_check` 核每条 expectation 都有证据；`project_build_finish` 标 Ready | 结论与证据一致，未知项单列 |
| 9 交接 | `/handoff` + `core_handoff_write` | 下一个 agent 只靠磁盘能复现 |

每一步之后更新计划状态；形成判断时 `core_hypothesis_record`，证据到位后 `core_hypothesis_update`；定论写 `core_finding_record`，至少带一个证据 id。

## 三、专项技能（按目标分流）

| 场景 | 技能 |
|---|---|
| 网站前端实现、避免 AI 味 | `/frontend-design` |
| 照设计稿/截图实现 | `/image-to-code` |
| 响应式与断点还原 | `/responsive-design`、`/design-system` |
| Apple 风格界面与动效 | `/apple-design` |
| 一次性验证交互原型 | `/prototype` |
| Electron 桌面壳 / 打包 | `/electron-app-dev`、`/pack-desktop` |
| Android / Compose 实现 | `/android-architecture`、`/compose-ui`、`/pack-android` |
| 网站 E2E / 截图验收 | `/webapp-testing`、`/qa` |
| 重建代码审查 | `/code-review`、`/tdd` |
| 需要复用已登录会话做对照 | `/browser-cdp`（仅用户授权的目标） |
| 需要读目标内部、反编译、抓包 | `/pack-reverse`、`/reverse-engineer-anything`（先过授权闸门） |
| 把对话压缩成交接文档 | `/handoff`、`/claude-handoff` |

工具集与关键工具速查见 `references/tool-map.md`。

## 四、本机状态（已实测）

- CLI：`E:\tools\craft-anything\craft-anything-0.6.1-windows-x64-portable\craft-anything-cli.exe`
- 桌面端：同目录 `craft-anything.exe`
- MCP：`~/.workbuddy/mcp.json` 中 `craft-anything`，参数 `mcp --all-tools`，**Clean room 默认**
- 工具数：纯 `mcp` 30 个；`mcp --all-tools` 108 个；`mcp --all-tools --deep` 323 个
- 已就绪：Chromium、GDB、Java 26、objdump
- 未装（需要时再补，不要假装能用）：Ghidra、adb、JADX、Apktool、Frida、mitmproxy、binwalk、tshark、rizin
- WorkBuddy 只在主进程启动时读一次 MCP 配置；改完 `mcp.json` 必须**彻底退出托盘主进程 → 重开 → 新开对话**，并在 MCP 服务管理里信任（configHash 变了要重新信任）
- 官方 skill `/craft-anything` 已装在 `~/.workbuddy/skills/craft-anything/`；本包只做流程编排，不重写它的规约

## 五、输出规范

1. **项目目录**：默认 `Documents/Craft Anything`，不装 C 盘的约定下改到 `<项目目录>\Craft Anything`（CLI `--project` 或桌面端 Settings → General）。目录内：`craft.json`、`capture/`、`app/`、`checks/`、`investigation.cany/`、`inbox/`。
2. **报告结构**：目标与版本 → 授权依据 → 要满足的 expectation → 每条结论的证据 id → 像素/行为差异表 → 未解决项与原因。
3. **不写**：无法复现的推测、把"字符串里出现过"当成"功能存在"、把静态事实说成运行时行为、把"没测"说成"通过"。
4. 凭据、cookie、个人信息不落进 notes、findings、handoff。

## 六、本机约定

- 项目/产物**不装 C 盘**，优先 D/E 盘。
- 判断进程只用 PowerShell `Get-Process` / `Get-CimInstance Win32_Process`（同时看 `.Path`）；**绝不 `taskkill /F /IM node.exe` / `python.exe`**，只按 PID 精确终止并核对 CommandLine。
- WorkBuddy 沙箱注入 `ELECTRON_RUN_AS_NODE=1`，跑 Electron 必须 `env -u ELECTRON_RUN_AS_NODE`；沙箱无 GPU，需要真实渲染时交给用户桌面终端。
- `craft-anything-cli` 是独立 Rust 二进制，不受 Electron 沙箱影响；命令行兜底示例见 `references/tool-map.md`。

## 与相邻包的分工

| 你真正要的 | 去哪个包 |
|---|---|
| 拆解/还原已发布产物、找缺陷、抓包、固件 | `/pack-reverse` |
| 从零做网站 / 桌面 / 安卓 | `/pack-web` / `/pack-desktop` / `/pack-android` |
| 视频、音频、漫剧素材 | `/pack-cut` / `/pack-manju` / `/pack-animation` |
| **照着已有东西做一个能跑的、并逐项比对** | 本包 `/pack-replica` |

> 本包只做"看得见的复刻"，不把别人的产品改成能白嫖的版本。
