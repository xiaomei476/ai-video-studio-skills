"""Windows CPU shot. Copy run.py and scene.py to a fresh project work folder.
Run keys, inspect all PNGs, then render --approved and check. Add --plan to preview.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time

ROOT = Path(__file__).resolve().parent
MANIM = Path(os.environ['VIDEO_SHOT_MANIM'])
PYTHON = MANIM.with_name("python.exe")
KEYS = (0, 39, 95)
FPS, NFRAMES = 24, 96
CLIP = ROOT / "clip.mp4"
TMP = ROOT / "tmp"
KEY_DIR = ROOT / "keys"
QA = ROOT / "qa"
LOG = ROOT / "run.jsonl"
STATE = ROOT / "tmp" / "keys.json"
RENDER = [MANIM, "render", "--silent", "--renderer", "cairo", "--disable_caching",
          "--progress_bar", "none", "-v", "ERROR", "--media_dir", "tmp/manim",
          "-r", "1920,1080", "--fps", str(FPS)]
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
           CUDA_VISIBLE_DEVICES="-1", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
for key in ("TEMP", "TMP", "TMPDIR", "XDG_CACHE_HOME", "MPLCONFIGDIR", "APPDATA",
            "LOCALAPPDATA", "USERPROFILE", "HOME", "PIP_CACHE_DIR"):
    ENV[key] = str(TMP)
ENV.pop("MANIM_SHOT_FRAME", None)


def record(**data):
    entry = dict(time=time.strftime("%Y-%m-%dT%H:%M:%S%z"), **data)
    with LOG.open("a", encoding="utf-8") as out:
        out.write(json.dumps(entry, ensure_ascii=False) + "\n")


def command(cmd, frame=None, binary=False):
    argv = list(map(str, cmd))
    env = ENV.copy()
    if frame is not None:
        env["MANIM_SHOT_FRAME"] = str(frame)
    print((f"frame={frame} " if frame is not None else "") + sp.list2cmdline(argv), flush=True)
    if args.plan:
        return
    start = time.perf_counter()
    proc = sp.run(argv, cwd=ROOT, env=env, capture_output=True)
    stderr = proc.stderr.decode("utf-8", "replace")
    stdout = "" if binary else proc.stdout.decode("utf-8", "replace")
    record(command=argv, frame=frame, seconds=round(time.perf_counter()-start, 3),
           exit=proc.returncode, stdout=stdout, stderr=stderr)
    if stderr:
        print(stderr, file=sys.stderr)
    if stdout:
        print(stdout)
    proc.check_returncode()
    return proc.stdout


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def hashes():
    files = [ROOT/"scene.py", ROOT/"run.py", *(KEY_DIR/f"{i:03d}.png" for i in KEYS)]
    return {str(f.relative_to(ROOT)): digest(f) for f in files}


def keys():
    command([PYTHON, "-B", "-c",
             "import sys,manim,manimpango,cairo;print(sys.version,'Manim',manim.__version__,"
             "'ManimPango',manimpango.__version__,'Cairo',cairo.cairo_version_string())"])
    if not args.plan:
        KEY_DIR.mkdir(exist_ok=True)
    for frame in KEYS:
        name = f"{frame:03d}"
        command([*RENDER, "--format", "png", "-o", name, "scene.py", "Growth"], frame)
        if not args.plan:
            (TMP/f"manim/images/scene/{name}.png").replace(KEY_DIR/f"{name}.png")
    if not args.plan:
        STATE.write_text(json.dumps(hashes(), indent=2), encoding="utf-8")


def require_keys():
    if not STATE.is_file() or json.loads(STATE.read_text(encoding="utf-8")) != hashes():
        raise RuntimeError("Inputs or previews changed. Run keys and review the new images.")


def render():
    if not args.plan:
        if not args.approved:
            raise RuntimeError("Inspect all three previews before render --approved")
        require_keys()
    command([*RENDER, "--format", "mp4", "--video-codec", "libx264",
             "--pixel-format", "yuv420p", "--encoder-option", "crf=16",
             "-o", "clip", "scene.py", "Growth"])
    if not args.plan:
        require_keys()
        # Path.rename refuses to overwrite an existing destination on Windows.
        (TMP/f"manim/videos/scene/1080p{FPS}/clip.mp4").rename(CLIP)


def check():
    if not args.plan:
        require_keys()
        QA.mkdir(exist_ok=True)
    for tool in ("ffprobe", "ffmpeg"):
        command([tool, "-version"])
    probe = command(["ffprobe", "-v", "error", "-show_entries",
                     "stream=codec_type,codec_name,width,height,pix_fmt,avg_frame_rate,"
                     "nb_frames,duration,start_time", "-of", "json", "clip.mp4"])
    decoder = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-xerror",
               "-hwaccel", "none", "-i"]
    command([*decoder, "clip.mp4", "-vf", "scale=320:180,tile=4x6",
             "-fps_mode", "passthrough", "-y", "qa/grid-%02d.png"])
    raw = ["-vf", "scale=320:180", "-pix_fmt", "rgb24", "-fps_mode", "passthrough",
           "-f", "rawvideo", "pipe:1"]
    video = command([*decoder, "clip.mp4", *raw], binary=True)
    refs = {i: command([*decoder, f"keys/{i:03d}.png", *raw], binary=True) for i in KEYS}
    if args.plan:
        return
    stream, = json.loads(probe)["streams"]  # Exactly one stream, with no audio.
    expected = dict(codec_type="video", codec_name="h264", width=1920, height=1080,
                    pix_fmt="yuv420p", avg_frame_rate=f"{FPS}/1", nb_frames=str(NFRAMES))
    if (any(stream[k] != v for k, v in expected.items()) or float(stream["start_time"]) != 0
            or abs(float(stream["duration"]) - NFRAMES/FPS) > .001):
        raise RuntimeError(f"Unexpected media properties: {stream}")
    size = 320 * 180 * 3
    if len(video) != size * NFRAMES:
        raise RuntimeError("Incomplete full decode")
    frames = [video[n*size:(n+1)*size] for n in range(NFRAMES)]
    if any(max(f) < 100 for f in frames):
        raise RuntimeError("Dark frame during decode")
    # Match each actual frame to its own PNG, also ruling out a swapped sequence.
    errors = {}
    for i, ref in refs.items():
        if len(ref) != size:
            raise RuntimeError(f"Invalid still image: {i}")
        delta = {j: round(sum(abs(a-b) for a, b in zip(ref, frames[j])) / size, 3) for j in KEYS}
        if min(delta, key=delta.get) != i or delta[i] > 3:
            raise RuntimeError(f"Frame {i} fails key comparison: {delta}")
        errors[i] = delta
    result = dict(sha256=digest(CLIP), decoded=len(frames), stream=stream, key_rgb_mae=errors)
    print(json.dumps(result, indent=2))
    record(verified=result)


def main():
    if not args.plan:
        for target in (KEY_DIR, TMP, CLIP, QA, LOG, STATE, TMP/"manim"):
            if not target.resolve().is_relative_to(ROOT):
                raise ValueError(f"Path outside the shot: {target}")
        if CLIP.exists() and args.action != "check":
            raise FileExistsError("Use a new shot folder. Existing clip.mp4 is preserved.")
        TMP.mkdir(exist_ok=True)
    start = time.perf_counter()
    code = 1
    try:
        {"keys": keys, "render": render, "check": check}[args.action]()
        code = 0
    finally:
        if not args.plan:
            record(action=args.action, driver=sys.executable, argv=sys.argv,
                   cwd=str(ROOT), exit=code, seconds=round(time.perf_counter()-start, 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["keys", "render", "check"])
    parser.add_argument("--approved", action="store_true")
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()
    main()
