# 本地 AI 配乐与环境声

只用于非商用研究和试片。两套权重的许可范围不同。项目的 MIT 许可不覆盖这些模型。接商业广告、付费交付或授权不明时，使用已获授权的音源，给统一入口加 `--commercial` 阻止这两条生成路线。原始权重、生成音频和成片的权利需要分别核对。

| 入口 | 固定模型与权重许可 | 生成格式 | 提示词重点 |
|---|---|---|---|
| `music` | [Meta MusicGen Small](https://huggingface.co/facebook/musicgen-small/tree/4c8334b02c6ec4e8664a91979669a501ec497792) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) | 32 kHz，单声道 PCM16 | 用英文写情绪、乐器、节奏和密度，优先无歌词伴奏 |
| `sfx` | [CVSSP AudioLDM S Full v2](https://huggingface.co/cvssp/audioldm-s-full-v2/tree/feeb3d14203495a4b6ac0893cbdedb2159b4819c) · [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) | 16 kHz，单声道 PCM16 | 写清声音来源、距离、空间和动作，短促拟音一次生成一个事件 |

## 准备

本机验证环境为 Python 3.12.10、PyTorch 2.11.0+cu128、Transformers 5.17.0、Diffusers 0.40.0、Accelerate 1.15.0、Safetensors 0.8.0、NumPy 2.5.4 和 SentencePiece 0.2.1。Diffusers 已弃用 AudioLDMPipeline，更新环境后先重跑环境声小样。使用官方模型卡对应的 [MusicGen](https://huggingface.co/facebook/musicgen-small) 和 [AudioLDM](https://huggingface.co/cvssp/audioldm-s-full-v2) 权重。代码分别见 [AudioCraft](https://github.com/facebookresearch/audiocraft) 和 [AudioLDM](https://github.com/haoheliu/AudioLDM)。

已有安装时用 `auto doctor` 核对。换机时将 `VIDEO_SHOT_AUDIO_PY` 指向可用的 Python 解释器，`VIDEO_SHOT_AUDIO_ROOT` 指向独立安装目录的绝对路径。只下载本次需要的一套或两套，将上表固定版本中的 JSON、TXT、MODEL、Safetensors 文件及 README 按原有结构分别放到该目录的 `models/musicgen-small` 和 `models/audioldm-s-full-v2`，对照上游文件详情核对 SHA-256。无需重复下载 BIN。两套权重合计约 4.05 GB，另需留出运行环境和缓存空间。生成时仅加载本地模型，缓存放到安装目录的 `cache`。

## 在项目的 work/本次任务 中运行

沿用 [技能入口](../SKILL.md) 的 `$route` 和 `$py`。下面的命令按先预检、再试片、最后复查的顺序执行。检查计划中的设备和输出路径，确认是非商用任务后才执行 `run`。

```powershell
$audio = Join-Path (Split-Path $route) 'audio_studio.py'
& $py -B $route auto doctor
$music = @('--engine','music','--text','Warm solo piano, gentle flowing arpeggios, soft instrumental film score','--seed','42','--seconds','6','--output','piano.wav')
$ambience = @('--engine','sfx','--text','Gentle ocean waves breaking on a sandy beach, clear soothing waves rolling in and receding, high quality field recording','--seed','18','--seconds','6','--output','waves.wav')
& $py -B $route auto plan @music
& $py -B $route auto plan @ambience
& $py -B $route auto run @music --wait 90
& $py -B $audio music --check --seconds 6 --output piano.wav
& $py -B $route auto run @ambience --wait 90
& $py -B $audio sfx --check --seconds 6 --output waves.wav
```

- 单条 1～10 秒，可填小数。路径必须是当前作业下的新相对 WAV 文件名。统一入口在 `.studio` 记录命令和结果。GPU 用半精度，调度默认预留 768 MiB，加上 3072 MiB 预算需至少 3840 MiB 空闲。一次运行一套模型。等待上限由 `--wait` 指定。显存或共享锁不足时自动模式可用 CPU，显式 `--device gpu` 强制 GPU。CPU 用单精度，仍需数 GB 内存。
- 单独诊断可用 `& $py -B $audio sfx --plan --text 'forest birds' --seconds 3 --output birds.wav`，需为当前进程设置安装根目录变量。`files_ready` 只检查必要文件是否存在且非空，`missing` 给出缺失项。单独生成须用音频解释器，参数为 `--device cuda` 或 `--device cpu`。直接调用时不经过统一入口的商业用途判断和 Windows 互斥锁。配置了 `VIDEO_SHOT_WORKFLOW_ROOT` 的 CUDA 作业还会申请原有 `gpu_slot`。
- 生成时按目标采样点裁切，去直流偏移，首尾分别淡入 8 ms、淡出 40 ms，峰值约为 −2 dBFS。`--check` 核对格式、采样点数、近静音、恒定电平、满刻度和截断，并输出峰值、均方根电平及文件 SHA-256。检查不能证明声音符合画面或许可证要求。
- 完整听一遍，留意电子噪声、突兀起音、异常人声和尾音截断。配乐要避开对白，环境声进出对齐空间变化，拟音的实际起音对齐画面接触帧。重做时更换种子和输出名，保留选择依据。需要循环时先检查节拍和接缝，再交叉淡化，混合后单独回听。

## 试片记录

在 i7-14650HX、16 GB 内存、RTX 5060 Laptop 8 GB 上对示例提示词和种子各做了一次 6 秒试片。CPU 生成钢琴用时 33.24 秒，听到和弦与分解旋律，尾部仍在演奏。GPU 生成海浪用时 27.72 秒，听到两次浪涌与回落，PyTorch 峰值分配约 920 MiB。计时含模型加载，显存数字只统计进程中的 PyTorch 张量。CPU 也已生成环境音，MusicGen 的 CUDA 路径尚未实测。不同设备和运行库可能改变生成结果。
