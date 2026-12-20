"""Exercise the film checker on short, generated test patterns in work/."""
from fractions import Fraction
import importlib.util
import json
import os
import runpy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave


ROOT = Path(os.environ.get("VIDEO_SHOT_TEST_ROOT", Path(__file__).resolve().parents[1] / "video-shot"))
CHECKER = ROOT.resolve() / "assets/edit/qa.py"


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
class FilmChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.base = Path(cls.tmp.name)
        cls.flags = ["--size", "192x108", "--fps", "24", "--frames", "48"]
        cls.planned = ["--black", "3:6", "--black", "46:48"]
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi",
                        "-i", "testsrc2=s=192x108:r=24:d=2", "-f", "lavfi",
                        "-i", "sine=frequency=1000:sample_rate=48000:duration=2",
                        "-vf", "drawbox=color=black:t=fill:enable='between(n,3,5)+gte(n,46)'",
                        "-af", "volume=6dB", "-c:v", "libx264", "-c:a", "aac", "-threads", "1",
                        "cut.mp4"], cwd=cls.base, check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", "cut.mp4",
                        "-itsoffset", "0.25", "-i", "cut.mp4", "-map", "0:v", "-map", "1:a",
                        "-c", "copy", "late.mp4"], cwd=cls.base, check=True)

    def inspect(self, expected_rc, *args, clip="cut.mp4"):
        cmd = [sys.executable, "-B", str(CHECKER), clip, *args]
        result = subprocess.run(cmd, cwd=self.base, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected_rc, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["ok"], expected_rc == 0)
        return report

    def test_black_and_eof(self):
        report = self.inspect(1, *self.flags)
        self.assertEqual(report["black_frames"], [[3, 6], [46, 48]])
        self.assertEqual(report["failed"], ["no_black_frames"])
        self.inspect(0, *self.flags, *self.planned)
        self.inspect(1, *self.flags, "--black", "3:7", "--black", "46:48")

    def test_frame_contract(self):
        bad = self.inspect(1, *self.flags[:-1], "49", *self.planned)
        self.assertEqual(bad["failed"], ["frame_count"])
        bad = self.inspect(1, "--size", "108x192", "--fps", "24/1", "--frames", "48", *self.planned)
        self.assertEqual(bad["failed"], ["resolution_progressive"])

    def test_audio_offset(self):
        report = self.inspect(1, *self.flags, *self.planned, clip="late.mp4")
        self.assertIn("av_start_delta", report["failed"])
        self.assertGreater(report["audio_minus_video_start_s"], 0.20)

    def test_contact_and_audio(self):
        review = self.inspect(0, *self.flags, *self.planned, "--beat", "24")
        folder = Path(review["beat_dir"])
        self.assertEqual(folder.parent, self.base.resolve())
        self.assertEqual((folder / "0000024.jpg").read_bytes()[:2], b"\xff\xd8")
        with wave.open(str(folder / "0000024.wav"), "rb") as fp:
            self.assertAlmostEqual(fp.getnframes()/fp.getframerate(), 1.0, places=2)

    def test_impossible_inputs(self):
        for flags in [["--size", "192x108"], [*self.flags, "--black", "3:50"],
                      [*self.flags, "--fps", "24/0"], [*self.flags, "--beat", "47"]]:
            with self.subTest(flags=flags):
                self.assertIn("error", self.inspect(2, *flags))


@unittest.skipUnless(importlib.util.find_spec("numpy"), "optional mix checks need NumPy")
class MixSync(unittest.TestCase):
    def setUp(self):
        import numpy as np

        self.np = np
        self.measure = runpy.run_path(str(ROOT / "assets/edit/mix_sync.py"))["measure"]
        self.ref = np.random.default_rng(9).normal(0, 0.1, 48000)

    def test_gain_and_signed_delay(self):
        for lag in [0, 2007, -3300]:
            with self.subTest(lag=lag):
                shifted = self.np.roll(self.ref, lag) * 0.7 + 0.02
                result = self.measure(self.ref, shifted)
                self.assertEqual(result["samples"], lag)

    def test_reject_ambiguous(self):
        tone = self.np.sin(self.np.arange(48000) * 2 * self.np.pi / 48)
        for inp, out, status in [(tone, tone, "ambiguous"), (tone, self.ref, "low_match"),
                                 (tone, tone * 0, "silent"), (tone, tone[:1000], "too_short")]:
            self.assertEqual(self.measure(inp, out), {"status": status})

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_fractional_fps_at_one_frame(self):
        compare = runpy.run_path(str(ROOT / "assets/edit/mix_sync.py"))["compare"]
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            ref, export = Path(d) / "ref.wav", Path(d) / "mix.wav"
            for lag in (2002, 2003):
                for p, v in [(ref, self.ref), (export, self.np.roll(self.ref, lag))]:
                    with wave.open(str(p), "wb") as f:
                        f.setnchannels(1)
                        f.setsampwidth(2)
                        f.setframerate(48000)
                        f.writeframes((v * 32767).astype("<i2").tobytes())
                rows, ok = compare(ref, export, [12], Fraction(24000, 1001), 24)
                self.assertEqual(rows[0]["samples"], lag)
                self.assertEqual(ok, lag == 2002)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_same_length_different_audio_start(self):
        compare = runpy.run_path(str(ROOT / "assets/edit/mix_sync.py"))["compare"]
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            ref, export = Path(d) / "mix.wav", Path(d) / "export.wav"
            for p, values in [(ref, self.ref), (export, self.np.roll(self.ref, 3600))]:
                with wave.open(str(p), "wb") as f:
                    f.setnchannels(1)
                    f.setsampwidth(2)
                    f.setframerate(48000)
                    f.writeframes((values * 32767).astype("<i2").tobytes())
            results, ok = compare(ref, export, [12], 24, 24)
            self.assertFalse(ok)
            self.assertEqual(results[0]["ms"], 75)
            with self.assertRaises(ValueError):
                compare(ref, ref, [12], 24, 24)


if __name__ == "__main__":
    unittest.main()
