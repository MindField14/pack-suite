# Codex 适配

| 项 | 说明 |
|---|---|
| 用户级目录 | `~/.agents/skills/gaoxiao-houqin-xhs/` |
| 项目级目录 | `<项目>/.agents/skills/gaoxiao-houqin-xhs/`（Codex 从当前目录向上逐级扫描到仓库根） |
| 安装 | `python scripts/install.py --target codex`（项目级加 `--scope project`） |
| 显式触发 | `$gaoxiao-houqin-xhs ...`；或在输入框按 `$` / `/skills` 选择；描述匹配时自动调用 |
| 额外适配 | `agents/openai.yaml` —— Codex 选择器的可选 UI 元数据（`display_name` / `short_description` / `default_prompt` / `brand_color`）；harness 读取，不写进模型提示词 |
| 旧版路径 | 旧版 Codex 可能读取 `$CODEX_HOME/skills/`（默认 `~/.codex/skills/`）；若你的版本只认旧目录，把技能目录复制过去即可 |

示例：

> Use $gaoxiao-houqin-xhs 手头有 30 张换季花坛照片，出一组小红书投稿：6 张图 + 1 篇文案。

说明：

- 技能可用只需 `SKILL.md`（`name` + `description`）。`agents/openai.yaml` 是增强项，缺失也能运行。
- 本技能不依赖任何 MCP，`openai.yaml` 未声明 `dependencies.tools`；如未来加 MCP 再补。
- 参考文档：https://developers.openai.com/codex/concepts/customization
