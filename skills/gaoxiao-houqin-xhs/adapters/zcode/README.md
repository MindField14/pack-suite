# ZCode 适配

| 项 | 说明 |
|---|---|
| 用户级目录 | `~/.zcode/skills/gaoxiao-houqin-xhs/` |
| 项目级目录 | `<项目>/.zcode/skills/gaoxiao-houqin-xhs/` |
| 兼容目录 | ZCode 同时兼容 `.agents/skills/`（与 Codex 项目级同路径） |
| 安装 | `python scripts/install.py --target zcode`（项目级加 `--scope project`） |
| 显式触发 | 在输入框用 `$gaoxiao-houqin-xhs` 选用；或按 `description` 自动匹配 |
| 额外文件 | 无 —— 只需要 `SKILL.md` |

示例：

> $gaoxiao-houqin-xhs 帮我给后勤资产处出一组小红书投稿，6 张图配一段文案。

说明：

- ZCode 对 frontmatter 的硬限制：`name`、`description` 必填；`description` 超过 1024 字符会**整条丢弃**（不截断）；`name` 仅小写字母/数字/连字符。本技能实测 427 / 18，合规。
- 安装后到「设置 → 技能」点**刷新**，确认技能出现在列表并已启用。
- 技能目录里除 `SKILL.md` 外可带 `scripts/`、`references/`、`assets/`，正文用相对路径引用；本仓库结构符合。
- 参考文档：https://zcode-ai.com/cn/newdocs/skill · https://zcode.z.ai/en/docs/skill
