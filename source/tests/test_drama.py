"""Run from a project work directory. VIDEO_SHOT_TEST_ROOT selects an installed copy."""

import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave


ROOT = Path(os.environ.get("VIDEO_SHOT_TEST_ROOT", Path(__file__).resolve().parents[1] / "video-shot"))
ROOT = ROOT.resolve()
CHECKER = ROOT / "scripts/check_drama.py"
validate = runpy.run_path(str(CHECKER))["validate"]


class Storyboard(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "assets/drama/timeline.json").read_text(encoding="utf8"))
        self.directory = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.directory.cleanup)
        self.base = Path(self.directory.name)

    def check(self):
        return validate(self.data, self.base)

    def test_template_crosscut(self):
        result = self.check()
        self.assertEqual((result["shots"], result["cues"], result["duration_s"]), (4, 2, 4))
        self.assertEqual(result["warnings"], [])
        profile = result["continuity"]["太子"]
        self.assertEqual(profile["cues"], [1, 2])
        self.assertEqual(profile["visible_shots"], [3])

    def test_role_survives_cuts_and_inner_voice(self):
        # The character speaks on both sides of another person's line.
        other = dict(self.data["cues"][0], start=42, end=52, text="嗯？",
                     role="侍女", ref="maid-v1", voice="different")
        self.data["cues"].insert(1, other)
        self.assertEqual(self.check()["continuity"]["太子"]["cues"], [1, 3])
        cue = self.data["cues"][2]
        for key, value in [("voice", "different"), ("pitch", 31), ("rate", 6),
                           ("fx", "cave"), ("ref", "maid-v1"), ("rate", True),
                           ("pitch", float("nan")), ("fx", " ")]:
            with self.subTest(key=key, value=value):
                old, cue[key] = cue[key], value
                with self.assertRaisesRegex(ValueError, rf"cues\[2\].{key}"):
                    self.check()
                cue[key] = old
        del cue["voice"]
        with self.assertRaisesRegex(ValueError, "voice"):
            self.check()

    def test_face_in_silent_reaction_and_on_screen_speaker(self):
        self.data["shots"][3]["faces"] = {"太子": "wrong"}
        with self.assertRaisesRegex(ValueError, r"shots\[3\].faces"):
            self.check()
        del self.data["shots"][3]["faces"]
        self.data["shots"][2]["faces"] = {"侍女": "maid"}
        with self.assertRaisesRegex(ValueError, "lip"):
            self.check()

    def test_missing_faces_and_relabelled_inner_voice_warn(self):
        for shot in self.data["shots"]:
            shot.pop("faces", None)
        self.data["cues"][0]["role"] = "太子心声"
        warnings = self.check()["warnings"]
        self.assertTrue(any("faces" in w for w in warnings))
        self.assertTrue(any("aliases" in w for w in warnings))

    def test_legacy_and_malformed_switch(self):
        self.data["continuity"] = "false"
        with self.assertRaisesRegex(ValueError, "continuity"):
            self.check()
        del self.data["continuity"]
        for cue in self.data["cues"]:
            for key in ("voice", "pitch", "rate", "ref", "fx"):
                del cue[key]
        legacy = self.check()
        self.assertFalse(legacy["continuity"])
        self.assertIn("continuity", legacy["warnings"][0])

    def test_listen(self):
        plan = self.base / "timeline.json"
        def listen(code=0):
            plan.write_text(json.dumps(self.data), encoding="utf8")
            run = subprocess.run([sys.executable, "-B", str(CHECKER), "timeline.json", "--listen"],
                                 cwd=self.base, capture_output=True)
            self.assertEqual(run.returncode, code, (run.stdout, run.stderr))
            return json.loads(run.stdout)
        self.assertIn("wav", listen(2)["error"])
        def record(index, value, rate):
            self.data["cues"][index]["wav"] = name = f"{index}.wav"
            with wave.open(str(self.base / name), "wb") as out:
                out.setparams((1, 2, rate, 0, "NONE", "none"))
                out.writeframes(value * 800)
        record(0, b"AB", 8000)
        record(1, b"CD", 16000)
        self.assertIn("rate", listen(2)["error"])
        record(1, b"CD", 8000)
        first = listen()["listen_dir"]
        self.assertNotEqual(first, listen()["listen_dir"])
        d = self.base / first
        index = json.loads((d / "index.json").read_text(encoding="utf8"))
        self.assertEqual(index["太子"]["cues"], [1, 2])
        with wave.open(str(d / index["太子"]["file"]), "rb") as track:
            self.assertEqual(track.readframes(5000), b"AB"*800 + bytes(4000) + b"CD"*800)

    def test_invalid_tracks(self):
        for track, index, field, value in [
                ("shots", 0, "start", 1), ("shots", 1, "start", 25),
                ("shots", 1, "end", 49), ("shots", -1, "end", 95),
                ("shots", 0, "start", False), ("shots", 1, "action", " "),
                ("cues", 1, "start", 40), ("cues", 0, "end", 4),
                ("cues", 0, "text", ""), ("cues", 0, "role", None),
                ("cues", 1, "end", 97), ("cues", 1, "start", 52.0)]:
            with self.subTest(track=track, index=index, field=field, value=value):
                row = self.data[track][index]
                old, row[field] = row[field], value
                with self.assertRaises(ValueError):
                    self.check()
                row[field] = old

    def test_portrait_and_integer_rate(self):
        for key, value in [("width", 1920), ("fps", 23.976), ("height", 0), ("frames", True)]:
            with self.subTest(key=key):
                old, self.data[key] = self.data[key], value
                with self.assertRaises(ValueError):
                    self.check()
                self.data[key] = old

    def test_lip_rejects_wrong_role_and_touching_boundaries(self):
        self.data["shots"][2].pop("faces")
        self.data["cues"][0].update(role="侍女", ref="maid")
        self.data["shots"][2]["lip"] = "侍女"
        self.data["cues"][0]["end"] = 48
        with self.assertRaisesRegex(ValueError, "lip"):
            self.check()
        self.data["cues"][0]["end"] += 1
        self.check()

    def test_fast_cue_is_only_a_warning(self):
        self.data["cues"][0]["end"] = 5
        self.assertEqual(len(self.check()["warnings"]), 1)

    def test_wav_tail_and_tolerance(self):
        cue = self.data["cues"][0]
        cue.update(wav="独白.wav", start=0, end=23)
        path = self.base / cue["wav"]
        with self.assertRaisesRegex(ValueError, "wav"):
            self.check()
        with wave.open(str(path), "wb") as stream:
            stream.setparams((1, 2, 24000, 0, "NONE", "none"))
            stream.writeframes(bytes(48000))
        self.assertEqual(self.check()["wavs_checked"], 1)
        cue["end"] = 22
        with self.assertRaisesRegex(ValueError, "exceeds"):
            self.check()
        cue["end"] = 24
        path.write_bytes(path.read_bytes()[:-2])
        with self.assertRaisesRegex(ValueError, "truncated"):
            self.check()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_video_qa_and_mismatch(self):
        self.data.update(width=180, height=320, fps=30, frames=120)
        self.data["shots"][-1]["end"] = 120
        plan = self.base / "时间轴.json"
        clip = self.base / "技术片.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-nostdin", "-n",
                        "-f", "lavfi", "-i", "color=c=blue:size=180x320:rate=30:d=4",
                        "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000:duration=4",
                        "-af", "volume=6dB", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", str(clip)], check=True)
        for expected in [0, 1]:
            with self.subTest(exit_code=expected):
                plan.write_text(json.dumps(self.data), encoding="utf-8-sig")
                result = subprocess.run([sys.executable, "-B", str(CHECKER), str(plan),
                                         "--video", str(clip)], capture_output=True)
                self.assertEqual(result.returncode, expected, (result.stdout, result.stderr))
                report = json.loads(result.stdout)["video"]
                self.assertTrue(report["full_decode"])
                self.assertEqual(report["decoded_frames"], 120)
                if expected:
                    self.assertIn("resolution_progressive", report["failed"])
                self.data.update(width=1080, height=1920)


if __name__ == "__main__":
    unittest.main()
