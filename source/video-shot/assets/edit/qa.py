"""Check one 9.75 s 1080p24 H.264/AAC clip with ffprobe and FFmpeg."""

import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import subprocess


FPS = 24
TARGET = 9.75
TOLERANCE = 1 / FPS


def run(*args):
    result = subprocess.run(args, capture_output=True, encoding="utf-8",
                            errors="replace", stdin=subprocess.DEVNULL, timeout=120)
    if result.returncode:
        raise RuntimeError(f"{args[0]} exited {result.returncode}: {result.stderr[-2000:]}")
    return result


def check(path, report):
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
    if not all(math.isfinite(t) for t in (duration, vd, ad)):
        raise ValueError("Invalid duration")
    report.update(video_codec=video["codec_name"], audio_codec=audio["codec_name"],
                  width=video["width"], height=video["height"], fps=float(fps),
                  field_order=video.get("field_order", "unknown"),
                  duration_s=duration, video_s=vd, audio_s=ad,
                  av_duration_delta_s=round(abs(vd - ad), 6),
                  tolerance_s=round(TOLERANCE, 6))

    # Decode to EOF once. No frame duplication, trimming, or encoded output.
    decoded = run("ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-xerror",
                  "-abort_on", "empty_output_stream", "-err_detect", "explode",
                  "-i", str(path), "-map", f"0:{video['index']}", "-map", f"0:{audio['index']}",
                  "-vf", "blackdetect=d=0:pic_th=0.98:pix_th=0.10,metadata=mode=print:key=lavfi.black_start",
                  "-af", "loudnorm=print_format=json", "-fps_mode", "passthrough",
                  "-progress", "pipe:1", "-f", "null", "-")
    counts = re.findall(r"^frame=\s*(\d+)", decoded.stdout, re.M)
    if not counts or "progress=end" not in decoded.stdout:
        raise ValueError("Missing FFmpeg end-of-stream progress")
    frames = int(counts[-1])
    starts = re.findall(r"lavfi\.black_start=(\S+)", decoded.stderr)
    report.update(full_decode=True, decoded_frames=frames,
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
        "1080p": (video["width"], video["height"]) == (1920, 1080)
                 and report["field_order"] == "progressive",
        "24_fps": fps == FPS,
        "duration": all(abs(t - TARGET) <= TOLERANCE + 1e-6 for t in (duration, vd, ad)),
        "frame_count": abs(frames - TARGET * FPS) <= 1,
        "av_duration_delta": abs(vd - ad) <= TOLERANCE + 1e-6,
        "no_black_frames": not starts and "black_start:" not in decoded.stderr,
        "loudness_minus15_plus_minus1_lufs": -16 <= loudness <= -14,
        "true_peak_at_most_minus1_dbtp": peak <= -1,
    }
    report["checks"] = checks
    report["failed"] = [name for name, passed in checks.items() if not passed]
    report["ok"] = not report["failed"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "JSON to stdout. Allow one frame of duration error and A/V duration difference. "
        "Flag any frame with at least 98% black pixels. "
        "Require -15 +/- 1 LUFS and true peak at or below -1 dBTP. "
        "Exit 0 on pass, 1 on failed checks, 2 on an operational error."))
    parser.add_argument("video", type=Path, help="local video file")
    path = parser.parse_args().video
    report = {"file": str(path), "ok": False, "full_decode": False}
    try:
        check(path.resolve(), report)
    except (OSError, ValueError, KeyError, ZeroDivisionError, RuntimeError,
            subprocess.SubprocessError) as exc:
        report["error"] = str(exc)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 2 if "error" in report else int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
