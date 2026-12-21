# WorkBuddy 适配

| 项 | 说明 |
|---|---|
| 用户级目录 | `~/.workbuddy/skills/gaoxiao-houqin-xhs/`（Windows：`C:\Users\<你>\.workbuddy\skills\gaoxiao-houqin-xhs\`） |
| 项目级目录 | `<项目>/.workbuddy/skills/gaoxiao-houqin-xhs/` |
| 安装 | `python scripts/install.py --target workbuddy`（项目级加 `--scope project`） |
| 显式触发 | `$gaoxiao-houqin-xhs ...`，或直接说“帮后勤出一组小红书投稿”等；按 `description` 自动匹配 |
| 额外文件 | 无 —— 直接读取 `SKILL.md` 的 `name` / `description` 与正文 |
| 安装后自检 | 在技能目录执行 `python scripts/verify_install.py`，应显示 `34/34 项通过` |

示例：

> $gaoxiao-houqin-xhs 手头有 30 张秋天换季花坛的照片，帮我出一组能投的，6 张图配一段文案。

说明：

- 安装/更新后新建会话，WorkBuddy 会重新扫描技能目录。
- 技能目录名需与 frontmatter `name` 一致（`gaoxiao-houqin-xhs`）。
- 需要 Python 3.10+ 与 `requirements.txt` 中的包；视频截帧专线另需 `ffmpeg` / `ffprobe`。
