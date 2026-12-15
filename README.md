# AI Video Studio Skills

`video-shot` 是一套给科普视频创作者用的 AI 协作 Skill。这是第一版实战整合。它把长篇视频拆成可以单独编辑、预览、验收和替换的镜头。先写清旁白要让观众看懂什么，再决定用 Manim 画算理、用 Inkscape 和 Blender 画结构、用 Motion Showreel 或 HyperFrames 做动效、用 ComfyUI 生成角色素材，最后用 Adobe 工具和 FFmpeg 完成包装与后期。

从 [Skill 入口](source/video-shot/SKILL.md) 开始。环境、实测参数和限制分别见 [Windows 工作流](source/video-shot/references/windows.md)、[二维四态对口型](source/video-shot/references/lipsync.md) 和 [Manim、Inkscape、Blender 板级图解](source/video-shot/references/diagram-board.md)。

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

## 实测边界

- 原工作站用 RTX 5060 Laptop 8 GB 跑过 Blender OptiX、板级图解和 ComfyUI 样例。Windows 指南保留样例尺寸、审核帧和原机观察值。不同驱动、字体、模型路径和 Adobe 输出模块需本地复查。模板的 NVENC 输出需要可用的 NVIDIA 编码器。
- 四态口型按对白响度估计开合。需要单独准备干声并标定嘴角。音素识别、遮挡及大幅转头需另行处理。
- 板级模板展示教学简图。Manim 的配对次数和状态更新次数仅用于说明计算结构。Resolve 当前只有连接探测流程。整集配音、镜头衔接与成片仍需人工验收。

## 致谢与许可

- `explainer-video` 提供科普叙事、拆镜和审片流程参考。
- `motion-showreel` 提供网页逐帧动效和 Windows 预览流程的外部接口。 [Garden Skills Motion Showreel](https://github.com/ConardLi/garden-skills/tree/main/skills/motion-showreel)
- HyperFrames 提供 HTML/GSAP 时间线、预检及渲染 CLI。 [HeyGen HyperFrames](https://github.com/heygen-com/hyperframes)
- `video-use` 提供可编辑剪辑清单和拼接辅助脚本。 [Browser Use Video Use](https://github.com/browser-use/video-use)
- Blender 图解参考中的社区技能出处见[板级图解](source/video-shot/references/diagram-board.md#board)。

[MIT](LICENSE) 适用于本仓库原创的 `video-shot` 调度、说明和模板。上游技能、第三方运行时、软件、字体和模型分别按各自许可获取及使用。本仓库发布内容仅含整合层与源模板。
