# 通用 Agent Skills 客户端

除上面列出的 6 个目录外，任何遵循 **Agent Skills** 开放格式的客户端（Cursor、GitHub Copilot、Gemini 等）都可以直接加载本技能。做法只有一步：

1. 查该客户端文档中「Skills / 技能」的用户级或项目级目录；
2. 把本仓库目录完整复制为 `<skills 目录>/gaoxiao-houqin-xhs/`，保证 `SKILL.md` 位于该目录根部，`scripts/`、`references/`、`assets/` 与它同级；
3. 按该客户端的方式显式调用（常见是 `/gaoxiao-houqin-xhs` 或 `$gaoxiao-houqin-xhs`）或直接描述需求等待自动匹配；
4. 首次使用前在技能目录运行 `python scripts/verify_install.py`，确认 `34/34 项通过`。

兼容性要点（已按规范自检）：

- `SKILL.md` frontmatter 只有 `name: gaoxiao-houqin-xhs`（仅小写字母、数字、连字符，18 字符，≤64）与 `description`（427 字符，≤1024）；不依赖客户端私有字段。
- 技能内引用一律走相对路径（`references/…`、`scripts/…`、`assets/…`），不依赖 MCP。
- 运行时依赖 Python 3.10+ 与 `requirements.txt`；视频截帧专线 `scripts/video_frames.py` 另需 `ffmpeg` / `ffprobe`。
- 中文字体按 Windows / macOS / Linux 查找，可用 `HOUQIN_FONT_BOLD` / `HOUQIN_FONT_REGULAR` / `HOUQIN_FONT_SERIF` 指定。
- 已内置的 6 个客户端路径可用 `python scripts/install.py --list` 查看；不在列表里的客户端按上述 1–4 步手动放置即可。
