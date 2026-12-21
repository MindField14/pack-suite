---
name: pack-reverse
description: 逆向工程专用：REA MCP（原生/JS/Electron/APK/固件/抓包）+ asar 解包重打包 + 混淆还原 · 触发：逆向、反编译、破解分析、asar、APK分析、脱壳、混淆还原、抓包、固件、Frida
---

# 逆向工程包（REA MCP 为主干）

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。
6. **结论必须有证据**：每个判断挂到具体文件/偏移/方法/请求上，不接受"看起来像"。

## 零、授权边界（每次开工先确认）

- 只对**自有软件、用户明确授权、或公开允许安全研究**的目标动手。
- 不产出绕过付费/许可/DRM 的补丁，不协助破解他人商业软件。
- 分析别人的软件时，产出限于互操作性说明、安全评估、缺陷报告。
- 证据包与报告默认留在本机，不自动外发。

## 一、先给目标分类（REA 的路由表）

| 目标形态 | 入口 |
|---|---|
| ASAR / 解包后的 JS / Electron 目录 | `analyze_javascript_application` |
| 打包的 `app.asar` 里找几个文件 | `open_binary` → `inspect_artifact`（`detail: "summary"`）→ 用 `source_paths` 分析选中文件 |
| ZIP / APK / IPA / MSIX / DMG / PyInstaller exe | `open_binary` → `inspect_artifact`（大包先 summary） |
| Android APK 的类/方法/引用 | `inspect_android_package`，再看被注册的 Android 工具 |
| 托管 PE / .NET CLI 程序集 | `inspect_managed_artifact` |
| Apple plist / IB / 资源目录 | `open_bundle_resources` |
| 原生程序静态行为 | `open_binary` + `trace_native_values`（只建立静态事实，不等于观察运行） |
| 原生程序动态/插桩 | 选 `runtime-observation` 里对应的 native runtime 工作流 |
| UEFI 固件 / NVAR | `inspect_artifact`；Linux 上外部扫描用 `inspect_firmware_regions` / `extract_firmware` |
| ESP32 镜像（`0xE9` magic） | `inspect_artifact`（不需要 provider） |
| 已打开的 Electron 运行时 | `list_electron_targets`；先 `inspect_electron_fuses` 看 `EnableNodeCliInspectArguments` 是否被关 |
| 已打开的浏览器页面 | `list_browser_targets` |
| 需要 agent 执行点击/输入/导航 | `capture_browser_scenario`（声明动作） |
| 被动流量抓包（SPA） | 默认只抓页面同源；API 常在别的源，先从 bundle 里找绝对 URL，再传 `allowed_origins` |
| 已有 HAR / SAZ / qlog / pcap | `inspect_web_network_capture` / `inspect_packet_capture`（pcap 需 TShark 4.x） |
| 发布暴露面体检（自有产品） | `audit_release_exposure`（每项有稳定 id、状态、修复建议） |

## 二、主线

| 步骤 | 动作 | 产出 / 判据 |
|---|---|---|
| 1 立项 | 写清目标、授权来源、要回答的问题（3 条以内） | 问题可被"是/否 + 证据"回答 |
| 2 收资产 | 安装目录、asar、APK、exe、流量、版本号 | 资产清单 + 每项 SHA256 |
| 3 分类 | 按上表选入口 | 选中的工具与理由 |
| 4 静态分析 | REA 对应工具，先 summary 再下钻 | 文件/符号/调用关系表 |
| 5 动态验证 | runtime observation / 浏览器场景 / 抓包 | 请求/调用日志，时间戳对齐 |
| 6 还原 | `/js-obfuscation-reversing`（字符串表、XOR、codeHash、反调试） | 还原前后的对照 |
| 7 产出 | 证据包 `export_evidence_bundle` + 报告 | 每条结论有出处 |
| 8 复核 | `/code-review` 审脚本与分析结论 | 结论与证据一致，无越权推测 |
| 9 交接 | `/handoff` | 下一个 agent 能只靠磁盘复现 |

## 三、专项技能（REA 覆盖不到的部分）

| 场景 | 技能 |
|---|---|
| Electron 应用：asar 解包 → 补丁 → 重打包（含闪退、明文 pyd、去加密实战） | `/electron-app-crack-analysis` |
| 两个打包产物之间搬功能 | `/electron-asar-feature-port` |
| JS 混淆：字符串表、XOR、codeHash、反调试 | `/js-obfuscation-reversing` |
| Modex-MH-Agent 接口还原四步（py→heal→wrapper→ui） | `/modex-mh-agent-crack` |
| APK/JAR/AAR 反编译、提 API、追调用链（jadx + Fernflower） | `/android-reverse-engineering`（需 JDK 17+ 与 jadx，自带依赖检查脚本） |
| Android/iOS 动态插桩：Frida hook、反调试/反注入、SSL unpinning、native SO hook、行为监控 | `/frida-mobile-security`（自带 31 个 Frida 模块、19 个监控器、12 个绕过脚本、`tools/`） |
| 内存 DEX dump（加固脱壳，panda/mem 双 dumper，ptrace-free） | `/dex-mem-dump` |
| 字节码 VM / VMP 壳：8 步流水线，动态 trace 反推 opcode | `/vmp-analysis`（自带 references） |
| 浏览器侧复用已登录会话做对比 | `/browser-cdp` |
| REA 官方技能全文与参考文档 | `/reverse-engineer-anything`（`references/` 下有 android / javascript / native / runtime / desktop-build 等） |

> Android 动态分析的前置：真机/模拟器 + `frida-server`（同架构推入 `/data/local/tmp` 并起进程）+ Python `frida` 绑定（`frida-mobile-security` 原项目有 `requirements.txt`）。缺这些就先说缺什么，别硬跑。

## 四、分析引擎缺口（当前本机状态）

REA 本体与 274 个工具已就绪，但**原生分析引擎都没配**，需要时按下面补：

| 引擎 | 缺什么 | 怎么补 |
|---|---|---|
| Ghidra | `GHIDRA_INSTALL_DIR` 未设 | 解压 Ghidra 12.2+，把安装目录写进环境变量 |
| IDA | `REA_IDA_MCP_CONFIG` 未设 | 指向你自己的 IDA MCP 注册 JSON |
| JADX（APK） | `REA_JADX_MCP_JAR` 未设 | 下 jadx-headless-mcp 0.8.0 all.jar，校验 SHA-256 后设绝对路径（REA 不代下）。**若只用 `/android-reverse-engineering`，它走本机 jadx CLI，不需要这个变量**；两者是两条独立通路 |
| Kuna | `REA_KUNA_COMMAND` 未设 | 指向自有 kuna 可执行文件 |

- 只做 **JS / Electron / APK 归档 / 流量**分析时，上面四个都不用装。
- 要反编译原生代码（C/C++、Rust、Go）才需要 Ghidra 或 IDA。
- 引擎没配就直说"这条结论做不了"，不要用猜的补上。

## 五、输出规范

1. **证据包**：`export_evidence_bundle` 落盘，附 SHA256 与生成时间。
2. **报告结构**：目标与版本 → 授权依据 → 问题清单 → 每条结论的证据（文件/偏移/方法/请求）→ 未解决项与原因。
3. **不写**：无法复现的推测、把"字符串里出现过"当成"功能存在"、把静态事实说成运行时行为。
4. 涉及凭据的命中只记规则 id 与位置，不落明文。

## 六、本机约定

- 项目/产物**不装 C 盘**，优先 D 盘。
- 判断进程只用 PowerShell `Get-Process` / `Get-CimInstance Win32_Process`（同时看 `.Path`）；**绝不 `taskkill /F /IM node.exe` / `python.exe`**，只按 PID 精确终止并核对 CommandLine。
- WorkBuddy 沙箱注入 `ELECTRON_RUN_AS_NODE=1`，跑 Electron 必须 `env -u ELECTRON_RUN_AS_NODE`；沙箱无 GPU，需要真实渲染时交给用户桌面终端。
- REA 的 MCP 命令写死了 npx 缓存路径，清缓存或升级后失效 → 重跑 `npx rea-agents@latest setup --client <客户端名>`（Claude Code 用 `claude-code`、Codex 用 `codex`、WorkBuddy 用 `workbuddy`）。

## 与相邻包的分工

| 你真正要的 | 去哪个包 |
|---|---|
| 拆解/还原已发布的产物、抓包、固件、混淆 | 本包 `/pack-reverse` |
| 从零做桌面客户端 | `/pack-desktop` |
| 从零做网站 | `/pack-web` |
| 从零做安卓 App | `/pack-android` |
| 视频/音频素材处理 | `/pack-cut` |

> 本包只回答"它是什么、怎么做的、有什么问题"，不负责把别人的产品改成能白嫖的版本。
