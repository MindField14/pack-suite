---
name: lemo-opuscar
description: Lemo-Opuscar 风格库短片：油画厚涂/浮世绘/卫星简报/产品拆解/显微叙事 · 触发：艺术短片、厚涂、科普、宣传片
---

# Lemo-Opuscar

## 这条线里谁干什么（先选入口，别八个都读一遍）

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
| 素材已经有了，只调时间线、字幕、配音、导出 | 整条线 `/pack-cut`（进剪映那一步现在手动） |
| 要实拍感镜头而不是代码画（AI 生视频） | `/seedance-prompt` 一族 |

整条线一条命令：`/pack-animation`（本机依赖实测与出片顺序都在那里）。


The styles, guides and tools live in the Lemo-Opuscar library (github.com/lemomo-ai/lemo-opuscar). This skill fetches it and hands you over to it.

1. **Get the library.** Run `sh "<skill base directory>/scripts/setup.sh"`. It clones or updates the library (default `~/lemo-opuscar`; a clone the user is standing in is used as it is) and prints `LIB=<path>` on its last line.
2. **Install the core tools early.** Start `sh "<skill base directory>/scripts/setup.sh" deps` right away, in the background if you can: it takes a few minutes the first time. Add `deps voice` or `deps music` later, only if the film needs them (`$LIB/TECHNIQUE.md` §1). Report missing system tools (Node, ffmpeg, Python) in your one round of questions; don't install system software yourself. Packages a style needs (its `STYLE.md` lists them) you install yourself, into the project folder.
3. **Follow the library.** Read `$LIB/AGENTS.md` and do what it says: finding the style, the one round of questions, the treatment, production and delivery.

What changes in skill mode:

| | |
|---|---|
| Project folder | `<name>/` in the folder the user started from (lowercase letters, digits, hyphens; avoid `#` and `?` in the path). Wherever the guides say `films/<name>/`, read this folder |
| Running tools | from `$LIB`, with the project's absolute path: `cd "$LIB" && node core/render/still.mjs "<project>" 1.5 3` |
| Library files in pages | absolute URLs: `/core/lib.js`, `/node_modules/three/…` (the project is served at `/@film/`) |
| Library files in scripts and `build.sh` | `$LIB/…`, with `LIB=<path>` at the top of `build.sh`; never `../..` |
| Demo source | not downloaded. `sh "<skill base directory>/scripts/setup.sh" demo <slug>`, only after your `TREATMENT.md` is written, to read its techniques; it is not meant to be rendered |

Deliver what `$LIB/DIRECTOR.md` §11 lists, in the project folder, and tell the user where it is.
