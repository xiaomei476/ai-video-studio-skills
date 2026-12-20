"""Validate a 9:16 storyboard and single caption track. Optional full video QA."""

import argparse
import hashlib
import re
import json
import math
from pathlib import Path
import runpy
import subprocess
import tempfile
import wave


def required_text(row, key, label):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}.{key}: expected nonempty text")
    return value.strip()


def check_wav(path, frames, fps):
    """Check an isolated dialogue file against its slot, allowing 1 frame rounding."""
    with wave.open(str(path), "rb") as audio:
        length, rate = audio.getnframes(), audio.getframerate()
        if rate <= 0 or length <= 0:
            raise ValueError("empty WAV or invalid sample rate")
        if length * fps > (frames + 1) * rate:
            raise ValueError(f"WAV {length / rate:.3f}s exceeds slot {frames / fps:.3f}s")
        # A partial download may still have a valid header.
        audio.setpos(length - 1)
        if len(audio.readframes(1)) != audio.getsampwidth() * audio.getnchannels():
            raise ValueError("truncated WAV")


def check_continuity(data, warnings, folder=None):
    """Check declared identities. Cue and shot numbers in the review index start at 1."""
    enabled = data.get("continuity", False)
    if type(enabled) is not bool:
        raise ValueError("continuity: expected true or false")
    if not enabled:
        warnings.append("continuity unchecked: set continuity=true and provide per-cue profiles")
        return {}

    cast = {}
    for i, cue in enumerate(data["cues"]):
        label = f"cues[{i}]"
        role = cue["role"].strip()
        profile = {key: required_text(cue, key, label) for key in ("voice", "fx", "ref")}
        # Optional versioned speaker and immutable reference. Acting instructions may vary.
        for key in ("voice_model", "voice_sha256"):
            profile[key] = required_text(cue, key, label) if key in cue else None
        digest = profile["voice_sha256"]
        if digest and (len(digest) != 64 or set(digest) - set("0123456789abcdef")):
            raise ValueError(f"{label}.voice_sha256: expected lowercase SHA-256")
        if "voice_reference" in cue:
            raw = Path(required_text(cue, "voice_reference", label))
            if not folder or raw.anchor or ".." in raw.parts or not digest:
                raise ValueError(f"{label}.voice_reference: supply a relative file and voice_sha256")
            audio = (Path(folder) / raw).resolve()
            if not audio.is_relative_to(Path(folder).resolve()) or not audio.is_file():
                raise ValueError(f"{label}.voice_reference: missing or outside episode")
            with audio.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise ValueError(f"{label}.voice_sha256: reference audio changed")
        for key in ("rate", "pitch"):
            number = cue.get(key)
            if type(number) not in (int, float) or not math.isfinite(number):
                raise ValueError(f"{label}.{key}: expected a finite number for {role}")
            profile[key] = number
        first = cast.setdefault(role, dict(profile, cues=[], visible_shots=[]))
        for key, value in profile.items():
            if value != first[key]:
                raise ValueError(f"{label}.{key}: {role} changed from {first[key]!r} "
                                 f"(cue {first['cues'][0]}) to {value!r}")
        first["cues"].append(i + 1)
    for i, shot in enumerate(data["shots"]):
        label = f"shots[{i}].faces"
        faces = shot.get("faces", {})
        if not isinstance(faces, dict):
            raise ValueError(f"{label}: expected role-to-reference mapping")
        lip = shot.get("lip", "").strip()
        if lip and "faces" in shot and lip not in faces:
            raise ValueError(f"shots[{i}].lip: {lip} is absent from faces")
        if lip and not faces:
            cast[lip]["visible_shots"].append(i + 1)
        for role in faces:
            if not isinstance(role, str) or not role.strip() or role.strip() != role:
                raise ValueError(f"{label}: expected a nonempty role without outer spaces")
            ref = required_text(faces, role, label)
            person = cast.setdefault(role, dict(ref=ref, cues=[], visible_shots=[]))
            if ref != person["ref"]:
                raise ValueError(f"{label}.{role}: expected {person['ref']!r}, got {ref!r}")
            person["visible_shots"].append(i + 1)
    if not any(shot.get("faces") for shot in data["shots"]):
        warnings.append("no shots[].faces: on-screen reference IDs unchecked")
    owners = {}
    for role, profile in cast.items():
        owner = owners.setdefault(profile["ref"], role)
        if role != owner:
            warnings.append(f"{role} and {owner} share a reference: check for role aliases")
    return cast


def write_listening_tracks(folder, cues, cast):
    """Concatenate original dry lines without any pitch, rate or level adjustments."""
    if not cast:
        raise ValueError("--listen requires continuity=true")
    folder = folder.resolve()
    if not folder.is_relative_to(Path.cwd().resolve()):
        raise ValueError("--listen: use a timeline inside the working directory")
    index = {}
    for role, profile in cast.items():
        if not profile["cues"]:
            continue
        rate = None
        for number in profile["cues"]:
            name = required_text(cues[number - 1], "wav", f"cues[{number - 1}]")
            with wave.open(str(folder / name), "rb") as src:
                if src.getnchannels() != 1 or src.getsampwidth() != 2:
                    raise ValueError(f"{name}: --listen needs mono PCM16")
                if rate is not None and rate != src.getframerate():
                    raise ValueError(f"{name}: sample rate changed for {role}")
                rate = src.getframerate()
        index[role] = dict(profile, file=f"role-{len(index)+1:02}.wav", sample_rate=rate)
    dest = Path(tempfile.mkdtemp(prefix="voice-review-", dir=folder))
    for profile in index.values():
        rate = profile["sample_rate"]
        with wave.open(str(dest / profile["file"]), "wb") as out:
            out.setparams((1, 2, rate, 0, "NONE", "none"))
            for i, number in enumerate(profile["cues"]):
                if i:
                    out.writeframesraw(bytes(2 * round(rate / 4)))
                with wave.open(str(folder / cues[number - 1]["wav"].strip()), "rb") as src:
                    while chunk := src.readframes(65536):
                        out.writeframesraw(chunk)
    (dest / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf8")
    return dest.name


def check_take(data, folder):
    """Tie the actual PCM files to the selected speaker, transcript and model version."""
    filename = Path(required_text(data, "voice_manifest", "timeline"))
    root = Path(folder).resolve()
    source = (root / filename).resolve()
    if filename.anchor or ".." in filename.parts or not source.is_relative_to(root):
        raise ValueError("voice_manifest: expected local take")
    manifest = json.loads(source.read_text(encoding="utf-8-sig"))
    if not re.fullmatch(r"[a-f0-9]{40}", manifest["revision"]):
        raise ValueError("voice_manifest: invalid revision")
    rows = manifest["lines"]
    if not isinstance(rows, list) or len(rows) != len(data["cues"]):
        raise ValueError("voice_manifest: dialogue count changed")
    for i, (cue, row) in enumerate(zip(data["cues"], rows)):
        label = f"cues[{i}]"
        if (cue["role"] != row["role"] or cue["text"] != row["text"]
                or cue.get("id", row["id"]) != row["id"] or cue.get("acting") != row["emotion"]
                or cue["voice"] != row["speaker"] or row["speaker"] != manifest["cast"][row["role"]]["speaker"]
                or cue["voice_model"] != manifest["model"]):
            raise ValueError(f"{label}: voice_manifest identity or text changed")
        path = (root / required_text(cue, "wav", label)).resolve()
        if path.parent != source.parent or path.name != row["wav"] or path.name != f"{row['id']}.wav":
            raise ValueError(f"{label}: WAV is not the selected take")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != row["sha256"]:
                raise ValueError(f"{label}: changed PCM or stale cache")
    pauses = []
    for i, (left, right) in enumerate(zip(rows, rows[1:])):
        starts = data["cues"][i+1]["start"] - data["cues"][i]["start"]
        actual = starts * 1000 / data["fps"] - left["samples"] / 24 + left["tail_ms"] + right["lead_ms"]
        pauses.append(dict(after=left["id"], planned_ms=left.get("gap_ms"), estimated_ms=round(actual)))
    return {"lines": len(rows), "model": manifest["model"], "revision": manifest["revision"],
            "between_lines": pauses}


def validate(data, folder):
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    for key in ("width", "height", "fps", "frames"):
        if type(data.get(key)) is not int or data[key] <= 0:
            raise ValueError(f"{key}: expected a positive integer")
    if data["width"] * 16 != data["height"] * 9:
        raise ValueError("expected 9:16 portrait dimensions")
    fps, frames = data["fps"], data["frames"]
    warnings = []
    wav_count = 0
    for track in ("shots", "cues"):
        if not isinstance(data.get(track), list) or not data[track]:
            raise ValueError(f"{track}: expected a nonempty array")
        previous = 0
        for i, row in enumerate(data[track]):
            label = f"{track}[{i}]"
            if not isinstance(row, dict):
                raise ValueError(f"{label}: expected an object")
            start, end = row.get("start"), row.get("end")
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= frames:
                raise ValueError(f"{label}: expected integer 0 <= start < end <= {frames}")
            if start < previous:
                raise ValueError(f"{label}: start {start} precedes previous end {previous}")
            if track == "shots":
                if start != previous:
                    raise ValueError(f"{label}: uncovered frames [{previous}, {start})")
                required_text(row, "action", label)
                if "lip" in row:
                    required_text(row, "lip", label)
            else:
                required_text(row, "role", label)
                text = required_text(row, "text", label)
                cps = sum(c.isalnum() for c in text) * fps / (end - start)
                if cps > 8:
                    warnings.append(f"{label}: review reading speed ({cps:.1f} chars/s)")
                if "wav" in row:
                    name = Path(required_text(row, "wav", label))
                    if name.anchor:
                        raise ValueError(f"{label}.wav: expected a relative path")
                    try:
                        check_wav(folder / name, end - start, fps)
                    except (OSError, EOFError, wave.Error, ValueError) as exc:
                        raise ValueError(f"{label}.wav ({name}): {exc or 'invalid WAV'}") from exc
                    wav_count += 1
            previous = end
        if track == "shots" and previous != frames:
            raise ValueError(f"shots: uncovered tail [{previous}, {frames})")
    for i, shot in enumerate(data["shots"]):
        if "lip" in shot and not any(
            cue["role"].strip() == shot["lip"].strip()
            and cue["start"] < shot["end"] and shot["start"] < cue["end"]
            for cue in data["cues"]
        ):
            raise ValueError(f"shots[{i}].lip: no overlapping cue for {shot['lip']}")
    cast = check_continuity(data, warnings, folder)
    take = check_take(data, folder) if "voice_manifest" in data else None
    return dict(shots=len(data["shots"]), cues=len(data["cues"]), wavs_checked=wav_count, continuity=cast, voice_take=take,
                frames=frames, fps=fps, duration_s=round(frames / fps, 6), warnings=warnings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", type=Path, help="UTF-8 timeline.json")
    parser.add_argument("--video", type=Path, help="also decode and check a local H.264/AAC file")
    parser.add_argument("--listen", action="store_true", help="write one mono PCM16 review WAV per role")
    args = parser.parse_args()
    report = {"ok": False}
    try:
        data = json.loads(args.timeline.read_text(encoding="utf-8-sig"))
        report.update(validate(data, args.timeline.parent))
        if args.listen:
            report["listen_dir"] = write_listening_tracks(args.timeline.parent, data["cues"], report["continuity"])
        if args.video:
            qa = Path(__file__).resolve().parents[1] / "assets/edit/qa.py"
            report["video"] = {"file": str(args.video), "full_decode": False}
            runpy.run_path(str(qa))["check"](
                args.video.resolve(), report["video"], size=(data["width"], data["height"]),
                target_fps=data["fps"], target=data["frames"] / data["fps"])
            report["ok"] = report["video"]["ok"]
        else:
            report["ok"] = True
    except (OSError, ValueError, KeyError, ArithmeticError, RuntimeError, EOFError, wave.Error,
            subprocess.SubprocessError) as exc:
        report["error"] = str(exc)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 2 if "error" in report else int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
