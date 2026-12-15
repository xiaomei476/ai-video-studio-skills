# 中文算理与板级特写

在本机项目的 `work/<任务>` 下运行。以下两组命令各用新子目录。`init` 复制可编辑模板，`plan` 列出调用，`keys` 写预览。改脚本、SVG 或预览后重新预检并审图。渲染只读已确认的版本，换片用新目录。`run.jsonl` 记录命令、耗时和退出码。

```powershell
$py = 'python' # 或填写你的 Python 解释器路径
$route = Join-Path $env:VIDEO_SHOT_SKILL_ROOT 'scripts/route.py'
```

## Manim

适合需要逐项增减、能用手算核对的关系。例片按文字的先后顺序点亮下三角。第六个位置可以看六个位置，因此累计从 15 加到 21。右侧读到第六个位置就做第六次固定维度的状态更新。两种操作单次成本不同，不能据此推算秒数。

```powershell
& $py -B $route manim init causal
& $py -B $route manim plan causal
& $py -B $route manim keys causal
# 暂停。看 keys/000.png、039.png、095.png。核对下方计数、中文字形和字幕空间。
& $py -B $route manim render causal --approved
& $py -B $route manim check causal
```

- `assets/manim/scene.py` 默认 `CAUSAL=True`。输入 4、6、8 时，含自身的配对数分别为 10、21、36。仅讲双向全连接时用完整方阵 16、36、64。改动开关后重做三帧。成片中先把图解让给观众看，再解释增长规律。
- 本机 `<VIDEO_SHOT_MANIM>` 0.22.1，Cairo CPU、微软雅黑和 Cascadia Mono，FFmpeg/FFprobe 9.0 在 PATH。缺字先核对字体，数字改用能覆盖所需字符的字体。此例未用 LaTeX。
- `clip.mp4` 为 4 秒静音画面，H.264、1920×1080、24 fps。`check` 完整解码 96 帧，比较预览和同帧的缩略 RGB 误差，输出 `qa/grid-01.png` 至 `grid-04.png`。看过整段和计数转折后才能用于剪辑。改片长或分辨率需同步改 `scene.py` 的动画和 `run.py` 的帧号、路径、验证条件。

## Board

只演示 GPU 与板载显存的位置关系和一次数据写入。线数、方向、封装及发光均为教学简化，不能用于生产布线。源图用自己绘制的 12 条线，未使用外部参考片画面。

```powershell
& $py -B $route board init board03
& $py -B $route board plan board03
& $py -B $route board keys board03 --device OPTIX
# 暂停。keys/hero.png 看构图，plan.png 看连接，macro.png 看脉冲与铜线的贴合。
& $py -B $route board render board03 --device OPTIX --approved
& $py -B $route board check board03
```

1. `<VIDEO_SHOT_INKSCAPE>` 1.4.4（dcaf3e7）执行 `inkscape.com layout.svg "--actions=select-all;object-stroke-to-path" --export-plain-svg --export-filename=traces.svg`。保持 460 × 420 画布、12 条无变换的绝对坐标 `M x,y L x,y` 折线及端点。编辑中段转折后检查导出的 12 条轮廓是否闭合。更换拓扑要同步改接点、脉冲与质检条件。
2. `<VIDEO_SHOT_BLENDER>` 5.3.1（6dba84d904e6）。用 `-b --factory-startup --disable-autoexec --offline-mode --python-exit-code 5 -P scene.py -- keys OPTIX` 运行，正式帧将 `keys` 换为 `render`。外层入口持有工作站 GPU 锁。只验过这套模板的 RTX 5060 Laptop OptiX。设备没选上就停止，保持与 ComfyUI 串行。
3. `bpy.ops.import_curve.svg` 读真实轮廓。先把尺寸写进几何再倒角。SVG 归一化会放大曲线点半径，挤出前把 `pt.radius` 复位为 1。多次出现的器件共用网格，镍、石墨和铜分别设置金属度与粗糙度。冷主光拉开芯片层次，柔光保文字，暖轮廓灯避开 VRAM 标签。
4. 用 `group.interface.new_socket` 暴露 0 到 1 的起止比例。`GN_BusPulse` 按中心线裁切，再用圆截面封口成网格，最后赋发光材质。5.3.1 取 `socket = getattr(mod.properties.inputs, identifier)`，设置 `socket.value` 后用 `socket.keyframe_insert(data_path="value", frame=t)`。旧写法 `mod[identifier]` 在本机抛出 TypeError。
5. 预览以 960×540、5 采样检查三视角。检查求值后的网格坐标、体积、合并同位点后的非流形边、铜层高度与主体投影边距。第 1、24、48 帧向下投射采样光段各顶点，验证下方有铜线且光段整体向右。此检查不保证中间每帧无碰撞。`hero.png` 是第 24 帧 1080p、40 采样，`board.blend` 可编辑，`render.json` 保存设备和实测坐标。若旧预览或宿主进程卡住，保留日志，只结束自己启动的作业，确认显存释放后再试。

参考 [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills) 的硬表面、灯光和节点组织原则及 [capybala-bpy-skill](https://github.com/capybala18/capybala-bpy-skill) 的无头质检思路。这里只保留本机跑通的实现，无需加载整套社区技能。

## Resolve

只在需要确认宿主是否可连接时运行。脚本不主动打开应用，不写工程或调整设置。

```powershell
$probe = Join-Path $env:VIDEO_SHOT_SKILL_ROOT 'scripts/resolve_status.py'
& (Join-Path $env:VIDEO_SHOT_RESOLVE 'ResolvePython/ResolvePython.exe') -B $probe --native
& $py -B $probe --mcp
```

本机 Studio 21.1.0.0017 的内置 Python 3.14.4 能导入原生模块，MCP 21.1 可枚举 14 个工具。欢迎页后再次探测仍为 `host=false`、`project_manager=false`、`running=false`。两个探针的退出码 0 仅表示查询完成。启动日志出现缺包排队提示，未见补齐记录。避免重复拉起触发下载。版本字符串无法验证授权，不能据此认定被许可拦截。

若宿主已稳定打开，复查 `host`、`project_manager` 和 MCP 的 `running`。结合本机 `<SETUP_ROOT> 下 Resolve 随附的 Scripting/README.md` 及[官方手册](https://documents.blackmagicdesign.com/UserManuals/DaVinci_Resolve_21.1_Reference_Manual.pdf?_v=1788850810000#page=106)核对本地脚本权限。原生连接成立再对独立测试工程验证导入、调色和导出。当前不把 Resolve 列入可出片工具。
