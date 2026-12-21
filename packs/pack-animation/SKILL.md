---
name: pack-animation
description: 代码动画包：8 套画风/风格库出片，口播·MG·文字PV·产品片分流 · 触发：动画、代码做视频、口播、MG、文字PV、宣传片、画风、逐帧
---

# 代码动画出片包（画面是代码画的，不用生图生视频模型）

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。


## 一、先选入口，别八个都读一遍

| 你手里有什么 | 打这个 |
|---|---|
| 一段中文口播稿，要 15–60 秒讲解动画（7 套画风，成片能直接拖进剪映） | `/dashi-animationstyle` |
| 一个想法/文章/剧本，要剧本+分镜+可改源码+带声音 MP4 | `/wtt-code-animation-studio` |
| 只有一句话需求，想先看三个方案的静帧再定 | `/xilo-opus-video` |
| 点名要 15 套 MG 风格之一（本地 `<项目目录>\mg-styles-15`，自带 harness 与评审量表） | `/mg-motion-styles` |
| 要艺术画风短片，或要拆解复刻别人的动画（36 实做风格+16 配方，镜头表先行） | `/huashu-art-motion` |
| 要 Lemo-Opuscar 风格库那种：油画厚涂/浮世绘/卫星简报/产品拆解/显微叙事 | `/lemo-opuscar` |
| 歌词或纯文字 PV，要绿幕/透明 PNG/AE 工程（本地 JIZURA，浏览器里渲染） | `/jizura-lyric-video` |
| 把一个前端项目或网页做成电影感产品宣传片（124 张镜头卡+已验收模板） | `/video-shotcraft` |
| 素材已经有了，只调时间线、字幕、配音、导出 | `/pack-cut`（时间线默认走达芬奇 MCP） |
| 要实拍感镜头而不是代码画（AI 生视频） | `/seedance-prompt` 一族（`/pack-cut`）；完整漫剧一条龙走 `/pack-manju` |
| Word/Excel/PPT 类办公文档与排版 | `/pack-office`（默认 WPS）|

## 二、本机实测（作者环境，路径按你自己的机器替换）

- **渲染主链路通**：Chrome（`C:\Program Files\Google\Chrome\Application\chrome.exe`）与 Edge 都在盘上、`ffmpeg 8.1.2`（winget Gyan）在 PATH、node v24.21.0、`uv` 在 `~/.local/bin`、Python 侧 playwright+numpy+PIL 已装；实测 `playwright.chromium.launch(channel="chrome")` 无头起页并截图成功——逐帧截图合成 mp4 这条路是真的能跑。
- **依赖已装并实测（2026-10-20）**：`/video-shotcraft` 的 `template/`（remotion 4.0.484，185 包）跑通 `npx remotion compositions src/index.ts` ⇒ 列出 `AiflPromo 1920×1080@30 1085 帧(36.17s)`，Remotion 顺带下了自己的 headless shell（113 MB）；`workbench`（155 包，vite 6.4.3/@react-three/fiber 9.6.1/zod 4.3.6）索引脚本已跑通：150 张 demo 卡、24 个工程素材、音效 149 / BGM 5。npm 12 拦了 esbuild 的 postinstall，实测 `require('esbuild').version` 仍可用，不用管。
- **`mg-styles-15` 有两道墙，别当能出片**：① **字体不在仓库**——`<项目目录>/mg-styles-15/assets/fonts/fonts.css` 引 32 个家族/48 个文件，作者 README 明写"字体文件不进库，按 url 路径自己放"，而 15/15 个 demo 都 `await document.fonts.load(...)` 后才置 `window.__ready`，缺字体 ⇒ 页面抛 NetworkError、harness 一帧都出不来。要么照 README 补齐字体，要么把渲染当"看源码+改风格"用。② **Chrome 路径写死成 macOS 默认**：`harness/render.mjs` 里 `MG_CHROME || '/Applications/Google Chrome.app/...'`，本机每次跑都得带 `MG_CHROME=C:/Program Files/Google/Chrome/Application/chrome.exe`。
- **workbench 的 Windows 修复（已做）**：`/video-shotcraft` 的 `workbench/scripts/gen-index.mjs` 原来直接 `symlinkSync`，本机非开发者模式抛 `EPERM(errno -4048)` ⇒ 加了 junction 兜底（目录联接免特权）；另按其 README 补了 `workbench/demosrc → ../demos` 的联接（打包时符号链退化成了空目录）。差异只在那 1→8 行；原先存在 `<项目目录>/skill/qoder-refresh-backup/` 的字节副本已于 2026-12-02 随目录清理删除，现在改这个文件靠技能内自带的当前版本，别去找旧备份。
- **python 侧装成了但没污染全局**：`<项目目录>\mg-styles-15\.venv`（新），装的是 requirements.txt 的七个钉版本，唯一改动是 `matplotlib==3.9.1` 在本机索引上只有 `3.9.1.post1` 的 wheel（3.9.1 只有 sdist，源码编译失败）。实测通过：numpy 2.4.6 / scipy 1.16.3 / soundfile 写读 48k@48000 / numba JIT / pedalboard 0.9.25(`Pedalboard([GSMFullRateCompressor()])`) / pyloudnorm −17.72 LUFS / matplotlib Agg 出图。跑配乐用 `.venv\Scripts\python.exe`，不是全局 python。
- **仍未装/仍缺**：ImageMagick 没有（PATH 与 Program Files 都查过）。
- **本地资产在不在**：`<项目目录>\mg-styles-15`（354 文件/152 MB，含 harness/preview.html+render.mjs、prompts、rubric）✓；`<项目目录>\jizura\JIZURA-main\zh-hans\index.html`（2.3 MB 单文件构建）✓；`~/lemo-opuscar` ✓ 但不是 git 库，`/lemo-opuscar` 内置的 setup.sh 会 clone/更新，第一次跑别跳过。
- **两个已写死的限制**：`mg-motion-styles` 的 15 支原片 `videos/`（418 MB）没解出来，看效果走在线站或从 `Downloads\mg-styles-15-main (1).zip` 单解；`jizura` 的渲染只能在浏览器里，`tools/export_ae_data.js` 是构建期脚本，不是"歌词进、视频出"的命令行。
- **`huashu-art-motion` 有一条 macOS 专有**：它自带的音源三选项里"系统声音录入"在其 README 明写 macOS only，本机（Windows）只剩"已有录音沿用"和"火山复刻音色"两条，别按 README 当现成能力用。

## 三、通用出片顺序（六个技能都是这个骨架）

定画风（一句话+色板，全片只用一种）→ 写镜头表/方案 → **先出静帧或几秒预览给用户看** → 确认后写全片 brief → 逐帧渲 + ffmpeg 合成 → 导出的片段拖进达芬奇（默认）或剪映上时间线。跳过"预览再确认"这一步就是在抽卡。

## 四、交付前三条判据

1. 时长：按旁白秒数反推，抽帧核对首尾帧不是空白或纯黑；
2. 碰撞：逐镜静帧查不出跨轨道问题（字幕带纯色会削掉正文），要从成品 mp4 抽帧拼底部条带再看；
3. 一致性：全片一套 theme/色板，屏上数字与口播是同一个数（`huashu` 有 lint 脚本可跑）。

## 五、这 8 项的分工怎么看

每个动画技能正文顶部都写了"这条线里谁干什么"，按那句话分流即可。要批量改技能描述，用作者仓库里的 `optimize_animation_line.py`（不在本包内），别手改。
