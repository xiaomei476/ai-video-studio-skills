"""Run from work/<run>. All fixtures and subprocess outputs stay in a temporary work directory."""
import hashlib
from contextlib import contextmanager, chdir
from unittest.mock import patch
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(os.environ.get("VIDEO_SHOT_TEST_ROOT", Path(__file__).resolve().parents[1] / "video-shot")).resolve()
ROUTE = ROOT / "scripts/route.py"
studio = runpy.run_path(str(ROOT/"scripts/studio.py"))
validate = runpy.run_path(str(ROOT/"scripts/check_drama.py"))["validate"]
pick = studio["select"]


class Decisions(unittest.TestCase):
    def setUp(self):
        self.ready = dict.fromkeys(studio["MEDIA"] | studio["LEGACY"], True)

    def choice(self, task, free=6144, **kwargs):
        return pick(task, [], None, self.ready, free, 768, **kwargs)

    def test_plans(self):
        for text, target in [("公式展开", "manim"), ("工业剖面", "blender"), ("动态粒子", "three"),
                             ("粗剪", "losslesscut"), ("合并视频", "moviepy"), ("达芬奇时间线", "resolve"),
                             ("雨声音效", "sfx"), ("原创配乐", "music"), ("角色配音", "drama")]:
            with self.subTest(task=text):
                self.assertEqual(self.choice(text)["engine"], target)
        self.assertFalse(self.choice("有点好看")["ready"])

    def test_gpu_and_missing_tools(self):
        self.assertEqual(self.choice("粒子", 200)["device"], "cpu")
        self.assertFalse(self.choice("图生视频", None)["ready"])
        self.assertFalse(self.choice("环境音", 200, device="gpu")["ready"])
        self.assertEqual(self.choice("环境声", 4000)["device"], "gpu")
        self.ready["moviepy"] = False
        self.assertEqual(self.choice("蒙太奇")["engine"], "ffmpeg")
        self.assertFalse(self.choice("拼接", no_fallback=True)["ready"])
        self.ready["ffmpeg"] = False
        self.assertFalse(self.choice("蒙太奇")["ready"])

    def test_music_rights(self):
        self.assertFalse(self.choice("配乐", commercial=True)["ready"])
        for text in ["商用广告配乐", "去网上找BGM", "商业预告音效", "不要生成音乐生成素材"]:
            self.assertFalse(self.choice(text)["ready"])
        self.assertTrue(self.choice("非商用试片配乐")["ready"])
        self.assertFalse(self.choice("配乐", prompt="commercial ad music")["ready"])

    def test_paths(self):
        for name in (".", "../outside.wav", "X:/escape.wav", "sub/../out.xml", "foo:bar.mp4", "CON.wav", "foo./a.mp4"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                studio["local"](name, new=True)


class Job(unittest.TestCase):
    def setUp(self):
        if "work" not in [p.lower() for p in Path.cwd().parts]:
            self.skipTest("run from work/")
        temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.d = Path(temp.name)

    def run_cli(self, *args, fail=False, **env):
        cp = sp.run([sys.executable, "-B", ROUTE, "auto", *args], cwd=self.d, capture_output=True,
                    env=dict(os.environ, PYTHONUTF8="1", TEMP=str(self.d), TMP=str(self.d), **env),
                    encoding="utf-8", timeout=45)
        self.assertEqual(cp.returncode != 0, fail, cp.stderr)
        return cp

    def test_cpu_does_not_hold_gpu(self):
        state = {"held": False}

        @contextmanager
        def fake_lock(wait):
            state["held"] = True
            try:
                yield True
            finally:
                state["held"] = False

        def check_cpu(a, cfg, selected, inputs, run, record, resources):
            self.assertEqual(selected["device"], "cpu")
            self.assertFalse(state["held"])
            self.assertFalse(record["gpu_lock"])

        main = studio["main"]
        with chdir(self.d), patch.dict(main.__globals__, gpu_slot=fake_lock, run_job=check_cpu,
                                        doctor=lambda cfg: {"three": True}, free_gpu=lambda: 200, emit=lambda obj: None):
            self.assertEqual(main(["run", "--task", "粒子", "--output", "test.mp4"]), 0)

    def test_voice_binding(self):
        data = json.loads((ROOT/"assets/drama/timeline.json").read_text(encoding="utf8"))
        ref = self.d/"speaker.wav"
        ref.write_bytes(b"sample")
        for i, cue in enumerate(data["cues"]):
            cue.update(voice_model="cast-v1", voice_reference=ref.name,
                       voice_sha256=hashlib.sha256(b"sample").hexdigest(), acting=["紧张", "平静"][i])
        validate(data, self.d)
        data["cues"][1]["voice_model"] = "other"
        with self.assertRaisesRegex(ValueError, "voice_model"):
            validate(data, self.d)
        data["cues"][1]["voice_model"] = "cast-v1"
        ref.write_bytes(b"another speaker")
        with self.assertRaisesRegex(ValueError, "reference audio changed"):
            validate(data, self.d)

    def test_plan_no_outputs(self):
        source = self.d/"shots.txt"
        source.write_text("粒子飞越\n可编辑时间线\n商用广告配乐\n", encoding="utf-8")
        cp = self.run_cli("plan", "--script", source.name, "--reserve", "24000")
        shots = json.loads(cp.stdout)["shots"]
        self.assertEqual([s["engine"] for s in shots], ["three", "resolve", "music"])
        self.assertEqual(shots[0]["device"], "cpu")
        self.assertFalse(shots[2]["ready"])
        self.assertFalse((self.d/".studio").exists())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_actual_fallback_then_xml_and_cuts(self):
        sp.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=24:duration=1",
                "-f", "lavfi", "-i", "sine=sample_rate=48000:duration=1", "-c:v", "libx264", "-c:a", "aac",
                "clip.mp4"], cwd=self.d, check=True)
        # A valid executable which cannot import MoviePy. Force a real failed attempt even on a full workstation.
        fake = shutil.which("ffprobe")
        cp = self.run_cli("run", "--task", "拼接", "--input", "clip.mp4", "--input", "clip.mp4",
                          "--output", "mix.mp4", VIDEO_SHOT_MOVIEPY=fake)
        result = json.loads(cp.stdout)
        self.assertEqual([row["engine"] for row in result["attempts"]], ["moviepy", "ffmpeg"])
        self.assertEqual(studio["probe"](self.d/"mix.mp4")["frames"], 48)
        self.assertFalse(result["unexpected_new_top_level"])
        self.run_cli("run", "--task", "达芬奇", "--input", "mix.mp4", "--output", "edit.xml")
        self.assertEqual(ET.parse(self.d/"edit.xml").findtext("./sequence/duration"), "48")
        self.run_cli("run", "--task", "无损粗剪", "--input", "mix.mp4", "--span", "0:1:开场",
                     "--output", "mix-proj.llc", VIDEO_SHOT_LOSSLESSCUT="")
        llc = json.loads((self.d/"mix-proj.llc").read_text(encoding="utf8"))
        self.assertEqual(llc["cutSegments"][0]["name"], "开场")
        self.run_cli("run", "--task", "达芬奇", "--input", "clip.mp4", "--output", "edit.xml", fail=True)
        self.assertEqual(ET.parse(self.d/"edit.xml").findtext("./sequence/duration"), "48")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_master_mux_and_timing(self):
        sp.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=24:duration=1",
                "-c:v", "libx264", "picture.mp4"], cwd=self.d, check=True)
        for name, seconds in [("master.wav", 1), ("wrong.wav", 2)]:
            sp.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=sample_rate=48000:duration={seconds}",
                    "-ac", "2", name], cwd=self.d, check=True)
        cmd = self.run_cli("plan", "--task", "FFmpeg 保持画面配母带", "--input", "picture.mp4",
                           "--input", "master.wav", "--output", "final.mp4")
        self.assertIn("copy", json.loads(cmd.stdout)["shots"][0]["command"])
        self.run_cli("run", "--input", "picture.mp4", "--audio-master", "wrong.wav", "--output", "wrong.mp4", fail=True)
        self.assertFalse((self.d/"wrong.mp4").exists())
        cp = self.run_cli("run", "--input", "picture.mp4", "--audio-master", "master.wav", "--output", "final.mp4")
        self.assertEqual(json.loads(cp.stdout)["status"], 0)
        self.assertEqual(studio["probe"](self.d/"final.mp4")["channels"], 2)
        def video_stream(filename):
            return sp.check_output(["ffmpeg", "-v", "error", "-i", filename, "-map", "0:v:0", "-c:v", "copy",
                                    "-f", "hash", "-hash", "sha256", "-"], cwd=self.d)
        self.assertEqual(video_stream("picture.mp4"), video_stream("final.mp4"))
