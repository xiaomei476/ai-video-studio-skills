# 中文多角色实配与复听

先把角色、台词、表演和停顿分开。当前后端用 [Qwen3-TTS 1.7B CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice)，一位角色绑定一个预置说话人。每句单独推理，整批只加载一次模型。固定说话人仍可能出现音色漂移，不能只凭 speaker 字段验收。

## 先按定妆图选年龄、气质，再锁声

1. 从定妆图和人物设定写出听觉目标。年龄段、说话姿态、共鸣和音量分开记录。青年将领可以有力度、清朗、带锋芒。沉着的成年女性可以有明晰的字头、稳定的中音和克制的句尾。不要靠“男低女高”包办选角。角色设定和用户明确反馈优先。
2. 新选角时，每个重要角色尽量听两位候选人用同一段真实台词表演。包括三至五字的反问或命令、正常长句、情绪反转前后相邻两句。把演员标识藏起来先听年龄感，再对着定妆照看是否合适。记录哪几个字显得年幼、苍老、矫饰或跑出方言。年龄描述用人物设定或听感区间，避免按长相给精确年龄。只听长句会漏掉短问句的尖尾。
3. 声线底色偏老时整角重选。只有几句显幼时，先给同一预设试“沉着反问，重音置前，尾字下收”，再连前后句复听。降低音量只改变响度。不要把整条升降调或增添低频当成年龄修正。若换演员，整角重录并重新核对口型和字幕。
4. 对演员是否像这个角色、跨镜是否还是一个人、情绪是否成立、停顿是否自然分别给出结论。CAM++ 仅辅助第二项。音高变化、识别分数和性别标识都不能替代第一项。若同声线依然像换了年龄，继续选录，再验最终混音。

例如，二十多岁男剑客要连听发令、失势和低声提醒，听得出慌乱也要保留青年本嗓。沉稳的姐姐试“你的剑？”和“谁逼的？”，前者有把握，后者有压力，两句都要防止幼态尖尾。把“外貌和设定 → 目标听感 → 试听片段 → 选用理由和残余问题”写在当集审片记录里，人物专属选角留在本集。

## 同文试选与录制

把以下两份 UTF-8 文件放在项目的 `work/<本次运行>`。按实际角色替换姓名。为各预设保留相同的文本和随机种子，先试平静、动怒、收声的三句，再确定整集声线。同一人跨场景、回忆、心声或改称呼，仍用相同的 role。改变情绪写在 instruct，保持年龄与声线描述一致。不要用自动轮换的预设。

`cast.json` 记录每位演员的固定部分。下面的名字和预设仅演示格式，新剧根据试音结果填写。

```json
{
  "阿澄": {"speaker":"Serena","sex":"F","style":"三十岁成熟女子，沉稳克制，中音圆润，句尾平收，标准普通话。"},
  "林川": {"speaker":"Ryan","sex":"M","style":"二十五岁青年男子，英气自信，音色清朗结实，标准普通话。"}
}
```

`lines.json` 按剪辑顺序，每个编号对应一段最终干声。text 里只写实际要说的字。instruct 是给模型的指令，emotion 用于复核，gap_ms 为导演建议的两人接话间距。

```json
[
  {"id":"01","role":"阿澄","sex":"F","text":"你听，钟停了。","emotion":"警觉","instruct":"放轻声音，听字后稍停。","gap_ms":340},
  {"id":"02","role":"林川","sex":"M","text":"不对……还有一声。","emotion":"迟疑","instruct":"先压低声音，迟疑一下再确认。","gap_ms":650}
]
```

## 生成与接片

```powershell
# 沿用技能入口的 $py 和 $route
$tools = Split-Path $route
$job = @('--task','中文配音','--input','lines.json','--cast','cast.json','--output','take01/manifest.json','--seed','42')
& $py -B $route auto doctor
& $py -B $route auto plan @job
& $py -B $route auto run @job --wait 60
& $py -B (Join-Path $tools 'voice_studio.py') --check --input lines.json --cast cast.json --output take01/manifest.json
& $py -B (Join-Path $tools 'speaker_check.py') --lines lines.json --voices take01 --output cast-check.json
```

- 使用新的相对目录。每句保存 24 kHz 单声道 PCM16 WAV。查看 `progress.jsonl` 的逐句记录和 `manifest.json` 的说话人、完整指令、种子、版本、样本数、WAV 摘要、静音段与显存峰值。程序只裁多余的首尾静音，保留内部换气，不自动倍速或移调。阈值估算可能把弱辅音、呼吸和闭塞音记成静音。逐句听清头尾、漏字、重字和多音字。
- 以实际干声长度排口型与字幕。句间另补的空白约为 `max(0, gap_ms - 上句 tail_ms - 下句 lead_ms)`，按视频帧率取整。角色打断、迟疑、等动作完成三种情况分别听。句内节奏若机械，优先改标点和表演指令，保留角色预设，只重配问题句。多次生成保存不同 take，入选清单记录实际来源，再跑 --check。
- 最终时间线顶层可写 `"voice_manifest":"take01/manifest.json"`。每个 cue 的 id、voice、voice_model、wav、role、text、acting 与入选清单逐条对应。voice 填实际 speaker，voice_model 填清单的 model，acting 填本句 emotion。保留 `continuity: true` 和定妆字段。运行 [drama check 和 drama sound](drama.md)，核对角色、文件与摘要，按角色听首中尾干声，最后听对白和成片。对照音不要放进最终时间线。

## 只换问题句

例如第二句需要补录，保留原编号，重新生成到 take02。若改过台词或表演指令，先同步修订最终 lines.json。使用相同模型版本和角色配置，以 take01 为底选出新版本。以下命令不做推理，也不覆盖上一版。

```powershell
$voice = Join-Path $tools 'voice_studio.py'
& $py -B $voice --input lines.json --cast cast.json --base take01 --use 02:take02 --output chosen/manifest.json
& $py -B $voice --input lines.json --cast cast.json --output chosen/manifest.json --check
& $py -B (Join-Path $tools 'speaker_check.py') --lines lines.json --voices chosen --output chosen-check.json
```

多句替换可重复写 `--use 编号:目录`。程序按最终剧本顺序选取台词，不带入清单外的对照音。先核版本、声线、指令和 WAV 摘要，再原样复制干声。用新时长重排镜头，字幕、口型和混音一起复核。整条换人和突然升高、变薄、变老要分别记录。特别复听连续两句由同一人从惊恐转低语的位置。

## 交叉验证

两个角色时用 [CosyVoice 官方附带的 CAM++](https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512/blob/main/campplus.onnx) 做复听排序。按[官方前端](https://github.com/FunAudioLLM/CosyVoice/blob/main/cosyvoice/cli/frontend.py#L101-L111)转 16 kHz、80 维滤波器组特征，在 CPU 计算每句特征的余弦相似度。单角色、第三角色和真人身份识别不适用这一对比脚本。

1. 每人另配同一条完整句，分别用中性、愤怒、委屈等方式演。对照音与正式音在独立评审清单内合并，对照行加 `"control":true`。评审脚本先核对剧本、入选清单和每条音频，再将对照与正片分开统计，跨句比较排除自比。
2. 优先看 `dialogue_refs` 和 `control_refs`。有效活动达到 1.5 秒才纳入长句参考，少于 200 毫秒不评分。短命令、气声、哭腔都要亲听。相似度只比较本批次，不设通用及格线，也不能证明情绪准确。
3. 把同文音频打乱，混入相同性别但不同预设的对照，隐藏编号含义与字幕，先凭听感归组，再揭晓。若对照未识别、原角色被听成别人或停顿出戏，复听原句与上下文，必要时重配。

## 部署参数

在部署副本的 `scripts/studio.local.json` 或环境中设置 `VIDEO_SHOT_TTS_PY`（独立 Python）、`VIDEO_SHOT_TTS_MODEL`（完整本地模型目录）、`VIDEO_SHOT_TTS_REVISION`（已核验的 40 位版本号）、`VIDEO_SHOT_TTS_CACHE`，以及 CPU 检测所需的 `VIDEO_SHOT_CAMPPLUS` 和可选的 `VIDEO_SHOT_VOICE_QA_PACKAGES`。执行前检查完整模型与依赖，默认离线使用。路由先估算 4608 MiB 和 768 MiB 预留量。Windows 下指定 `--wait 60` 时在同一等待预算内依次检查互斥锁、外部渲染锁和空闲显存。超时保留声线设置并报告错误，默认不等待。CPU 仅在明确指定并检查内存后试用。CPU 默认使用 float32。本机在 CPU 试音时显式设置 `$env:VIDEO_SHOT_TTS_CPU_DTYPE='bfloat16'` 并传 `--device cpu`，可减少权重内存，速度显著慢于 GPU。切换设备后即使种子相同也要重听实际录音，才决定是否入片。
