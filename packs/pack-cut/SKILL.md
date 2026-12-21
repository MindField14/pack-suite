---
name: pack-cut
description: 剪片包：Seedance 出素材 + 达芬奇 MCP 做时间线/字幕/调色/渲染 · 触发：剪片、剪辑、达芬奇、DaVinci Resolve、生成视频、文生视频、运镜、配音、字幕、导出
---

# 剪片包（Seedance 出素材 + 达芬奇 MCP 成片）

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。
6. **剪辑默认走达芬奇 MCP**。剪映只在两种情况下用：用户明确点名要剪映，或达芬奇连不上且用户同意降级。

## 一、先想清楚再写提示词

| 需求 | 命令 |
|---|---|
| 只有点子，要长成分镜 | `/seedance-interview`（快速版 `/seedance-interview-short`） |
| 写/改/译/压提示词 | `/seedance-prompt`（要短就 `/seedance-prompt-short`，30–100 字） |
| 长故事拆多段 | `/seedance-sequence`；从已生成片段续写 `/seedance-continuation` |
| 题材模板 | `/seedance-recipes`（产品广告/剧情/MV/风光/商用） |

## 二、镜头语言逐项调

运镜 `/seedance-camera` ｜ 打光 `/seedance-lighting` ｜ 动作 `/seedance-motion` ｜
特效 `/seedance-vfx` ｜ 角色一致 `/seedance-characters` ｜ 风格 `/seedance-style` ｜
音频口型音效 `/seedance-audio` ｜ 中英词表 `/seedance-vocab-zh` / `/seedance-vocab-en`

## 三、出问题时的定位顺序

1. 被拦/降质 → `/seedance-filter`（保住创意换说法）；涉名人品牌版权 → `/seedance-copyright`
2. 提示词太水 → `/seedance-antislop`
3. 成片糊/抖/跑题/音画不同步 → `/seedance-troubleshoot`
4. 跨平台接入与批量拼接 → `/seedance-pipeline`；总入口/各平台面 → `/seedance-2.0-main`
5. 多语言素材 → `/seedance-examples-ja` / `-ko` / `-zh`

## 四、落到达芬奇时间线（默认路径）

### 4.0 开跑前三项检查（缺一项都会白忙）

1. **达芬奇已装且版本 ≥ 18**：本机 21.1。
2. **开启外部脚本**：达芬奇 → Preferences → System → General → `External scripting using` 设为 **Local**（默认是 None，不改就连不上，MCP 会一直报未运行）。
3. **确认可连**：先调 `get_resolve_status`；返回 `running: false` 就调 `launch_resolve`（首次启动慢，工具超时 60s）。**不要在这之前就写剪辑脚本**。

### 4.1 建项目、导素材、建时间线

用 `run_script`（沙箱内，`resolve` 与 `project` 已注入）。**沙箱没有 `os`**，所以绝对路径必须由调用方在脚本里以字面量列表给出：

```python
FILES = [
    r"D:\work\shot_01.mp4",
    r"D:\work\shot_02.mp4",
]
pm = resolve.GetProjectManager()
project = pm.GetCurrentProject() or pm.CreateProject("cut_20261202")
pool = project.GetMediaPool()
items = pool.ImportMedia([{"FilePath": p} for p in FILES])
timeline = pool.CreateEmptyTimeline("main")
project.SetCurrentTimeline(timeline)
```

判据：`items` 数量 == 素材数量；`project.GetCurrentTimeline()` 非空。

### 4.2 追加片段到轨道（字段名是坑）

`AppendClipInfo` 的键是**小写开头**的 `mediaPoolItem`，不是 `MediaPoolItem`：

```python
pool.AppendToTimeline([{
    "mediaPoolItem": items[0],
    "startFrame": 0,        # 源入点
    "endFrame": 120,        # 源出点（不含）
    "trackIndex": 1,        # 视频轨
    "recordFrame": 0,       # 时间线落点
}])
```

- 视频/音频分流：`"mediaType": 1`（仅视频）/ `2`（仅音频）。
- 多轨：字幕/配音放 `trackIndex: 2` 及以上。
- 判据：`timeline.GetItemListInTrack("video", 1)` 数量与预期一致。

### 4.3 字幕

- 首选自动字幕：`timeline.CreateSubtitlesFromAudio()`（可能弹一次授权框，需在达芬奇界面点确认；脚本不能代替）。
- 已有 SRT：在达芬奇界面导入字幕轨；脚本侧只能读时间线状态确认存在。
- 字幕样式/断行参数：`resolve.SUBTITLE_CHARS_PER_LINE` 等常量，配合 `ProjectSettings` 的 `limitSubtitleCPL` 调整。
- 判据：`timeline.GetItemListInTrack("subtitle", 1)` 非空，抽样 3 条与音频对得上。

### 4.4 渲染出片

```python
job = project.AddRenderJob()          # 先把设置写好再 Add
project.StartRendering([job])
```

设置必须在 `AddRenderJob()` **之前**落：

```python
project.SetRenderSettings({
    "TargetDir": OUT_DIR,
    "CustomName": "final",
    "ExportVideo": True,
    "ExportAudio": True,
    "FormatWidth": 1920,
    "FormatHeight": 1080,
    "FrameRate": 25.0,
    "VideoQuality": "Best",
    "ExportSubtitle": True,
    "SubtitleFormat": "BurnIn",      # BurnIn / EmbeddedCaptions / SeparateFile
})
```

轮询：`project.IsRenderingInProgress()` 为 True 时等；完成后 `project.GetRenderJobStatus(job)` 看状态与百分比。不要 `StartRendering` 一返回就宣布完成。

### 4.5 验收（缺一不算完）

1. 输出文件存在且大小 > 0；
2. `ffprobe` 读时长/分辨率/帧率，与时间线一致（差 > 1 帧要查）；
3. 抽首/中/尾三帧截图，确认不是黑帧、字幕没被裁；
4. 音轨存在且不是静音（`ffprobe` 看 audio stream + 抽样音量）。

### 4.6 MCP 工具对照（14 个）

| 用途 | 工具 |
|---|---|
| 查状态 / 启动 | `get_resolve_status`、`launch_resolve` |
| 查 API | `get_scripting_api`、`search_scripting_api`、`get_scripting_docs`、`get_whats_new` |
| 执行脚本 | `run_script`（沙箱）、`run_script_unsafe`（需要文件/网络/子进程时） |
| LUT | `generate_lut`、`list_luts`、`delete_lut` |
| DCTL | `list_dctls`、`delete_dctl`、`update_dctl` |

**沙箱边界**：`run_script` 里没有 `os` / `sys` / `pathlib` / `shutil`。凡是读文件、写文件、调 ffmpeg，改用 `run_script_unsafe`，并保持脚本最小。

## 五、剪映（备选，不是默认）

`jianying-editor` 在技能库中，仅在以下情况用：
- 用户明确要求剪映；
- 达芬奇未装/连不上，且用户同意降级。

三条约束：① 剪辑脚本**不要写进技能目录**，放项目根目录或 `scripts/`；② 剪映专业版 v5.9+ 用 `draft_info.json`，按老 `draft_content.json` 读会失败；③ 不要与 `pack-manju` 的第 9 步同时写同一草稿。

## 六、本机限制（2026-12-02 更新，旧说法已作废）

- ~~ComfyUI 与本地大模型路线暂不可用~~ **已过时，别照抄**：本机 ComfyUI 本体 + MCP + Krea2 / MiniMax H3 / ACE-Step / IndexTTS-2 权重与节点均已实测在位。要从零 AI 生成画面，转 `/pack-manju` 或 `/comfy` 家族。
- **付费红线**：不调用任何云端付费 API（禁 `ATLASCLOUD_API_KEY`、`comfy cloud`、`api_*` 模板、`--allow-spend`）。
- **TouchDesigner 本机没装**：`/touchdesigner-mcp` 没有应用可连，依赖的 `nc` 也不在 PATH。
- 交付前若要 PPT/文档形态（提案、脚本、分镜表）走 `pack-office`（默认 WPS）；软著材料走 `pack-ruanzhu`。
- **画面不靠 AI 生、要代码画**（讲解动画、MG、文字 PV）⇒ `/pack-animation`；完整漫剧一条龙 ⇒ `/pack-manju`。

## 与相邻包的分工

| 你真正要的 | 去哪个包 |
|---|---|
| 已有素材，剪辑/字幕/调色/渲染 | 本包 `/pack-cut`（达芬奇 MCP） |
| AI 生成画面 + 配音 + 终检 + 发布 | `/pack-manju` |
| 代码逐帧渲染的讲解/MG/文字 PV | `/pack-animation` |
| 从一句需求到分镜/提示词细节 | 本包前三节（seedance 一族） |
