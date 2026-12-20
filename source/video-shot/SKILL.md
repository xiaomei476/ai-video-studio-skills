---
name: video-shot
description: 在 Windows 上制作和检查视频。支持二次元竖屏漫剧、爽文短剧分镜、多角色配音与对口型、中文科普动画、硬件剖面和教程。按镜头组合 Manim、Inkscape、Blender、Motion Showreel、HyperFrames、ComfyUI 与后期剪辑。支持战斗动画、产品宣传片、悬疑恐怖、搞笑动画、音乐 MV、历史纪录片和游戏宣传 CG。支持自动选工具、显存调度、Three.js、MoviePy、LosslessCut、Blender MCP、达芬奇 XML 交接、中文多角色配音、跨镜头音色和停顿检查及本地 AI 音乐和环境声。
---

# 按镜头制作视频

先确认观众已知什么、这一镜让他亲眼看懂什么、下一镜承接哪个动作。按表现力选工具，可以只用一项。单纯写稿、读文档、找参考、申请授权和安装软件不启动渲染。仅获准做小样时不要扩大成整集。软件未登录或有授权弹窗就记录原话并跳过。

实际制作先看[自动选工具与显存调度](references/studio.md)，用 `route.py auto doctor` 查看本机状态，`auto plan --script shots.txt` 按行规划。对白用[中文多角色实配与复听](references/voice-studio.md)，选型见[中文声线与停顿](references/chinese-voices.md)。非商用试片可用[AI 音乐与环境声](references/audio-studio.md)，用户指定音源优先。

| 观众需要看见 | 入口 | 优先检查 |
|---|---|---|
| 战斗、产品、悬疑、喜剧、音乐 MV、历史纪录片、游戏 CG | [独立短片与分片协作](references/film.md) | 按片型选最难的视听落点。用实际总帧数检查成片，抽取前后帧和声音核对接触、反转、重拍与计划黑场 |
| 人物交锋、证据揭晓、反转与悬念 | [drama · 竖屏漫剧](references/drama.md) | 对照设定和定妆图，先试[年龄与气质](references/voice-studio.md)，复听短反问和情绪转折，再锁定每人声线，心声沿用原角色。按人串听，对齐首中尾特写、口型、字幕和配乐，核验 9∶16 导出 |
| 按键落下，屏幕状态改变 | motion | 动作与音效合拍，文字不能越界 |
| 消息离开聊天框，工具返回带来源的结果 | hyperframes | 请求、等待、回执分清先后。演示数据标明模拟 |
| 视线看不到的物理结构及运动 | blender | 光线勾边，镜头跟随主体，标签指向正确；先做低成本预览 |
| 词数翻倍，逐次看清配对和更新次数 | [manim](references/diagram-board.md#manim) | 先分清因果与双向。数格子复算，别把次数比读成耗时比 |
| 板上哪块负责计算，数据沿哪里走 | [board](references/diagram-board.md#board) | Inkscape 路径转铜线，Blender 实体和几何节点光段共用线稿。检查俯视、斜视与微距 |
| 角色、环境、反应 | comfy | 三张草图选构图，正式图再看脸和手。需要运动才从合格首帧做图生视频 |
| 二维角色说话、屏幕表情与声波 | [口型脚本与用法](references/lipsync.md) | 先锁对白干声。谁在画面中开口就驱动谁，标嘴角，查停顿、重音、转头和轮廓 |
| 可编辑文字、依次亮起的加载条 | ae | 检查中文字体和明暗变化，用本机输出模块抽时间点 |
| 可编辑分层提示和透明叠图 | ps | 先查透明度，再叠真实人物底片，检查脸、手、字幕的活动区域 |
| 旁白、乐声、字幕和剪接点 | edit | 听清每个字，口播落在相应画面，检查交付视频的完整解码 |

## 拆镜、编写、预检、成片

1. 拆到可观察的动作。记下旁白原句、出镜物、动作前后和预计时长。纯二维标注能说明的内容可以叠在三维镜头上。
2. 在项目的 `work/<本次任务>` 里运行下列 PowerShell。指定未占用的相对目录。编辑复制出来的脚本或 HTML，保留原模板。仅使用 [本机实测说明](references/windows.md) 中已通过的路径。模板里的数字、人物、台词、字幕和时长都可替换，需同步改动审核时间点与媒体断言。
3. 打开 3～5 张关键帧，含动作两端和转折处。核对黑屏、遮挡、穿模、过曝、文字、语义、逻辑、方向与前后镜连续性。写下看见的证据。改过素材的重新预检。把 `--approved` 留给确实看过图且符合当前授权范围的执行者。
4. 在新目录渲染，回看开头、切点、中段、结尾和所有缩略帧，完整解码。成片有声音时核对字幕、口播和响度。失败只重做相关镜头，保留工程、命令、日志和已验收成果。验收后才将选中版本提升到交付目录。

```powershell
$py = 'python' # 或填写你的 Python 解释器路径
$route = Join-Path $env:VIDEO_SHOT_SKILL_ROOT 'scripts/route.py'
& $py -B $route motion init input01
# 在 input01/site/index.html 改内容，调整 input01/run.py 的预检时间
& $py -B $route motion keys input01
# 现在看 input01/keys 下的 PNG。审片通过再执行后两行
& $py -B $route motion render input01 --approved
& $py -B $route motion check input01
```

换成 `hyperframes` 时预检后另写该镜头目录的 `review.md`。换成 `blender` 时可在 keys、render 后附 `--device OPTIX`。生成式和混音输入见本机说明。脚本检查输入和预览是否变化，不能替人判断画面质量。模板之间没有固定先后顺序。

## 资源与回退

可用[达芬奇时间线](references/resolve-bridge.md)离线交接。写入前先[检查连接](references/diagram-board.md#resolve)并核对授权和工程名。Blender MCP 只做场景和视图复核。

先看 `nvidia-smi`。ComfyUI 每次只开一个作业，跟 Blender GPU 渲染错开。锁忙或显存不足就等，不自动关闭用户的聊天模型、用户打开的软件或别人的服务。出错核对本次 receipt、进程、端口和实际空闲显存，确认释放才接下一项。保留用户素材与其他运行记录，临时目录限本次工作区。Windows 遇到路径含空格用参数数组，禁止用鼠标模拟作为渲染入口。
