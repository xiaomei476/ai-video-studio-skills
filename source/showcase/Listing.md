# Agensi

## Name

Video Shot

## Summary

Plan animated explainers and vertical dramas on Windows, audition Mandarin voices against the same lines, revise individual shots and check your final export with Video Shot.

## What it does

- Break a script into shots, each with one action to show or one idea to explain.
- Preview a tricky animation or dialogue exchange before rendering the full sequence.
- Compare Mandarin voices on the same lines, assign a voice to each character and record individual retakes.
- Review cuts frame by frame with the surrounding audio, then replace the shots that need work.
- Verify the final frame count, flag unexpected black frames and compare audio timing with your master recording.

## Who it is for

Educators animating technical ideas, artists making vertical comics and small teams cutting product spots or animated shorts. It works best if you use a coding agent and are comfortable setting up local video tools.

## About

A character can keep the same voice for a whole scene and still sound twenty years too old. A diagram can be perfectly drawn and disappear before the viewer sees the connection. Video Shot lets you try the difficult few seconds first.

### How it works

Start with one line of narration, a scene or a rough script. Ask your agent to map each idea to a shot and preview a key moment. For dialogue, compare a short question with a longer reply. For an explainer, check whether a highlight lands on the word that names it. Keep the take that works, then build the edit around it.

### What you can change

The shot list, voice assignments, dialogue recordings and edit timings stay separate. If the second line feels rushed, change that line and check the cut on either side. Keep the rest of the artwork and the selected takes.

### Watch the reel

The same approach applies to scenes without dialogue. In the showcase, watch two blades meet in Shadow Strike (斩影). Listen as two siblings argue over the family sword in Zhaoxue Chooses Its Master (照雪认主). Seven glass elements glide together in the fictional YAOXI 50 lens. A racer banks into a closing gate in SUNSKIM, a game concept film. And in The Whale Who Blew the Moon Skyward (吹月亮的鲸), the moon starts as a spark on a whale’s back.

## Technical details

Video Shot is an Agent Skill with Python scripts, editable scene and timeline templates, and production guides written primarily in Chinese. Its setup checker lists available tools. Its planner suggests a tool for each shot using Chinese keywords and file types. You can override those choices.

The five films are examples of finished work. Their footage, artwork, soundtracks and project files are separate from the download.

## See it in action

**The request, translated from Chinese**

> Give a young swordsman the confidence of someone in his twenties. His older sister should sound calm and composed. Listen to how their ages come across before recording the full scene.

**The finished episode**

Shen Yan commands the family sword to come to him. It won’t budge. A silver-haired woman says, “Zhaoxue. It’s been a while.” The sword rises. Glowing on the blade is the name of the sister he thought had died ten years ago.

In the first cut of Zhaoxue Chooses Its Master (照雪认主), the young swordsman sounded too old. His sister’s voice rose too sharply at the end of “Your sword?” We compared two Mandarin voices per role with the names hidden, recast both parts and recut 27 shots around 16 fresh takes. His two-part command leaves a 470 ms pause. When he pleads for mercy, she cuts in after about 90 ms. The reel features their earlier exchange about who owns the sword. We kept the art and music, checked all 25 captions and listened through the final 38-second mix.

## Requirements and limitations

- Use an agent that supports Agent Skills. The tested setup uses Windows and Python 3.12. Install FFmpeg and FFprobe for export checks.
- Install the tools and models you need separately. Examples include Manim for animated diagrams, Blender for 3D scenes and Qwen3-TTS for Mandarin dialogue. ComfyUI also requires your own workflows and integration scripts.
- Supply your own assets and review the final cut. Automated checks can flag timing issues, but you still need to judge the acting, lip sync and subtitle placement.

## FAQ

**Can I start with one scene?**

Yes. Give your agent a short script and ask for a shot list and a preview of the hardest moment. For a dialogue scene, try the question and reply together.

**Can I keep the pictures if I change a voice?**

Yes. Keep the artwork, record the new lines and adjust the cuts, mouth movements and captions to match. If you change the actor, record all of that character’s lines again.

**Can I use it for paid work?**

The original scripts and templates use the MIT license. Check the rights for your tools, models, voices and media separately. For paid work, supply cleared audio. The MusicGen and AudioLDM examples are for noncommercial tests only.

## Use cases

Science explainers, vertical motion comics, Mandarin dialogue retakes, animated product films, storybook shorts, game concept trailers

## Tags

Video Editing, Animation, Explainer Videos, Motion Comics, Mandarin Dubbing, Storyboarding, FFmpeg

# 中文

## 商品简介

Video Shot 是一款面向 Windows 创作者的 Codex 视频制作技能。做科普时，可以先试播最难讲清的几秒动画。做竖屏漫剧时，可以让两种声线试演同一句中文台词，选好角色后逐句重录、按镜头修改。下载包提供脚本、可编辑模板和中文指南。五部样片仅供展示，制作软件和模型需另装。

## 短版动态

一刀落下，一头鲸吹起月亮。中间还藏着一把不听主人号令的剑。

把我们用 Video Shot 做的五部短片剪进了 28.5 秒。记得开声音，听听第 6 秒那对姐弟怎么争一把剑。为了让弟弟听着有年轻人的锐气、姐姐一句反问就能压住场，我们把整集 16 句台词都重配了。

你最想看哪一部的制作过程？

## 动态标题

《照雪认主》只有 38 秒，为什么把 16 句台词全重录了？

## 动态正文

“听我号令。剑来！”

雪地里的剑纹丝不动。银发女子轻声招呼它。

“照雪。好久不见。”

剑飞到了她身边，剑身上亮起了“沈昭”二字。沈砚明明记得，姐姐十年前就死了。

《照雪认主》第一版里，沈砚听着年纪偏大。姐姐那句“你的剑？”本来要带点讥讽，尾音却挑得太尖，少了几分从容。

这次用 Video Shot 给姐弟俩各试了两种声线，藏起名字听同一句对白。选定后重配了全部 16 句，保留原画和音乐，重新剪了 27 个镜头。成片只有 38 秒，留意两处停顿。弟弟发令，等了近半秒才喊出“剑来”。轮到他求饶，姐姐那句“谁逼的？”几乎贴着他的话尾追了上来。

另外四部也各有一瞬间值得细看。《斩影》里两把刀迎面相撞，《曜隙 50》里七枚镜片合拢，《掠日线》里飞行器侧身穿过即将合上的闸门。到了《吹月亮的鲸》，鲸背上的一点金光慢慢升空，变成了一轮月亮。

想从一小段开始的话，试试把最难演的一句交给 Video Shot，让两个声音各说一次，再决定谁来演。

五部短片用于展示创作过程。技能包含制作脚本、模板和中文指南，制作软件与模型需另装。
