# 高校后勤小红书投稿 Skill（gaoxiao-houqin-xhs）

高校后勤（后勤处 / 后勤资产处 / 物业服务部）向学校官方小红书号投稿的一整套做法：一组固定 **6 张 3:4 图 + 1 篇文稿**，从选片、图像手法、文案写作到自审闸门与撞车检查，全链路可复现。

默认实例为 **燕京理工学院 · 后勤资产处**（`assets/instance.yanli.json`；邮箱、小红书号等联系字段已留空）。换学校复制该文件改字段即可。

## 多 Agent 适配

技能本体遵循通用 **Agent Skills** 格式（根目录 `SKILL.md`，frontmatter 只有 `name` + `description`），同一份目录可直接用于多个客户端；差异只在安装目录与触发方式。已提供统一安装器与各 Agent 专项说明：

| Agent | 用户级目录（放 `gaoxiao-houqin-xhs/`） | 项目级目录 | 显式触发 | 适配 |
|---|---|---|---|---|
| WorkBuddy | `~/.workbuddy/skills/` | `.workbuddy/skills/` | `$gaoxiao-houqin-xhs` 或描述匹配 | [adapters/workbuddy](adapters/workbuddy/README.md) |
| Claude Code | `~/.claude/skills/` | `.claude/skills/` | `/gaoxiao-houqin-xhs` 或描述匹配 | [adapters/claude-code](adapters/claude-code/README.md) · `.claude-plugin/plugin.json` |
| Codex | `~/.agents/skills/` | `.agents/skills/` | `$gaoxiao-houqin-xhs` | [adapters/codex](adapters/codex/README.md) · `agents/openai.yaml` |
| Qoder（中国版） | `~/.qoder-cn/skills/` | `.qoder/skills/` | `/gaoxiao-houqin-xhs` | [adapters/qoder](adapters/qoder/README.md) |
| Qoder（国际版） | `~/.qoder/skills/` | `.qoder/skills/` | `/gaoxiao-houqin-xhs` | 同上 |
| ZCode | `~/.zcode/skills/` | `.zcode/skills/` | `$gaoxiao-houqin-xhs` | [adapters/zcode](adapters/zcode/README.md) |
| 其他 Agent Skills 客户端 | 见客户端文档 | 见客户端文档 | 见客户端文档 | [adapters/generic](adapters/generic/README.md) |

```bash
python scripts/install.py --list            # 查看各 Agent 目录安装状态（不写盘）
python scripts/install.py --target workbuddy
python scripts/install.py --target claude-code
python scripts/install.py --target codex
python scripts/install.py --target qoder-cn   # Qoder 国际版用 qoder
python scripts/install.py --target zcode
python scripts/install.py --target all
```

安装器只复制技能目录（自动排除 `.git` / `__pycache__` / `.pyc`），默认不建符号链接；目标已存在时需 `--force`，卸载用 `--uninstall`，可加 `--dry-run` 预览。目录名须与 frontmatter `name` 一致（`gaoxiao-houqin-xhs`）。

## 仓库内容

| 路径 | 内容 |
|---|---|
| `SKILL.md` | 技能入口与完整规约：投稿基准、过审口径、工作流、交付格式、红线 |
| `GUIDE.html` | 图文使用手册（封面、5 分钟上手、七步流程、案例、闸门、常见坑） |
| `adapters/` | 多 Agent 适配：Claude Code / Codex / Qoder / WorkBuddy / ZCode / 通用客户端的目录、触发与限制 |
| `agents/openai.yaml` | Codex 技能选择器的可选 UI 元数据 |
| `.claude-plugin/plugin.json` | Claude Code 插件清单（`skills: "./"`） |
| `references/` | 25 份规范文档：设计方法、过审样本、文案规则、视频文案、素材授权等 |
| `scripts/` | 21 个 Python 脚本：统一安装器 `install.py`、选片、图像手法、文稿/`.docx` 出稿、闸门、打包、素材采集校验、安装自检 |
| `assets/` | 六套卡库与配色总览（形式库 9 / 流派库 34 / 腾讯美工库 5 / 米哈游美工库 4 / 电影海报库 1 / 原版素材索引 29）、原版素材 |
| `evals/evals.json` | 21 条评测点（说明性，可按需接入评测框架） |

## 环境与安装

- Python 3.10+
- `pip install -r requirements.txt`（Pillow、numpy、python-docx、opencv-python-headless）
- 中文字体：按 Windows / macOS / Linux 自动查找；也可用环境变量 `HOUQIN_FONT_BOLD` / `HOUQIN_FONT_REGULAR` / `HOUQIN_FONT_SERIF` 指向字体文件
- 视频截帧专线 `scripts/video_frames.py` 另需 `ffmpeg` / `ffprobe`

安装到 Agent（推荐统一安装器，自动按 Agent 放对目录；默认用户级，`--scope project` 为项目级）：

```bash
python scripts/install.py --list
python scripts/install.py --target workbuddy
python scripts/install.py --target claude-code
python scripts/install.py --target codex
python scripts/install.py --target qoder-cn   # 国际版用 qoder
python scripts/install.py --target zcode
python scripts/install.py --target all
```

也可以手动把整个目录复制为 `<skills 目录>/gaoxiao-houqin-xhs/`，保持 `SKILL.md` 在根目录、`scripts/` 在旁。各 Agent 的目录与触发方式见 [adapters/README.md](adapters/README.md)。

## 安装后先自检

```bash
python scripts/verify_install.py
```

期望输出 `34/34 项通过` 与 `安装完整`：不联网、不读项目素材、不改盘上文件；检查依赖、中文字体、六套卡库与全量档案、卡里的配方是否真的在代码里实现、29 行原版素材是否都在盘、配色四指标、闸门各库加载器，最后真实出一张 1242×1656 的图。

补充校验：

```bash
python scripts/_selftest.py        # 自测；本机无真实素材时自动生成合成夹具
python scripts/materials.py check  # 原版素材授权、文件存在与 sha256 校验
```

`_selftest.py` 默认用合成夹具；要用自己的素材跑全量回归，把 `HOUQIN_MAT` 指向含 `素材/` 与素材清单的目录。

## 使用

在支持 Skills 的 Agent 中提到「小红书投稿」「后勤号文案」「校园号运营」「一组图配一段话」「只写文案」「只审文案」「视频文案」「做中国风版式」等即可触发；完整流程、硬约束与交付格式见 [`SKILL.md`](SKILL.md)。核心交付命令示例：

```bash
python scripts/build_docx.py spec.json --out 投稿包 --slim --gate-docx spec/组名_闸门稿.docx
python scripts/check_gate.py spec.json --out 投稿包 --slim-docx
python scripts/pack_video.py 投稿/标题-后勤资产处-小红书
```

## 换学校

1. 复制 `assets/instance.yanli.json` 为新实例文件（如 `assets/instance.myschool.json`），改 `school`、`short`、`dept`、`must_tags`、`published_formats`、`family_blocked`、`red_lines` 等字段；
2. 调用闸门时用 `--instance assets/instance.myschool.json` 传入新配置。

`evals/evals.json` 里的 `photos` 为示例素材目录占位，请替换为你自己的素材路径。

## 素材与许可

- **代码与文档**：MIT，见 [`LICENSE`](LICENSE)。
- **`assets/原版素材/艺术史/` 21 张**：来自 Wikimedia Commons 的原作，授权为 Public domain / CC0 / CC BY / CC BY-SA，逐条作者、许可与来源页见 [`ATTRIBUTION.md`](ATTRIBUTION.md)。这些素材不适用根目录 MIT 许可，按各自原始许可分发。
- **`assets/原版素材/游戏规格/` 8 张**：由 `scripts/mk_game_specs.py` 按公开可查规格用代码复刻的对照图（G01–G08），**不是**腾讯 / 米哈游官方美术资源，不含官方截图、角色立绘、图标或 logo；官方与拆解出处链接见 `assets/原版素材/游戏官方出处.tsv`。图内已标注「规格复刻 · 非官方美术资源 · 只作风格基准，不进成图」。
- 其余 `assets/` 卡库与 `docs/img` 截图随本项目按 MIT 发布（`docs/img` 截图为燕京理工学院后勤资产处实例演示）。

## 边界与红线

- 本技能面向高校后勤官方账号投稿；不做商业投放、不承诺维修时效或供暖时间温度、不拍摄合同/采购价/外包公司名等（见 `SKILL.md`「红线」）。
- 过审与否最终仍以平台实审为准；机检闸门只保证「能不能交付」，不代表「设计成立」。
