"""Per-shot planning and execution for video-shot. Run from a project's work directory."""
import argparse
import contextlib
import ctypes
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess as sp
import sys
import tempfile
import time
from fractions import Fraction

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULTS = HERE / "studio.local.json"
LEGACY = {"manim", "board", "blender", "motion", "hyperframes", "edit", "drama", "comfy"}
MEDIA = {"voice", "three", "moviepy", "ffmpeg", "losslesscut", "resolve", "music", "sfx"}
BUDGET = {"three": 1536, "blender": 3072, "board": 3072, "comfy": 5376,
          "music": 3072, "sfx": 3072, "voice": 4608}
MASTER_TASK = r"配母带|封装母带|母带封装|挂母带|audio master|mux audio"
RULES = (
    ("ffmpeg", MASTER_TASK),
    ("resolve", r"达芬奇|resolve|可编辑时间线|交接调色|\.xml\b"),
    ("losslesscut", r"losslesscut|无损|粗剪|切段表|标记剪点"),
    ("sfx", r"环境声|环境音|音效|拟音|sfx|foley|ambience|sound effect"),
    ("music", r"配乐|音乐生成|伴奏|bgm|musicgen|soundtrack"),
    ("voice", r"中文配音|情绪配音|合成对白|生成干声|台词合成|qwen3[- ]tts"),
    ("drama", r"角色配音|台词|漫剧|声线|口型|独白|旁白|对白"),
    ("edit", r"混音|字幕|压低音乐|对白混剪|音画同步"),
    ("moviepy", r"moviepy|拼接|串接|合并视频|蒙太奇|顺剪|快剪|剪辑"),
    ("ffmpeg", r"ffmpeg|转码|重编码"),
    ("board", r"电路板|pcb|铜线走向"),
    ("manim", r"manim|公式|矩阵|坐标系|数学|算法步骤|函数图"),
    ("comfy", r"图生视频|文生图|wan\b|comfyui|角色原画"),
    ("three", r"three\.?js|webgl|粒子|点云|星轨|星空|实时三维|程序化|3d 飞越|光轨"),
    ("blender", r"blender|刚体|流体|光追|产品微距|工业剖面|结构爆炸|材质|写实三维|3d|三维"),
    ("hyperframes", r"hyperframes|网页|对话框|网页交互|界面演示"),
    ("motion", r"图标|二维动效|文字动效|转场|标题动画"),
)


def config():
    if DEFAULTS.exists():
        for name, value in json.loads(DEFAULTS.read_text(encoding="utf-8-sig")).items():
            if name.startswith("VIDEO_SHOT_"):
                os.environ.setdefault(name, value)
    names = ("TTS_PY TTS_MODEL TTS_CACHE TTS_REVISION CAMPPLUS VOICE_QA_PACKAGES NODE PLAYWRIGHT THREE CHROME MOVIEPY LOSSLESSCUT AUDIO_ROOT AUDIO_PY BLENDER BLENDER_MCP "
             "MANIM INKSCAPE HYPERFRAMES COMFY_APP WORKFLOW_ROOT RESOLVE RESOLVE_MODULES").split()
    return {k: os.environ["VIDEO_SHOT_"+k] for k in names if "VIDEO_SHOT_"+k in os.environ}


def exists(path):
    return bool(path) and Path(path).is_file()


def doctor(cfg):
    def has(key, name):
        return bool(cfg.get(key)) and (Path(cfg[key]) / name).is_file()
    import runpy
    audio_script = HERE / "audio_studio.py"
    tts_script = HERE / "voice_studio.py"
    tts_files = runpy.run_path(str(tts_script))["REQUIRED"] if tts_script.exists() else ()
    requirements = runpy.run_path(str(audio_script))["REQUIRED"] if audio_script.exists() else {}
    def audio_ready(kind, repo):
        return (kind in requirements and exists(cfg.get("AUDIO_PY", sys.executable)) and
                all(has("AUDIO_ROOT", f"models/{repo}/{f}") for f in requirements[kind]))
    ff = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    return dict(
        voice=exists(cfg.get("TTS_PY")) and bool(tts_files) and bool(cfg.get("TTS_REVISION"))
              and all(has("TTS_MODEL", f) for f in tts_files),
        ffmpeg=ff,
        moviepy=ff and exists(cfg.get("MOVIEPY")) and (HERE / "studio_edit.py").is_file(),
        three=ff and has("THREE", "build/three.module.js") and has("THREE", "build/three.core.js")
              and has("PLAYWRIGHT", "package.json") and exists(cfg.get("CHROME"))
              and bool(shutil.which(cfg.get("NODE", "node"))),
        losslesscut=ff, losslesscut_gui=has("LOSSLESSCUT", "App/LosslessCut.exe"),
        resolve=ff and (HERE / "resolve_bridge.py").is_file(),
        resolve_mcp=has("RESOLVE", "ResolveMCP.exe"),
        blender_mcp=has("BLENDER_MCP", "Start-BlenderMCP.ps1"),
        blender=exists(cfg.get("BLENDER")), board=exists(cfg.get("BLENDER")) and bool(
            shutil.which(cfg.get("INKSCAPE", "inkscape"))),
        comfy=has("COMFY_APP", "ComfyUI/main.py") and has("COMFY_APP", "python_embeded/python.exe")
              and all(has("WORKFLOW_ROOT", "source/"+p) for p in (
                  "cherry_comic_mcp.py", "workflows/comfy_bootstrap.py", "workflows/models.yaml")),
        manim=exists(cfg.get("MANIM")), motion=has("PLAYWRIGHT", "package.json"),
        hyperframes=has("HYPERFRAMES", "node_modules/hyperframes/bin/hyperframes.mjs"),
        drama=(HERE / "check_drama.py").is_file(), edit=ff and (ROOT / "assets/edit/cut.py").is_file(),
        music=audio_ready("music", "musicgen-small"), sfx=audio_ready("sfx", "audioldm-s-full-v2"))


def free_gpu():
    try:
        line = sp.check_output(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                               stderr=sp.DEVNULL, timeout=5).splitlines()[0]
        return int(line)
    except (ValueError, IndexError, OSError, sp.SubprocessError):
        return None


@contextlib.contextmanager
def gpu_slot(wait):
    # One lock across installed and source dispatchers in this Windows session.
    if os.name != "nt":
        yield False
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.ReleaseMutex.argtypes = kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    h = kernel.CreateMutexW(None, 0, r"Local\VideoShotStudioGpu1")
    held = False
    try:
        held = bool(h) and kernel.WaitForSingleObject(h, int(wait*1000)) in (0, 128)
        yield held
    finally:
        if held:
            kernel.ReleaseMutex(h)
        if h:
            kernel.CloseHandle(h)


def voice_slot(stack, external, required, wait):
    """Bound the total wait for the Windows lock, other renderers and free VRAM."""
    deadline = time.monotonic() + wait
    while True:
        held = stack.enter_context(gpu_slot(max(0, deadline - time.monotonic())))
        busy = external is not None and external.exists()
        free = free_gpu() if held and not busy else None
        if held and not busy and free is not None and free >= required:
            return True, False, free
        # Do not hold the dispatcher's mutex while another task finishes.
        stack.close()
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not held:
            return False, busy, free
        time.sleep(min(2, remaining))


def select(task, inputs, forced, ready, free, reserve, device="auto", commercial=False, no_fallback=False, prompt=""):
    match = next(((key, m.group()) for key, pattern in RULES if (m := re.search(pattern, task, re.I))), None)
    if forced:
        engine, reason = forced, "指定引擎"
    elif match:
        engine, reason = match
    elif inputs and inputs[0].suffix.lower() == ".html":
        engine, reason = "three", "WebGL HTML"
    elif inputs and all(p.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"} for p in inputs):
        engine, reason = "moviepy", "同规格视频"
    else:
        return dict(task=task, engine=None, ready=False, reason="请补充可见动作、素材格式或指定工具")
    budget = BUDGET.get(engine, 0)
    need = budget + reserve if budget else 0
    mode = "gpu" if need and device != "cpu" and (free or 0) >= need else "cpu"
    fallback = None
    if engine == "moviepy":
        fallback = "ffmpeg"
        if not ready.get(engine) and ready.get(fallback) and not forced and not no_fallback:
            engine, fallback, reason = "ffmpeg", None, reason + " · MoviePy 不可用"
    elif need and mode == "gpu" and engine not in {"comfy", "blender", "board", "voice"}:
        fallback = "cpu"
    if no_fallback:
        fallback = None
    available = ready.get(engine, False)
    if engine == "voice" and mode == "cpu" and device != "cpu":
        available, reason = False, "显存不足，保留原班声线，待空闲时重排。CPU 须显式指定并核实内存。"
    if engine == "comfy" and mode == "cpu":
        available, reason = False, "等待显存再运行 ComfyUI"
    context = re.sub(r"非商用|非商业|不商用|不用于商业用途|non[- ]commercial", "", task+" "+prompt, flags=re.I)
    if engine in {"sfx", "music"} and (commercial or re.search(
        r"商用|商业|广告|付费交付|commercial|paid campaign|brand advert|仅用授权曲库|网上找|禁止生成|不要生成", context, re.I
    )):
        available, reason = False, "改用已有授权音乐或音效，禁用本地非商用权重"
    if need and device == "gpu" and mode != "gpu":
        available, reason = False, "强制 GPU，预算不足或未知"
    return dict(task=task, engine=engine, ready=available, reason=reason, device=mode,
                required_free_mib=need, fallback=fallback, mode="existing_job" if engine in LEGACY else "media")


def local(path, *, new=False):
    p = Path(path)
    base = Path.cwd().resolve()
    win = PureWindowsPath(path)
    if (p.anchor or win.anchor or ".." in win.parts or ":" in str(path) or p == Path(".")
            or any(PureWindowsPath(part).is_reserved() or part.endswith((" ", ".")) for part in win.parts)):
        raise ValueError(f"Expected a relative work path: {p}")
    full = (base/p).resolve()
    if not full.is_relative_to(base) or full == base or any(
        q.is_symlink() or getattr(q, "is_junction", lambda: False)() for q in [base/p, *(base/x for x in p.parents)]
    ):
        raise ValueError(f"Path escapes job: {p}")
    if new and full.exists():
        raise ValueError(f"Choose a new version: {p}")
    if not new and not full.exists():
        raise ValueError(f"Missing: {p}")
    return full


def probe(path):
    data = json.loads(sp.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                                      "-of", "json", str(path)], timeout=30))
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if not video:
        raise ValueError(f"No video stream: {path}")
    audio = [s for s in data["streams"] if s["codec_type"] == "audio"]
    fps = Fraction(video["avg_frame_rate"])
    duration = float(video.get("duration", data["format"].get("duration", 0)))
    frames = int(video.get("nb_frames", round(duration*fps)))
    if not fps or not math.isfinite(duration) or duration <= 0 or frames <= 0:
        raise ValueError("Need a finite clip with a known frame rate")
    return dict(size=(video["width"], video["height"]), fps=fps, duration=duration, frames=frames,
                audio=len(audio), channels=audio[0]["channels"] if audio else 0)


def write_segments(file, dest, spans):
    if dest.parent != file.parent or dest.suffix.lower() != ".llc":
        raise ValueError("Put .llc beside the media")
    duration = probe(file)["duration"]
    cuts = []
    for span in spans or [f"0:{duration}"]:
        start, end, *name = span.split(":", 2)
        a, b = float(start), float(end)
        if not 0 <= a < b <= duration + 1e-6:
            raise ValueError(f"Outside media duration: {span}")
        cuts.append(dict(start=a, end=b, name=name[0] if name else str(len(cuts)+1)))
    data = dict(version=2, mediaFileName=file.name, cutSegments=cuts)
    with dest.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def ffmpeg_join(inputs, audio, dest):
    args = ["ffmpeg", "-v", "error", "-nostdin", "-n"]
    labels, filters = [], []
    for i, path in enumerate(inputs):
        args += ["-i", str(path)]
        filters.append(f"[{i}:v:0]setpts=PTS-STARTPTS[v{i}]")
        labels.append(f"[v{i}]")
        if audio:
            filters.append(f"[{i}:a:0]aresample=48000,asetpts=PTS-STARTPTS[a{i}]")
            labels.append(f"[a{i}]")
    filters.append("".join(labels)+f"concat=n={len(inputs)}:v=1:a={int(audio)}[v]"+("[a]" if audio else ""))
    args += ["-filter_complex", ";".join(filters), "-map", "[v]"]
    if audio:
        args += ["-map", "[a]", "-c:a", "aac"]
    return args + ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart", str(dest)]


def mux_master(video, wav, dest):
    fmt = probe(video)
    data = json.loads(sp.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(wav)],
                                      timeout=30))
    tracks = data["streams"]
    if (wav.suffix.lower() != ".wav" or len(tracks) != 1 or tracks[0]["codec_type"] != "audio"
            or tracks[0].get("channels") not in (1, 2)):
        raise ValueError("Use one mono or stereo WAV master")
    track = tracks[0]
    length = float(track["duration"]) if "duration" in track else 0
    tolerance = 1 / float(fmt["fps"])
    if (not math.isfinite(length) or abs(length - fmt["duration"]) > tolerance + 1e-6
            or abs(fmt["frames"] / float(fmt["fps"]) - fmt["duration"]) > tolerance + 1e-6):
        raise ValueError(f"Master {length:.4f}s and picture {fmt['duration']:.4f}s must match within one frame")
    command = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", video, "-i", wav, "-map", "0:v:0",
               "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", dest]
    return command, {**fmt, "audio": 1, "master_seconds": length, "channels": track["channels"]}


def build(a, cfg, choice, stage, inputs):
    key, device = choice["engine"], choice["device"]
    py = [sys.executable, "-B"]
    if key == "voice":
        if (not a.cast or a.job or len(inputs) != 1 or not a.output or not 0 <= a.seed < 2**32
                or a.start_frame or a.audio_master):
            raise ValueError("Use one --input lines.json --cast cast.json --output take/manifest.json")
        cast = local(a.cast)
        out = local(a.output, new=True)
        if out.name != "manifest.json" or out.parent.exists():
            raise ValueError("Use a new take directory with a manifest.json file")
        import runpy
        voice = runpy.run_path(str(HERE/"voice_studio.py"))
        voice["validate"](voice["read"](inputs[0]), voice["read"](cast))
        return [cfg["TTS_PY"], "-B", HERE/"voice_studio.py", "--input", a.input[0],
                "--cast", a.cast, "--output", a.output, "--seed", str(a.seed),
                "--device", "cuda" if device == "gpu" else "cpu"], None
    if a.start_frame and key != "three":
        raise ValueError("--start-frame is for Three.js shots")
    if a.audio_master and (key != "ffmpeg" or len(inputs) != 1):
        raise ValueError("--audio-master requires one video input and FFmpeg")
    if key in LEGACY:
        if not a.job or a.output or len(inputs) > 1:
            raise ValueError("Use --job for an existing shot, no --output")
        if key != "comfy" and not local(a.job).is_dir():
            raise ValueError("Existing job expected")
        args = py + [HERE/"route.py", key, a.stage, a.job]
        if key in {"blender", "board"}:
            args += ["--device", "OPTIX" if device == "gpu" else "CPU"]
        if key == "comfy":
            if a.stage == "render" and not a.approved:
                raise ValueError("Review the first frame before rendering")
            if a.stage in ("plan", "render"):
                local(a.job, new=True)
            else:
                local(a.job)
            args += ["--model", a.model, "--text", a.text or a.task, "--seed", str(a.seed)]
        if a.approved:
            args += ["--approved"]
        if inputs:
            args += ["--input", inputs[0]]
        return args, None
    if not a.output or a.job:
        raise ValueError("Use a new relative --output")
    out = local(a.output, new=True)
    ext = {"music": ".wav", "sfx": ".wav", "losslesscut": ".llc", "resolve": ".xml"}.get(key, ".mp4")
    if out.suffix.lower() != ext:
        raise ValueError(f"Expected {ext}")
    if key in {"sfx", "music"}:
        if (not a.text or not 1 <= len(a.text.strip()) <= 300 or inputs or a.seconds is None
                or not 1 <= a.seconds <= 10 or not 0 <= a.seed < 2**32):
            raise ValueError("For audio use --text and --seconds 1..10 without --input")
        return [cfg.get("AUDIO_PY", sys.executable), "-B", HERE/"audio_studio.py", key, "--text", a.text,
                "--seed", str(a.seed), "--seconds", str(a.seconds), "--output", a.output,
                "--device", "cuda" if device == "gpu" else "cpu"], None
    if not inputs or any(not p.is_file() for p in inputs):
        raise ValueError("Supply local --input files")
    if key == "resolve":
        return py + [HERE/"resolve_bridge.py"] + [v for p in a.input for v in ("--input", p)] + [
            "--output", a.output], None
    if key == "losslesscut":
        if len(inputs) != 1:
            raise ValueError("One .llc per source")
        return ["write_segments", inputs[0], out, *a.span], None
    dest = stage/(key+"-"+device+".mp4")
    if a.audio_master:
        return mux_master(inputs[0], local(a.audio_master), dest)
    if key == "three":
        if len(inputs) != 1 or inputs[0].suffix.lower() != ".html" or not a.frames:
            raise ValueError("Use one trusted HTML document and --frames")
        return [cfg.get("NODE", "node"), HERE/"studio_render.cjs", inputs[0], dest,
                str(a.fps), str(a.frames), device, str(a.start_frame)], dict(frames=a.frames, audio=0, fps=Fraction(a.fps))
    clips = [probe(p) for p in inputs]
    fmt = clips[0]
    if any(c[k] != fmt[k] for c in clips for k in ("size", "fps", "audio", "channels")) or (
        fmt["audio"] > 1 or fmt["channels"] > 2):
        raise ValueError("Normalize video size, frame rate and sound tracks first. Use edit for mixed timelines.")
    expected = {**fmt, "frames": sum(c["frames"] for c in clips)}
    if key == "moviepy":
        return [cfg["MOVIEPY"], "-B", HERE/"studio_edit.py", dest, *inputs], expected
    return ffmpeg_join(inputs, fmt["audio"], dest), expected


def checked(command, env, run, attempt):
    args = list(map(str, command))
    log = run / f"attempt-{attempt}.log"
    result = {"command": args, "exit": 1}
    try:
        with log.open("wb") as f:
            cp = sp.run(args, env=env, stdout=f, stderr=sp.STDOUT, timeout=3600)
            result["exit"] = cp.returncode
        if cp.returncode:
            raise RuntimeError(log.read_text(encoding="utf8", errors="replace")[-900:])
    except (sp.TimeoutExpired, OSError, RuntimeError) as err:
        result["error"] = str(err)
        raise RuntimeError(str(err)) from err
    finally:
        (run/f"attempt-{attempt}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")


def validate_movie(dest, expected):
    got = probe(dest)
    if (got["frames"] != expected["frames"] or got["audio"] != expected["audio"]
            or abs(got["fps"] - expected["fps"]) > 0.001
            or got["size"] != expected.get("size", got["size"])):
        raise RuntimeError(f"Output mismatch: {got}, expected {expected}")
    if "master_seconds" in expected:
        audio = json.loads(sp.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0",
                                             "-show_streams", "-of", "json", str(dest)], timeout=30))["streams"][0]
        duration = float(audio.get("duration", 0))
        if (got["channels"] != expected["channels"] or not math.isfinite(duration)
                or abs(duration - expected["master_seconds"]) > 1024 / int(audio["sample_rate"]) + 0.001
                or abs(float(audio.get("start_time", 0))) > 1 / float(got["fps"])):
            raise RuntimeError("Unexpected master duration, channel count or start time")
    sp.run(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(dest), "-f", "null", "-"],
           check=True, timeout=600)


def run_job(a, cfg, choice, inputs, run, record, resources):
    out = local(a.output, new=True) if a.output else None
    env = dict(os.environ, TEMP=str(run), TMP=str(run), TMPDIR=str(run), PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1", XDG_CACHE_HOME=str(run),
               IMAGEIO_FFMPEG_EXE=shutil.which("ffmpeg") or "ffmpeg")
    for attempt in (1, 2):
        command, expected = build(a, cfg, choice, run, inputs)
        record["attempts"].append({"engine": choice["engine"], "device": choice["device"],
                                   "command": list(map(str, command))})
        if out and choice["engine"] != "voice":
            out.parent.mkdir(parents=True, exist_ok=True)
        if choice["engine"] == "losslesscut":
            write_segments(inputs[0], out, a.span)
            return
        try:
            checked(command, env, run, attempt)
            if expected:
                dest = run / (choice["engine"] + "-" + choice["device"] + ".mp4")
                validate_movie(dest, expected)
                # No clobber, even if another worker produced the requested name during rendering.
                if os.name == "nt":
                    dest.rename(out)
                else:
                    os.link(dest, out)
                    dest.unlink()
            if out and (not out.is_file() or not out.stat().st_size):
                raise RuntimeError("Output missing or empty")
            return
        except (RuntimeError, sp.SubprocessError, ValueError) as err:
            record["attempts"][-1]["error"] = str(err)
            fallback = choice.get("fallback")
            if (not fallback or attempt == 2 or (out and out.exists()) or
                    (fallback == "cpu" and a.device == "gpu") or a.no_fallback):
                raise
            if fallback == "cpu":
                resources.close()
                choice = {**choice, "device": "cpu", "fallback": None}
            else:
                choice = {**choice, "engine": fallback, "fallback": None}


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str), flush=True)


def execute(a):
    cfg = config()
    ready = doctor(cfg)
    free = free_gpu()
    if a.action == "doctor":
        emit(dict(free_mib=free, files=ready, paths=cfg, reserve_mib=a.reserve, tool="video-shot"))
        return
    cwd = Path.cwd().resolve()
    if "work" not in [s.lower() for s in cwd.parts[:-1]] or cwd.is_relative_to(ROOT):
        raise ValueError("Start in project/work/<run>")
    if (not a.audio_master and len(a.input) == 2 and Path(a.input[1]).suffix.lower() == ".wav"
            and re.search(MASTER_TASK, a.task, re.I)):
        a.audio_master = a.input.pop()
    if a.cast:
        if a.engine and a.engine != "voice":
            raise ValueError("Use --cast with the voice engine")
        a.engine = "voice"
    if a.audio_master:
        if a.engine and a.engine != "ffmpeg":
            raise ValueError("Select FFmpeg or omit --engine for --audio-master")
        a.engine = "ffmpeg"
        local(a.audio_master)
    inputs = [local(p) for p in a.input]
    if a.script and (a.action != "plan" or a.task):
        raise ValueError("Use --script for planning only, one shot per line")
    tasks = ([line.strip() for line in local(a.script).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
             if a.script else [a.task or ""])
    if not tasks or (not tasks[0] and not inputs and not a.engine):
        raise ValueError("Supply --task, --input or --engine")
    def pick(task, available):
        return select(task, inputs, a.engine, ready, available, a.reserve, a.device, a.commercial, a.no_fallback, a.text or "")
    choices = [pick(task, free) for task in tasks]
    if a.action == "plan":
        if not a.script and (a.output or a.job) and choices[0]["ready"]:
            command, _ = build(a, cfg, choices[0], Path("<run>"), inputs)
            choices[0]["command"] = list(map(str, command))
        emit(dict(free_mib=free, shots=choices))
        return
    first = choices[0]
    if not first["engine"]:
        raise ValueError(first["reason"])
    if a.output:
        local(a.output, new=True)
    cache = cwd / ".studio"
    if cache.is_symlink() or getattr(cache, "is_junction", lambda: False)() or cache.resolve() != cache:
        raise ValueError("Invalid run log folder")
    cache.mkdir(exist_ok=True)
    before = set(cwd.iterdir())
    run = Path(tempfile.mkdtemp(prefix="job-", dir=cache))
    record = dict(log=run, cwd=cwd, status=1, attempts=[], plan=first)
    try:
        wants_gpu = first["engine"] in BUDGET and a.device != "cpu"
        with contextlib.ExitStack() as resources:
            external = Path(cfg["WORKFLOW_ROOT"]) / "work/cherry-comic-gpu.lock" if cfg.get("WORKFLOW_ROOT") else None
            if wants_gpu and first["engine"] == "voice" and ready.get("voice"):
                held, busy, current = voice_slot(resources, external, first["required_free_mib"], a.wait)
            else:
                held = resources.enter_context(gpu_slot(a.wait)) if wants_gpu else False
                busy = external is not None and external.exists()
                current = free_gpu() if held and not busy else None
            record["external_lock_present"] = busy
            choice = pick(tasks[0], current)
            if busy and wants_gpu and first["engine"] == "voice" and not choice["ready"]:
                choice["reason"] = "其他渲染任务仍持有 GPU 锁，保留原角色，稍后重试"
            if choice["device"] != "gpu":
                resources.close()
                held = False
            record.update(free_mib=current, gpu_lock=held, selected=choice)
            if not choice["ready"]:
                raise ValueError(f"{choice['engine']} unavailable: {choice['reason']}. Check auto doctor.")
            run_job(a, cfg, choice, inputs, run, record, resources)
            record["status"] = 0
    except Exception as err:
        record["error"] = str(err)
        raise
    finally:
        allowed = {cwd/Path(p).parts[0] for p in (a.output, a.job) if p and Path(p).parts}
        record["unexpected_new_top_level"] = sorted(map(str, set(cwd.iterdir()) - before - allowed))
        (run/"receipt.json").write_text(json.dumps(record, ensure_ascii=False, default=str, indent=2), encoding="utf8")
        emit(record)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("doctor", "plan", "run"))
    parser.add_argument("--task", default="")
    parser.add_argument("--script")
    parser.add_argument("--cast", help="Fixed CustomVoice speaker bindings by role")
    parser.add_argument("--input", action="append", default=[])
    parser.add_argument("--output")
    parser.add_argument("--engine", choices=sorted(MEDIA | LEGACY))
    parser.add_argument("--span", action="append", default=[])
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--start-frame", type=int, default=0)
    parser.add_argument("--audio-master", help="Replace sound with an aligned mono or stereo WAV, copy picture")
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--text")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--reserve", type=int, default=768)
    parser.add_argument("--device", choices=("auto", "cpu", "gpu"), default="auto")
    parser.add_argument("--wait", type=int, default=0)
    parser.add_argument("--job")
    parser.add_argument("--model", choices=("wan", "h3", "moss", "canny"), default="wan")
    parser.add_argument("--stage", choices=("plan", "keys", "render", "check", "sound"), default="keys")
    parser.add_argument("--approved", action="store_true")
    parser.add_argument("--no-fallback", action="store_true")
    parser.add_argument("--commercial", action="store_true")
    a = parser.parse_args(argv)
    if (not 0 <= a.start_frame <= 10000000 or not 0 <= a.wait <= 600 or not 0 <= a.reserve <= 1048576 or not 1 <= a.fps <= 240
            or a.frames is not None and not 1 <= a.frames <= 1000000):
        parser.error("Invalid --start-frame, --wait, --reserve, --fps or --frames")
    try:
        execute(a)
    except (ValueError, OSError, RuntimeError, sp.SubprocessError, ArithmeticError) as err:
        parser.error(str(err))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
