"""Map a dry PCM16 dialogue stem to per-frame mouth poses. No network, no model."""
import argparse
import json
import math
import wave
from pathlib import Path
import numpy as np


def envelope(path, lines, fps=24, gate=.008):
    if not 1 <= fps <= 120 or not 0 < gate < .5:
        raise ValueError("fps 1..120 and 0 < gate < .5 required")
    if not isinstance(lines, list) or not lines:
        raise ValueError("Supply a nonempty array of dialogue timings")
    with wave.open(str(path), "rb") as f:
        rate, length = f.getframerate(), f.getnframes()
        if f.getsampwidth() != 2 or f.getnchannels() != 1 or length == 0:
            raise ValueError("Provide a nonempty mono PCM16 WAV of clean dialogue")
        y = np.frombuffer(f.readframes(length), "<i2").astype(np.float32) / 32768
    if len(y) != length:
        raise ValueError("Truncated audio")
    total = math.ceil(length*fps/rate)
    result = [dict(role="", rms=0., open=0., state=0) for _ in range(total)]
    prev = 0
    for row in lines:
        if (not isinstance(row, dict) or type(row.get("frame")) is not int or
            type(row.get("end")) not in (int, float) or not math.isfinite(row["end"])
            or not isinstance(row.get("role"), str) or not row["role"].strip()):
            raise ValueError("Expected frame (integer), end (seconds) and role (name)")
        start = int(row["frame"])
        end = min(total, math.ceil(row["end"]*fps-1e-6))
        if start < prev or not start < end or row["end"] > length/rate+.0001:
            raise ValueError(f"Invalid or overlapping line at {start}")
        prev = end
        levels = []
        for n in range(start, end):
            window = y[round(n*rate/fps):min(round((n+1)*rate/fps),round(row["end"]*rate))]
            levels.append(float(np.sqrt(np.mean(window**2))) if len(window) else 0.)
        rms = np.array(levels)
        ref = max(gate*4, np.percentile(rms, 92))
        floor = max(gate, ref*.047)
        drive = np.clip((rms-floor)/(ref-floor), 0, 1)**.70
        # A short symmetric response has no net lookahead. Silence wins over smoothing.
        smoothed = np.convolve(np.pad(drive,1), [.16,.68,.16], "valid")
        pose = 0
        for i, value in enumerate(smoothed):
            if rms[i] <= floor:
                value = 0.
            cuts = [.085, .385, .70]
            while pose and value < cuts[pose-1]-.035:
                pose -= 1
            while pose < 3 and value > cuts[pose]+.015:
                pose += 1
            result[start+i] = dict(role=row["role"], rms=round(float(rms[i]),6),
                                   open=round(float(value),4) if pose else 0., state=pose)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wav", type=Path)
    cli.add_argument("lines", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--fps", type=float, default=24)
    cli.add_argument("--gate", type=float, default=.008)
    args = cli.parse_args()
    track = envelope(args.wav, json.loads(args.lines.read_text(encoding="utf-8-sig")), args.fps, args.gate)
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(track, output, ensure_ascii=False)
    print(len(track), "frames", [sum(e["state"] == i for e in track) for i in range(4)])
