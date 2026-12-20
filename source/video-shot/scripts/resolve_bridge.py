"""Create an editable FCP 7 timeline from matching, constant-frame-rate clips."""
import argparse
from dataclasses import dataclass
from fractions import Fraction
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class Format:
    width: int
    height: int
    fps: Fraction
    channels: int
    sample_rate: int


@dataclass(frozen=True)
class Clip:
    path: Path
    fmt: Format
    frames: int
    timecode: str | None


def output_path(raw):
    cwd = Path.cwd().resolve()
    name = PureWindowsPath(raw)
    reserved = getattr(ntpath, "isreserved", lambda part: PureWindowsPath(part).is_reserved())
    if ("work" not in [part.lower() for part in cwd.parts]
            or cwd.is_relative_to(Path(__file__).resolve().parents[1])):
        raise ValueError("Run in a project work/<job> directory outside the skill")
    if (name.anchor or name.suffix.lower() != ".xml" or ":" in raw or name.stem != name.stem.strip()
            or any(part == ".." or part.endswith((" ", ".")) or reserved(part)
                   for part in name.parts)):
        raise ValueError("Use a relative XML path within this job")
    path = cwd / raw
    for part in (path, *path.parents):
        if part == cwd:
            break
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            raise ValueError("Linked output paths are not allowed")
    if not path.resolve().is_relative_to(cwd):
        raise ValueError("Output escapes this job")
    return path


def probe(path):
    path = path.resolve(strict=True)
    if not path.is_file() or not path.as_uri().startswith("file:///"):
        raise ValueError(f"{path}: use a local video file")
    exe = shutil.which("ffprobe")
    if not exe:
        raise ValueError("ffprobe is missing from PATH")
    # Count decoded frames and check their presentation timestamps, not rounded seconds.
    fields = ("stream=codec_type,width,height,avg_frame_rate,time_base,field_order,sample_aspect_ratio,"
              "start_time,nb_frames,duration,sample_rate,channels:stream_tags=timecode,rotate:"
              "stream_side_data=rotation:format_tags=timecode:frame=media_type,best_effort_timestamp")
    proc = subprocess.run([exe, "-v", "error", "-protocol_whitelist", "file", "-show_entries", fields,
                           "-of", "json", str(path)], capture_output=True, timeout=600)
    if proc.returncode or proc.stderr.strip():
        raise ValueError(f"{path}: ffprobe failed: {proc.stderr.decode('utf8', 'replace')[:500]}")
    data = json.loads(proc.stdout)
    videos = [s for s in data["streams"] if s["codec_type"] == "video"]
    audio = [s for s in data["streams"] if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audio) > 1:
        raise ValueError(f"{path}: expected one video and up to one audio stream")
    video = videos[0]
    tags = video.get("tags", {})
    if (video.get("field_order", "unknown") not in {"unknown", "progressive"}
            or video.get("sample_aspect_ratio", "1:1") not in {"1:1", "N/A"}
            or int(tags.get("rotate", 0)) or any(s.get("rotation") for s in video.get("side_data_list", []))):
        raise ValueError(f"{path}: normalize rotation, interlacing and pixel aspect ratio first")
    fps = Fraction(video["avg_frame_rate"])
    ticks = 1 / (fps * Fraction(video["time_base"]))
    stamps = [row["best_effort_timestamp"] for row in data["frames"] if row["media_type"] == "video"]
    count = len(stamps)
    if not count or count != int(video.get("nb_frames", count)):
        raise ValueError(f"{path}: missing frames or frame count mismatch")
    if (fps <= 0 or fps not in (round(fps), Fraction(round(fps) * 1000, 1001))
            or any(abs(t - stamps[0] - i * ticks) > min(1, ticks / 4) for i, t in enumerate(stamps))):
        raise ValueError(f"{path}: normalize to constant integer or NTSC frame rate first")
    channels = sample_rate = 0
    if audio:
        sound = audio[0]
        channels, sample_rate = int(sound["channels"]), int(sound["sample_rate"])
        if channels not in (1, 2) or sample_rate <= 0:
            raise ValueError(f"{path}: use mono or stereo audio")
        start = Fraction(sound.get("start_time", "0")) - Fraction(video.get("start_time", "0"))
        duration = sound.get("duration")
        if (not any(row["media_type"] == "audio" for row in data["frames"]) or abs(start * fps) >= 1
                or (duration and abs((start + Fraction(duration)) * fps - count) > 1)):
            raise ValueError(f"{path}: align audio with the video before exporting")
    fmt = Format(video["width"], video["height"], fps, channels, sample_rate)
    tc = tags.get("timecode") or data.get("format", {}).get("tags", {}).get("timecode")
    return Clip(path, fmt, count, tc)


def put(parent, **fields):
    for name, value in fields.items():
        ET.SubElement(parent, name).text = str(value)


def timeline_xml(name, clips):
    fmt = clips[0].fmt
    if any(c.fmt != fmt for c in clips):
        raise ValueError("Match dimensions, frame rate, audio channel count and sample rate first")

    def rate(parent):
        put(ET.SubElement(parent, "rate"), timebase=round(fmt.fps),
            ntsc="FALSE" if fmt.fps.denominator == 1 else "TRUE")

    def video_format(parent):
        sample = ET.SubElement(parent, "samplecharacteristics")
        rate(sample)
        put(sample, width=fmt.width, height=fmt.height, pixelaspectratio="square", fielddominance="none")

    def audio_format(parent):
        put(ET.SubElement(parent, "samplecharacteristics"), samplerate=fmt.sample_rate)

    def source(node, clip):
        put(node, name=clip.path.name, pathurl=clip.path.as_uri(), duration=clip.frames)
        rate(node)
        if clip.timecode:
            tc = ET.SubElement(node, "timecode")
            rate(tc)
            put(tc, string=clip.timecode)
        media = ET.SubElement(node, "media")
        video_format(ET.SubElement(media, "video"))
        if fmt.channels:
            sound = ET.SubElement(media, "audio")
            audio_format(sound)
            put(sound, channelcount=fmt.channels)

    root = ET.Element("xmeml", version="5")
    seq = ET.SubElement(root, "sequence", id="sequence-1")
    put(seq, name=name, duration=sum(c.frames for c in clips))
    rate(seq)
    media = ET.SubElement(seq, "media")
    video = ET.SubElement(media, "video")
    video_format(ET.SubElement(video, "format"))
    tracks = [ET.SubElement(video, "track")]
    if fmt.channels:
        audio = ET.SubElement(media, "audio")
        audio_format(ET.SubElement(audio, "format"))
        tracks.extend(ET.SubElement(audio, "track") for _ in range(fmt.channels))

    cursor = 0
    files = {}
    for i, clip in enumerate(clips, 1):
        ids = [f"clipitem-{i}-{channel}" for channel in range(len(tracks))]
        for ch, track in enumerate(tracks):
            item = ET.SubElement(track, "clipitem", id=ids[ch])
            put(item, name=clip.path.name, duration=clip.frames)
            rate(item)
            put(item, start=cursor, end=cursor + clip.frames, **{"in": 0, "out": clip.frames})
            if clip.path not in files:
                files[clip.path] = f"file-{i}"
                source(ET.SubElement(item, "file", id=files[clip.path]), clip)
            else:
                ET.SubElement(item, "file", id=files[clip.path])
            if ch:
                put(ET.SubElement(item, "sourcetrack"), mediatype="audio", trackindex=ch)
            if fmt.channels:
                for j, ref in enumerate(ids):
                    link = ET.SubElement(item, "link")
                    put(link, linkclipref=ref, mediatype="audio" if j else "video", trackindex=j or 1, clipindex=i)
                    if j and fmt.channels == 2:
                        put(link, groupindex=1)
        cursor += clip.frames
    ET.indent(root, space="  ")
    return b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n' + ET.tostring(root, "utf-8") + b"\n"


def import_current(manager, project_name, xml):
    project = manager.GetCurrentProject() if manager else None
    if not project or project.GetName() != project_name or not project.GetUniqueId():
        raise ValueError("Open the exact requested Resolve project first")
    uid = project.GetUniqueId()
    name = xml.stem
    pool = project.GetMediaPool()
    count = project.GetTimelineCount()
    if not pool or not isinstance(count, int) or count < 0:
        raise ValueError("Cannot inspect Resolve timelines")
    for i in range(1, count + 1):
        timeline = project.GetTimelineByIndex(i)
        if not timeline or not timeline.GetName() or timeline.GetName().strip().casefold() == name.casefold():
            raise ValueError(f"Could not verify that timeline name is free: {name}")
    current = manager.GetCurrentProject()
    if (not current or current.GetUniqueId() != uid or current.GetName() != project_name
            or current.GetTimelineCount() != count or current.IsRenderingInProgress() is not False):
        raise ValueError("Project changed or is busy. No import attempted")
    # Only write call. Resolve can update the media pool even when import fails.
    result = pool.ImportTimelineFromFile(str(xml), {"timelineName": name, "importSourceClips": True})
    if not result or result.GetName() != name or project.GetTimelineCount() != count + 1:
        raise RuntimeError("Import unconfirmed. Inspect Resolve timelines and media pool before retrying")


def apply(xml, project_name):
    if not all(os.getenv(k) for k in ("VIDEO_SHOT_RESOLVE", "VIDEO_SHOT_RESOLVE_MODULES")):
        raise ValueError("Set VIDEO_SHOT_RESOLVE and VIDEO_SHOT_RESOLVE_MODULES first")
    app_dir = Path(os.environ["VIDEO_SHOT_RESOLVE"]).resolve(strict=True)
    sys.path.insert(0, str(Path(os.environ["VIDEO_SHOT_RESOLVE_MODULES"]).resolve(strict=True)))
    os.environ["RESOLVE_SCRIPT_LIB"] = str(app_dir / "fusionscript.dll")
    with os.add_dll_directory(str(app_dir)):
        import DaVinciResolveScript as api
        app = api.scriptapp("Resolve")
        if not app:
            raise ValueError("Resolve host unavailable. XML retained for manual import")
        import_current(app.GetProjectManager(), project_name, xml)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--input", type=Path, required=True, action="append")
    parser.add_argument("--output", required=True, help="Relative .xml path. Stem becomes the timeline name")
    parser.add_argument("--apply", action="store_true", help="Import into the exact already-open idle Resolve project")
    parser.add_argument("--project", help="Exact current project name, required only with --apply")
    args = parser.parse_args()
    if args.apply != (args.project is not None) or (args.apply and not args.project.strip()):
        parser.error("--apply and --project must be given together, with an exact project name")
    xml = output_path(args.output)
    if xml.exists() and not args.apply:
        raise FileExistsError(f"Use a new XML path: {xml}")
    clips = [probe(p) for p in args.input]
    content = timeline_xml(xml.stem, clips)
    ET.fromstring(content)
    if args.apply and xml.exists():
        if xml.read_bytes() != content:
            raise FileExistsError("The existing XML differs. Pick a new --output name")
    else:
        xml.parent.mkdir(parents=True, exist_ok=True)
        with xml.open("xb") as output:
            output.write(content)
    if args.apply:
        apply(xml, args.project)
    fmt = clips[0].fmt
    print(json.dumps(dict(ok=True, xml=str(xml), timeline=xml.stem, clips=len(clips),
                          frames=sum(c.frames for c in clips), fps=str(fmt.fps),
                          width=fmt.width, height=fmt.height, audio_channels=fmt.channels,
                          sample_rate=fmt.sample_rate, applied=args.apply)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, ZeroDivisionError, ImportError,
            TypeError, AttributeError, ET.ParseError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Resolve bridge: {exc}")
