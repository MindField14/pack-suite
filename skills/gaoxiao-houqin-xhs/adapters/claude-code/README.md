# Claude Code 适配

| 项 | 说明 |
|---|---|
| 用户级目录 | `~/.claude/skills/gaoxiao-houqin-xhs/` |
| 项目级目录 | `<项目>/.claude/skills/gaoxiao-houqin-xhs/` |
| 安装 | `python scripts/install.py --target claude-code`（项目级加 `--scope project`） |
| 显式触发 | `/gaoxiao-houqin-xhs ...`，或描述匹配自动选用 |
| 额外适配 | 根目录 `.claude-plugin/plugin.json`（`name` / `version` / `description` / `skills: "./"`），可用于 Claude Code 插件式加载；直接复制技能目录同样有效（`install.py` 做的就是整目录复制） |

示例：

> /gaoxiao-houqin-xhs 我们后勤资产处想给学校小红书号投稿，手头有秋天换季花坛的照片，帮我出一组 6 张图配一段文案。

说明：

- Claude Code 读取 `SKILL.md` 的 YAML frontmatter（`name` + `description`）；本技能 `name` 为 18 字符、`description` 为 427 字符，符合规范（小写字母/数字/连字符、≤64 / ≤1024）。
- 无需 MCP；所有重活由技能目录里的 Python 脚本完成。
- 参考文档：https://code.claude.com/docs/en/skills
