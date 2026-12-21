# Blender 视频路线规约（pack-manju 第 6 步四选一）

配 2026-12-07 改造。第 6 步"画面怎么动起来"由**作者选一条**，不是流程默认。
四条路线共用第 1–5 步（故事/剧本/分镜/音频/出图）和第 7–10 步（QC/终检/成片/发布），
只在第 6 步分叉。全程零付费、零云端 key。

## 四条路线怎么选（先读这张表，别默认）

| | A · ComfyUI 图生视频 | B · Blender 2.5D | C · Blender 纯 3D | D · Blender MCP 实时驱动 |
|---|---|---|---|---|
| 画面从哪来 | AI 首帧/参考帧 → H3 生成运动 | 已有 AI 静帧分层贴平面，相机+分层位移造运动 | 程序化几何从头建角色/场景 | 同 B 或 C，只是用 MCP 实时建/改 |
| 运动谁负责 | AI 模型（不可控） | Blender 相机关键帧+视差（确定性） | Blender 角色/相机关键帧（确定性） | Blender（同 B/C，确定性） |
| 怎么驱动 | 跑模板 | 写 spec + 批处理脚本 | 写 spec + 批处理脚本 | **MCP 工具实时操作活着的 Blender** |
| 角色漂移 | 高风险（通病） | **零**（同一张图） | **零**（同一个模型） | 零（同 B/C） |
| 出图资产复用 | 复用 | **完全复用**（第 5 步的成果直接用） | 不复用（只当参考图） | 同 B/C |
| 表情/口型 | AI 生成，不稳 | 做不到（平面不动） | 基础块，精细表情极费工 | 同 B/C |
| 大运镜/动作戏 | 不稳 | 中等（推拉摇移+视差） | **强**（随便转） | 强（同 C） |
| 迭代手感 | 重抽一次镜头 | 改 spec 重跑 | 改 spec 重跑 | **边看边改，不写 spec** |
| 画质天花板 | 高（有崩坏风险） | = 静帧画质 | 取决于建模/材质投入 | 同 B/C |
| 单镜耗时 | 分钟级+显存 | 秒级（Cycles CPU 实测） | 秒级（Cycles CPU 实测） | 交互分钟级（含调参） |
| 复现性 | job_id | spec 齐全即可 | spec 齐全即可 | **必须把交互参数落 shot.json** |
| 适合题材 | 氛围空镜、短镜头 | **文戏、对话、氛围**（推荐起步） | 动作戏、大运镜、系列化 | 镜头还在试、要反复调机位/材质 |
| 脚本/工具 | ComfyUI 模板（见 SKILL.md） | `scripts/blender_25d.py` | `scripts/blender_3d.py` | `mcp__blender__*`（见下路线 D） |

**决策规则**：
1. 现在的痛点是"图好、视频差" → 默认选 **B**。它保住已验证的 AI 出图，只换掉不可控的运动。
2. 题材是文戏/对话/氛围、角色要稳 → **B**。
3. 有动作戏、大运镜、角色要长期复用做系列 → **C**（接受建模投入）。
4. 只有无人物空镜、需要 AI 特有的质感 → **A**，仍走 H3 免费模板，红线不变。
5. 镜头还在试、想看着画面一点点调（机位/光/材质/关键帧），或不想写 spec → **D**。定稿后把参数落 `shot.json`，可随时切回 B/C 批处理。
6. B/C/D 都不需要 ComfyUI 本体在跑（只要第 5 步的静帧已出），A 需要。D 额外需要 Blender MCP bridge 在 9876 监听（见路线 D）。

作者选定后写进 `manju/route_decision.md`：`路线 / 题材理由 / 哪些镜头例外走别的路线 / 作者签名确认`。
**换路线等于换第 6 步整段产物**，已接受的镜头不因换路线重做，在清单里标注来源路线即可。

---

## 路线 B · Blender 2.5D 分层运镜

### 前提
第 5 步已产出**分层 PNG**：同一机位拆成背景层 / 中景层 / 人物层，各自透明底（RGBA）。
主角静帧 `refs/hero.png` 必须已确认 canonical——分层图里的人物必须和它同一张脸。

### 分层图从哪来（第 5 步的额外要求）
1. 用 `image_krea2_turbo_t2i` 出完整静帧（已有流程不变）。
2. 拆层二选一：
   - **抠图拆**：本地用 `rembg`（需装）或 `comfyui_controlnet_aux` 的 person segmentation 把人物抠成透明底；背景单独出一张无人物图。
   - **分层生**：分别出"纯背景"和"人物透明底"两张，人物用同一 identity LoRA 锚定。
3. 每层**同尺寸**（如 1080×1920），透明底存 PNG。层名统一 `BG` / `MID` / `HERO`。

### spec.json 字段
```json
{
  "workdir": "<项目>/manju/clips/sNN_25d",
  "out_mp4": "sNN.mp4",
  "fps": 12, "seconds": 3, "samples": 8,
  "width": 1080, "height": 1920,
  "layers": [
    {"name": "BG",   "file": "refs/sNN_bg.png",   "z": 0, "scale": 6.5},
    {"name": "MID",  "file": "refs/sNN_mid.png",  "z": 1, "scale": 5.5},
    {"name": "HERO", "file": "refs/sNN_hero.png", "z": 2, "scale": 5}
  ],
  "camera": {
    "type": "ORTHO",
    "loc_start": [0, 0, 8], "loc_end": [0.15, 0, 8],
    "target": [0, 0, 0],
    "ortho_scale_start": 5, "ortho_scale_end": 4.2
  },
  "animation": {
    "parallax": {
      "BG":   {"dx": 0, "dy": 0},
      "MID":  {"dx": 0.15, "dy": 0},
      "HERO": {"dx": 0.35, "dy": 0.05}
    }
  }
}
```

- `scale` = 平面**高度**（世界单位，对齐相机视野高度）。背景层要 ≥ 相机 ortho_scale 才能铺满。
- `z` 越大越靠近相机；俯视相机从 +Z 往下看，**顺序 BG < MID < HERO**。
- `ortho_scale_start → end` 做推近（end 小=推近）；`loc_start → end` 做平移。
- `parallax` 是各层起止帧的位移（世界单位），近层动得多=视差。BG 一般不动。
- 运镜就是"推拉摇移"：推近改 ortho_scale，平移改 loc，视差改 parallax。**不需要相机旋转**（旋转会在俯视时退化，脚本已固定正对）。

### 跑法
```bash
BLENDER="/d/Program Files/Blender Foundation/Blender 5.3/blender.exe"
SK="$HOME/.workbuddy/skills/pack-manju/scripts"
"$BLENDER" -b --factory-startup --python "$SK/blender_25d.py" -- --self-test
"$BLENDER" -b --factory-startup --python "$SK/blender_25d.py" -- --spec <项目>/manju/clips/sNN_25d/shot.json
```
- `-b` 后台无 GUI，沙箱无 GPU 也能跑（Cycles CPU）。
- 自测造三张测试分层图，零外部依赖，产出 `selftest_25d.mp4`。
- 真实跑完在 `workdir/frames/` 留序列帧、`workdir/out_mp4` 出 mp4。

### 闸门（进 QC 前必过）
- 三层都在、都是 RGBA、同尺寸；人物层和 `character_bible.md` 的 Identity anchor 一致；
- 首帧/末帧抽出来目检：背景铺满无黑边、人物正立、层次对；
- 视差量合理（近层位移 < 平面宽度的 1/4，否则露边）；
- 时长按 beat 累加；尾帧可导出给下一镜（复用 `extract_last_frame.py`）。

### 边界（诚实说清）
- **平面不动**：人物不会眨眼、转身、走路，只能靠分层位移和相机运镜制造"活起来"的错觉。文戏/氛围够用，动作戏不行。
- 表情是静帧里定的，无法中途变化。要变表情 → 换一张分层图，做切镜，不要硬推。
- 口型对不上：台词镜头用字幕或侧脸/远景，别给正脸特写配长台词。

---

## 路线 C · Blender 纯 3D 程序化角色

### 前提
接受"角色要从零建"：第 5 步的 AI 静帧**只当造型参考**，不做纹理贴图进去。
角色是程序化几何（球头+拉伸球身+圆柱四肢+眼睛），扁平卡通材质，零漂移。

### 适合 / 不适合
- ✅ 系列化、角色长期复用、动作戏、大运镜、需要角色转身/走动/跳。
- ❌ 精细表情、口型、复杂服装、写实画风——这些是纯 3D 最费工的活，本脚本只给基础块。
- 画风会和 Krea2 漫画感不同（是 3D 卡通），选之前先做单镜样片给作者看。

### spec.json 字段
```json
{
  "workdir": "<项目>/manju/clips/sNN_3d",
  "out_mp4": "sNN.mp4",
  "fps": 12, "seconds": 3, "samples": 12,
  "width": 1080, "height": 1920,
  "background": [0.12, 0.14, 0.2],
  "ground": true, "ground_color": [0.3, 0.32, 0.38],
  "characters": [
    {
      "name": "Hero", "root": [0, 0, 0],
      "color": [0.9, 0.6, 0.3],
      "moves": [
        {"frame": 1,  "delta": [0, 0, 0]},
        {"frame": 18, "delta": [0.6, 0, 0], "rot_z": 0.5},
        {"frame": 36, "delta": [1.2, 0, 0.2], "rot_z": 1.0}
      ]
    }
  ],
  "camera": {
    "type": "PERSP",
    "loc_start": [0, -7, 2.5], "loc_end": [0.5, -5.5, 2.5],
    "target": [0, 0, 1.2]
  },
  "key_light": [4, -4, 8], "key_energy": 1200
}
```

- `characters[].root` 是角色初始位置，`color` 是扁平材质色。
- `moves` 是关键帧：`frame` 帧号、`delta` 相对初始位置的位移、`rot_z` 绕 Z 旋转（转身）。角色各部件一起动，像简单绑定。
- `camera.type` 支持 `PERSP`（透视）和 `ORTHO`（正交，配 `ortho_scale_start/end`）。
- `background`/`ground_color` 是 RGB 0–1 列表；`key_light`/`key_energy` 调主光。

### 跑法
```bash
"$BLENDER" -b --factory-startup --python "$SK/blender_3d.py" -- --self-test
"$BLENDER" -b --factory-startup --python "$SK/blender_3d.py" -- --spec <项目>/manju/clips/sNN_3d/shot.json
```
自测产出一个走动+转身的卡通角色 `selftest_3d.mp4`。

### 闸门（进 QC 前必过）
- 角色在每镜能认出（同一 `name`+`color` 就是同一角色，跨镜别改）；
- 动作关键帧和分镜 beat 对得上；相机运镜符合 `2d-anime-grammar.md` 的 hold/burst 节奏（**禁 lens/bokeh/景深机身词**，这是 2D 漫剧语法，3D 也遵守）；
- 首/中/尾帧目检：角色完整无穿模、地面与背景干净、无死黑；
- 跨镜复用同一角色配置，写进 `refs/character_bible.md` 的 3D 版（几何参数+材质色+moves 默认值）。

### 扩展（脚本没做的，别硬塞）
- 精细表情/口型：本脚本不做。要做的話是另一量级（shape key / 骨骼 / 口型库），当新任务立项，不在此 pack 内硬塞。
- 多角色：往 `characters` 数组加对象即可，各自 root 错开。
- 导入真 3D 模型（glTF/FBX）替代程序化几何：可在脚本里加 `bpy.ops.import_scene.gltf`，属于进阶，作者自行扩展。

---

## 路线 D · Blender MCP 实时驱动

### D 到底是什么（先摆正定位）
D **不是新画风**，是"换一种手去操作 Blender"。画面还是 B（2.5D 分层）或 C（纯 3D）那一套，
区别是：B/C 写一份 `shot.json` 丢给后台脚本跑；D 是**保持一个活着的 Blender 会话**，
WorkBuddy 通过 MCP 工具直接往会话里发 Python、读场景结构、出图、看结果，边看边改。

| 对比 | B/C 批处理 | D 实时驱动 |
|---|---|---|
| 改一个机位 | 改 spec → 重跑脚本 | `execute_blender_code` 改 `cam.location` → 立刻 `render_viewport_to_path` 看 |
| 看场景有什么 | 读脚本 | `get_objects_summary` 直接返回层级 |
| 调材质/光 | 改 spec 数值 | 代码里改 `mat.diffuse_color` / `light.energy`，即时渲染 |
| 产出 | `shot.json` 天然可复现 | **必须手动把最终参数落 `shot.json`**，否则换台机器/重开会话就丢 |

**所以 D 的正确用法**：用它"试"和"调"，定稿后立刻把参数固化成和 B/C 同结构的 `shot.json`；
复现、批量、交接仍交给 B/C 脚本。D 与 B/C 是同一产物的两种驱动方式，不是四选一里互斥的画风。

### 启动 bridge（2026-12-07 本机实测可用）
本机已装 Blender Lab 官方 MCP 插件（`bl_ext.user_default.mcp`，已在 userpref 启用），
MCP server 端是 `C:\Users\<user>\.local\bin\uv.exe --directory <tools>\blender_mcp\mcp run blender-mcp`，
走 stdio；插件侧在 Blender 内开 socket 监听 `localhost:9876`。

```bash
# 1) 后台常驻起 Blender + bridge（--online-mode 必须有，插件要求 online access 才起 server）
"D:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --online-mode --command blender_mcp
# 输出：MCP server started on localhost:9876, press Ctrl+C to exit.

# 2) 确认监听
netstat -ano | findstr 9876     # 应有 127.0.0.1:9876 LISTENING

# 3) 确认 MCP 工具能打到 Blender
#    WorkBuddy 里调 mcp__blender__get_objects_summary，能返回场景对象即通
```

- **没 9876 就没 D**：`execute_blender_code` 会报 `Cannot connect to Blender at localhost:9876`。先起 bridge 再谈别的。
- **GUI 路线也可以**：在 Blender 界面里 Preferences → 扩展 → MCP 插件开 Auto Start，打开 Blender 就自动监听，能额外用 `get_screenshot_of_window_as_image` 截图看视口。后台模式（`--command`）省资源、无 GUI 依赖，本包默认推荐后台。
- **`*_for_cli` 备用工具**（如 `get_blendfile_summary_datablocks_for_cli`）不连 9876，直接开后台 Blender 读文件，但需 env `BLENDER_PATH` 指向 `blender.exe`；本机已写进 `~/.workbuddy/mcp.json` 的 `blender.env`，**重启 WorkBuddy 后生效**。

### 常用工具（D 路线够用的一组）
| 工具 | 用来干嘛 | 实测 |
|---|---|---|
| `mcp__blender__execute_blender_code` | 核心：发任意 bpy 代码；把结果赋给 `result` 字典返回 | ✓ 建立方体+相机+渲染出 PNG（45 KB） |
| `mcp__blender__get_objects_summary` | 读场景集合/对象层级、选中/可见状态 | ✓ 返回对象名、类型、父级 |
| `mcp__blender__get_blendfile_summary_datablocks` | 数据块统计、当前场景/引擎/工作区 | ✓ 38 IDs、BLENDER_EEVEE |
| `mcp__blender__render_viewport_to_path` | 按当前设置出图 | ⚠️ **只取文件名**，写到 `bpy.app.tempdir/blender_mcp/`（返回真实路径），**不能指定目录** |
| `mcp__blender__render_thumbnail_to_path` | 临时降质出小图预览 | ⚠️ 同上，只取文件名写到临时目录 |
| `mcp__blender__get_screenshot_of_window_as_image` | 截 Blender 窗口（GUI 模式） | 需 GUI，后台模式不可用 |
| `mcp__blender__jump_to_view3d_object_by_name` | 视口聚焦对象（GUI 模式） | 需 GUI |
| `mcp__blender__get_python_api_docs` / `search_api_docs` | 查 Blender 5.3 API / 手册 | 可用 |

`execute_blender_code` 的代码约定：在 Blender 的 Python 环境跑，完整 `bpy` 访问；
要拿回数据就 `result = {"key": value}`（必须 JSON 可序列化，别把 Blender 对象直接塞进去）；
本地路径用正斜杠 `<项目目录>/...`。报错会带完整 traceback 回来，照着改即可。

> **产物路径陷阱（实测）**：`render_viewport_to_path` / `render_thumbnail_to_path` 的 `output_path`
> 参数**只取 basename**，强制写到 `bpy.app.tempdir/blender_mcp/`（工具源码 `os.path.join(bpy.app.tempdir, "blender_mcp", os.path.basename(...))`）。
> 想把 mp4 序列帧写进 `clips/sNN_mcp/frames/`，**必须用 `execute_blender_code` 自己设**
> `scene.render.filepath = "E:/.../frames/"` + `bpy.ops.render.render(animation=True)`，
> 或渲染后 `shutil.copy` 到目标目录。实测 `render.png` 走 `execute_blender_code` 自带 `write_still=True`
> 成功写到 `<项目目录>/skill/.mcp_probe/render.png`（45 KB），绝对路径可写。

### 一镜的工作流（D 路线）
1. **确认 bridge**：9876 LISTENING + `get_objects_summary` 返回 → 没通先修。
2. **建场景**：`execute_blender_code` 发一段 bpy —— 走 B 就把分层 PNG 贴平面（逻辑抄 `blender_25d.py`），走 C 就程序化建角色（抄 `blender_3d.py`）。也可直接复用两个脚本里的函数，先 `exec(open(...).read())` 载入。
3. **看一眼**：`execute_blender_code` 降 samples/分辨率后 `bpy.ops.render.render(write_still=True)` 出小图（或用 `render_thumbnail_to_path` 出图后到它返回的 `bpy.app.tempdir/blender_mcp/` 路径去读）→ 目检机位/光/层次 → 不满意就改一个变量重渲（沿用第 7 步"只改一个变量"纪律）。
4. **打关键帧**：代码里设 `cam.location`/`obj.location` 后 `keyframe_insert`，或 `scene.frame_set(f)` 循环改值。
5. **出序列帧**：`execute_blender_code` 里设 `scene.render.filepath = "E:/.../clips/sNN_mcp/frames/"` + `bpy.ops.render.render(animation=True)` 写到目标目录（**别用 `render_*_to_path` 工具，它只取文件名写到 Blender 临时目录**）。
6. **合成 mp4**：ffmpeg 把序列帧合成 `clips/sNN.mp4`（命令见两个脚本尾部）。
7. **落 spec（D 独有、不可省）**：把机位 start/end、材质色、光、关键帧、samples、帧数写成 `clips/sNN_mcp/shot.json`，结构照抄 B/C 的 spec。落了这一步，D 才算能复现、能交接。
8. **尾帧衔接**：`extract_last_frame.py` 抽最后一帧给下一镜。

### 闸门（进 QC 前必过）
- bridge 全程在线；每步渲染前 `get_objects_summary` 确认场景状态符合预期；
- 首/中/尾帧目检：无死黑、无穿模、运动符合分镜 beat；2D 漫剧语法照守（禁 lens/bokeh/景深机身词）；
- **`shot.json` 已落盘且与画面一致**（D 的硬闸门——没落 spec 不许进 QC）；
- 跨镜同角色用同一建模参数，写进 `character_bible.md` 的 3D 版；
- 尾帧可导出、时长按 beat 累加。

### 边界（诚实说清）
- **后台模式不支持 deferred 返回**：`execute_blender_code` 里别用 `check_is_finished` 异步，所有请求要同步跑完。
- **后台模式无 GUI 截图**：`get_screenshot_*` / `jump_to_*` 要开 GUI 版 Blender 才可用；后台靠 `render_*_to_path` + 读图代替。
- **会话即状态**：关掉 Blender 或 bridge 断了，未落 `shot.json` 的改动全丢。D 必须"边调边落盘"。
- **不省建模/材质投入**：D 只是驱动方式，C 的精细表情/口型费工问题照样存在。
- **零付费零云端不变**：D 全程本地 bpy + Cycles/EEVEE CPU，无 key、无 credit。

---

## 四路线共用的收尾（第 7–10 步不变）
所有路线产出的 `clips/sNN.mp4` 都回到原流程：LOG/job_ids（Blender 路线记 spec 路径+渲染参数，不记 prompt_id）、
ffmpeg trim/retime、video_doctor、独立终检、剪映/达芬奇成片、发布闸门。
Blender 路线**没有 ComfyUI job_id**，`LOG.md` 里写清 `路线B/C/D + spec路径 + 帧数 + samples` 即可。
发布仍保留"含AI生成内容"声明（B/D 用了 AI 静帧；C/D 角色是程序生成，若场景参考了 AI 图也要声明）。
