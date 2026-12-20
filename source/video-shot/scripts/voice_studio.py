"""Offline Mandarin casting with Qwen3-TTS 1.7B CustomVoice, one line at a time."""
import argparse
from hashlib import sha256
import importlib.metadata
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import time
import wave

MODEL = "Qwen3-TTS-12Hz-1.7B-CustomVoice"
REQUIRED = ("config.json", "model.safetensors", "generation_config.json", "vocab.json",
            "merges.txt", "tokenizer_config.json", "speech_tokenizer/config.json",
            "speech_tokenizer/model.safetensors", "speech_tokenizer/preprocessor_config.json")
VOICES = dict(vivian="F", serena="F", uncle_fu="M", dylan="M", eric="M",
              ryan="M", aiden="M", ono_anna="F", sohee="F")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def required(row, key):
    field = row.get(key)
    if not isinstance(field, str) or not field.strip() or field != field.strip():
        raise ValueError(f"Missing or invalid {key}")
    return field


def validate(lines, cast):
    if not isinstance(lines, list) or not lines or not isinstance(cast, dict) or not cast:
        raise ValueError("Expected a nonempty dialogue array and a role map")
    selected = set()
    for name, info in cast.items():
        if not name.strip() or name.strip() != name or not isinstance(info, dict):
            raise ValueError("Invalid role")
        key = required(info, "speaker").lower()
        if key not in VOICES or VOICES[key] != required(info, "sex"):
            raise ValueError(f"{name}: verify preset speaker and sex")
        if key in selected:
            raise ValueError("Two roles share a preset. Resolve role aliases first.")
        selected.add(key)
    ids = set()
    for row in lines:
        if not isinstance(row, dict):
            raise ValueError("Each line must be an object")
        label = required(row, "id")
        if (not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", label) or PureWindowsPath(label).is_reserved()
                or label.lower() in ids or label.lower() in {"manifest", "progress"}):
            raise ValueError(f"Duplicate or unsafe line id: {label}")
        ids.add(label.lower())
        role = required(row, "role")
        if role not in cast:
            raise ValueError(f"{role}: not in cast")
        actor = cast[role]
        if (required(row, "sex") != actor["sex"] or row.get("speaker", actor["speaker"]) != actor["speaker"]
                or row.get("voice_model", MODEL) != MODEL):
            raise ValueError(f"{label}: changed voice identity")
        if len(required(row, "text")) > 80 or len(required(row, "instruct")) > 300:
            raise ValueError(f"{label}: split long lines or shorten acting instructions")
        required(row, "emotion")
        gap = row.get("gap_ms", 0)
        if type(gap) is not int or not 0 <= gap <= 30000:
            raise ValueError(f"{label}: invalid gap_ms")
    return lines


def features(wav, rate=24000):
    """Keep breathing room. Report quiet spans only, with no automatic changes inside a sentence."""
    import numpy as np
    y = np.asarray(wav, dtype=np.float32).ravel()
    if rate != 24000 or not 0.2 * rate <= len(y) <= 35 * rate or not np.isfinite(y).all():
        raise ValueError("Expected finite 24 kHz mono speech, 0.2 to 35 seconds")
    n = rate // 100
    blocks = np.pad(y, (0, (-len(y)) % n)).reshape(-1, n)
    rms = np.sqrt(np.mean(blocks ** 2, axis=1))
    if float(rms.max()) < .002:
        raise ValueError("Silent take")
    cutoff = max(.00045, float(rms.max()) * .013)
    voiced = np.flatnonzero(rms > cutoff)
    if len(voiced) < 6:
        raise ValueError("Too little speech")
    a, b = int(voiced[0]), int(voiced[-1]) + 1
    first, last = max(0, a - 3) * n, min(len(y), (b + 6) * n)
    pcm = y[first:last].copy()
    peak = float(np.max(np.abs(pcm)))
    # Do not stretch, shift pitch or replace internal pauses.
    gain = min(2.5, .80 / peak)
    pcm *= gain
    fade = np.linspace(0, 1, int(rate*.003))
    pcm[:len(fade)] *= fade
    pcm[-len(fade):] *= fade[::-1]
    breaks = [dict(at_ms=int((left+1)*10-first*1000/rate), ms=int((right-left-1)*10))
              for left, right in zip(voiced, voiced[1:]) if right-left-1 >= 90//10]
    values = np.round(pcm * 32767).astype("<i2").tobytes()
    return values, dict(seconds=round(len(pcm)/rate, 6), samples=len(pcm), lead_ms=round((a*n-first)*1000/rate),
                        tail_ms=max(0, round((last-b*n)*1000/rate)), inner_pauses_ms=[p["ms"] for p in breaks],
                        quiet_spans=breaks, raw_samples=len(y), trim_start=first, trim_end=len(y)-last,
                        gain=round(gain, 5), threshold_rms=round(cutoff, 7))


def encode(path, data):
    with path.open("xb") as f:
        with wave.open(f, "wb") as writer:
            writer.setparams((1, 2, 24000, 0, "NONE", ""))
            writer.writeframes(data)


def verify_line(path, src, out, cast):
    speaker = cast[src["role"]]["speaker"]
    for field in ("id", "text", "role", "sex", "instruct", "emotion"):
        if out[field] != src[field]:
            raise ValueError(f"Stale {field} in {src['id']}")
    if (out.get("gap_ms", 0) != src.get("gap_ms", 0)
            or out["prompt"] != cast[src["role"]].get("style", "") + src["instruct"]):
        raise ValueError(f"{src['id']}: stale prompt or pause setting")
    wav = path.parent / (src["id"] + ".wav")
    if (out["speaker"] != speaker or out["wav"] != wav.name or wav.is_symlink()
            or sha256(wav.read_bytes()).hexdigest() != out["sha256"]):
        raise ValueError(f"{src['id']}: changed speaker or WAV")
    with wave.open(str(wav), "rb") as f:
        if (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes()) != (1, 2, 24000, out["samples"]):
            raise ValueError(f"{src['id']}: unexpected audio format")
        if out["samples"] <= 0 or len(f.readframes(f.getnframes())) != 2 * out["samples"]:
            raise ValueError(f"{wav}: empty or truncated audio")


def verify(path, lines, cast):
    info = read(path)
    rows = info["lines"]
    if (info["model"] != MODEL or info["cast"] != cast or len(rows) != len(lines)
            or not re.fullmatch(r"[0-9a-f]{40}", info["revision"])):
        raise ValueError("Model, reference revision, cast or cue count differs")
    for src, out in zip(lines, rows):
        verify_line(path, src, out, cast)
    return len(rows)


def assemble(lines, cast, output, base, use, revision, local):
    """Verify selected lines against the final script before copying any audio."""
    ids = {line["id"] for line in lines}
    selected = {}
    for item in use:
        key, sep, name = item.partition(":")
        if not sep or not name or key not in ids or key in selected:
            raise ValueError(f"Unknown or duplicate --use id:folder: {item}")
        selected[key] = name
    sources = {}
    for name in dict.fromkeys([base, *selected.values()]):
        path = local(Path(name) / "manifest.json")
        data = read(path)
        if (data["model"] != MODEL or not re.fullmatch(r"[0-9a-f]{40}", data["revision"])
                or data["revision"] != revision):
            raise ValueError(f"{name}: model or revision changed")
        validate(data["lines"], data["cast"])
        sources[name] = path, data["cast"], {row["id"]: row for row in data["lines"]}
    info = dict(model=MODEL, revision=revision, cast=cast, lines=[])
    files = []
    for row in lines:
        key, role = row["id"], row["role"]
        name = selected.get(key, base)
        path, actors, rows = sources[name]
        if key not in rows or actors.get(role) != cast[role]:
            raise ValueError(f"{name}/{key}: missing line or changed actor")
        item = rows[key]
        verify_line(path, row, item, cast)
        files.append(path.parent / item["wav"])
        info["lines"].append(dict(item, take=name))
    output.parent.mkdir(parents=True, exist_ok=False)
    for wav in files:
        shutil.copyfile(wav, output.parent / wav.name)
    with output.open("x", encoding="utf8") as manifest:
        json.dump(info, manifest, ensure_ascii=False, indent=2)
    return verify(output, lines, cast)


def generate(lines, cast, output, seed, device):
    folder = Path(os.environ["VIDEO_SHOT_TTS_MODEL"])
    revision = os.environ["VIDEO_SHOT_TTS_REVISION"]
    if (not folder.is_absolute() or not re.fullmatch("[0-9a-f]{40}", revision)
            or not all((folder/name).is_file() for name in REQUIRED)):
        raise ValueError("Set TTS_MODEL and TTS_REVISION to the verified local CustomVoice weights")
    conf = read(folder/"config.json")
    if conf.get("tts_model_type") != "custom_voice" or conf.get("tts_model_size") != "1b7":
        raise ValueError("This workflow requires the 1.7B CustomVoice model")
    from_cache = Path(os.environ.get("VIDEO_SHOT_TTS_CACHE", str(output.parent.parent/".tts-cache")))
    from_cache.mkdir(parents=True, exist_ok=True)
    os.environ.update(HF_HOME=str(from_cache/"hf"), HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      HF_HUB_DISABLE_PROGRESS_BARS="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false",
                      TORCH_HOME=str(from_cache/"torch"), NUMBA_CACHE_DIR=str(from_cache/"numba"),
                      CUDA_CACHE_PATH=str(from_cache/"cuda"), MPLCONFIGDIR=str(from_cache/"matplotlib"))
    start = time.perf_counter()
    import torch
    from qwen_tts import Qwen3TTSModel
    cuda = device == "cuda"
    if cuda:
        if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0] < 4450 * 2**20:
            raise RuntimeError("Not enough free CUDA memory. Reschedule the same cast.")
        torch.cuda.reset_peak_memory_stats()
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    else:
        cpu_dtype = os.environ.get("VIDEO_SHOT_TTS_CPU_DTYPE", "float32")
        if cpu_dtype not in ("float32", "bfloat16"):
            raise ValueError("VIDEO_SHOT_TTS_CPU_DTYPE must be float32 or bfloat16")
        dtype = getattr(torch, cpu_dtype)
    api = Qwen3TTSModel.from_pretrained(str(folder), device_map="cuda:0" if cuda else "cpu", dtype=dtype,
                                        attn_implementation="sdpa", local_files_only=True)
    api.model.eval()
    result = dict(model=MODEL, revision=revision, cast=cast, device=device, dtype=str(dtype),
                  torch=torch.__version__, qwen_tts=importlib.metadata.version("qwen-tts"),
                  load_s=round(time.perf_counter()-start, 2), lines=[])
    output.parent.mkdir(parents=True, exist_ok=False)
    with torch.inference_mode(), (output.parent/"progress.jsonl").open("x", encoding="utf8") as log:
        for row in lines:
            begin = time.perf_counter()
            actor = cast[row["role"]]
            # Every take can be regenerated independently of the order.
            actual_seed = seed
            torch.manual_seed(actual_seed)
            prompt = actor.get("style", "") + row["instruct"]
            sampling = dict(temperature=.75, subtalker_temperature=.8, top_k=50,
                            max_new_tokens=max(70, min(400, len(row["text"])*7+40)))
            outs, sr = api.generate_custom_voice(text=row["text"], speaker=actor["speaker"], language="Chinese",
                                                  instruct=prompt, non_streaming_mode=True, **sampling)
            raw, stats = features(outs[0], sr)
            path = output.parent / (row["id"] + ".wav")
            encode(path, raw)
            meta = {**row, **stats, "speaker": actor["speaker"], "prompt": prompt,
                    "wav": path.name, "sha256": sha256(path.read_bytes()).hexdigest(),
                    "seed": actual_seed, "sampling": sampling, "compute_s": round(time.perf_counter()-begin, 2)}
            if cuda:
                meta["peak_allocated_mib"] = torch.cuda.max_memory_allocated() // 2**20
                meta["peak_reserved_mib"] = torch.cuda.max_memory_reserved() // 2**20
            result["lines"].append(meta)
            print(json.dumps(meta, ensure_ascii=False), file=log, flush=True)
            print(row["id"], row["role"], actor["speaker"], stats["seconds"], stats["inner_pauses_ms"], flush=True)
    result["elapsed_s"] = round(time.perf_counter()-start, 2)
    with output.open("x", encoding="utf8") as manifest:
        json.dump(result, manifest, ensure_ascii=False, indent=2)
    print("verified", verify(output, lines, cast), flush=True)


def main():
    from studio import config, local
    settings = config()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True)
    p.add_argument("--cast", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    p.add_argument("--seed", type=int, default=42)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--base", help="Assemble approved dry takes from this folder, without inference")
    p.add_argument("--use", action="append", default=[], metavar="ID:FOLDER")
    a = p.parse_args()
    cwd = Path.cwd().resolve()
    if ("work" not in [x.lower() for x in cwd.parts[:-1]] or cwd.is_relative_to(Path(__file__).resolve().parents[1])
            or not 0 <= a.seed < 2**32):
        p.error("Run from project/work/<job>, use an unsigned seed")
    lines, cast = read(local(a.input)), read(local(a.cast))
    validate(lines, cast)
    output = local(a.output, new=not a.check)
    if output.name != "manifest.json" or output.parent == cwd:
        p.error("Use a take folder, e.g. voices/manifest.json")
    if a.use and not a.base:
        p.error("--use requires --base")
    if a.check:
        print("verified", verify(output, lines, cast))
    elif a.base:
        print("verified", assemble(lines, cast, output, a.base, a.use, settings.get("TTS_REVISION"), local))
    else:
        if output.parent.exists():
            p.error("Choose a new take folder")
        generate(lines, cast, output, a.seed, a.device)


if __name__ == "__main__":
    main()
