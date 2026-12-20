# Video Shot · 从分镜到成片

**一刀落下，一头鲸吹起月亮。** 这五部短片都用到了 Video Shot，一套在 Windows 上配合 Codex 使用的视频制作技能。

[![五部作品依次展现双刀相撞、姐弟争剑、七枚镜片合拢、飞行器穿闸和鲸吹起月亮。点击在 YouTube 观看有声版](source/showcase/Video-Shot.gif)](https://www.youtube.com/watch?v=zyPPZSm3OFc)

**[在 YouTube 观看 28.5 秒有声版](https://www.youtube.com/watch?v=zyPPZSm3OFc)** · [在 Agensi 免费使用](https://www.agensi.io/skills/video-shot)

*《斩影》 · 《照雪认主》 · 《曜隙 50》 · 《掠日线》 · 《吹月亮的鲸》*

### 38 秒的漫剧，为什么重录了 16 句对白？

《照雪认主》里，弟弟认定家传宝剑只听他的。姐姐只回了一句“那就让它自己选。”第一版里，意气风发的弟弟听起来老了几十岁，姐姐一句“你的剑？”又太像小姑娘。

我们让每个角色的两种候选声线试演相同的台词，隐藏名字，连着听平静、质问和收尾的几句。选定后，保留原画和音乐，重配全部对白，再按新录音的停顿重剪 27 个镜头。弟弟发令时停了近半秒，姐姐追问“谁逼的？”时却几乎没给他喘气的机会。

[看配音选角与重录方法](source/video-shot/references/voice-studio.md) · [查看中英文作品介绍](source/showcase/Listing.md)

### 从最难的几秒开始

剧情片先写谁在争什么，科普片先写观众需要看懂什么。用 `video-shot` 把剧本拆成能单独预览和替换的镜头。先听一句对手戏，或试播一个关键动画，再决定整片的节奏。可以按镜头选用角色原画、ComfyUI、Manim、Inkscape、Blender、Motion Showreel 或 HyperFrames，再用 Adobe 工具和 FFmpeg 完成后期。

制作短剧时从 [竖屏漫剧](source/video-shot/references/drama.md) 开始。在下方快速上手的工作目录内，执行 `python -B $route drama init ep01`，修改生成的 `ep01/timeline.json`，再执行 `python -B $route drama check ep01` 核对时间线、同角色的声线设置与定妆照标识。每句都配好干声后，用 `python -B $route drama sound ep01` 按角色串听，结合首中尾近景复核。成片用 `python -B $route drama check ep01 --input ep01/final.mp4` 验收。绘图、配音和剪辑沿用各自的工具。

从 [Skill 入口](source/video-shot/SKILL.md) 开始。环境、实测参数和限制分别见 [Windows 工作流](source/video-shot/references/windows.md)、[二维四态对口型](source/video-shot/references/lipsync.md) 和 [Manim、Inkscape、Blender 板级图解](source/video-shot/references/diagram-board.md)。

战斗动画、产品片、悬疑片、喜剧、音乐 MV、历史纪录片和游戏宣传 CG 参阅[短片制作与复核](source/video-shot/references/film.md)。成片检查可指定分辨率、帧率、总帧数和计划黑场，按帧号导出前后画面与相邻声音。

## 工作室五阶段升级

从 [自动选工具与显存调度](source/video-shot/references/studio.md) 开始。在已有项目的 `work/<本次任务>` 中运行 `python -B <技能目录>/scripts/route.py auto doctor` 检查安装，再用 `auto plan --script shots.txt` 逐行规划。运行前核对镜头意图、输入文件和工具，制作后保留实际命令和验收记录。部署副本可配置本机的 `scripts/studio.local.json`，环境变量优先。

| 制作环节 | 本次验证与后续边界 |
|---|---|
| 画面与剪辑 | Three.js r187 在 WebGL2 和软件渲染下分别输出 H.264，MoviePy 2.2.1 拼接。LosslessCut 3.70.2 成功启动，导出两段剪点表，桌面实片导出待测。 |
| [中文配音](source/video-shot/references/chinese-voices.md) | [固定角色并按句重录](source/video-shot/references/voice-studio.md)。Qwen3-TTS 1.7B CustomVoice 在 8 GB 显卡完成双角色 16 句，支持同文多情绪盲听、CAM++ 辅助比对和对白间距检查。 |
| 自动调度 | Windows 多进程互斥，先查空闲显存，再决定 GPU、CPU 或排队。模拟 MoviePy 缺包后 FFmpeg 接手续剪并完成解码，缺贴图和越界路径都被拒绝。可用 `--start-frame` 从指定帧试渲，用 `--audio-master` 封装等长 WAV，测试确认封装前后画面码流哈希一致。 |
| 三维与调色 | Blender 5.3.1 独立 MCP 会话实测状态、场景和视图。Resolve 21.1 MCP 状态查询及[可编辑 XML](source/video-shot/references/resolve-bridge.md) 通过，待已授权宿主在线时核实实际导入与回读。 |
| [本地 AI 声轨](source/video-shot/references/audio-studio.md) | MusicGen Small 用 CPU、AudioLDM S Full v2 用 GPU 和 CPU 实测输出。限非商用试片。音乐的 CUDA 路径待测。 |

在 Windows 维护副本与技能安装目录分别通过 36 项测试及技能格式校验。部署配置、程序、权重和缓存不随技能仓库分发。

## Windows 快速上手

先安装 Python 3.12、Manim 和 FFmpeg。让 `ffmpeg` 和 `ffprobe` 能从 PATH 调用。在仓库根目录打开 PowerShell。下列命令使用 Manim 模板，先查看计划和预览，再决定是否渲染。

```powershell
$project = (Get-Location).Path
$env:VIDEO_SHOT_SKILL_ROOT = Join-Path $project 'source/video-shot'
$env:VIDEO_SHOT_MANIM = (Get-Command manim.exe -ErrorAction Stop).Source
$route = Join-Path $env:VIDEO_SHOT_SKILL_ROOT 'scripts/route.py'
New-Item -ItemType Directory -Force 'work/first-shot' | Out-Null
Push-Location 'work/first-shot'
try {
    python -B $route manim init causal
    python -B $route manim plan causal
    python -B $route manim keys causal
} finally {
    Pop-Location
}
```

打开 `work/first-shot/causal/keys` 检查配对计数、中文字幕空间和字形。回到 `work/first-shot` 后，用同一个 `$route` 执行 `python -B $route manim render causal --approved` 和 `python -B $route manim check causal`。重新试片时给 `init` 一个新的相对镜头名。安装到支持 Agent Skills 的工具时，将整个 `source/video-shot` 目录放入该工具的技能发现目录，保留子目录结构，并将 `VIDEO_SHOT_SKILL_ROOT` 指向实际目录。

## 配置其他路线

`<PROJECT_ROOT>` 代表你自己的项目目录，`<SETUP_ROOT>` 代表你安装软件的目录。参考文档中的 `<VIDEO_SHOT_…>` 指向下表对应的环境变量。给当前 PowerShell 会话填入真实软件位置，例如 `$env:VIDEO_SHOT_BLENDER = Join-Path $setupRoot 'Blender/blender.exe'`，其中 `$setupRoot` 由你设置。只需配置本次要用的路线。软件与依赖按各自上游说明安装。

| 路线 | 环境变量与值 |
|---|---|
| Manim | `VIDEO_SHOT_MANIM` 指向虚拟环境中的 `manim.exe`，同目录需有 `python.exe`。 |
| Blender / Board | `VIDEO_SHOT_BLENDER` 指向 `blender.exe`。Board 还需 `VIDEO_SHOT_INKSCAPE` 指向 `inkscape.com`。可用 `--device CPU` 试构图。GPU 运行需共享锁适配。 |
| Motion Showreel | `MOTION_SCRIPTS` 指向上游技能的 `scripts` 目录，保留其 Node 依赖及 Playwright 浏览器。 `VIDEO_SHOT_NODE` 指向 `node.exe`。 |
| HyperFrames | `VIDEO_SHOT_HYPERFRAMES` 指向包含 `node_modules/hyperframes` 的运行时根目录，模板基于 CLI 0.10.4 及其附带的 GSAP 3.15.0。设置 `VIDEO_SHOT_NODE` 和指向 Chrome Headless Shell 可执行文件的 `VIDEO_SHOT_CHROME`。 |
| After Effects / Photoshop | `VIDEO_SHOT_AFTERFX` 指向 `AfterFX.exe`，`VIDEO_SHOT_AE_DIR` 指向含 `aerender.exe` 的目录，`VIDEO_SHOT_PHOTOSHOP` 指向 `Photoshop.exe`。按 Windows 工作流配置本地导出模板。 |
| 后期剪辑 | `VIDEO_SHOT_VIDEO_USE` 指向 Video Use 安装根目录，模板从该目录调用 `Runtime/Scripts/python.exe` 和 `source/video-use/helpers/render.py`。准备授权口播和镜头后再混音。 |
| ComfyUI / GPU 共享锁 | `VIDEO_SHOT_COMFY_APP` 指向包含 `python_embeded` 与 `ComfyUI` 的便携版根目录。`VIDEO_SHOT_WORKFLOW_ROOT` 指向自己的集成目录，按下文适配。 |
| Resolve 探测 | `VIDEO_SHOT_RESOLVE` 指向含 `fusionscript.dll` 或 `ResolveMCP.exe` 的宿主目录，原生探测另设 `VIDEO_SHOT_RESOLVE_MODULES` 为脚本模块目录。 |

ComfyUI 调度模板依赖自备的 `source/workflows`，其中包含 `comfy_bootstrap.py`、`models.yaml` 和 [脚本所用工作流](source/video-shot/scripts/shot.py)。Python 依赖包括 NumPy、OpenCV、requests、psutil。对口型只需 NumPy 和 OpenCV 用于嘴部绘制。ComfyUI 与 Blender GPU 路线共用 `source/cherry_comic_mcp.py` 的 `gpu_slot(name)` 上下文接口。自备适配需持有跨进程共享锁并回传是否取得锁，忙时跳过作业。工作流、模型和共享锁实现需要自行提供。

## 双角色试片记录

本轮采用固定预设、逐句合成、只重录问题句的做法。首批 16 句正片、6 条情绪样音、2 条干扰音共用一次模型加载。RTX 5060 Laptop 上以 BF16 和 SDPA 串行推理耗时 168.96 秒，含加载时间。PyTorch 分配峰值 4119 MiB，整卡每半秒采样最高 5854 MiB。调度允许在有限时间内等待其他渲染任务释放显存，超时停止，避免中途换声。

单个独立 AI 试听者按两条参考音给六条匿名音频归组，正确识别四条情绪样音和两条其他音色。委屈时男声变薄、女声气息加重。样本小，不能推出不同人物、不同设备的表现。复听发现声纹接近仍可能显得太老或太幼。后续使用[年龄和气质试选](source/video-shot/references/voice-studio.md)，先看定妆与人物设定，匿名比较真实短问句、发令与对手戏。再锁定角色，分别检查连贯性和表演。已在 16 句双角色试片完成男、女各两种候选人试听及整集重配。CPU 以 BF16 录短句、GPU 录整段均已验证。后续优先做同一性别的多角色长对白和手机外放复听。

## 实测边界

- 全片核对可直接运行 `python -B <技能目录>/assets/edit/qa.py clip.mp4 --size 1920x1080 --fps 24 --frames 384`，把三个参数改成剪辑计划值。可选的 `--audio-ref master.wav` 需要 NumPy，用于核对完整混音与编码后音轨的局部时间差。不传母带时只检查流的起点和时长，不能发现等长音频内部错位。影片与漫剧测试可从工作区的 `work` 目录运行 `python -B -m unittest discover -s <仓库>/source/tests`，依赖 FFmpeg、FFprobe 和 libx264。

- 漫剧模板的预检可单独使用 Python 标准库。成片检查需要 FFmpeg 和 FFprobe，按清单读取竖屏尺寸、整数帧率和片长。用四秒钟的技术测试片核过竖屏解码、响度和音画时长。自动检查不能证明口型、台词、字幕排版或音乐许可正确。改动后可在项目的 work 子目录用 `python -B <仓库根目录>/source/tests/test_drama.py` 复测。
- 原工作站用 RTX 5060 Laptop 8 GB 跑过 Blender OptiX、板级图解和 ComfyUI 样例。Windows 指南保留样例尺寸、审核帧和原机观察值。不同驱动、字体、模型路径和 Adobe 输出模块需本地复查。模板的 NVENC 输出需要可用的 NVIDIA 编码器。
- 四态口型按对白响度估计开合。需要单独准备干声并标定嘴角。音素识别、遮挡及大幅转头需另行处理。
- 板级模板展示教学简图。Manim 的配对次数和状态更新次数仅用于说明计算结构。Resolve 可离线交接时间线，默认不写工程。整集配音、镜头衔接与成片仍需人工验收。

## 致谢与许可

- `explainer-video` 提供科普叙事、拆镜和审片流程参考。
- `motion-showreel` 提供网页逐帧动效和 Windows 预览流程的外部接口。 [Garden Skills Motion Showreel](https://github.com/ConardLi/garden-skills/tree/main/skills/motion-showreel)
- HyperFrames 提供 HTML/GSAP 时间线、预检及渲染 CLI。 [HeyGen HyperFrames](https://github.com/heygen-com/hyperframes)
- `video-use` 提供可编辑剪辑清单和拼接辅助脚本。 [Browser Use Video Use](https://github.com/browser-use/video-use)
- Blender 图解参考中的社区技能出处见[板级图解](source/video-shot/references/diagram-board.md#board)。

[MIT](LICENSE) 适用于本仓库原创的 `video-shot` 调度、说明和模板。上游技能、第三方运行时、软件、字体和模型分别按各自许可获取及使用。展示动图独立于技能安装目录，样片与素材不随技能分发。《曜隙 50》为虚构产品，《掠日线》为游戏概念 CG。
