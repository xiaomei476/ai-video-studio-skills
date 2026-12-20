"""Check H.264/AAC with ffprobe and FFmpeg. Use --size, --fps and --frames for a custom edit."""

import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile


FPS = 24
TARGET = 9.75


def run(*args):
    result = subprocess.run(args, capture_output=True, encoding="utf-8",
                            errors="replace", stdin=subprocess.DEVNULL, timeout=120)
    if result.returncode:
        raise RuntimeError(f"{args[0]} exited {result.returncode}: {result.stderr[-2000:]}")
    return result


def black_ranges(log, frames):
    """Read actual decoded frame numbers. At EOF blackdetect's last time is inclusive."""
    marker = re.compile(r"\[Parsed_metadata_\d+ @ [^]]+\] frame:\s*(\d+)\b")
    current = None
    opened = None
    result = []
    for line in log.splitlines():
        match = marker.search(line)
        if match:
            current = int(match[1])
        if "lavfi.black_start=" in line:
            if opened is not None or current is None:
                raise ValueError("Missing frame number or repeated black start")
            opened, current = current, None
        if "lavfi.black_end=" in line:
            if opened is None or current is None or current <= opened:
                raise ValueError("Invalid black end marker")
            result.append((opened, current))
            opened, current = None, None
    if opened is not None:
        result.append((opened, frames))
    if not result and "black_start:" in log:
        raise ValueError("Black detected but frame markers unavailable")
    return result


def check(path, report, *, size=(1920, 1080), target_fps=FPS, target=TARGET,
          expected_black=(), exact_frames=None):
    tolerance = 1.0 / target_fps
    if not path.is_file():
        raise FileNotFoundError(path)
    probe = run("ffprobe", "-v", "error", "-show_streams", "-show_format",
                "-of", "json", "-i", str(path))
    data = json.loads(probe.stdout)
    streams = data["streams"]
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    if not video or not audio:
        raise ValueError("Both video and audio streams are required")

    fps = Fraction(video["avg_frame_rate"])
    duration = float(data["format"]["duration"])
    vd, ad = float(video["duration"]), float(audio["duration"])
    vs, aus = float(video["start_time"]), float(audio["start_time"])
    if not all(math.isfinite(t) for t in (duration, vd, ad, vs, aus)):
        raise ValueError("Invalid duration")
    report.update(video_codec=video["codec_name"], audio_codec=audio["codec_name"],
                  width=video["width"], height=video["height"], fps=float(fps), fps_ratio=str(fps),
                  field_order=video.get("field_order", "unknown"),
                  duration_s=duration, video_s=vd, audio_s=ad,
                  av_duration_delta_s=round(abs(vd - ad), 6),
                  audio_minus_video_start_s=round(aus - vs, 6),
                  tolerance_s=round(tolerance, 6))

    # Decode to EOF once. No frame duplication, trimming, or encoded output.
    decoded = run("ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-xerror",
                  "-abort_on", "empty_output_stream", "-err_detect", "explode",
                  "-i", str(path), "-map", f"0:{video['index']}", "-map", f"0:{audio['index']}",
                  "-vf", "blackdetect=d=0:pic_th=0.98:pix_th=0.10,metadata=mode=print:key=lavfi.black_start,"
                  "metadata=mode=print:key=lavfi.black_end",
                  "-af", "loudnorm=print_format=json", "-fps_mode", "passthrough",
                  "-progress", "pipe:1", "-f", "null", "-")
    counts = re.findall(r"^frame=\s*(\d+)", decoded.stdout, re.M)
    if not counts or "progress=end" not in decoded.stdout:
        raise ValueError("Missing FFmpeg end-of-stream progress")
    frames = int(counts[-1])
    starts = re.findall(r"lavfi\.black_start=(\S+)", decoded.stderr)
    black = black_ranges(decoded.stderr, frames)
    report.update(full_decode=True, decoded_frames=frames, black_frames=black,
                  black_starts_s=[float(t) for t in starts])
    stats = re.search(r'\{\s*"input_i"\s*:[^{}]+\}', decoded.stderr)
    if not stats:
        raise ValueError("Missing loudnorm input measurements")
    measurements = json.loads(stats.group())
    loudness, peak = float(measurements["input_i"]), float(measurements["input_tp"])
    if not math.isfinite(loudness) or not math.isfinite(peak):
        raise ValueError("Silent audio or invalid loudness/true peak")
    report.update(integrated_lufs=loudness, true_peak_dbtp=peak)

    checks = {
        "h264_aac": (video["codec_name"], audio["codec_name"]) == ("h264", "aac"),
        "1080p" if size == (1920, 1080) else "resolution_progressive":
            (video["width"], video["height"]) == size and report["field_order"] == "progressive",
        f"{target_fps}_fps": fps == target_fps,
        "duration": all(abs(t - target) <= tolerance + 1e-6 for t in (duration, vd, ad)),
        "frame_count": (frames == exact_frames if exact_frames is not None
                        else abs(frames - round(target * target_fps)) <= 1),
        "av_start_delta": abs(vs - aus) <= tolerance + 1e-6,
        "av_duration_delta": abs(vd - ad) <= tolerance + 1e-6,
        "planned_black_frames" if expected_black else "no_black_frames": black == list(expected_black),
        "loudness_minus15_plus_minus1_lufs": -16 <= loudness <= -14,
        "true_peak_at_most_minus1_dbtp": peak <= -1,
    }
    report["checks"] = checks
    report["failed"] = [name for name, passed in checks.items() if not passed]
    report["ok"] = not report["failed"]


def beat_review(path, beats, fps, total):
    """Export a three-frame strip and the matching local sound for human review."""
    if any(not 0 < n < total - 1 for n in beats):
        raise ValueError("Review frames need both neighbours")
    cwd = Path.cwd().resolve()
    if "work" not in (part.lower() for part in cwd.parts):
        raise ValueError("Run --beat in the project's work directory")
    folder = Path(tempfile.mkdtemp(prefix="beat-review-", dir=cwd))
    for n in sorted(set(beats)):
        start = max(n / float(fps) - 0.5, 0)
        # Decoded indices avoid seeking to a nearby I-frame or confusing 24 with 23.976.
        vf = (f"select='between(n,{n-1},{n+1})',"
              "scale=480:-2:flags=lanczos,setsar=1,tile=3x1")
        jpg = folder / f"{n:07d}.jpg"
        wav = jpg.with_suffix(".wav")
        run("ffmpeg", "-v", "error", "-n", "-nostdin", "-i", str(path),
            "-map", "0:V:0", "-vf", vf, "-frames:v", "1", "-q:v", "2", str(jpg),
            "-map", "0:a:0", "-ss", str(start), "-t", "1", "-c:a", "pcm_s16le", str(wav))
        if not jpg.is_file() or not wav.is_file() or wav.stat().st_size <= 80:
            raise ValueError(f"Incomplete review for frame {n}")
    return str(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Without format options the demo is 1920x1080, 24 fps and 234 frames. "
        "Frame numbers start at zero. Black intervals exclude the end. "
        "Default mix target: -15 +/- 1 LUFS, true peak <= -1 dBTP. "
        "Exit 0 on pass, 1 on failed checks, 2 on an operational error."))
    parser.add_argument("video", type=Path, help="local H.264/AAC file")
    parser.add_argument("--size", help="e.g. 1920x1080")
    parser.add_argument("--fps", help="e.g. 24 or 30000/1001")
    parser.add_argument("--frames", type=int, help="require exactly this many decoded frames")
    parser.add_argument("--black", metavar="FIRST:END", action="append", default=[],
                        help="require exactly these planned black intervals, repeatable")
    parser.add_argument("--beat", type=int, action="append", default=[], help="review frame index, repeatable")
    parser.add_argument("--audio-ref", type=Path,
                        help="spot-check against the pre-encode final mix, requires NumPy")
    args = parser.parse_args()
    report = {"file": str(args.video), "ok": False, "full_decode": False}
    try:
        path = args.video.resolve()
        custom = (args.size, args.fps, args.frames)
        if any(v is not None for v in custom) and not all(v is not None for v in custom):
            raise ValueError("Supply --size, --fps and --frames together")
        size = tuple(map(int, args.size.lower().split("x"))) if args.size is not None else (1920, 1080)
        fps = Fraction(args.fps) if args.fps is not None else FPS
        total = args.frames if args.frames is not None else round(TARGET * FPS)
        if len(size) != 2 or min(size) <= 0 or fps <= 0 or total <= 0:
            raise ValueError("Dimensions, frame count and frame rate must be positive")
        planned = []
        for span in args.black:
            first, end = map(int, span.split(":"))
            if not 0 <= first < end <= total or (planned and first <= planned[-1][1]):
                raise ValueError("Specify distinct ordered black ranges within the edit")
            planned.append((first, end))
        check(path, report, size=size, target_fps=fps, target=total / float(fps),
              expected_black=planned, exact_frames=args.frames)
        if args.beat:
            report["beat_dir"] = beat_review(path, args.beat, report["fps"], report["decoded_frames"])
        if args.audio_ref:
            from mix_sync import compare
            rows, passed = compare(args.audio_ref.resolve(), path, args.beat,
                                   Fraction(report["fps_ratio"]), report["decoded_frames"])
            report["audio_alignment"] = rows
            report["checks"]["audio_alignment"] = passed
            if not passed:
                report["failed"].append("audio_alignment")
                report["ok"] = False
    except (OSError, ValueError, KeyError, ArithmeticError, RuntimeError,
            subprocess.SubprocessError) as exc:
        report.update(ok=False, error=str(exc))
    print(json.dumps(report, indent=2, allow_nan=False))
    return 2 if "error" in report else int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
