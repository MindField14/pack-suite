# Craft Anything 工具速查（v0.6.1 本机实测）

## 工具集分布（`craft-anything-cli commands --format json --deep`）

| 工具集 | 数量 | 用途 |
|---|---:|---|
| native | 55 | 原生二进制函数、控制流、伪代码、调用点 |
| core | 37 | 目标、证据、brief/plan/hypothesis/finding/handoff、归档比对 |
| formats | 36 | 文件格式、Wasm、pcap、固件、crash dump |
| projects | 29 | rebuild 启动/状态/问答/停止、项目账本 |
| adb | 24 | Android 设备与截图 |
| browser | 22 | CDP 观察、网站截图/抓取、像素与快照比对 |
| setup | 20 | 引擎、AI、注册状态 |
| application | 17 | 应用图、ledger、导出比对、rebuild 声明核验 |
| android | 14 | APK 清单与图 |
| apple | 14 | iOS/macOS bundle |
| runtime | 14 | 运行观察与捕获比对 |
| javascript | 11 | JS/Electron 页面 |
| frida | 9 | 动态插桩 |
| managed | 8 | .NET 程序集 |
| java | 6 | Java/JAR |
| build | 6 | 项目内文件读写、命令、checklist |
| database | 1 | 数据库文件 |

合计 323（`--all-tools --deep`）。Clean room 下 `--all-tools` 实测 108；不加 `--all-tools` 只有 30 个 Essentials。

## 复刻主干工具

- 立项/记忆：`core_investigation_show`、`core_brief_write`、`core_plan_update`、`core_hypothesis_record`、`core_hypothesis_update`、`core_finding_record`、`core_handoff_write`、`core_journal_read`、`core_unknown_add`
- 目标/证据：`core_target_open`、`core_targets_list`、`core_session_show`、`core_evidence_browse`、`core_evidence_export`
- 网站观察：`web_site_open`、`web_site_capture`、`web_page_states_capture`、`web_page_screenshot_take`、`web_pages_list`、`web_page_show`、`web_page_js_analyze`、`web_page_watch`、`web_site_close`
- 比对：`web_snapshots_compare`、`web_pixels_compare`、`core_archives_compare`、`app_graphs_compare`、`runtime_captures_compare`、`app_rebuild_claim_check`
- 账本：`app_ledger_build`
- 重建：`rebuild_start`、`rebuild_status`、`rebuild_activity_show`、`rebuild_note`、`rebuild_note_withdraw`、`rebuild_stop`、`project_show`、`project_inbox_answer`、`rebuild_check`、`project_build_finish`
- 项目内构建：`build_files_list`、`build_file_read`、`build_file_write`、`build_file_edit`、`build_checklist`、`build_command_run`
- 工具集开关：`list_toolsets`、`enable_toolset`、`settings_set`

工具名和 schema 以**实时 tool list 为准**；本表只用于选路，不用于伪造参数。

## 命令行兜底

CLI 路径：

```text
E:\tools\craft-anything\craft-anything-0.6.1-windows-x64-portable\craft-anything-cli.exe
```

```bash
craft-anything-cli doctor                       # 体检
craft-anything-cli commands --format md --deep  # 全工具清单
craft-anything-cli web-site-capture --help      # 查单个工具参数
craft-anything-cli rebuild https://example.com "Recreate this website"
craft-anything-cli rebuild - "A snake game in Rust" --rounds 1
```

每个 MCP tool 都有同名 CLI 子命令；短横线形式，例如 `core_target_open` → `core-target-open`。带 `--json` 传结构化参数。

## 模式开关

- Clean room（默认）：只读目标外部可见信息。被拒的工具返回 `details.reason = clean_room`，不要绕过。
- Deep mode：`settings_set deep_mode true` 或启动参数 `--deep`；会读目标代码/文件/JS/内部资源，必须先拿到授权。
- `--allow-run`：允许运行代码/改设备的工具不经逐次确认；本包**默认不加**，需要时单独问我。
