# 多 Agent 适配索引

本技能遵循 **Agent Skills** 开放格式：根目录 `SKILL.md`，YAML frontmatter 只有 `name: gaoxiao-houqin-xhs`（18 字符）与 `description`（427 字符，≤1024 上限）。同一份技能目录可直接被下列客户端加载，差异只在「技能放在哪个目录」和「怎么显式触发」。

| Agent | 用户级目录（放 `gaoxiao-houqin-xhs/`） | 项目级目录 | 显式触发 | 本仓库适配文件 | 专项说明 |
|---|---|---|---|---|---|
| **WorkBuddy** | `~/.workbuddy/skills/` | `.workbuddy/skills/` | `$gaoxiao-houqin-xhs` 或描述匹配 | 无（读 `SKILL.md`） | [workbuddy/README.md](workbuddy/README.md) |
| **Claude Code** | `~/.claude/skills/` | `.claude/skills/` | `/gaoxiao-houqin-xhs` 或描述匹配 | `.claude-plugin/plugin.json` | [claude-code/README.md](claude-code/README.md) |
| **Codex** | `~/.agents/skills/` | `.agents/skills/` | `$gaoxiao-houqin-xhs` | `agents/openai.yaml` | [codex/README.md](codex/README.md) |
| **Qoder（中国版）** | `~/.qoder-cn/skills/` | `.qoder/skills/` | `/gaoxiao-houqin-xhs` | 无 | [qoder/README.md](qoder/README.md) |
| **Qoder（国际版）** | `~/.qoder/skills/` | `.qoder/skills/` | `/gaoxiao-houqin-xhs` | 无 | 同上 |
| **ZCode** | `~/.zcode/skills/` | `.zcode/skills/` | `$gaoxiao-houqin-xhs` | 无（兼容 `.agents/skills/`） | [zcode/README.md](zcode/README.md) |
| **其他 Agent Skills 客户端** | 见客户端文档 | 见客户端文档 | 见客户端文档 | 无 | [generic/README.md](generic/README.md) |

## 一键安装

```bash
python scripts/install.py --list                      # 查看各目录安装状态（不写盘）
python scripts/install.py --target workbuddy          # 用户级
python scripts/install.py --target claude-code
python scripts/install.py --target codex
python scripts/install.py --target qoder-cn           # 中国版；国际版用 qoder
python scripts/install.py --target zcode
python scripts/install.py --target all                # 上面 6 个全装（含 Qoder 国际版）
python scripts/install.py --target claude-code --scope project --project-dir <项目>
python scripts/install.py --target codex --uninstall
```

- 安装器**只复制**技能目录（自动排除 `.git` / `__pycache__` / `.pyc` 等），不建符号链接。
- 目标已存在时默认跳过；确认要覆盖时加 `--force`（只允许覆盖识别为 `gaoxiao-houqin-xhs` 的目录）。
- `--uninstall` 会校验目录内 `SKILL.md` 的 `name` 后才删除；`--dry-run` 只打印不写盘。
- 所有 Agent 共用同一套 Python 依赖与字体配置，见根目录 [`README.md`](../README.md)。
- 每个 Agent 的目录约定、触发示例与规范限制见各自 `README.md`。
