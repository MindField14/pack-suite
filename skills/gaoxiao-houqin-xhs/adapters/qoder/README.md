# Qoder 适配（中国版 / 国际版）

| 项 | Qoder 中国版 | Qoder 国际版 |
|---|---|---|
| 用户级目录 | `~/.qoder-cn/skills/gaoxiao-houqin-xhs/` | `~/.qoder/skills/gaoxiao-houqin-xhs/` |
| 项目级目录 | `<项目>/.qoder/skills/gaoxiao-houqin-xhs/` | `<项目>/.qoder/skills/gaoxiao-houqin-xhs/` |
| 安装 | `python scripts/install.py --target qoder-cn` | `python scripts/install.py --target qoder` |
| 显式触发 | `/gaoxiao-houqin-xhs ...` | `/gaoxiao-houqin-xhs ...` |
| 额外文件 | 无 | 无 |

示例：

> /gaoxiao-houqin-xhs 这组是校园绿化换季照，帮我做一组 6 张投稿图加一篇文案。

说明：

- Qoder 的 Skill 就是带 `SKILL.md` 的目录，目录名即技能名；`name` 仅小写字母/数字/连字符（≤64），`description` ≤1024 字符。本技能为 `gaoxiao-houqin-xhs`（18）与 427 字符，合规。
- 项目级安装时也加 `--scope project`。
- 项目级与用户级同名时客户端按自身优先级处理；建议只装一处，避免版本不一致。
- 无需额外元数据文件；Claude Code/Codex 的适配文件对 Qoder 无害，可忽略。
- 参考文档：https://docs.qoder.cn/user-guide/skills · https://docs.qoder.com/cli/Skills
