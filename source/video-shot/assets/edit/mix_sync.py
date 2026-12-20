"""Optional audio spot checks for a picture-locked mix and its export."""
from pathlib import Path
import subprocess

RATE = 48000


def audio_window(path: Path, at: float):
    import numpy as np

    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{max(0, at - 0.6):.9f}",
         "-i", str(path), "-map", "0:a:0", "-t", "1.2", "-ac", "1",
         "-ar", str(RATE), "-f", "f32le", "-"],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=45)
    if proc.returncode:
        raise ValueError(proc.stderr.decode("utf8", "replace")[-500:])
    return np.frombuffer(proc.stdout, dtype="<f4").astype("float64")


def measure(master, export, rate=RATE):
    """Slide the central excerpt of the master against the decoded export."""
    import numpy as np

    n = min(len(master), len(export))
    radius = min(round(rate * 0.15), n // 4)
    if n < rate // 5:
        return {"status": "too_short"}
    x = master[radius:n-radius].astype("float64")
    y = export[:n].astype("float64")
    x -= x.mean()
    if min(x.std(), y.std()) < 1e-5:
        return {"status": "silent"}
    size = 1 << (n + len(x) - 2).bit_length()
    corr = np.fft.irfft(np.fft.rfft(x[::-1], size) * np.fft.rfft(y, size), size)[len(x)-1:n]
    # Normalize each candidate separately so a louder, different beat cannot win.
    def sums(v):
        total = np.cumsum(np.r_[0., v])
        return total[len(x):] - total[:-len(x)]
    power = sums(y * y) - sums(y) ** 2 / len(x)
    corr /= np.sqrt(np.maximum(power, 1e-20) * (x @ x))
    best = int(corr.argmax())
    peak = float(corr[best])
    other = corr[np.abs(np.arange(len(corr)) - best) > rate * 0.005]
    if not np.isfinite(peak) or peak < 0.7:
        return {"status": "low_match"}
    if abs(best - radius) == radius or (other.size and float(other.max()) > peak - 0.02):
        return {"status": "ambiguous"}
    lag = best - radius
    return dict(status="measured", samples=lag, ms=round(lag * 1000 / rate, 3),
                correlation=round(peak, 5))


def compare(master, export, beats, fps, frames):
    try:
        import numpy  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("--audio-ref requires NumPy") from exc
    if not master.is_file():
        raise FileNotFoundError(master)
    if master.samefile(export):
        raise ValueError("Use the final mix before encoding as --audio-ref")
    indices = sorted(set(beats or [int(frames * part / 10) for part in (1, 3, 5, 7, 9)]))
    samples = []
    for frame in indices:
        t = frame / fps
        row = measure(audio_window(master, t), audio_window(export, t))
        samples.append(dict(frame=frame, **row))
    return samples, all(s["status"] == "measured" and abs(s["samples"]) <= RATE / fps for s in samples)
