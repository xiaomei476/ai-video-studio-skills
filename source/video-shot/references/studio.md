# 从分镜到可执行命令

先定受众与镜头落点，再把每行拆成一个镜头或一个后期动作。例如「微距展示金属材质」「粒子飞越山谷」「两段镜头拼接」「达芬奇可编辑时间线」。台词和音效另列。中文关键词与文件类型决定初选，显存和工具状态决定执行方式。遇到模糊描述或一行包含多个意图，拆行或用 `--engine` 指定。规划不生成镜头内容。

## 预检与执行

从项目的 `work/<本次任务>` 开始。沿用技能入口的 `$py`、`$route`。文件都用当前目录下的相对路径，拒绝覆盖、上跳和链接逃逸。运行前先核对工作目录。自己编写或审过的 HTML 和脚本才能执行。

```powershell
& $py -B $route auto doctor
& $py -B $route auto plan --script shots.txt
& $py -B $route auto plan --task '粒子飞越山谷' --input valley.html --frames 96 --fps 24 --output valley.mp4
& $py -B $route auto run --task '粒子飞越山谷' --input valley.html --frames 96 --fps 24 --output valley.mp4
& $py -B $route auto run --task '拼接镜头' --input valley.mp4 --input ridge.mp4 --output flight.mp4
& $py -B $route auto run --task '无损粗剪' --input flight.mp4 --span '0:1.5:起飞' --span '2:4:俯冲' --output flight-proj.llc
& $py -B $route auto run --task '达芬奇可编辑时间线' --input valley.mp4 --input ridge.mp4 --output flight.xml
```

- `doctor` 报告文件和可用显存。安装文件存在仍需运行小样验证。规划时指定输入输出可查看命令，`<run>` 表示临时目录。正式运行会记录实际参数、各次返回码、错误和工作目录顶层新增项至 `.studio/job-*/`。检查日志范围有限，外部程序仍可能写到其他位置。
- 已有模板用 `auto run --task '刚体运动' --job metal01 --stage keys`。可选 plan、keys、render、sound、check，具体依原引擎支持。先看预览，再按旧规则加 `--approved`。图生视频使用 `--engine comfy --stage plan --model wan --text ... --input first.png --job 新镜头目录`。不自动建工程。手工入口仍可用。
- **Three.js** 通过 Playwright 逐帧抓取本地 WebGL2 画布，再管道编码 H.264。用 importmap 将 `three` 指向 `/three/build/three.module.js`，`three/addons/` 指向 `/three/examples/jsm/`。页面挂载一个偶数尺寸 Canvas，设置 `preserveDrawingBuffer:true`，定义 `window.renderFrame=(frame,seconds)=>{ /* 绝对时间更新后 renderer.render(scene,camera) */ }`。支持返回 Promise。帧号从 0 起，不用系统时钟和随机初值。场景静态资源放 HTML 同目录内，外站请求禁用。先看 1～2 秒低清试片，再扩到成片。此轨无声。用 `--start-frame 120 --frames 48 --fps 24` 从原片第 5 秒起试渲 2 秒，回调拿到绝对帧号 120～167 和对应时间。临时日志 `attempt-*.log` 每输出一秒的帧数据以及结束时写入进度，最终以回执和 FFprobe 为准。
- **MoviePy 2** 对齐分辨率、帧率和音轨规格后按顺序拼接。单条视频为重编码。失败或帧数对不上时，自动从原输入改用 FFmpeg 重做一次，再复核帧数、音轨和完整解码。混合规格、多音轨、字幕与精细混音走 edit。需要纯 FFmpeg 时指定 `--engine ffmpeg`。
- **已有混音母带** 时用 `auto run --input picture.mp4 --audio-master master.wav --output final.mp4`。也可按顺序写 `auto run --task "保持画面配母带" --input picture.mp4 --input master.wav --output final.mp4`。画面码流原样复制，单声道或立体声 WAV 编为 AAC，替换原有音轨，不保留字幕等附加轨。音画时长相差超过一帧时停止，先查起点、采样率和剪辑长度。成片另用 `qa.py` 的 `--audio-ref master.wav` 检查混音内部错位。
- **LosslessCut** 导出[官方 CLI 支持的片段表](https://losslesscut.app/docs/cli)，与影片同目录，例如 `flight.mp4` 配 `flight-proj.llc`。每个 `--span` 是起始秒、终止秒、名称。桌面工具另行打开影片微调，导出后核实关键帧偏移。生成表格不会自动操作桌面或剪掉源片。
- **DaVinci Resolve** 按[时间线交接](resolve-bridge.md)输出 FCP 7 XML。只在明确获准写入指定工程后才考虑原生导入。宿主未连接时保留 XML 和媒体，可继续用 MoviePy 或 edit 出片。
- **声轨** 中文合成走[配音与跨镜头核验](voice-studio.md)的 `--cast` 入口。选型另见[中文配音与盲听](chinese-voices.md)。台词按角色锁声，`drama sound` 串听。非商用研究可按[AI 配乐与环境声](audio-studio.md)试音。示例为 `auto run --task '雨声音效' --text 'soft rain falling on leaves outside' --seconds 4 --output rain.wav`。商用、指定曲目、要求网络选曲或禁止生成时选用已获许可的素材。商用显式加 `--commercial`，不要依赖关键词判断许可。

## 显存与回退

使用第一张 NVIDIA 显卡的实时空闲 MiB。Three.js 预算 1536、Blender 与板级图解及音乐和环境声模型 3072、中文配音 4608、ComfyUI 5376，各加 `--reserve` 默认 768。这些是调度起点，镜头复杂度和后台占用会改变峰值。预检和执行之间会再查。Windows 同会话自动作业用命名互斥锁串行，占用时 `--wait 90` 最多等 90 秒，默认不等。检查已配置工作流的共享锁，旧入口和外部应用仍可能独立使用 GPU。

显存不足、锁忙或读数未知时，Three.js 走软件 WebGL，音频走 CPU，Blender 选 CPU，ComfyUI 等待重排。CPU 仍消耗内存，先查系统余量。Three.js 与音频在 GPU 执行失败且没有输出时最多再试一次 CPU。强制 `--device gpu` 不改 CPU，`--no-fallback` 关闭 MoviePy 不可用时的替代和运行失败重试。失败时保留日志，检查原因，换新文件名再做。不要关闭别人的进程或为腾显存替换角色声线。

## 安装配置

路径用 `VIDEO_SHOT_` 加以下变量名。可在部署副本的 `scripts/studio.local.json` 存完整变量名与本机路径，进程环境优先。可移植仓库不包含个人配置、模型与软件包。NODE、MOVIEPY、AUDIO_PY、BLENDER、CHROME、MANIM、INKSCAPE 指向程序，其中 MOVIEPY 是装有 v2 的 Python。THREE、PLAYWRIGHT 指向对应包根目录，LOSSLESSCUT、BLENDER_MCP、AUDIO_ROOT 指向安装目录。其余沿用 COMFY_APP、WORKFLOW_ROOT、HYPERFRAMES、RESOLVE、RESOLVE_MODULES。

**Blender MCP** 用于场景与视角复核。安装带受限启动器时，用 PowerShell 7.4+ 启动独立会话。只连接 127.0.0.1，按顺序查 `get_addon_status`、`get_scene_info`、`look`，比对相机与多视角。生成、修改和保存仍走审过的 Blender 脚本。结束仅关闭自己启动的进程。若本次会话未加载 MCP，先用原有 `blender keys`，在重新加载配置的会话再连接。

```powershell
$paths = (& $py -B $route auto doctor | ConvertFrom-Json).paths
$start = Join-Path $paths.BLENDER_MCP 'Start-BlenderMCP.ps1'
$instance = & $start -BlendFile (Resolve-Path '.\shot.blend').Path
# 在 MCP 中检查完再执行停止命令
& $start -StopProcessId $instance.ProcessId
```
