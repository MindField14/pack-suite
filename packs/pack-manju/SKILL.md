---
name: pack-manju
description: 漫剧一条龙（纯本地版）：情绪故事核→导演简报→剧本→分镜→角色手册→主角定妆→ComfyUI 出图→视频四选一（ComfyUI 图生视频／Blender 2.5D 分层运镜／Blender 纯 3D 建模渲染／Blender MCP 实时驱动）→本地配音→独立终检→剪映时间线→发布 · 触发：漫剧、动态漫、条漫、漫画改视频、漫画视频化、用 ComfyUI 做漫剧、AI 漫剧、漫剧分镜、漫剧配音、角色一致性、Blender 做漫剧、3D 漫剧、动态漫运镜、Blender MCP 做视频
---

# 漫剧包（纯本地零付费版：Seedance 叙事方法 + ComfyUI 本地出图 + 视频四路线 + 剪映成片）

## 视频路线四选一（2026-12-07 加，作者定，不默认）

第 6 步"画面怎么动起来"由作者按题材选一条，四条共用第 1–5、7–10 步：

| 路线 | 画面怎么动 | 适合 | 脚本 / 驱动 |
|---|---|---|---|
| **A · ComfyUI 图生视频** | AI 首帧/参考帧 → H3 生成运动 | 无人物空镜、要 AI 特有质感 | 免费模板（下方） |
| **B · Blender 2.5D 分层运镜** | 已有 AI 静帧分层贴平面，相机关键帧+视差 | **文戏/对话/氛围，图好视频差的默认解** | `scripts/blender_25d.py`（批处理） |
| **C · Blender 纯 3D 建模渲染** | 程序化几何建角色/场景，角色+相机关键帧 | 动作戏、大运镜、系列化长期复用 | `scripts/blender_3d.py`（批处理） |
| **D · Blender MCP 实时驱动** | 通过 MCP 工具直接操作活着的 Blender 会话，边看边调 | 镜头还在试、要反复改机位/材质/关键帧、不想写 JSON spec | `mcp__blender__*` 工具（交互） |

- **默认建议 B**：你观察到"图好、视频差"的根因是 AI 图生视频的失败几乎都在运动上，静帧没问题。B 保住已验证的 AI 出图，只把运动换成 Blender 可控运镜，零角色漂移。
- **选 C 的代价**：角色从零建（2D 资产只当参考），画风变成 3D 卡通，精细表情/口型极费工——脚本只给基础块。接受这些再选。
- **D 不是新画风，是新驱动方式**：D 实现的是 B（2.5D 分层）或 C（纯 3D）的画面，区别是"实时操作 Blender 看一眼改一眼"代替"写 spec 批处理"。代价是每镜必须把最终参数落盘才能复现。9876 bridge 实测已打通（见下方开跑前必查）。
- 作者定完写 `manju/route_decision.md`（路线/理由/例外镜头/确认）。**完整对比与 spec 字段见 `references/blender-routes.md`，选 B/C/D 前必读。**
- B/C/D 不需要 ComfyUI 本体在跑（只要第 5 步静帧已出）；A 需要，且红线不变。

## 与相邻包的分工（2026-12-02）

| 你要的 | 去哪 |
|---|---|
| 完整漫剧（故事→分镜→本地出图/视频→配音→终检→发布） | **本包** |
| 已有素材，只做时间线/字幕/导出 | `/pack-cut`（默认达芬奇 MCP，剪映仅备选） |
| 代码逐帧渲染的讲解动画/MG/文字 PV | `/pack-animation` |
| 写网文短/长篇、拆文、去 AI 味（纯文本） | `/pack-writing` |
| Word/Excel/PPT/PDF 办公文档（默认 WPS） | `/pack-office` |

## 本包的花钱红线（先读，不可越界）

**本包从头到尾不调用任何付费 API、不需要任何云端 key、不花一分钱。**

| 禁止 | 具体是什么 | 本机替代（已验证在位） |
|---|---|---|
| `ATLASCLOUD_API_KEY` / `api.atlascloud.ai` | `atlas_seedance_generate.py` 固定走这家付费网关 | 本地 MiniMax H3 / Krea2 权重，见下 |
| `comfy cloud` / `--where cloud` / `comfy cloud login` | Comfy Cloud 订阅额度 | `--where local`（默认），`comfy model download` 下开源权重也免费 |
| `comfy generate` | partner nodes（Flux / Ideogram / DALL·E / Recraft / Reve）按次收费 | 本地模板 `image_krea2_turbo_t2i` 等 |
| `run_template --allow-spend` / `confirm_spend=True` | 花钱闸门被显式打开 | 一律不开；模板只选 `api: false` |
| `api_*` 前缀模板（如 `api_minimax_h3_t2v`） | 同一标题的付费孪生，走云端扣 credits | 用免费的 `video_minimax_h3_t2v` 兄弟模板 |
| 即梦 / 火山 Ark / fal / doubao 等任何云端生图生视频 CLI | 需账号、登录、额度 | 本机 PATH 上本来也没有，不要去装 |
| `seedance-pipeline` 的云端混合路线 | 平台选型 + 批量接入云端 | **本包不调用**；seedance 家族只取零 key 的方法层 |

**遇到某个环节"本地做不了"时的唯一正确动作**：停下，说清缺什么、有哪几条本地路可走，让我选。**不许**顺手改走云端、"先生成个样子看看"、或拿 key 缺失当理由跳过。

不需要为"花钱"再来找我授权——本包不花钱。仍需我拍板的只有三种：**对外发布**、**两条本地路都合理要选一条**、**需要下载大权重占磁盘**。另有硬门槛：主角定妆静帧和配音音色必须先给我看/先听。

## 开跑前必查（不满足就停，先报缺什么）

| 检查项 | 判据 | 不满足时 |
|---|---|---|
| ComfyUI 本体 | `Get-NetTCPConnection -LocalPort 8188 -State Listen` 有监听 | 用 `E:\ComfyUI TE模式启动器 v7.2.0\ComfyUI_TE模式启动器.exe` 或 `comfy launch` 起本体；MCP 代理进程在跑**不等于**本体在跑 |
| 模板确为免费 | 每条模板 `tags` 里**没有** `API`，且 `api == false` | 换同名 `video_*` / `image_*` / `audio_*` 兄弟模板；`api_*` 一律拒用 |
| 生图权重 | `models/checkpoints/Krea2/Krea2-TurboNSWAIO_v10_fp8.safetensors` 在（17 GB） | 本机**已有**；真实盘点见下 |
| 视频权重 | `models/diffusion_models/Minimax_H3/` 有 `minimax_h3_fl2va_pruned_int8_convrot.safetensors` 等 | 本机**已有** 3 个共 59 GB |
| 音乐权重 | `models/diffusion_models/acestep/` 有 `acestep_v1.5_xl_turbo_bf16.safetensors` | 本机**已有** 3 个共 28 GB |
| 配音权重 | `models/IndexTTS-2/` 有 bigvgan / qwen0.6bemo4 / semantic_codec / w2v-bert-2.0 | 本机**已有**；或用 `edge_tts`（已装，系统 TTS，零 key） |
| MCP 链路（A 路线） | ComfyUI MCP 的 `discover` / `search_templates` 能返回 | 不通就查当前客户端的 MCP 配置与信任状态 |
| Blender MCP bridge（D 路线） | `netstat -ano \| findstr 9876` 有 LISTENING；`mcp__blender__get_objects_summary` 能返回场景 | 没起就跑 `"D:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --online-mode --command blender_mcp`（插件已启用，后台常驻）；详见 `references/blender-routes.md` 路线 D |
| ffmpeg / ffprobe | `ffmpeg -version` 可用 | 本机 8.1.2 在 PATH ✓ |
| Blender（B/C/D 路线） | `blender.exe --version` 可用；路线 B 还需第 5 步的分层 PNG 已出 | 本机 `D:\Program Files\Blender Foundation\Blender 5.3\blender.exe` ✓，Cycles CPU 后台渲染实测可跑；**B/C/D 不需要 ComfyUI 本体在跑** |
| story-* 脚本的 node | 脚本里写死的 `...\hermes\tools\node-26.7.0-win32-x64\node.exe` **本机不存在** | 改用 PATH 上的 `node`，别照脚本原文跑 |

## 本机真实资源（作者环境实测；路径按你的安装位置替换）

`comfy model list` + 直接扫 `models/` 全部子目录的结果：

| 用途 | 权重（路径相对 `E:\ComfyUI_windows_portable-G313\ComfyUI\models\`） | 数量/体量 |
|---|---|---|
| 主力生图 checkpoint | `checkpoints/Krea2/Krea2-TurboNSWAIO_v10_fp8.safetensors` | 17 GB |
| 生图扩散模型 | `diffusion_models/Krea2/`（fp8 / int8 / GGUF Q4，含 `krea2_turbo_GGUF_Q4.gguf`） | 22 个 / 246 GB |
| 漫画风格 LoRA | `loras/Krea2-风格/Krea2-漫画白鲸记风格_NSW.safetensors`、`softwatercolor`、`neondrip` 等 | 28 个 / 8.9 GB |
| **角色一致 LoRA** | `loras/Krea2-功能/Krea2-四视图QuadView_krea2_v1.safetensors`、`Krea2-编辑identity_edit_v1_2.safetensors` | 16 个 / 3.9 GB |
| 姿态 / 检测 | `detection/vitpose-l-wholebody.onnx`、`yolo/face_yolov8*.pt`、`hand_yolov8*.pt`、`person_yolov8*-seg.pt` | 齐全 |
| VAE / CLIP | `vae/krea2RealVae_v10.safetensors`、`clip/clip_l.safetensors`、`clip_vision/`、`style_models/flux1-redux-dev.safetensors` | 齐 |
| **图生视频 / 参考生视频** | `diffusion_models/Minimax_H3/`（`minimax_h3_i2v` 用 fl2va、`r2v` 用 ref2va、GGUF Q4）、`vae/minimax_h3_video_vae_fp16.safetensors`、`text_encoders/qwen3vl_32b_minimax_h3-Q4_K_M.gguf` | 3 个模型 59 GB + 配套 |
| H3 加速 LoRA | `loras/minimax_h3/minimax_h3_fl2v_lightx2v_turbo_4step_v0.1_comfy.safetensors` | 4 步 turbo |
| BGM / 音效 | `diffusion_models/acestep/`（turbo/sft/base）、`vae/ace_1.5_vae.safetensors`、`text_encoders/qwen_0.6b_ace15.safetensors` | 3 个 / 28 GB |
| **本地配音** | `models/IndexTTS-2/`（bigvgan、qwen0.6bemo4-merge、semantic_codec、w2v-bert-2.0、campplus） | 约 10 GB |
| 超分 | `SEEDVR2/seedvr2_ema_3b_fp8_e4m3fn.safetensors`、7B int8、`upscale_models/4x-UltraSharpV2.safetensors` | 齐 |
| 辅助 | `LLM/Qwen3.5-4B-Q4_K_M.gguf`、`embeddings/` 大量负面嵌入 | 齐 |

**对应自定义节点已装**：`TE-Speed-MiniMaxH3`（H3 视频）、`comfyui-krea2edit-main` + `ComfyUI-ConditioningKrea2Rebalance`（Krea2）、`ComfyUI-Easy-IndexTTS2`（配音）、`ComfyUI-qwenmultiangle`（多角度一致）、`ComfyUI_IPAdapter_plus`、`comfyui_controlnet_aux`、`ComfyUI-LTXVideo`、`ComfyUI-WanVideoWrapper`、`ComfyUI-SeedVR2_VideoUpscaler`、`ComfyUI-VideoHelperSuite`、`ComfyUI-GGUF`、`ComfyUI-MMAudio`。

**仍缺**（碰到就停）：`controlnet/` 目录空（但有 detection + qwenmultiangle + 姿态节点可替代）；原生 Wan 2.1 扩散权重没有（只有 `vae/wan_2.1_vae.safetensors`），所以 `templates-wan2_1_infinitetalk_music` 口型模板跑不了，口型走 LTX 或 H3 原生带音频；`cli-hub`、`pyJianYingDraft`、`librosa`、`go`、`jq` 未装；JianyingPro 与 `bili` CLI 已装。

## 步骤（按顺序，每步做完给一句结论再走下一步）

| # | 用哪个技能 | 产出 | 完成判据 |
|---|---|---|---|
| 1 | `/story-short-write` + `/seedance-interview` + `/seedance-copyright` + `/comfy-director` | `story_core.md`（含导演简报）、`rights_map.md`、`screenplay.md` | 先定**目标情绪**和**一个反转**；`seedance-interview` 零轮提问先给 2–3 句 mini-treatment + 取舍假设 + 导演语言制作简报（加载 `seedance-2.0-main/references/directors-read.md` 十字段）；素材权属确认写进 `rights_map.md`；再过 comfy-director 因果检验+陌生人检验。**剧本先交付给我看，再碰管线** |
| 2 | `/story-deslop` + `/seedance-antislop`（可选 `/story-review`） | 定稿 `screenplay.md` | 前者清解释腔，后者清提示词里掩盖未决决策的空话；每句不推剧情/不铺垫反转/不推高情绪就删 |
| 3 | `/comfy-director` + `/seedance-sequence` + `video-creation` storyboard 字段 + `shot_table_check.py` | `shotlist.md`：scene map + sequence map + clip 01 contract | 每镜卡片含 `clip_id / scene_id / parent_clip_id / narrative_job / continuity_locks / allowed_changes / arc_position / status`，补 audio arc + timing map；**场景边界就是合法剪辑点**，连续输出链上限默认 2、硬顶 3；脚本扫过无缺字段（`--text` 收**文件路径**） |
| 4 | `/seedance-audio` + `/comfy` 本地 `audio_ace_step1_5_xl_turbo` + `/jianying-editor` TTS 子集或 `ComfyUI-Easy-IndexTTS2` | `audio/sound_layers.md`、`audio/vo_*.wav`、`audio/bgm.wav`、`audio/cue_*.wav` | 每镜按 `Dialogue / Sound / SFX / Music / Silence` 写 sound layer；BGM 由 **ACE-Step 本地生成**（不再只产规范）；**音色先出几条候选让我听**；一条短片只用一个说话人；H3 可原生带音频，但口型不保证，台词镜头以实际 wav 为准 |
| 5 | `/comfy` + `/comfy-relay` + `/seedance-characters` + `seedance-style/2d-anime-grammar.md` | `refs/hero.png`、`refs/character_bible.md`；走 B 时另出 `refs/sNN_{bg,mid,hero}.png` 分层图 | **先出静帧给我看，确认后才设为 canonical identity**；用 `image_krea2_turbo_t2i` 或 `image_minimax_h3_image_t2i` + 漫画风格 LoRA；多角度用 `Krea2-四视图QuadView` LoRA 或 `ComfyUI-qwenmultiangle`；角色卡写全 `Tag / Identity anchor / Position / Action / Expression / Constraint`；**2D 漫剧禁 lens/bokeh/景深/机身词汇**。**走路线 B 时额外拆分层 PNG**（背景/中景/人物各自透明底、同尺寸，见 `references/blender-routes.md`）；走 C 时静帧只当造型参考 |
| 6 | **作者四选一**：A `/comfy`+`video-shotcraft`+`/seedance-prompt`+`/seedance-continuation`；B `scripts/blender_25d.py`；C `scripts/blender_3d.py`；D `mcp__blender__*`（均配 `extract_last_frame.py` 做尾帧衔接） | `keyframes/sNN_*.png`、`clips/sNN.mp4`；B/C/D 另出 `clips/sNN_*/shot.json` + `frames/` | **先按开头表选 A/B/C/D 并写 `route_decision.md`**。**A**：免费 `video_minimax_h3_i2v`/`r2v`/`i2v_continuation`/`video_pika_h3_flex_fl2va`，`@Image1` 换节点输入，续镜基于已接受尾帧，每次 `fetch_template` 后 `local_check`。**B**：分层 PNG + 相机关键帧 + 视差，`blender -b --python blender_25d.py -- --spec shot.json`，先跑 `--self-test`。**C**：程序化角色 + moves 关键帧，`blender_3d.py` 同法。**D**：先确认 9876 bridge 在跑，全程用 `execute_blender_code` 建场景/设关键帧/出图（`get_objects_summary` 读结构），边看边调，最后把机位/材质/关键帧落 `shot.json` 供复现；⚠️ `render_*_to_path` 工具只取文件名写到 Blender 临时目录，产物必须走 `execute_blender_code` 自设 render.filepath。B/C/D 用 Cycles CPU，无 GPU 可跑；四路线尾帧都用 `extract_last_frame.py` 抽给下一镜 |
| 7 | `/comfy` + `/comfy-debug` + `/seedance-troubleshoot`（贯穿） | `LOG.md`、`job_ids.txt`、`qc/QC_LOG.md` | 提交时追加 `<job名> <prompt_id>`，重投另起新行；出问题**先诊断再改**（模式不匹配/参考冲突/动作过载/缺保留约束），只改一个变量；诊断不等于授权再生成；显存不够换 GGUF Q4 或降分辨率，不换云端 |
| 8 | ffmpeg + `video-creation/video_doctor.py` + `video-shotcraft/final-review` + `moderation_prescreen.py` + 本地 SeedVR2 | `final/`、`qc/FINAL_REVIEW.md`、`qc/doctor/` | 精确 trim/retime；`volumedetect` 无死音/被埋台词，约 -14 LUFS；**派独立 subagent 终检**（干净上下文）、带帧号证据；位图放大 >2.45x 先用本地 SeedVR2 超分 |
| 9 | `video-shotcraft/jianying-export` **或** `/jianying-editor` | 剪映草稿 + 交付 mp4 | `jianying-editor` 已在技能库中（2026-12-02 复查），可直接 `/jianying-editor` 做字幕/配音/导出。两条路**二选一，不要同时写同一草稿**：导出可编辑草稿（`pyJianYingDraft` 未装 → 先跑 `smoke_test.py`）；或用 App 的 `add_narrated_subtitles` / `import_srt`；都不行就手工，专业版 v5.9+ 用 `draft_info.json` |
| 10 | `/bili-cli` + `/seedance-copyright` 复核 | 投稿 + 数据回流 | **发布前先找我授权**（唯一必须授权的动作）；默认保留"含AI生成内容"声明；复核角色/画风来源与 `rights_map.md` 一致；`bili video danmaku --peaks` 反哺下一部选题 |

**第 5 步不能跳过**：先看主角静帧再批量出图，是本地流程里最省显存时间的闸门——定妆被否再批量生成等于全部重做。配音同理，先听音色再烘进口型镜头。

## 免费模板选型（全部 `api: false`，2026-11-28 实测查得到）

流程固定：先 `search_templates(query=..., exclude_api=true)` → `get_template` → `fetch_template` → **`local_check`（强制，需本体在跑）** → 才 `run_workflow`。

| 环节 | 模板名（免费） | 本机配套 |
|---|---|---|
| 生图定妆 / 关键帧 | `image_krea2_turbo_t2i`、`image_krea2_turbo_t2i_int8`、`image_krea2_turbo_int8_image_style_reference` | Krea2 checkpoint + diffusion_models + 漫画 LoRA |
| 生图（H3 路线） | `image_minimax_h3_image_t2i`、`image_p_h3_t2i` | H3 权重 + Qwen3VL text encoder |
| 图像编辑 / 角色替换 | `image_minimax_h3_image_edit`、`image_minimax_h3_image_character_swap`、`image_p_h3_image_edit` | 换脸保身份、改服装不改人 |
| 首帧 → 视频 | `video_minimax_h3_i2v`、`video_minimax_h3_i2v_continuation`、`video_fastvideo_fasth3_i2v` | fl2va 权重 + 4-step LoRA |
| 参考图 → 视频（漫剧主力） | `video_minimax_h3_r2v`、`video_minimax_h3_multiframe_reference`、`video_pika_h3_flex_ref2va` | ref2va 权重；多图锚定身份 |
| 首尾帧衔接 | `video_pika_h3_flex_fl2va` | Pika H3 Flex LoRA |
| 姿态驱动 | `video_minimax_h3_fun_controlnet_union` | vitpose + controlnet 节点 |
| 口型 | `video_ltx2_3_ia2v`、`templates-wan2_1_infinitetalk_music` | 后者需 Wan 2.1 扩散权重（本机**没有**，别选）；前者走 LTX |
| BGM / 音效 | `audio_ace_step1_5_xl_turbo`、`audio_ace_step_1_5_split`、`audio_ace_step1_5_xl_base`、`audio_minimax_music_3` | ACE-Step 权重已装 |
| 超分 | 本地 SeedVR2 节点（不走模板） | 3B/7B 权重已装 |

**实测记录**：`video_minimax_h3_i2v`（71 KB / 9 节点）、`video_minimax_h3_r2v`（46 KB / 29 节点）、`audio_ace_step1_5_xl_turbo`（22 KB / 13 节点）三份模板 `fetch` 成功；`image_krea2_turbo_t2i` 此次遇远端读超时（缓存未命中），重试或先 `comfy templates refresh`——不是缺权重。完整 `local_check` 要等 ComfyUI 本体启动后才能做，启动前不许声称"已验证可跑"。

## seedance 家族：只取零 key 的方法层

本机 seedance 全族 29 个技能都在。**本包只用叙事/连续性/提示词/QC 方法，以及本地 QA 脚本；任何需要云端账号或额度的能力一律不碰。**

### 强推（已嵌进上面步骤）

| 技能 | 补的短板 | 步骤 |
|---|---|---|
| `/seedance-interview` | 一句话点子 → mini-treatment + 导演语言制作简报；零轮提问先给草案 | 1 |
| `/seedance-sequence` | scene/sequence map、clip 01 契约、链深上限、跨会话 Project State Capsule | 3 |
| `/seedance-characters` | 稳定角色标签 + Identity anchor + 三层动作层级 + Continuity Ledger 10 项 | 1、5、6 |
| `seedance-style/2d-anime-grammar.md` | 二维动画语法：赛璐璐/背景层、hold vs burst、impact frame、smear；禁 lens 词汇 | 5、6 |
| `/seedance-troubleshoot` | 22 行诊断树 + "保留已通过项、只改一个变量"的 retake 纪律 | 7、8 |
| `seedance-2.0-main` 本地 QA 脚本 | 尾帧抽取、分镜缺项检查、过审预扫、prompt/连续性/状态检查 | 3、6、8 |
| `/seedance-copyright` | IP/肖像/品牌闸门 | 1、10 |

### 可选（按需调用）

`/seedance-interview-short`（快速访谈）、`/seedance-prompt-short`（30–100 字 i2v 提示词）、`/seedance-camera`（**lens anchors 禁用于 2D**）、`/seedance-lighting` / `/seedance-motion` / `/seedance-vfx`、`/seedance-recipes`（反转/cliffhanger）、`/seedance-filter` / `/seedance-antislop`、`/seedance-examples-zh` / `/seedance-vocab-zh`、`/seedance-continuation`（须先有被接受尾帧）。

### 明确不碰（付费 / 无效）

- `/seedance-pipeline` 的云端混合路线、`atlas_seedance_generate.py`、`api_*` 模板、`comfy generate`、`comfy cloud` / `--where cloud` / `--allow-spend` —— **全部禁用，无需再问**。
- Seedance 本身是视频模型，**不是图像生成模型**，不能替代第 5/6 步出 `hero.png`；现在本地 Krea2/H3 已能出图，不再需要任何云端图像源。
- `seedance-2.0-main/skills/` 下 28 份内嵌副本与顶层正文实质相同，不要重复挂载。
- `docs/DESIGN_SERIES_MODE.md` 标着 `Status: design`，只能当方法论读。
- 多语言技能（vocab/examples 的 ja/ko/ru/es）与中文漫剧无关。

### 本地 QA 脚本正确用法（已实跑）

脚本在 `seedance-2.0-main/scripts/` 下，Python 3.12 + ffmpeg 8.1.2 即可，**无 key**。实测：`shot_table_check` 对测试分镜正确报出"block 2: no camera side / no light"；`moderation_prescreen` 返回 0 finding；`extract_last_frame.py --self-test` 通过。

```bash
# --text 收的是【文件路径】，不是文本字符串（传字符串会 OSError）
python shot_table_check.py --text <分镜文件.md>
python moderation_prescreen.py <提示词文件或目录>
python extract_last_frame.py --self-test
python extract_last_frame.py -o <输出尾帧.png> <已接受的片段.mp4>
```

`prompt_lint.py` / `continuity_chain_check.py` / `project_state_check.py` 收 `repo` 目录参数，用 `--help` 查。

## 其他补进来的技能

| 技能 | 补的短板 | 步骤 | 本机限制 / 注意 |
|---|---|---|---|
| `/story-short-write` | "情绪目标 + 单反转"故事核 | 1 | 脚本 node 路径写死，改成 PATH node |
| `/story-deslop` | 旁白/台词的 AI 解释腔 | 2 | 同上 |
| `/story-review` | 剧本层独立审查 | 2 可选 | 本机无 story subagent，降级 solo |
| `/seedance-audio` | sound layer 分层、口型约束、验收清单 | 4 | 只产规范不产 wav；wav 由 ACE-Step/IndexTTS 产出 |
| `video-shotcraft` 音效/BGM | 149 个音效（16 类）+ BPM 卡点 | 4、8 | `librosa` 未装，用 `uv run --with librosa` |
| `video-shotcraft` ComicPanelSplit | 同一主角三机位分格 | 6 | 位图放大 >2.45x 会糊，先本地 SeedVR2 超分 |
| `video-shotcraft` jianying-export | 可编辑剪映草稿 | 9 | `pyJianYingDraft` 未装，Windows 脚本未真机验证 |
| `video-shotcraft` final-review | 独立终检，带帧号证据 | 8 | 必须干净上下文 subagent |
| `video-creation/video_doctor.py` | 首/中/尾帧、接触表、音频机器证据 | 8 | ffmpeg/ffprobe 有 |
| `/jianying-editor`（仅 TTS/字幕子集） | 配音候选 + 字幕对齐 | 4、9 | App 已装；不恢复整条时间线自动化 |
| `/bili-cli` | 发布与数据回流 | 10 | 需扫码登录；写操作要授权 |

**没纳入的**（别重复调研）：`story-cover`（缺 key + jq，且是小说封面）；`image-design`（cli-hub 缺、超分与 SeedVR2 重复、无身份锚定）；`music-and-audio`（要 8GB+ 显存、缺 go）；`docx`/`pdf`（文档形态优先 `pack-ruanzhu`，pdf 三件套未装）；`banner-design`/`gaoxiao-houqin-xhs`/`qa`/`review-animations`（场景不符）。

## 连续性工具箱（每镜挑一种，按强度排）

1. 主角 `hero.png` 作参考图带进每镜 H3 i2v / r2v（Identity anchor 逐字对齐）
2. 同一身份换角度：`Krea2-四视图QuadView` LoRA 或 `ComfyUI-qwenmultiangle` 出 N 个机位；时间线上用 ComicPanelSplit 三格并列（同一主体）
3. 上一镜**已接受的尾帧**当下一镜首帧 —— `extract_last_frame.py` 抽，或 `video_minimax_h3_i2v_continuation`
4. 台词镜头用**实际播放的那段 wav** 驱动口型，只在同一个口型头上切角度，别在 VO 上盖 B-roll
5. 每镜提示词逐字重复服装/光线/镜头语言 —— 最便宜的兜底胶水
6. 稳定角色标签（Character A / B）+ Continuity Ledger 10 项（角色/道具/场景/轴线/视线/光/机位/动作态/声音态）

场景边界就是合法剪辑点；撑不住连续性的镜头**改剧本去掉**，不要把穿帮当"风格"。

## 产物目录

```
<项目>/manju/
  story_core.md         情绪目标 + 反转 + 导演简报
  rights_map.md         素材权属与 IP 改写决策
  screenplay.md         剧本（先给我看，再去 AI 腔）
  shotlist.md           scene map + sequence map + clip 01 contract + audio arc
  route_decision.md     视频路线 A/B/C/D + 题材理由 + 例外镜头 + 作者确认
  refs/character_bible.md  角色标签 / Identity anchor / 动作层级（走 C 时含 3D 几何参数）
  refs/hero.png         主角定妆（我确认后才 canonical）
  refs/sNN_{bg,mid,hero}.png  走 B 时的分层图（各自透明底、同尺寸）
  keyframes/sNN_*.png
  audio/sound_layers.md 每镜 Dialogue/Sound/SFX/Music/Silence
  audio/vo_*.wav  audio/bgm.wav  audio/cue_*.wav
  clips/sNN.mp4         四路线任选其一的产物
  clips/sNN_25d|3d|mcp/shot.json + frames/   走 B/C/D 时的 spec 与序列帧
  job_ids.txt           提交时追加，永不覆盖（B/C 写 spec 路径+参数，无 ComfyUI job_id）
  LOG.md                事件日志，追加式
  qc/QC_LOG.md          逐帧问题 + 诊断/只改一个变量
  qc/FINAL_REVIEW.md    独立终检（带帧号）
  qc/doctor/            机器证据 + 过审预扫
  final/                交付成片
```

## 收尾自检

1. 主角在每一镜都能认出来，且与 `character_bible.md` 的 Identity anchor 一致——连续性优先于单镜画质；
2. 每镜抽帧与剧本 beat 对得上，因果检验通过；scene 边界与 clip 契约对得上；
3. 时长按 beat 累加，首尾帧不是空白或纯黑（`video_doctor.py` 出证据）；
4. 台词口型由实际音频驱动；`volumedetect` 无 -91 dB 死音或被埋台词，约 -14 LUFS；每条 SFX 在**渲染产物**里听得见；
5. `LOG.md` + `job_ids.txt` 能让零记忆继任者只靠磁盘恢复；走 B/C/D 时 `route_decision.md` + spec + 渲染参数齐全，能只靠 spec 复现同一段（D 的交互参数必须落 `shot.json`，否则不可复现）；
6. 独立终检带 P/F 与帧号证据，终检者上下文干净；
7. 发布保留"含AI生成内容"声明（B 用了 AI 静帧；C 若参考了 AI 图也声明），角色/画风来源与 `rights_map.md` 一致；
8. **全程零云端调用**：`LOG.md` 里没有任何 `api_*` 模板、`comfy generate`、`--where cloud`、`atlas_*` 记录；B/C/D 是纯本地 Blender 渲染，无此风险；
9. **路线一致性**：每镜标了来源路线（A/B/C/D），同角色跨镜配置一致（B 用同一分层人物图、C 用同一 name+color、D 用同一建模脚本/参数落盘），例外镜头在 `route_decision.md` 有交代。

## 已过时的说法（别照抄）

- `/pack-cut` 正文里"ComfyUI 与本地大模型路线暂不可用"写于本地模型隔离时期，已于 2026-12-02 修正。**本机 Krea2 / MiniMax H3 / ACE-Step / IndexTTS-2 权重与节点均已实测在位**，只剩"本体没启动"和"模板 local_check 未做"两个动作，不再需要补模型。
- 旧版本包说"模型目录全空、必须补 FLUX/SDXL anime checkpoint 和 IP-Adapter" —— **错**。那是只看顶层目录的结论；子目录里有 246 GB Krea2 扩散模型和 59 GB MiniMax H3。IP-Adapter 目录确实空，但角色一致性改走 H3 r2v 参考图 + Krea2 四视图 LoRA + qwenmultiangle，不需要补。
- `/pack-cut` 撤下的是 `jianying-editor` 的**时间线自动化**，不是全部能力。本包只取 TTS/字幕子集，两者不要同时写同一草稿。
- seedance 家族能提供叙事、连续性、提示词和 QC 方法，但**不是图像模型、也不走付费云端**；本地画面源已由 Krea2 / MiniMax H3 承担。

## 本包自带资源（2026-12-07 加）
- `references/blender-routes.md` —— **视频四路线完整规约**：A/B/C/D 对比与决策规则、B 的分层图来源与 spec 字段、C 的角色/moves/camera 字段、D 的 MCP bridge 启动与工具用法、各自闸门与边界、共用的第 7–10 步收尾。选 B/C/D 前必读。
- `scripts/blender_25d.py` —— **2.5D 分层运镜渲染器**：透明底 PNG 贴平面（Emission+Transparent 混合）、相机关键帧推拉摇移、层间视差、Cycles CPU 渲染、ffmpeg 合成 mp4。`--self-test` 零依赖自测（Blender 原生 API 造测试图）。
- `scripts/blender_3d.py` —— **纯 3D 程序化角色渲染器**：球头+拉伸球身+圆柱四肢的角色、扁平卡通材质、moves 位移/转身关键帧、PERSP/ORTHO 相机、Cycles CPU+ffmpeg。`--self-test` 自测。
- 两脚本均 `blender -b --factory-startup --python <脚本> -- --self-test|--spec <json>` 运行，Blender 5.3 实测 Cycles CPU 后台可用（沙箱无 GPU 不影响），产出 mp4 已目检通过。
- **路线 D 不靠本包脚本**：走 WorkBuddy 的 `mcp__blender__*` 工具（Blender Lab 官方 MCP 插件，socket bridge 9876）。2026-12-07 实测：`execute_blender_code` 建场景+相机+渲染出 PNG 成功、`get_objects_summary` / `get_blendfile_summary_datablocks` 可读、`get_blendfile_summary_datablocks_for_cli` 需 env `BLENDER_PATH`（已配）。启动命令与完整工具表见 `references/blender-routes.md` 路线 D。
