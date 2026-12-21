# 环境、配乐与交付

使用 Python 3.10+，推荐在项目内建独立环境。以技能目录为工作目录，命令里的 python 换成该环境的解释器。Windows 用 venv 下的 Scripts/python.exe，macOS 和 Linux 用 bin/python。示例工程路径自行替换，路径空格需要加引号。

```sh
python -m venv /project/.venv
python -m pip install -r requirements-gpu.txt
python scripts/cityarc.py doctor
python scripts/cityarc.py new 杭州 HANGZHOU /project/hz
```

安装和运行要用同一个环境。GPU 版通过 ModernGL 调用 OpenGL 3.3，Linux 无显示器时会尝试 EGL。无法安装 GPU 依赖就用 requirements.txt 与 --engine cpu。auto 会在无法初始化 GL 时转为 CPU。若镜头包含依赖 GL 的专门动画，要看实际回退提示。FFmpeg 默认通过 imageio-ffmpeg 提供。若平台缺少可执行文件，设置 IMAGEIO_FFMPEG_EXE 指向含 libx264、AAC 的 FFmpeg。

字幕需要中文字体。Windows 优先 Noto Serif SC 或宋体，macOS 可用宋体或苹方，Linux 可安装 fonts-noto-cjk。环境变量 CITYARC_FONT、CITYARC_LATIN 可分别指向已有字体文件。运行 check 检查每个字形。检查失败时先换有字形覆盖的字体。

## 从经调研的分镜开始

```sh
python scripts/cityarc.py prompts /project/hz/storyboard.json --out /project/hz/prompts.json
python scripts/cityarc.py check /project/hz/storyboard.json
python scripts/cityarc.py proof /project/hz/storyboard.json --engine auto --out /project/hz/proof.jpg
python scripts/cityarc.py render /project/hz/storyboard.json --out /project/exports --engine auto --size 1440p
```

prompts 之前填写镜头，check 之前完成图像生成。proof 和 render 使用相同的 --engine。指定 CPU 时两处都写 --engine cpu。proof 的 5 列拼图按行从左至右排列。--size 可选 draft、720p、1080p、1440p 和 4k。默认输出 1440p，分享版最长边不超过 1920。只有明确需要更高分辨率且底片细节足够时才用 4k。

## 声音

- 默认将 [梧州篇原版音轨](../assets/reference.m4a) 直接封装到主片和分享版。48 kHz 双声道 AAC，全长约 20.05 秒。固定原速和原音量，保留第 15.75 秒重拍、16.18 秒回落、17.52 秒地名回归的时序。程序检查文件摘要，再将两版解码结果与原音轨逐采样比对。若检查失败，先还原完整的技能包。音频源自项目提供的参考片段，曲名和作者未核实。
- 仅当用户明确要求更换音乐时，给 render 追加 `--audio /project/music.wav`。需要自适应卡点时加 `--sync`。频谱变化量定位起音，内段剪辑点在原位置前后 5 帧内就近调整，至少保留 9 帧，结尾两处点题不移动。先听判断，过于平滑或自由速度的音乐可能需要手工选择起始段。
- 参考片模式用 `--audio /project/reference.mp4 --start 2.84`，按实际片段起点填写秒数。保持剪辑模板时不加 --sync。使用本地音轨，经解码、截取与 AAC 编码，不能保证与原始压缩码流相同。所选起点后需至少 20.05 秒。不要把整段带解说、弹窗或下一条视频的录屏当作纯配乐。说明音乐来源与未确认的授权状况。

## 复核与重跑

在新目标目录中交付。输出目录下 .cityarc 存逐镜片段、timing.json 和 report.json。缓存按代码、字体、输入、分镜及时间轴指纹复用。失败后用同一命令续作，若编码文件损坏加 --fresh。需要有意更新自己的旧版本才加 --replace。避免同一目录同一片名的并发写入。

查看日志中的 review_weak_cuts、review_flashes 以及 loop_delta。前两项显示差异偏弱的剪辑点与镜内大幅亮度变化的帧号。loop_delta 是首尾缩略灰度帧平均绝对差，越低越接近。回看标记帧前后。核验成片解码、时长、字幕、无黑白帧及持续冻结，注意判断闪烁是否为创作选择。自动检查无法判定景物身份、文化归属、真实感或所有音画错位。人工对照来源和抽样，确认首尾、动作落点、图集裁边和音乐高潮。发现重复错误时换图，亮度冲突时改 ink 或 dx，再导出受影响的镜头。
