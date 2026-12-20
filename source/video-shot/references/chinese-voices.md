# 中文配音选型与双角色盲听

后续在 RTX 5060 Laptop 8 GB 上完成了 Qwen3-TTS 1.7B CustomVoice 的双角色试片。情绪指令和固定说话人可同时使用。首批 24 条音频串行推理，PyTorch 峰值分配 4119 MiB，整卡采样最高 5854 MiB。实操见[配音与复听](voice-studio.md)。

以下为 2026-12-20 的初选调研。其他型号仅查项目文档、模型卡和推理代码，未做本机听感对比。

## 第一轮怎么选

- **没有参考录音，先试 Qwen3-TTS 0.6B CustomVoice。** 例如给甲固定 `Serena`，乙固定 `Uncle_Fu`，语言设为 `Chinese`。对比 1.7B CustomVoice 时保持同一组说话人，先同文中性朗读，再只改变情绪指令。若两人设定相近，追加两条相近声线测试，避免只靠男女声分辨。
- **要原创角色声线**，先用 1.7B VoiceDesign 为每人设计一条干净的中性样音，选定后保存样音和逐字稿。卸载设计模型，再用 Base 的 `create_voice_clone_prompt` 为每人生成独立的声音提示，跨句复用 `voice_clone_prompt`。见 [Qwen 官方示例](https://github.com/QwenLM/Qwen3-TTS/blob/022e286b98fbec7e1e916cb940cdf532cd9f488e/README.md#L290-L343)。逐句重新设计容易换声。Base 与 CustomVoice 的控制方式不同。
- **已有自制或获准使用的角色样音，想加强表演**，优先比较 IndexTTS 的情绪向量和 CosyVoice 3 的中文指令。模型许可与录音、声音使用授权分别核实。演示音频、影视片段或项目里的试听文件不能直接当作授权证明。

## 选型依据

| 模型 | 中文与表演控制 | 本机试用判断与授权 |
|---|---|---|
| Qwen3-TTS [0.6B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) / [1.7B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) CustomVoice | 两者都有 9 种预设音色。**0.6B 模型卡有情绪示例，但[官方 Python 推理代码](https://github.com/QwenLM/Qwen3-TTS/blob/022e286b98fbec7e1e916cb940cdf532cd9f488e/qwen_tts/inference/qwen3_tts_model.py#L799-L800)会将 `instruct` 清空。** 需要逐句导演时试 1.7B，例如“压低音量，前半句试探，最后两个字坚定”。 | Apache-2.0。模型仓库文件量约 [2.50 GB](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice/tree/main) / [4.52 GB](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice/tree/main)。先单句、单模型试较小版。 |
| [IndexTTS-2 / 2.5](https://github.com/index-tts/index-tts/blob/d9e41aac89fd00b3d71497fddb287b7f24613712/README.md#L232-L351) | 固定 `spk_audio_prompt`，用八维 `emo_vector` 或独立情绪音频配合 `emo_alpha`。2.5 的 `duration_factor` 可调时长比例，2.0 公布版未开放精确时长控制。 | [官方 WebUI](https://github.com/index-tts/index-tts/blob/d9e41aac89fd00b3d71497fddb287b7f24613712/webui.py#L115-L161) 对低于 10 GiB 的卡默认跳过文字情绪模型，2 用 FP16，2.5 在硬件支持时用 BF16。此时用向量，避免强开文字模块。适用 bilibili 自定义许可，见下文。 |
| [Fun-CosyVoice3-0.5B-2512](https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512) | 普通话、方言、情绪和语速指令。用同一份角色参考，按[官方示例](https://github.com/FunAudioLLM/CosyVoice/blob/06becc8476ae40d1cb9afe8143e7311e650a301c/example.py#L71-L95)分别试呼吸标记 `[breath]`、指令与拼音纠音。 | Apache-2.0。[文件清单](https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512/tree/main)包含多种权重和 ONNX 文件，不能按 0.5B 推定完整管线显存。先测短句峰值。 |
| [GPT-SoVITS V2Pro / ProPlus](https://github.com/RVC-Boss/GPT-SoVITS/blob/main/docs/cn/README.md) | 中文参考音频配逐字稿，先做免训练测试。用[接口](https://github.com/RVC-Boss/GPT-SoVITS/blob/6d51ffceafbf240145619af4c92408a6e54b7924/api_v2.py#L20-L42)的 `text_split_method` 和 `fragment_interval` 比较分句与间隔，情绪主要靠表演样本。 | 官方提供 Windows 运行方式。仓库与[预训练模型页](https://huggingface.co/lj1995/GPT-SoVITS)标 MIT，另查外部依赖和音色。核对整合包实际模型与 CUDA 版本，未验证本机峰值。 |
| [Chatterbox Multilingual V3](https://github.com/resemble-ai/chatterbox) / [普通话专版](https://huggingface.co/ResembleAI/Chatterbox-Multilingual-zh-cmn) | 用 `language_id="zh"`，固定中文参考。比较 `exaggeration` 与 `cfg_weight` 时同时检查语速。Turbo、Nano 面向英语。 | MIT。普通话专版还需共享组件。输出带 PerTh 水印，官方代码库已声明停止维护，作为备选。 |
| [VoxCPM 1.5](https://huggingface.co/openbmb/VoxCPM1.5) / [2](https://huggingface.co/openbmb/VoxCPM2) | 1.5 以参考样音延续风格，2 支持原创音色设计和参考音色叠加表演指令。 | Apache-2.0。[官方 FAQ](https://voxcpm.readthedocs.io/en/latest/faq.html)估计分别约 6 / 8 GB 显存。1.5 余量小，2 暂缓。Windows 遇 Triton 兼容问题可试 `optimize=False`。 |
| Fish Speech [S2-Pro](https://huggingface.co/fishaudio/s2-pro) / [Drama 3](https://github.com/fishaudio/fish-speech) | 多角色对话。S2-Pro 支持中文及局部 `[short pause]`、`[whisper]` 等标签。 | [官方 GPU 配置](https://speech.fish.audio/install/)分别列 24 GB 和 48 GB（FP8），跳过本机 GPU 首测。S2-Pro 权重商用需另获许可。Drama 3 适用[社区许可](https://github.com/fishaudio/fish-speech/blob/main/LICENSE)，有收入、托管服务等条件。 |

IndexTTS-2 的[中文协议 §2.2](https://huggingface.co/IndexTeam/IndexTTS-2/blob/main/LICENSE_ZH.txt)规定，用户或关联方相关产品或服务上月月活超过 1 亿，或上年收入超过人民币 1 亿元，须另申请许可。[英文版末条](https://huggingface.co/IndexTeam/IndexTTS-2/blob/main/LICENSE.txt)明确冲突时以中文为准。2.5 另查[对应权重许可](https://huggingface.co/IndexTeam/IndexTTS-2.5/blob/main/LICENSE)。

## Windows 8 GB 显存、16 GB 内存怎么验

本机 RTX 5060 Laptop 读取到总显存 8151 MiB，一次采样空闲 6199 MiB，系统可见物理内存 15.71 GiB。实际开工前重查。权重文件大小、进程显存和整卡占用是三个不同数字。[Qwen 仓库社区测试](https://github.com/QwenLM/Qwen3-TTS/issues/89)中，1.7B **Base** 英文长文单次与三段并行的峰值分别为 4.68 和 6.17 GB。该记录仅用于解释为何先串行，不能外推到本机、中文或 CustomVoice。

1. 与 ComfyUI、Blender、视频生成和其他大模型错峰。记录系统可用内存、显卡空闲量、驱动、PyTorch/CUDA 版本和精度。先确认显卡可执行一次实际张量计算。不要自行关闭用户程序。
2. 每次仅加载一个模型，批量为 1。依次试冷启动短句、长句、双人交替、卸载后重新加载。记录整卡峰值、进程内存峰值、系统可用内存最低值、首句等待和实时率（合成耗时 ÷ 成音时长）。出现显存不足、持续换页或卡顿，先释放本次模型，检查空闲资源，再换小模型或按语义缩短句子。训练资源另测。

## 两人跨句盲听

1. 每人先录一条不同于测试句的中性锚点，供听者记住甲、乙。测试时两人都读下列四条相同文本，避免靠台词猜人。换顺序再合成一次，其中一次重新加载模型。每个候选共 16 条，保存第一遍结果，重试另记。

   | 意图 | 台词 | 听什么 |
   |---|---|---|
   | 平静陈述 | 明早七点半，我在重庆银行门口等你。 | 数字、地名、多音字和尾音 |
   | 迟疑 | 等一下……你真的看清了吗？ | 停在哪里，问句是否自然 |
   | 压住怒气 | 我说过，别再碰那封信。 | 重音落在“别”，激动时是否换了人 |
   | 松一口气 | 原来是你。还好，你赶上了。 | 换气、收尾、情绪回落后是否仍像本人 |

2. 试听副本统一响度，隐藏模型、文件名和顺序，保留原始干声。先听随机单句，按锚点猜甲乙、写下听到的情绪和不自然的字词。再按角色串听首中尾，最后听交替对白。若同一人制作和评分，注明是自评。优先比较认对几条、错读漏字和重试次数，再看停顿、情绪与自然度各 1～5 分。反复串声、漏字或吞尾的片段先返工。
3. 句内靠语义、标点和该模型支持的气口控制。要精确卡切点时，先保留自然句尾，量出已有停顿，再在时间轴补足差额。例如目标 350 毫秒，前后干声已有 220 毫秒静音，只补 130 毫秒。保留可听见的呼吸。不要把控制标签带入字幕或交给不支持的模型朗读。
4. 锁定每人模型版本、`speaker` 或参考样音校验值、逐字稿、参数和种子，另记每句表演提示。按[漫剧核对流程](drama.md)保存同采样率单声道 PCM16 WAV，心声沿用同一角色。用 `drama sound` 串听，试听文件附加的 250 毫秒间隔只供核对。用原始逐句干声的实际发声时间排[口型](lipsync.md)、字幕和剪辑。
