---
name: pack-desktop
description: 桌面应用一条龙：Electron/PySide6 选型→壳→界面→后端→打包→安装器→运行验证 · 触发：桌面应用、Electron、客户端、Tauri、PySide6、打包exe、安装包、托盘、自动更新
---

# 桌面应用一条龙（从选型到能装的产物）

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。
6. **先出界面方向/静帧给我看再铺开**；定稿后写进样式约束，全应用一套。

## 一、选型（第一步别跳过）

| 你的情况 | 选 |
|---|---|
| 界面复杂、要 Web 生态、多组件嵌入 | Electron（`/electron-app-dev` 或 `/electron-app-shell-development`） |
| 纯 Python 工具、体积敏感、单窗口为主 | PySide6（`/pyinstaller-pyside6-windows` 一侧） |
| 要做多组件工作台（每组件独立端口/数据目录） | Electron + `/electron-shell-framework-dev` |

选型理由必须写下来（体积、启动速度、后端语言、团队熟悉度），不许"默认 Electron"。

## 二、主线

| 步骤 | 命令 | 产出 |
|---|---|---|
| 1 需求与架构 | `/grilling` → `/to-prd` → `/to-issues` → `/codebase-design` + `/domain-modeling` | PRD + issue + 模块边界 |
| 2 宿主壳 | `/electron-app-shell-development` 或 `/electron-app-dev` | 窗口、托盘、主题、单实例锁、模型 provider 接入 |
| 3 多组件框架 | `/electron-shell-framework-dev` | WebContentsView 隔离（独立端口、同级数据目录） |
| 4 Python 后端 | `/electron-fastapi-backend` | 后端进程、端口分配、健康检查、退出清理 |
| 5 界面 | `/apple-design` + `/design-system` + `/ui-styling` + `/shadcn` | 一套令牌、组件、深浅色 |
| 6 排版细节 | `/cjk-web-typography` + `/icons` + `/ui-design` + `/emil-design-eng` + `/animations` | 中文断行、图标、间距、动效决策 |
| 7 页面实现 | `/frontend-page-generator` 或 `/implement` + `/karpathy-guidelines` | 页面能跑，接口对接点明确 |
| 8 测试 | `/tdd`（核心逻辑）+ `/diagnosing-bugs`（崩溃/白屏） | 单测过，崩溃有根因 |
| 9 打包 | electron-builder 或 `/pyinstaller-pyside6-windows` | 可执行目录 / 单文件产物 |
| 10 安装器 | `/electron-nsis-repack` | NSIS 安装器（静默安装可验证） |
| 11 审查与版本 | `/code-review` + `/github` + `/git-guardrails-claude-code` | 双轴审查后提交 |
| 12 交接 | `/handoff` | 产物路径 + 判据 + 跳过项 |

## 三、本机血泪（别再踩）

- WorkBuddy 沙箱注入 `ELECTRON_RUN_AS_NODE=1`，会让 electron.exe 以纯 Node 模式跑（`require('electron')` 只返回路径字符串）→ 任何 electron 命令必须 `env -u ELECTRON_RUN_AS_NODE` 前缀。
- 沙箱无 GPU：Electron 42 可直接跑，43 启动即 FATAL "GPU process isn't usable"。要真实渲染/截图，交给用户桌面终端跑，或用 `--remote-debugging-port` + `/browser-cdp` 走 CDP 截图。
- npm 装 Electron 类依赖：设 `ELECTRON_MIRROR=https://registry.npmmirror.com/-/binary/electron/` 与 `ELECTRON_BUILDER_BINARIES_MIRROR`，用全新缓存目录；npm 12 会拦 install scripts，**Electron 42 的 package.json 没有 postinstall 字段，不会提示被拦**，装完必须自查 `node_modules/electron/dist/electron.exe` 是否存在。
- 判断进程**只用 PowerShell `Get-Process` / `Get-CimInstance Win32_Process`**（同时看 `.Path`），别信 Git Bash 下 `tasklist //FI`。
- **绝不 `taskkill /F /IM node.exe` / `python.exe`** —— 会中断 WorkBuddy/Hermes 后端；只按 PID 精确终止，终止前核对 CommandLine。
- 技能目录之间不能互相 `../` 引用（投递按目录复制），要共享就各自带副本。

## 四、界面硬约定（用户偏好）

- Apple Design：31px 细顶栏 + 74px 窄图标导航，SF Pro Display，毛玻璃，14px 圆角，dark mode。
- 主题切换用 Apple 分段控制器样式（非独立按钮 + gap）。
- 图标与文字、按钮内边距至少 6px。
- 删除系统菜单栏与大 logo 区，布局看齐 MRITE_2.50。

## 五、验收

装一次、起一次、看一次：安装器静默安装通过 → 应用能起 → 主流程跑通一条 → 打包体积与上次差异有记录 → 退出后无残留进程（PowerShell 按 PID 核）。

## 与相邻包的分工

| 你真正要的 | 去哪个包 |
|---|---|
| 桌面客户端开发 | 本包 `/pack-desktop` |
| 网页/Web 应用 | `/pack-web` |
| 安卓 App | `/pack-android` |
| 拆解已发布的客户端（asar/混淆/原生） | `/pack-reverse` |
| 视频成片 | `/pack-cut` |
| 办公文档导出 | `/pack-office`（默认 WPS） |

> 逆向不在这里。本包只管"做出来、打得出、跑得起来"；要看懂别人的产物或自己的旧包，转 `/pack-reverse`。
