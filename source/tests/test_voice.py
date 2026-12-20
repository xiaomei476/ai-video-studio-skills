"""Local-only dialogue checks. No downloads or inference."""
from contextlib import chdir, ExitStack, nullcontext
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

try:
    import numpy as np
except ImportError:
    np = None

ROOT = Path(os.environ.get("VIDEO_SHOT_TEST_ROOT", Path(__file__).resolve().parents[1] / "video-shot")).resolve()
VOICE = runpy.run_path(str(ROOT/"scripts/voice_studio.py"))
STUDIO = runpy.run_path(str(ROOT/"scripts/studio.py"))
CHECK = runpy.run_path(str(ROOT/"scripts/check_drama.py"))


class Cast(unittest.TestCase):
    def setUp(self):
        self.cast = {"女主": {"speaker": "Vivian", "sex": "F"}, "男主": {"speaker": "Dylan", "sex": "M"}}
        self.lines = [
            dict(id="01", role="女主", text="是吗？", sex="F", emotion="平静", instruct="从容地问。"),
            dict(id="02", role="男主", text="等等……", sex="M", emotion="焦急", instruct="急促地打断。"),
            dict(id="03", role="女主", text="住手！", sex="F", emotion="愤怒", instruct="急切地喊道。")]

    def test_acting_changes_only(self):
        VOICE["validate"](self.lines, self.cast)
        for name, value in [("sex", "M"), ("speaker", "Serena"), ("id", "01"), ("id", "../oops"),
                            ("id", "CON"), ("voice_model", "other"), ("instruct", ""), ("gap_ms", -50)]:
            with self.subTest(field=name), self.assertRaises(ValueError):
                VOICE["validate"](self.lines[:2]+[{**self.lines[-1], name: value}], self.cast)

    def test_voice_never_silently_recast(self):
        for free, expected in [(300, False), (None, False), (6200, True)]:
            result = STUDIO["select"]("合成对白", [], None, {"voice": True}, free, 768)
            self.assertEqual(result["engine"], "voice")
            self.assertEqual(result["ready"], expected)
            self.assertIsNone(result["fallback"])

    def test_wait_for_external_renderer_and_free_memory(self):
        slot = STUDIO["voice_slot"]
        lock = Mock()
        lock.exists.side_effect = [True, False, False, True]
        clock = Mock()
        clock.monotonic.return_value = 0
        vram = Mock(side_effect=[300, 6500])
        with patch.dict(slot.__globals__, time=clock, gpu_slot=lambda wait: nullcontext(True), free_gpu=vram):
            with ExitStack() as stack:
                self.assertEqual(slot(stack, lock, 5376, 10), (True, False, 6500))
            self.assertEqual(clock.sleep.call_count, 2)
            with ExitStack() as stack:
                self.assertEqual(slot(stack, lock, 5376, 0), (False, True, None))
            self.assertEqual(vram.call_count, 2)

    def test_choose_retake(self):
        if "work" not in [part.lower() for part in Path.cwd().parts]:
            self.skipTest("Run from work/")
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp, chdir(tmp):
            root = Path.cwd()
            for take, lines in (("first", self.lines), ("second", self.lines[1:2])):
                folder = root / take
                folder.mkdir()
                rows = []
                for line in lines:
                    wav = folder / (line["id"] + ".wav")
                    VOICE["encode"](wav, bytes([0, len(take)]) * 12000)
                    rows.append(dict(line, samples=12000, wav=wav.name, prompt=line["instruct"],
                                     speaker=self.cast[line["role"]]["speaker"],
                                     sha256=hashlib.sha256(wav.read_bytes()).hexdigest()))
                data = dict(lines=rows, cast=self.cast, model=VOICE["MODEL"], revision="a"*40)
                (folder / "manifest.json").write_text(json.dumps(data), encoding="utf8")
            dest = root / "selected" / "manifest.json"
            def choose(overrides, revision="a"*40):
                return VOICE["assemble"](self.lines, self.cast, dest, "first", overrides, revision, STUDIO["local"])
            for use in [["02:second", "02:first"], ["03:second"], ["99:first"], ["02:../other"]]:
                with self.assertRaises(ValueError):
                    choose(use)
            with self.assertRaisesRegex(ValueError, "revision"):
                choose([], "b"*40)
            self.assertFalse(dest.parent.exists())
            self.assertEqual(choose(["02:second"]), 3)
            self.assertEqual((dest.parent/"02.wav").read_bytes(), (root/"second/02.wav").read_bytes())
            self.assertEqual([x["take"] for x in VOICE["read"](dest)["lines"]], ["first", "second", "first"])
            with self.assertRaises(FileExistsError):
                choose([])

    @unittest.skipIf(np is None, "needs numpy")
    def test_pauses(self):
        tone = .3*np.sin(np.arange(12000)*.1)
        features = VOICE["features"]
        data, stats = features(np.concatenate([np.zeros(12000), tone, np.zeros(7200), tone, np.zeros(6000)]))
        self.assertEqual(stats["inner_pauses_ms"], [300])
        self.assertEqual((stats["lead_ms"], stats["tail_ms"]), (30, 60))
        self.assertEqual(len(data), 2*stats["samples"])
        self.assertAlmostEqual(stats["seconds"], 1.39)
        for bad in [np.zeros(12000), np.full(12000, np.nan), np.ones(40)]:
            with self.assertRaises(ValueError):
                features(bad)

    def test_bind_actual_take(self):
        if "work" not in [part.lower() for part in Path.cwd().parts]:
            self.skipTest("Run from work/")
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp, chdir(tmp):
            folder = Path.cwd()
            takes = folder/"takes"
            takes.mkdir()
            rows, cues = [], []
            model = VOICE["MODEL"]
            for index, row in enumerate(self.lines):
                audio = takes/(row["id"]+".wav")
                VOICE["encode"](audio, bytes([0, index+1])*12000)
                speaker = self.cast[row["role"]]["speaker"]
                rows.append(dict(row, speaker=speaker, samples=12000, wav=audio.name, prompt=row["instruct"],
                                 lead_ms=30, tail_ms=60,
                                 sha256=hashlib.sha256(audio.read_bytes()).hexdigest()))
                cues.append(dict(row, start=index*18, acting=row["emotion"], voice=speaker, voice_model=model, wav="takes/"+audio.name))
            manifest = takes/"manifest.json"
            manifest.write_text(json.dumps(dict(lines=rows, model=model, revision="a"*40, cast=self.cast)), encoding="utf8")
            timeline = dict(fps=24, cues=cues, voice_manifest="takes/manifest.json")
            self.assertEqual(VOICE["verify"](manifest, self.lines, self.cast), 3)
            self.assertEqual(CHECK["check_take"](timeline, folder)["lines"], 3)
            self.assertEqual(CHECK["check_take"](timeline, folder)["between_lines"][0]["estimated_ms"], 340)
            with self.assertRaisesRegex(ValueError, "stale"):
                VOICE["verify"](manifest, [dict(self.lines[0], gap_ms=3), *self.lines[1:]], self.cast)
            cues[2]["acting"] = "平静"
            with self.assertRaisesRegex(ValueError, "identity"):
                CHECK["check_take"](timeline, folder)
            cues[2]["acting"] = rows[2]["emotion"]
            cues[2]["voice"] = "Serena"
            with self.assertRaisesRegex(ValueError, "identity"):
                CHECK["check_take"](timeline, folder)
            cues[2]["voice"] = "Vivian"
            with audio.open("ab") as file:
                file.write(b"stale")
            with self.assertRaisesRegex(ValueError, "stale"):
                CHECK["check_take"](timeline, folder)
            with self.assertRaisesRegex(ValueError, "changed"):
                VOICE["verify"](manifest, self.lines, self.cast)
