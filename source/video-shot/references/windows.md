# Windows 镜头模板实测清单

本机基线 2026-12-14。以下项目使用同一张 RTX 5060 Laptop 8 GB，显存数字为整卡采样，不能当作该进程的净占用。项目文件夹和安装文件夹分开，新作业一律在项目的 work 子目录下运行。每次用新镜头名。先查剩余磁盘和显存，无头渲染也会用内存。下列例子沿用入口文档的 $py 和 $route。

## 运行环境

2026-12-15 增补见 [Manim、Inkscape → Blender 和 Resolve](diagram-board.md)。前两条可按镜头调用，Resolve 已扩展到[离线 XML 交接](resolve-bridge.md)。见[自动选工具](studio.md)。

- 编排 Python 3.12.10 使用本地 Python 环境。Node 24.18.0 在 `<VIDEO_SHOT_NODE>`。FFmpeg 与 FFprobe 9.0 在 本地安装目录，命令从 PATH 调用。先复核版本。
- Motion Showreel 脚本在 `<MOTION_SCRIPTS>`，Playwright 1.63.0。模板运行 `run.py keys` 检查文字边界和确定性，随后 `run.py encode` 与 `run.py check`。Windows 预检遇到时间戳字体问题用附带 inspect-win.mjs，仅当前进程指定字体。CPU 路线适合 Canvas 2D，不适用 WebGL。
- HyperFrames 插件 0.1.2，CLI 0.10.4 位于 `<VIDEO_SHOT_HYPERFRAMES>/node_modules/hyperframes/bin/hyperframes.mjs`。Chrome Headless Shell 159.0.8154.59 位于 `<VIDEO_SHOT_CHROME>`。入口在 init 时从同版 CLI 复制 GSAP 3.15.0，不依赖旧的 npx 临时目录。使用本机微软雅黑和 Consolas，换机器需要重查字体。执行 `verify.py lint inspect keys`，逐张审阅后写 review.md，再执行 `verify.py render` 和 `verify.py verify`。画面和时间轴同时保留。
- Blender 5.3.1 路径 `<VIDEO_SHOT_BLENDER>`。编辑 scene.py 中的几何、灯光和移动路径。run.py 将投影坐标转成逐帧文字引线，移动物体要重查跟踪点。模板按 72 帧设计。CPU 低清试构图、OptiX 预览和成片已实测，CUDA 仅保留可选参数，未验收。
- 所有镜头只保留本项目的新版本。渲染失败先找对应 .log、.json 或 qa 目录。审核失败后更换作业目录，重新生成预览。不要跨镜头复制旧的通过凭据。只清本次已确认不用的临时帧，不动用户原始资产。

## Blender

```powershell
& $py -B $route blender init bus01
& $py -B $route blender keys bus01 --device OPTIX
# 先检查 bus01/keys。尤其看运动转折处引线有没有指到相邻芯片
& $py -B $route blender render bus01 --device OPTIX --approved
& $py -B $route blender check bus01
```

实际内层命令为 `blender.exe -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 5 -P scene.py -- --device OPTIX --pass full --samples 12`。外层还会编码并复查。粗剪只需 clip.mp4；要换标注可重新使用无字 PNG。

## ComfyUI

- 0.46.0，Python 3.13.14，PyTorch 2.14.1+cu130。独立解释器 `<VIDEO_SHOT_COMFY_APP>/python_embeded/python.exe`，工作目录 `<VIDEO_SHOT_COMFY_APP>/ComfyUI`。复用 `<VIDEO_SHOT_WORKFLOW_ROOT>/source/workflows` 下的 comfy_bootstrap.py、models.yaml 和工作流，复用同级 source 下的 cherry_comic_mcp.gpu_slot。切勿只复制一个 JSON 后在未知环境运行。
- H3 为 MiniMax-H3 NVFP4，MOSS 为 Image SFT INT8，Canny 从 moss-canny.json 界面连线和控件转换，LoadImage 对应本次生成的 input/edge.png，上传的是边缘图。UI 版本、控件顺序或节点编号变化后先核实映射。三个出图模型每次测试三张 768×448 草图，以指定种子起连续加一。确认构图再按选中的一个种子出 1024×576。改尺寸可能改变构图，正式图必须再审。
- 每次 plan 只建 API JSON、输入图与命令记录，render 在另一个新目录重新按参数生成并运行。模型名、提示词、参考图和种子保持一致。API 的 filename_prefix 含种子。只依赖本机文件，不在工具里下载模型。
- 18199 端口或 GPU 锁占用、空闲显存不足 5250 MiB 或剩余磁盘不足 4 GiB 会停止。这是预检查，仍需尽量接近本机空载再启动，不能保证无溢出。检查 usage.csv、server.log、history 中 success 和输出数量，确认 receipt.json 的 status 为 ok，检查 freeAfterMiB。仅回收本次创建的子进程，child_stop 与作业退出码分别记录。不能按进程名批量结束。

```powershell
$text = '雨夜书房，短栗发的角色坐在画面右侧，看向左侧的电脑。两根薄荷色发夹，暖灯，窗外雨滴。手绘动画，无字。'
& $py -B $route comfy render choices --model h3 --seed 643435 --text $text --drafts
# 实际看三张图，以下假定中间一张通过
& $py -B $route comfy render still --model h3 --seed 643436 --text $text --approved
# 再确认首图，才将其用作构图参考
$ref = 'still/output/s643436_00001_.png'
& $py -B $route comfy plan edgeplan --model canny --input $ref --seed 643436 --text $text
& $py -B $route comfy render edges --model canny --input $ref --seed 643435 --text $text --drafts
```

MOSS 文生图用 `--model moss`，无需参考图。Canny 主要约束轮廓，务必重查肤色、手部接触和数量。仅有模型出图成功不可自动入片。

### Wan2.2 I2V A14B FP8

先看上一步草图及正式首帧。单次慢动作以一件事为限。示例用 643437，640×352，49 张 PNG，先高噪再低噪，两个采样器使用同一个种子。封装前检查 0、12、24、36、48 号和 49 帧总览。保留最后一张检查端点，前 48 张按 16 fps 输出 3 秒静音镜头。放大到 1080p 后裁掉极少量左右边缘，原始细节仍是 640×352。

```powershell
& $py -B $route comfy render comfy/wan --model wan --text 'Locked camera. She blinks once, then leans a little closer to the screen.' --seed 643437 --input moss/output/s643437_00001_.png --approved
& $py -B $route comfy keys comfy/wan --model wan
# 看 keys 和 all.png，确认人物、动作、背景连续
& $py -B $route comfy check comfy/wan --model wan --approved
```

此处 check 同时编码和解码复查。先看生成的 proof.png。验证样本耗时约 14 分钟，整卡峰值 7543 MiB，模型卸载后空闲 6671 MiB。只有在人物自己动起来才有信息增量时用这条路线。

## Adobe 文字和分层图形

- AE 2027 27.0x78 在 `<VIDEO_SHOT_AE_DIR>`。复用 title.jsx 新建工程，info.jsx 查询本机模板，`AfterFX.exe -noui -r` 后核实真实产物。仅有 ready.txt 时不能判通过。此机直接 saveFrameToPng 没有落图，改用 `aerender.exe -project <AEP> -comp Load -s 0 -e 68 -i 17 -OMtemplate <本机含 TIFF 的名称> -output <目录>/k_[#####].tif`，转 PNG 后检查，再以本机 40 Mbps H.264 模板导出。保留本地化模板名尾部空格。
- Photoshop 2026 27.2.0.15 在 `<VIDEO_SHOT_PHOTOSHOP>`。传入 layer.jsx，宿主创建分层 PSD 和五张透明 PNG。在首次启动前检查无运行实例，JSX 限定无打开文档才新建。仅当本次启动标志存在并且关闭本次文档后没有任何其他文档，才发退出事件。若有用户文档或账号要求，停止该路线。不要终止已有进程。
- AE 和 PS 的 render 结果分别是 clip.mp4 和 insert.mp4，自动生成 proof.png 或 final.png。PS 底片示例是同级的 Wan 镜头，保持 1920×1080、3 秒。更换底片先改 insert.py 的缩放和位置并实际预检合成区域。只要可编辑图层可省略 --input 和 render。两个宿主串行运行。

```powershell
& $py -B $route ae init ae
& $py -B $route ae keys ae
# 目检五帧后
& $py -B $route ae render ae --approved
& $py -B $route ps init ps --input comfy/wan/clip.mp4
& $py -B $route ps keys ps
# 检查 PSD、五张 RGBA 及真实底图的位置后
& $py -B $route ps render ps --approved
```

## 旁白、配乐与交付视频

Video Use 0.1.0 在 `<VIDEO_SHOT_VIDEO_USE>`。内层执行 `Runtime/Scripts/python.exe -B source/video-use/helpers/render.py cut.json --no-subtitles --no-loudnorm --fps 24 -o picture.mp4`，实际启动用绝对路径。为免双重压低音乐与重复烧字，字幕、混音和最终编码由外层 FFmpeg 9.0 负责。完整参数保留在 cut.py 和每次的 run.jsonl。

```powershell
& $py -B $route edit init final
# 编辑 final/cut.json、sub.ass、score.py。例程默认从同级 motion、ps、blender 取片
# 预先放好授权口播 v1.mp3、v2.mp3、v3.mp3，按真实时长调整时间点
& $py -B final/score.py
& $py -B $route edit sound final
& $py -B $route edit keys final
# 核对字幕、表情和讲到的部件，听完 sound.wav
& $py -B $route edit render final --approved
& $py -B $route edit check final
```

本次使用 zh-CN-XiaoxiaoNeural 正常语速。模板内配器用代码合成，三段 MP3 由上游提供。可以改用等长的 speech.wav、bed.wav、cues.wav，48 kHz 双声道。speech 触发 sidechaincompress，混音后统一响度，h264_nvenc、AAC 导出。此例 9.75 秒、24 fps、234 帧。保留结尾定格让观众读完四个标签。换长度时同步改 score.py 长度、cut.json、cut.py 的抽帧与尾帧处理、sub.ass 和 qa.py 的 TARGET。检查视频时长、音轨时长、逐行扫描、黑帧、−15 ± 1 LUFS 和真峰 ≤ −1 dBTP。最后听完整成片，特别是人声末尾、停顿和动作音效。

未开放的宿主不进入自动调度。C4D 出现授权方式菜单即停。Resolve 欢迎页已过，本机复查仍未拿到工程管理器。启动日志提示缺包，见[复测边界](diagram-board.md#resolve)。保留失败日志，重试用新目录。
