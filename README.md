# Pack Suite（含依赖技能）2026-12-21

一个压缩包，装完即可用：`packs/` 是 12 个流程包，`skills/` 是 253 个技能（全量收录）。

## 本次相对 20261207 的变化

- 新增 `cityarc-film`（CityArc 万城一弧）：城市 / 省域宣传片生成技能（v1.0.1，12-16 安装，22 个文件）。
- `pack-ruanzhu` 更新（12-21）；`ruanzhu-application-materials` 更新（12-21，文件 26 → 57，新增/改写了申报表脚本与 7 份 reference）。
- 其余 pack 与技能与 20261207 一致。顶部计数：12 packs + 253 skills。

## 目录

```
packs/    12 个 pack（流程编排）
skills/   253 个技能（具体能力）
```

## 安装

两个目录都要复制到客户端的 skills 目录，**合并到同一层**：

```bash
# macOS / Linux（Claude Code 为例）
cp -r packs/*   ~/.claude/skills/
cp -r skills/*  ~/.claude/skills/
```

```powershell
# Windows
Copy-Item -Recurse -Force packs\*  "$env:USERPROFILE\.claude\skills\"
Copy-Item -Recurse -Force skills\* "$env:USERPROFILE\.claude\skills\"
```

技能目录（按客户端选一个）：

| 客户端 | 用户级技能目录 |
|---|---|
| WorkBuddy | `~/.workbuddy/skills/` |
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.agents/skills/`（旧版 `~/.codex/skills/`） |
| Qoder（中国版） | `~/.qoder-cn/skills/` |
| Qoder（国际版） | `~/.qoder/skills/` |
| ZCode | `~/.zcode/skills/` |

装完重启客户端（或刷新技能列表）。输入 `/pack-web` 能识别即成功。

## 包与依赖

- **pack-android** — 45 个依赖
- **pack-animation** — 12 个依赖
- **pack-cut** — 26 个依赖
- **pack-desktop** — 35 个依赖
- **pack-manju** — 33 个依赖
- **pack-office** — 22 个依赖
- **pack-paper** — 14 个依赖
- **pack-replica** — 24 个依赖
- **pack-reverse** — 16 个依赖
- **pack-ruanzhu** — 8 个依赖
- **pack-web** — 69 个依赖
- **pack-writing** — 23 个依赖

完整对应关系见 `DEPENDENCIES.md`。

## 本机依赖说明

- `pack-manju` 路线 D 依赖 Blender 5.3 + Blender Lab MCP 插件（socket 9876）；未起 bridge 时 D 不可用，B/C 后台脚本路线不受影响。
- `craft-anything` 依赖本地安装的 Craft Anything CLI/MCP（见该技能文档）；未安装时 pack-replica 的 MCP 工具不可用，可退回 CLI 路径。
- `gaoxiao-houqin-xhs` 文案 `.docx` 交付需 `python-docx`，poster raw 调色需 `opencv-python-headless`；缺包时 `verify_install.py` 会报 FAIL。
- `cityarc-film` 需要 Python 3.10+、Pillow / numpy / imageio-ffmpeg（GPU 路线另需 moderngl）；首次使用先跑 `python scripts/cityarc.py doctor`。
