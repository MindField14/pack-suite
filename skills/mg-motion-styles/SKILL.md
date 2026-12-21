---
name: mg-motion-styles
description: 本地 mg-styles-15 的 15 套 MG 风格做 10 秒短片（提示词+源码+harness+评审量表） · 触发：MG动画、花字、包豪斯、HUD
---

# mg-styles-15：15 套 MG 风格短片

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


本地素材库在 `<项目目录>\mg-styles-15`（354 文件 / 151.2 MB，MIT）。原作者 Vincentwei1021；仓库里 15 支 10 秒成片全部是「Claude 从一份提示词写代码做出来」，并把**提示词、风格说明、完整源码**一起放出来。

`videos/` 我没有解出来（15 个 mp4，418 MB，占原仓库约 73% 体积）。要看原片效果去 https://vincentwei1021.github.io/mg-styles-15/ 在线看，或从 `C:\Users\<user>\Downloads\mg-styles-15-main (1).zip` 里单独解 `videos/`。

## 15 种风格

| slug | 风格 | 原片规格 | 建议技术路线（提示词里的，可换但要说明理由） |
|---|---|---|---|
| `01-flat-vector` | 扁平矢量动画 Flat / Vector 2D Motion Graphics | 1920x1080 @30fps | HTML: SVG + GSAP (CustomEase/CustomBounce/MorphSVG); motion blur mb=4 for fast moves |
| `02-line-art` | 线条动画 Line Art / Line Animation | 1920x1080 @30fps | HTML: SVG paths + stroke-dashoffset (getTotalLength) + GSAP; a virtual camera that follows |
| `03-isometric` | 等轴 2.5D Isometric / 2.5D | 1920x1080 @30fps | HTML: Three.js OrthographicCamera at true isometric angle + soft shadows + AO |
| `04-3d-render` | 3D 渲染系（C4D/Blender 质感） 3D Render / CGI Motion Design | 1920x1080 @24fps | Blender 5.1.2 CLI (bpy → Cycles on Metal GPU + OIDN denoise, or EEVEE) —— **本机没装 Blender** |
| `05-cel-boil` | 逐帧手绘 / 线条沸腾 Cel Animation / Frame-by-Frame & Line Boil | 1920x1080 @24fps | HTML Canvas2D: custom variable-width brush renderer (centreline + pressure → outline polygons) |
| `06-collage` | 拼贴剪贴 Collage / Cutout Animation | 1920x1080 @30fps | HTML: DOM/Canvas with PNG cutouts from /assets/images (rembg), SVG/CSS white-edge + halftone |
| `07-liquid` | 液态流动 Liquid Motion | 1920x1080 @30fps | HTML WebGL2 fragment shader: 2D SDF metaballs (smooth-min) + fake 3D lighting from field gradient |
| `08-morph` | 形变动画 Morphing / Shape Morph | 1920x1080 @30fps | HTML: SVG + flubber or GSAP MorphSVGPlugin (tune shapeIndex), color-field wipes |
| `09-bauhaus` | 几何构成 / 包豪斯 Geometric / Bauhaus Motion | 1920x1080 @30fps | HTML: SVG/Canvas + GSAP on a strict modular grid, beat grid at 120 BPM |
| `10-synthwave` | 复古系（80s Synthwave / Y2K 千禧） Retro: 80s Synthwave / VHS / Y2K | 1920x1080 @30fps | HTML WebGL (perspective grid, sun, mountains shader) + canvas chrome text + CSS/SVG glow |
| `12-aurora-glass` | 弥散渐变 / 玻璃拟态 Gradient Blur (Aurora) & Glassmorphism | 1920x1080 @30fps | HTML WebGL: aurora mesh-gradient shader + glass refraction (SDF lens, chromatic dispersion) |
| `18-hanazi` | 综艺花字 Variety Show Kinetic Captions (Hanazi) | **1080x1920** @30fps | HTML DOM/SVG: multi-layer text-stroke 花字 components + spring pops + SVG burst/sweat/sparkle |
| `19-paperclip` | 粗描边贴纸人科普 MG（回形针/林超风格） Bold-outline Sticker Explainer MG | 1920x1080 @30fps | HTML: one huge canvas (e.g. 6000×3000 px) with a camera transform (long eases), SVG charts |
| `20-pixel` | 像素风 Pixel Art / 8-bit | 1920x1080 @30fps | HTML Canvas at 320×180 internal resolution, integer-scaled ×6 with nearest-neighbour; sprites |
| `22-hud` | 赛博朋克 HUD / FUI Cyberpunk HUD / FUI (Fictional UI) | 1920x1080 @30fps | HTML: SVG/Canvas FUI layers + Three.js wireframe hologram; seeded random data; glow/scanlines |

`demos\<同名 slug>\` 是该风格的完整可跑源码，`prompts\<slug>.md` 是它的提示词（各约 8 KB）。

## 提示词的固定结构（这套库最值钱的部分）

`# Style` → `# Output (fixed)`（尺寸 / 帧率 / 严格 10.000 秒 / H.264 MP4 / 立体声 AAC 48 kHz / −14 LUFS / true peak ≤ −1 dBTP）→ `# Suggested technical route` → `# Creative seed`（按秒写钩子→升级→高潮→结尾 + 3–6 个具体色值 + 音乐风格与关键音效）→ **`# Signature features and key techniques`** → `# How to work` → `# Rules` → `# Craft checklist (what a jury looks for)` → `# Before you deliver, score yourself honestly` → `# Deliver`。

改的时候**只改 `Creative seed` 和 `Output`**（换主题、换文案、换品牌名、改竖屏 1080×1920），**`Signature features` 那段不许删** —— 它是"这种风格被一眼认出来"的依据，也是评审的打分对象。要发明一种新风格，照 `template.md` 填那四段；它特别强调 Signature features 要**可检验** —— 写「overshoot 用 cubic-bezier(0.34,1.56,0.64,1)，错峰 2–4 帧」，不要写「动效要有弹性」。品牌名和文案一律用虚构的。

## 怎么做一支

1. 选风格：按上表的视觉特征选 slug，别凭名字猜；拿不准就打开 `prompts\<slug>.md` 读它的 Style 与 Signature features。
2. 建工程目录（**不要**直接改 `demos\`，那是参考实现），把该风格提示词整段当规格。
3. 写页面。硬约定：页面必须定义 `window.renderAt = async (t) => {...}`，就绪后置 `window.__ready = true`；可选 `window.DEMO = {width,height,fps,duration}` 覆盖默认值。**画面只由 t 决定**；CSS 动画和 WAAPI 会被 harness 自动 seek 到 t。
4. 渲染：`node harness/render.mjs <你的页面目录>` → 出 `out\video.mp4`。常用参数：`--stills 0.5,2,4.25`（出静帧自查）、`--audio path.wav`、`--mb 4`（运动模糊，耗时翻倍）、`--w/--h/--fps/--duration`、`--crf 14`、`--scale 0.5`（先出低清小样对节奏）、`--workers`、`--from/--to`（只重渲一段）、`--mkv`（ffv1 无损）、`--tmap map.json`（重定时进合集）、`--links track.json`。
   harness 自己起一个 `node:http` 把仓库根挂成站点根，所以源码里 `fetch('/demos/<slug>/cues.json')`、`fetch('/assets/fonts/...ttf')` 这类都是**本地路径**，不需要联网。
5. 音频：每支风格的 `audio.py` 用代码合成配乐与音效（15 支原片共用 103 个乐器采样，在 `lib\audio\`，它的 README 有 21 KB 说明），和画面共用同一张时间表。
6. **自评 + AI 评审闭环**（原片就是这么改两轮的）：先按提示词里的 Craft checklist 自己打分；再**另开一个 AI 会话**用 `rubric.md` 当评委 —— 它要求评委先抽 contact sheet（每 0.5 秒一帧）+ 关键秒的全分辨率帧再判，按 style_fidelity / concept_wow / motion_craft / design_typography 等维度打 1–10，**刻度是钉死的**：5=合格学生作业，6=不错的模板水平，7=扎实专业，8=高端代理，9=获奖入围，10=世界最佳，并明写「大多数首次渲染只值 5–7，不要虚高」。原片终评 7.57–8.21。把评审意见贴回来改一轮再评。

## 依赖与本机状态

- Node **v24.21.0** ✓、ffmpeg **8.1.2** ✓（已在 PATH，WinGet 那份）—— 这两个我实测过。
- headless Chrome：harness 要能找到浏览器（本机有 Edge 与 Playwright chromium 145，xilo 自检确认 WebGL2 可用）。
- Python + numpy：跑 `audio.py` 需要。
- Blender：只有 `04-3d-render` 用它，本机**没装**，那一种暂时做不了。

## 我还没验证的

**这套东西我一次都没跑过**：没渲过任何一支片，没验过 `harness/render.mjs` 在 Windows + 本机 Chrome 上跑得通，也没验过 `audio.py` 的依赖齐不齐。上面关于 harness 的用法是从 `harness/render.mjs` 头部注释和 README 的「How a film is made」读出来的，准确；但"能出片"是待验，不是结论。第一次用要先拿一个风格跑 `--stills` 小样打通链路，再谈精修。

## 安全

扫过 62 处 `fetch` / `curl` / `Function` / `spawn` / `exec` 调用点：**0 个外部 URL** —— `fetch` 全是 `/demos/...`、`/assets/fonts/...` 这类本地路径；`curl` 命中的全是英文单词（"卷曲"）出现在注释与标识符里；唯一的 `child_process` 在 `harness/render.mjs` 里调 Chrome 和 ffmpeg。
