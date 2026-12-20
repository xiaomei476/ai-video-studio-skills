"""MoviePy 2 straight cuts. The parent checks stream compatibility before launch."""
from contextlib import ExitStack
from pathlib import Path
import sys
from moviepy import VideoFileClip, concatenate_videoclips


def main(output, *paths):
    with ExitStack() as stack:
        clips = [stack.enter_context(VideoFileClip(path, audio_fps=48000)) for path in paths]
        cut = stack.enter_context(concatenate_videoclips(clips, method="chain"))
        cut.write_videofile(output, fps=clips[0].fps, codec="libx264", preset="fast", audio_codec="aac",
                            audio_fps=48000, temp_audiofile=str(Path(output).with_suffix(".m4a")),
                            ffmpeg_params=["-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart"],
                            logger=None)


if __name__ == "__main__":
    main(*sys.argv[1:])
