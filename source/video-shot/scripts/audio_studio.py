"""Offline, non-commercial music and ambience drafts. Run under project/work/<job>."""
import argparse
import array
import hashlib
import io
import json
import math
import os
import sys
import time
import wave
from contextlib import nullcontext
from pathlib import Path, PureWindowsPath


MODELS = {
    "music": ("facebook/musicgen-small", 32000, "CC BY-NC 4.0"),
    "sfx": ("cvssp/audioldm-s-full-v2", 16000, "CC BY-NC-SA 4.0"),
}
REQUIRED = {
    "music": ("config.json", "generation_config.json", "model.safetensors", "tokenizer.json",
              "tokenizer_config.json", "special_tokens_map.json", "spiece.model"),
    "sfx": ("model_index.json", "scheduler/scheduler_config.json", "tokenizer/tokenizer.json",
            "tokenizer/tokenizer_config.json", "tokenizer/vocab.json", "tokenizer/merges.txt",
            "text_encoder/config.json", "text_encoder/model.safetensors",
            "unet/config.json", "unet/diffusion_pytorch_model.safetensors",
            "vae/config.json", "vae/diffusion_pytorch_model.safetensors",
            "vocoder/config.json", "vocoder/model.safetensors"),
}


def target(raw, check):
    cwd = Path.cwd().resolve()
    rel = Path(raw)
    win = PureWindowsPath(raw)
    if (win.anchor or ".." in win.parts or ":" in raw or rel.suffix.lower() != ".wav"
            or any(PureWindowsPath(part).is_reserved() or part.endswith((" ", "."))
                   for part in win.parts)):
        raise ValueError("Use a relative WAV name without drives, devices, ADS or traversal")
    path = cwd / rel
    if ("work" not in (p.lower() for p in cwd.parts)
            or "work" not in (p.lower() for p in path.parent.parts[:-1])
            or path.is_relative_to(Path(__file__).resolve().parents[1])):
        raise ValueError("Run in a project work/<job> directory outside the skill")
    for part in (path, *path.parents):
        if part == cwd:
            break
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            raise ValueError("Linked output paths are not allowed")
    if not path.resolve().is_relative_to(cwd):
        raise ValueError("Output must stay in the current job")
    if check:
        if not path.is_file():
            raise ValueError("No WAV to check")
    elif path.exists():
        raise ValueError("Output exists. Choose a new version")
    return path


def inspect_wav(data, rate, seconds):
    with wave.open(io.BytesIO(data)) as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, rate):
            raise ValueError(f"Expected mono PCM16 at {rate} Hz")
        n = wav.getnframes()
        if not rate <= n <= rate * 10 or (seconds is not None and round(rate * seconds) != n):
            raise ValueError(f"Unexpected length of {n} samples")
        pcm = array.array("h", wav.readframes(n))
    if sys.byteorder == "big":
        pcm.byteswap()
    if len(pcm) != n:
        raise ValueError("Truncated PCM")
    peak = max(map(abs, pcm))
    rms = math.sqrt(sum(x*x for x in pcm) / n)
    if rms < 3 or peak >= 32767 or max(pcm) == min(pcm):
        raise ValueError("Silent, constant or full-scale PCM. Review the prompt and seed")
    return dict(samples=n, seconds=n / rate, peak_dbfs=round(20 * math.log10(peak / 32768), 2),
                rms_dbfs=round(20 * math.log10(rms / 32768), 2), sha256=hashlib.sha256(data).hexdigest())


def runtime(root, device):
    cache = root / "cache"
    (cache / "tmp").mkdir(parents=True, exist_ok=True)
    for key, sub in {"TMP": "tmp", "TEMP": "tmp", "TMPDIR": "tmp", "HF_HOME": "hf",
                     "HF_HUB_CACHE": "hf/hub", "TORCH_HOME": "torch", "CUDA_CACHE_PATH": "cuda",
                     "XDG_CACHE_HOME": "", "NUMBA_CACHE_DIR": "numba", "MPLCONFIGDIR": "matplotlib",
                     "TORCHINDUCTOR_CACHE_DIR": "torchinductor", "TRITON_CACHE_DIR": "triton"}.items():
        os.environ[key] = str(cache / sub)
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_PROGRESS_BARS="1")
    workflow = os.environ.get("VIDEO_SHOT_WORKFLOW_ROOT")
    if workflow and device == "cuda":
        sys.path.insert(0, str(Path(workflow) / "source"))
        from cherry_comic_mcp import gpu_slot
        return gpu_slot("video-shot-audio")
    return nullcontext(True)


def generate(a, model_dir, rate):
    # WDDM's device-wide free memory can be lower than the process's CUDA budget.
    if a.device == "cuda":
        from studio import free_gpu
        card_free = free_gpu()
        if card_free is not None and card_free < 3072:
            raise RuntimeError(f"Only {card_free} MiB free. Retry when GPU jobs finish or use --device cpu")
    import numpy as np
    import torch

    stats = {}
    if a.device == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA unavailable. Check the interpreter or explicitly select --device cpu")
        free = torch.cuda.mem_get_info()[0] // 2**20
        if card_free is not None:
            free = min(free, card_free)
        if free < 3072:
            raise RuntimeError(f"Only {free} MiB free. Retry after other GPU jobs finish")
        stats["free_mib_before"] = free
        dtype = torch.float16
    else:
        torch.set_num_threads(min(6, torch.get_num_threads()))
        dtype = torch.float32
    torch.manual_seed(a.seed)
    n = round(rate * a.seconds)
    opts = dict(local_files_only=True, use_safetensors=True)
    with torch.inference_mode():
        if a.kind == "music":
            from transformers import AutoTokenizer, MusicgenForConditionalGeneration
            tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
            model = MusicgenForConditionalGeneration.from_pretrained(
                model_dir, dtype=dtype, **opts).to(a.device).eval()
            inputs = tokenizer([a.text], return_tensors="pt").to(a.device)
            # MusicGen emits 50 frames/s. Include the stagger of its four codebooks.
            tokens = math.ceil(a.seconds * 50) + 4
            values = model.generate(**inputs, do_sample=True, guidance_scale=3.0, max_new_tokens=tokens)
            audio = values[0, 0].float().cpu().numpy()
        else:
            from diffusers import AudioLDMPipeline
            pipe = AudioLDMPipeline.from_pretrained(model_dir, dtype=dtype, **opts).to(a.device)
            pipe.set_progress_bar_config(disable=True)
            # Round up to a whole latent frame, then trim to the requested sample count.
            length = math.nextafter(math.ceil(a.seconds * 25) / 25, math.inf)
            audio = pipe(a.text, num_inference_steps=40, audio_length_in_s=length,
                         generator=torch.Generator(device=a.device).manual_seed(a.seed)).audios[0]
    x = np.array(audio[:n], dtype=np.float32, copy=True)
    if len(x) != n or not np.isfinite(x).all() or x.std() < 1e-5:
        raise ValueError("Short, invalid or silent model output")
    x -= x.mean()
    x[:rate // 125] *= np.linspace(0, 1, rate // 125)
    x[-rate // 25:] *= np.linspace(1, 0, rate // 25)
    pcm = np.rint(x * (26000 / np.abs(x).max())).astype("<i2")
    data = io.BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(pcm.tobytes())
    if a.device == "cuda":
        stats["torch_peak_mib"] = torch.cuda.max_memory_allocated() // 2**20
    return data.getvalue(), stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=MODELS)
    parser.add_argument("--output", required=True)
    parser.add_argument("--text", type=str.strip)
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--check", action="store_true")
    a = parser.parse_args()
    if (not a.check and a.seconds is None) or (a.seconds is not None and not 1 <= a.seconds <= 10):
        parser.error("Use --seconds from 1 to 10")
    if not a.check and (not a.text or len(a.text) > 300 or not 0 <= a.seed < 2**32):
        parser.error("Supply a short --text (1 to 300 characters) and an unsigned 32-bit seed")
    repo, rate, license_name = MODELS[a.kind]
    path = target(a.output, a.check)
    result = dict(kind=a.kind, output=str(path), rate_hz=rate)
    if a.check:
        if path.stat().st_size > 1024 * 1024:
            parser.error("Unexpected WAV size")
        result.update(inspect_wav(path.read_bytes(), rate, a.seconds), action="check")
    else:
        root = os.environ.get("VIDEO_SHOT_AUDIO_ROOT")
        folder = Path(root) / "models" / repo.split("/")[-1] if root else None
        missing = [name for name in REQUIRED[a.kind] if not folder or not folder.is_absolute()
                   or not (folder / name).is_file() or (folder / name).stat().st_size == 0]
        result.update(model=repo, weights_license=license_name, text=a.text, seed=a.seed,
                      seconds=a.seconds, model_dir=str(folder) if folder else None,
                      device=a.device, files_ready=not missing, missing=missing,
                      action="plan" if a.plan else "generate")
        if not a.plan:
            if missing:
                parser.error("Configure VIDEO_SHOT_AUDIO_ROOT and install the model locally first")
            start = time.perf_counter()
            with runtime(Path(root), a.device) as acquired:
                if not acquired:
                    raise RuntimeError("GPU busy")
                data, stats = generate(a, folder, rate)
            result.update(inspect_wav(data, rate, a.seconds), **stats)
            path.parent.mkdir(parents=True, exist_ok=True)
            with target(a.output, False).open("xb") as handle:
                handle.write(data)
            result["elapsed_s"] = round(time.perf_counter() - start, 2)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, ImportError, wave.Error, EOFError) as exc:
        sys.exit(f"Audio failed: {exc}")
