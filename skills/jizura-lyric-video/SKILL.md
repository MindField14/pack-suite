---
name: jizura-lyric-video
description: 本地 JIZURA 做歌词/文字 PV：按 seed 出变体，导 MP4/绿幕/透明PNG/AE工程 · 触发：文字PV、歌词动画、动态文字
---

# JIZURA（字面）— 歌词 / 文字 PV 自动编排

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


本地应用，不是在线服务。入口 `<项目目录>\jizura\JIZURA-main\zh-hans\index.html`（简体中文构建；根目录 `index.html` 是日文默认），v0.10.1，MIT。单文件构建版，**双击即可用，歌词与曲子都在浏览器内处理，不出本机**（只从 Google Fonts 按需拉字体）。

它的价值：把「文字 PV 常用表达」拆成 860 个小部品 + 若干风格包，每次按 `seed` 重新组合，所以同一首词能无限出不同版本。它不擅长的是叙事分镜、真实影像、非文字画面。

## 已在本机验证过的部分（2026-10-18）

1. 从 `file://` 打开后引擎完整初始化：主画布 1031×580 + 29 个 192×108 风格预览都渲染出来。
2. 界面是**有语义 id 的普通 DOM**（不是自绘 canvas UI），可直接驱动：
   `#lyrics`(textarea) · `#fileProject`(input[type=file]，收 `.json`) · `#fileLrc` · `#audioFile` · `#fontFile` · `#btnSave`(保存工程) · `#btnAE`(导出到 AE) · `#btnOmakase` / `#btnOmakaseBig`(一键随机) · `#btnShuffle`(随机编排) · `#btnPlay` · `#btnTap`(轻点同步) · `#btnClearLyrics` · `modeEasy` / `modePro` / `modeMobile`。
3. 实测跑通一轮：塞 4 行中文歌词 → 点 `#btnOmakase` → 状态变成「4 行 / 12 个镜头 · 一键随机：胭脂渐变 × 图形」。
4. 用 `URL.createObjectURL` 挂钩子 + 点 `#btnSave`，可以**不下载文件**就把工程 JSON 读出来（12,268 字节）。

## 还没验证的部分 —— 别当成能用

- **没有真的出过一支 MP4**。MP4 走 WebCodecs + mp4-muxer，需要**可见的浏览器窗口**；Qoder 内置浏览器在隐藏态既拒绝截图，也**不会完成下载**（文件永远停在 `.tmp`）。所以导出这一步要在桌面上的 Edge 里做，或由用户点保存。
- 没有验证 `#btnAE` 导出的 AE 工程能否进 After Effects。
- 没有验证载入音频后的节拍对齐。

## 工程 JSON 的 schema（34 个顶层键，实测抓自真实导出）

```
version=1  timingOrder=2  appVersion="0.10.1"  themeId=null
内容   title, artist, lyrics(原始文本，\n 分行), lang("auto"|"ja"|"zh-hans"|"zh-hant"|"ko"|"en")
外观   style, mood, colors{enabled,accentOn}, fonts{display}, userFonts[], keyBg("off"|"green"|"black")
开关   extra, wa(和/日式), horror, typo, kinetic, unify, typeset, centerDir("tb"), centerFree
输出   seed(int), aspect("16:9"|"9:16"|"4:3"|"3:4"|"1:1"|"4:5"|"21:9"), res(720|...4K), fps(24|30|60)
动效   fx{motion,glitch,chroma,decor,density,texture,flash,onTwos,koma,hud,bgSwitch,hideNo,hideTime}
分组   enabled{layout,enter,hold,exit,decor,treat,bg,cam,fx,trans}
时间   timing{bpm,offset,snap,tail,lineTimes,lineScale}
微调   overrides{}  locks{tech,params}
```

**关键性质：分镜结果不进 JSON。** 实测 12 个镜头自动编排之后 `overrides` 仍是 `{}` —— 镜头是由 `seed` + `style` + `mood` + `fx` + `enabled` 现算出来的。所以"可复现"等于"记住这几个字段"，而不是去手写 12 个镜头。反过来说，**不要试图用 JSON 直接指定镜头内容**；要变就换 `seed`，要锁住就填 `locks` / `overrides`。

**`enabled` 才是那 860 个部品的真开关矩阵**，这是本工具最值钱的接口。它是 10 个组，每组一张 `{部品id: true|false}` 表：`layout`（版面，最大的一组）、`enter`（入场）、`hold`（持续动作）、`exit`（出场）、`decor`（装饰件）、`treat`（文字质感：outline/extrude/halftone/hatch…）、`bg`（背景构成）、`cam`（镜头运动）、`fx`（转场特效）、`trans`（片段间转场）。id 前缀有含义：`hr*` = horror 包、`kn*` = kinetic 包、`ty*` = typo 包，其余是通用件。**要"少一点花活"就把对应组的开关关掉，而不是去找参数** —— 例如 `enabled.decor.glitchRects=false`、整组收 `cam`。想精确控制观感，就读一份真实导出的 `enabled`，按 id 点名改。

可选值（抓自 `src/`）：

- `style` 12 个（`src/11q_sets.js` 的 `STYLES`）：`noir crimson caution magenta paper hud mint specimen transit blueprint rouge mono`
- `mood`（`src/08b_omakase.js` 的 `MOODS`，每个 style 白名单一部分）：`glitch editorial graphic emotional calm pop horror`
- 完整取值与含义要回源码查，别猜；`08b_omakase.js` 是"一键随机"的实现（它给每个 mood 配的是 `fx` 各维度的**取值区间**，如 `glitch: {motion:[0.6,0.9], glitch:[0.75,1], …}`），也是理解风格×情绪怎么配的最佳入口。`fx` 里那些 0–1 的小数就是从这里来的。


## 怎么做

**A. 人主导（最稳，默认）**：打开 `zh-hans\index.html` → 贴歌词 → 按 `R` 或「一键随机」出几版 → 选一个 → 需要卡点就 `#audioFile` 载入曲子（会检测节拍）→ 导出。要叠进剪映就把 `keyBg` 设成 green/black 或导透明 PNG 序列。

**B. 我代跑（用 browser-use）**：id 都是语义的，`fill` / `click` 就够，不需要按像素。要读当前工程就挂钩子：

```js
const cap=[]; const orig=URL.createObjectURL;
URL.createObjectURL=b=>{cap.push(b); return orig.call(URL,b)};
document.getElementById('btnSave').click();
const json = await cap[0].text();   // 完整工程
```

要注入我生成的工程，用 `#fileProject` 这个真 `<input type=file>` 走 `upload_file`，**不要**去找"打开"按钮的像素位置。

**C. 生成工程 JSON 再导入**（可脚本化，适合批量出多版）：按上面的 schema 填 `lyrics / style / mood / seed / aspect / res / fps / keyBg`，写成 `.json`，用 B 的 `upload_file` 导入。批量变体就只换 `seed`。

## 硬限制

- **没有 URL / 参数注入入口**：`src/` 里 `location.hash`、`URLSearchParams`、`loadProject` 全为 0 命中，不能靠链接复现状态。
- **渲染只能在浏览器里**：`tools/export_ae_data.js` 名字像命令行，其实是**构建期**把风格包、字体、情绪、表达式权重导成 `ae/data.json` 给 AE 面板对齐用的，不是"歌词进、视频出"。
- 字体走 Google Fonts 按需拉取；离线时回退本机字体，效果会变。
- 商用自由（输出物版权归制作者），但歌词本身的权利归原著作权人。
