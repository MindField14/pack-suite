---
name: portable-agent-skill
description: 把一个 WorkBuddy 技能（~/.workbuddy/skills/<name>/）移植成 Claude Code 与 Codex CLI 都能用的可移植版本。当用户要求"把这个 skill 做一版适用 claude / codex 的"、"移植 skill"、"让技能在这两个工具里能用"、"装到 .claude/skills 或 .codex/skills"时使用本技能。也适用于把已有 Claude/Codex 技能反向同步到 WorkBuddy。
version: 1.0.0
agent_created: true
---

# 技能跨工具移植（WorkBuddy ⇄ Claude Code / Codex CLI）

## 一、先记住这条结论：格式是通用的，别白写一遍

Claude Code 与 Codex CLI 读的是**同一套 Agent Skills 规范**（Anthropic 提出、被 Codex 原生采纳）：
一个目录 + `SKILL.md`（YAML frontmatter 的 `name` / `description`）+ 可选 `scripts/`、`references/`、`assets/`。
两边都是"会话启动时用 description 匹配请求 → 命中后加载正文"。

**所以移植的实质工作不是转换格式，而是三件事**：调 frontmatter、改路径约定、修脚本的跨平台假设。

### 安装目录对照

| 工具 | 个人 | 项目 | 直接调用 |
|---|---|---|---|
| WorkBuddy | `~/.workbuddy/skills/` | `<项目>/.workbuddy/skills/` | 自动匹配 |
| Claude Code | `~/.claude/skills/` | `.claude/skills/` | `/技能名` |
| Codex CLI | `~/.codex/skills/` | `.codex/skills/`、`.agents/skills/` | `$技能名` |

Codex 另有一个 `~/.agents/skills/`，部分版本会扫描；若该目录在本机存在，可一并安装。

**动手前先侦察**：跑 `ls ~/.claude/skills ~/.codex/skills`，看用户是否已经把两边做成镜像。
若是镜像（本机实测就是这样，两边逐字节一致），照做即可，别自创布局。

## 二、frontmatter 怎么调

| 字段 | WorkBuddy | Claude / Codex |
|---|---|---|
| `name` | 保留（小写+连字符，≤64） | 同 |
| `description` | 保留 | **必须重写强化**——见下 |
| `agent_created` | WorkBuddy 专有 | **删掉** |
| `allowed-tools` | 不用 | 加上，如 `Bash, Read, Write, Edit, Glob, Grep` |
| `version` / `dependencies` | 可用 | 可选；不认识也只会被忽略 |

**`description` 是唯一的发现入口**，必须自己承载触发词（WorkBuddy 版往往偏简略）。
规则：写清「做什么 + 什么时候用」，把用户可能说的原话都塞进去。

```yaml
# 好：含具体触发词
description: 生成中国版权保护中心《计算机软件著作权登记》全套申请材料（软著）。
  产出说明书、源程序文档、Explanation.txt 及其 docx/pdf。当用户提到"软著""软件著作权"
  "申请材料""60页""补正""版权中心"时使用。
# 差：Claude 无法判断何时调用
description: 软著材料工具
```

Claude 侧上限：`name` 64 字符、`description` 1024 字符；正文建议 <500 行。

## 三、路径约定：最容易漏的一条

WorkBuddy 里技能目录**就是**工作目录，所以 `scripts/xxx.py` 这种相对路径能用。
Claude Code / Codex 的工作目录是**用户项目**，相对路径必然解析失败。

移植时在正文开头显式给出约定，并把所有命令改成绝对路径：

```bash
SKILL_DIR="$HOME/.claude/skills/<技能名>"   # Claude Code
SKILL_DIR="$HOME/.codex/skills/<技能名>"    # Codex CLI
python "$SKILL_DIR/scripts/foo.py" ...
```

脚本内部读自己的资产要用 `Path(__file__).parent`，不要依赖 cwd。

## 四、脚本跨平台化：逐项排查

移植到 Claude/Codex 的用户可能不在 Windows，而 WorkBuddy 技能常常带着 Windows 假设。
按这份清单过一遍：

| 检查点 | 常见写法 | 改法 |
|---|---|---|
| 可执行文件定位 | 硬编码 `C:\Program Files\...` | 环境变量 → 各平台常见路径 → `shutil.which` |
| 查找命令 | `subprocess.run(["where", x], shell=True)` | 直接 `shutil.which(x)`（免子进程、免 GBK 解码错） |
| 结束进程 | `taskkill /F /IM x /T` | Windows 用 taskkill，POSIX 用 `pkill -f x`，无则 `killall` |
| 固定端口 | `PORT = 2002` | `socket.bind(("127.0.0.1", 0))` 向系统要空闲端口 |
| 杀进程时机 | 脚本开头无条件杀 | **改成显式 `--force-kill`**——无条件杀会丢用户未保存的文档 |
| 字体名 | SimSun / SimHei | 保留为默认（提交件通行约定），另加 `--font-preset` 与逐个覆盖选项 |
| 临时目录 | `tempfile.mkdtemp` | 沙箱可能拒写；改在 cwd 建目录 + 写探针验证可写 |
| 子进程输出 | `subprocess.PIPE` | 沙箱可能禁命名管道；改重定向到文件 |

### 一个必须记住的坑：不要用 `os.execve` 做"换解释器重执行"

有些脚本需要特定解释器（例如 LibreOffice 自带的、带 `uno` 模块的 python）。
用 `os.execve` 看起来优雅，但**在 Windows 上对管道型 stdio 不可靠**：
`python x.py | tail` 时缓冲区随进程映像被替换而消失，输出全丢且不报错。

正确做法——spawn 子进程并透传退出码，三平台行为一致：

```python
def _reexec_child(argv, env):
    sys.stdout.flush(); sys.stderr.flush()
    sys.exit(subprocess.run(argv, env=env).returncode)
```

配套要用环境变量做重入保护，否则会无限自我调用。

## 五、AGENTS.md：只放"何时用哪个技能"

Codex 的 `AGENTS.md` **每个会话都加载**，所以别把技能正文抄进去，否则每次对话白付 token。
只写：技能名、触发场景、关键铁律、技能目录。技能的具体步骤留在 SKILL.md 里按需加载。

Claude Code 侧没有这个常驻文件的概念（技能纯靠 description 发现），所以 AGENTS.md 是给 Codex 的。

## 六、交付与验证

移植包建议包含：`SKILL.md`、`README.md`（安装/用法/与 WorkBuddy 版的差异表）、
`AGENTS.md`（可选）、`install.py`（一键装到两侧 + `--list` 体检 + `--uninstall`）、
`references/`、`scripts/`。

**验证清单（每条都别省）**：

```bash
# 1) frontmatter：name 合法性、description 长度与触发词覆盖、正文行数
# 2) 全部脚本 py_compile 通过
# 3) 定位类函数在真实环境返回正确路径（如 find_libreoffice()）
# 4) 端到端跑一次真实转换链，产出物要能打开、页数正确
# 5) 从**无关工作目录**用绝对路径调用已安装的脚本 —— 这条专门验证 §三 的约定
# 6) 两侧安装目录 diff -r 一致（若用户是镜像布局）
```

第 5 条最容易翻车也最值得做：它同时验证了自举逻辑、路径解析和依赖探测。

## 六·五、移植后原版与便携版会分叉（必然发生，要主动收口）

移植不是一次性动作。**交付之后，用户大概率还会回来改功能——而改动往往只落在其中一份**，
于是原版与便携版悄悄分叉：实测踩过一次，`md_to_docx_images.py` 的便携版多了
`--font-preset` 字体切换，技能原版没有；下次在 WorkBuddy 里跑同一个脚本，行为就不一致了。

**规则**：

1. **改动前先 `diff` 两份同名脚本**，别假设它们相同。分叉时通常**便携版更新**
   （因为它经过跨平台改造），但要用 `diff` 确认哪边是超集，别凭感觉覆盖。
2. **超集胜出，然后双向同步**：把超集那份覆盖到其余所有副本
   （`~/.workbuddy/skills/<name>/` + `~/.claude/skills/<name>/` + `~/.codex/skills/<name>/` + 交付源码目录），
   再用 `md5sum` 四份对齐，而不是只改一处。
3. **文档跟着代码一起同步**：脚本改了行为，两版 SKILL.md 里对应的描述（含自检清单条目）
   都要改。带具体数字的描述更好用——比如「页码右端 A4 应为 x≈558pt，若 x≈328pt 说明
   ×××」，比「页码要右对齐」可执行得多。
4. **同步后重跑验证清单**（上一节 1–6 条），并重打便携版 zip。

判据很简单：**用户下次在任何一侧改了一行代码，两版是否还能说同一件事？**

## 七、诚实交代未验证的部分

这类移植通常只在一台机器上实测。**macOS / Linux 的分支是按官方文档和通行部署位置写的，
并不等于验证过**。交付时必须在 README 的「已知限制」里写清哪些平台未实测，
而不是让用户以为全平台都跑过了。
