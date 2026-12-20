# DaVinci Resolve 可编辑时间线

已有多段剪好的影片，想在达芬奇里继续调整剪点或调色时，用 [resolve_bridge.py](../scripts/resolve_bridge.py) 导出 Final Cut Pro 7 XML（`xmeml` 版本 5）。默认离线运行，只需 Python 和 PATH 中的 `ffprobe`。XML 引用本机源片，单独拷走 XML 不包含媒体。

## 离线导出

在项目的 `work/<本次任务>` 目录运行。按剪辑顺序重复传入 `--input`，指定未占用的相对 `.xml` 路径。文件名去掉扩展名后作为时间线名称。

```powershell
$bridge = Join-Path $env:VIDEO_SHOT_SKILL_ROOT 'scripts/resolve_bridge.py'
python -B $bridge --input '开场.mp4' --input '近景.mp4' --output '粗剪01.xml'
```

若已用统一入口，可将相同的输入和输出参数交给 `python -B $route auto run --engine resolve`。自动调度只导出 XML。

- 每个源片保留整段视频。按实际解码帧数顺接，第一段从第 0 帧开始，下一段从上一段的结束边界开始。支持整数和 NTSC 分数帧率，例如 30000/1001。
- 片段须统一分辨率、帧率、声道数和采样率。使用单视频流、方形像素、逐行扫描且无旋转标记的影片。可全部静音，或每片包含一条单声道或立体声音频流。立体声左右声道分别放在 A1、A2，并与 V1 的对应片段关联。
- 遇到可变帧率、明显音画错位、多条音频流或规格混杂时，先整理素材后重试。脚本不会转码、伸缩或混音。

在已有的目标工程中选择“文件 → 导入 → 时间线”，选取 XML 并确认源片位置。检查导入后的总帧数、分辨率、左右声道、各剪点前后画面和素材在线状态。移动源片后需要重新链接。导出成功仅说明 XML 已生成。

## 明确授权后导入已打开的工程

先运行[只读连接检查](diagram-board.md#resolve)。需要原生宿主与工程管理器均可用。将 `VIDEO_SHOT_RESOLVE` 设为 Resolve 安装目录，`VIDEO_SHOT_RESOLVE_MODULES` 设为随附 `Scripting/Modules` 目录。使用随附 ResolvePython，保留已核对的素材顺序及 XML 名。

```powershell
$resolvePy = Join-Path $env:VIDEO_SHOT_RESOLVE 'ResolvePython/ResolvePython.exe'
& $resolvePy -B $bridge --input '开场.mp4' --input '近景.mp4' --output '粗剪01.xml' --apply --project '当前工程的准确名称'
```

`--apply` 与 `--project` 必须同时给出。脚本仅对当前名称完全匹配、未在渲染、没有同名时间线的工程调用一次 `MediaPool.ImportTimelineFromFile`。此操作会新增时间线并导入源片到媒体池。脚本不会启动应用、切换或创建工程、删除时间线、替换 XML 或主动保存工程。复用已有 XML 时会重新探测并逐字节核对生成内容，文件有差异则停止。

导入期间不要切换工程或编辑时间线。宿主不响应或回读结果异常时先检查媒体池和时间线，避免重复导入。此次验收覆盖离线 XML 及模拟接口，真实工程写入和回读尚未验证。

格式依据见 Apple 的 [FCP 7 元素定义](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Elements/Elements.html)、[帧边界规则](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Topics/Topics.html)和 [v5 DTD](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/DTD/DTD.html)。宿主接口以当前安装版本的 `Scripting/DaVinciResolveScript.pyi` 中 `ImportOptions` 和 `MediaPool.ImportTimelineFromFile` 为准。
