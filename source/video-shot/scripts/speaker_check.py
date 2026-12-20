"""Local CAM++ consistency QA for two fictional voices in isolated synthetic dialogue.

Supply --model or VIDEO_SHOT_CAMPPLUS (campplus.onnx). Requires numpy, scipy,
kaldi-native-fbank and onnxruntime. No network calls or saved embeddings.
https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512/blob/main/campplus.onnx
https://github.com/FunAudioLLM/CosyVoice/blob/main/cosyvoice/cli/frontend.py#L101-L111
https://github.com/modelscope/3D-Speaker/blob/main/speakerlab/bin/infer_sv.py
"""

import argparse
import hashlib
import itertools
import json
import os
import sys
from pathlib import Path
import re
import statistics
import wave


MODEL_SHA256 = "a6ac6a63997761ae2997373e2ee1c47040854b4b759ea41ec48e4e42df0f4d73"
MIN_ACTIVE_MS = 200
REFERENCE_MS = 1500


def read_lines(path, controls):
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("需要非空的台词数组")
    ids = set()
    for pos, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k].strip()
                                                for k in ("id", "role", "text", "emotion")):
            raise ValueError(f"第 {pos} 条需要非空字符串 id、role、text、emotion")
        key = row["id"]
        if not re.fullmatch(r"[\w-]+", key) or key.casefold() in ids:
            raise ValueError(f"无效或重复的台词编号 {key!r}")
        ids.add(key.casefold())
        if not isinstance(row.get("control", False), bool):
            raise ValueError(f"{key} 的 control 必须为布尔值")
        row["control"] = key in controls or row.get("control", False)
    unknown = set(controls) - {r["id"] for r in rows}
    if unknown:
        raise ValueError(f"清单缺少指定对照 {sorted(unknown)}")
    roles = {r["role"] for r in rows if not r["control"]}
    if len(roles) != 2 or any(r["role"] not in roles for r in rows):
        raise ValueError("需有两个角色的正式台词，对照句角色名也要一致")
    return rows


def create_encoder(path):
    import onnxruntime as ort
    import kaldi_native_fbank as knf
    import numpy as np
    import scipy
    from scipy.signal import resample_poly

    model = path.read_bytes()
    if hashlib.sha256(model).hexdigest() != MODEL_SHA256:
        raise ValueError("CAM++ 校验失败，请使用 Fun-CosyVoice3-0.5B-2512 的 campplus.onnx")
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    session = ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])
    fbank = knf.FbankOptions()
    fbank.frame_opts.dither = 0
    fbank.frame_opts.samp_freq = 16000
    fbank.mel_opts.num_bins = 80

    def encode(wav):
        with wave.open(str(wav), "rb") as audio:
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 24000):
                raise ValueError(f"{wav.name} 需要 24 kHz 单声道 PCM16")
            samples = audio.getnframes()
            raw = audio.readframes(samples)
        if len(raw) != samples * 2 or not samples:
            raise ValueError(f"{wav.name} PCM 为空或不完整")
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
        # Energy is a proxy for useful duration, not a speech detector. Keep the
        # original waveform intact for embedding and count only complete bins.
        bins = x[:samples // 480 * 480].reshape(-1, 480)
        rms = np.std(bins, axis=1)
        active = 20 * int((rms > max(0.001, 0.01 * rms.max(initial=0))).sum())
        info = {"duration_s": round(samples / 24000, 5), "active_ms": active,
                "quality": "too_short_or_quiet" if active < MIN_ACTIVE_MS else
                           "short" if active < REFERENCE_MS else "reference"}
        if active < MIN_ACTIVE_MS:
            return info, None
        fb = knf.OnlineFbank(fbank)
        fb.accept_waveform(16000, resample_poly(x, 2, 3))
        fb.input_finished()
        features = np.stack([fb.get_frame(i) for i in range(fb.num_frames_ready)])
        features -= features.mean(axis=0, keepdims=True)
        vector = session.run(["output"], {"input": features[None]})[0][0]
        norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm == 0 or vector.shape != (192,):
            raise ValueError(f"{wav.name} 无法提取有效 CAM++ 特征")
        return info, vector / norm

    versions = {lib.__name__: lib.__version__ for lib in (np, scipy, knf, ort)}
    return encode, {"model": "Fun-CosyVoice3-0.5B-2512/campplus.onnx", "sha256": MODEL_SHA256,
                    "providers": session.get_providers(), "versions": versions}


def summary(values):
    scores = [score for score in values if score is not None]
    if not scores:
        return {"n": 0, "median": None, "mean": None, "min": None, "max": None}
    return {"n": len(scores), "median": round(statistics.median(scores), 6),
            "mean": round(statistics.mean(scores), 6), "min": min(scores), "max": max(scores)}


def analyze(rows, matrix):
    main = [i for i, r in enumerate(rows) if not r["control"]]
    ref = [i for i in main if rows[i]["quality"] == "reference"]
    ctrl = [i for i, r in enumerate(rows) if r["control"] and r["quality"] == "reference"]
    ids = [r["id"] for r in rows]

    def compare(i, pool):
        result = {}
        for label, same in (("own", True), ("other", False)):
            result[label] = summary(matrix[i][j] for j in pool if i != j and
                                    (rows[i]["role"] == rows[j]["role"]) == same)
        a, b = result["own"]["median"], result["other"]["median"]
        result["median_gap"] = None if a is None or b is None else round(a - b, 6)
        return result

    def pair(i, j):
        return {"ids": [ids[i], ids[j]], "cosine": matrix[i][j],
                "same_role": rows[i]["role"] == rows[j]["role"],
                "same_emotion": rows[i]["emotion"] == rows[j]["emotion"],
                "controls": [rows[i]["control"], rows[j]["control"]],
                "both_long": all(rows[k]["quality"] == "reference" for k in (i, j))}

    for i, r in enumerate(rows):
        r["all_dialogue"] = compare(i, main)
        r["dialogue_refs"] = compare(i, ref)
        r["control_refs"] = compare(i, ctrl)

    roles = {}
    for role in dict.fromkeys(rows[i]["role"] for i in main):
        own = [i for i in main if rows[i]["role"] == role]
        good = [i for i in ref if rows[i]["role"] == role]
        anchors = list(dict.fromkeys((own[0], own[len(own) // 2], own[-1])))
        ranked = sorted(good, key=lambda i: rows[i]["dialogue_refs"]["own"]["median"]) if len(good) >= 3 else []
        roles[role] = {
            "dialogue_ids": [ids[i] for i in own], "reference_ids": [ids[i] for i in good],
            "first_middle_last": [ids[i] for i in anchors],
            "anchor_pairs": [pair(i, j) for i, j in itertools.combinations(anchors, 2)],
            "within_all": summary(matrix[i][j] for i, j in itertools.combinations(own, 2)),
            "within_refs": summary(matrix[i][j] for i, j in itertools.combinations(good, 2)),
            "lowest_own_median_ids": [ids[i] for i in ranked[:3]],
            "emotion_ids": {e: [ids[i] for i in own if rows[i]["emotion"] == e]
                            for e in dict.fromkeys(rows[i]["emotion"] for i in own)},
        }

    def between(pool):
        return summary(matrix[i][j] for i, j in itertools.combinations(pool, 2)
                       if rows[i]["role"] != rows[j]["role"])

    text_keys = [re.sub(r"\W+", "", r["text"]) for r in rows]
    matches = [pair(i, j) for i, j in itertools.combinations(range(len(rows)), 2)
               if text_keys[i] and text_keys[i] == text_keys[j]]
    return {"roles": roles, "between_all": between(main), "between_refs": between(ref),
            "same_text_pairs": matches, "lines": rows, "matrix_ids": ids, "cosine_matrix": matrix}


def main():
    from studio import config, local
    cfg = config()
    if cfg.get("VOICE_QA_PACKAGES"):
        sys.path.insert(0, cfg["VOICE_QA_PACKAGES"])
    parser = argparse.ArgumentParser(description="两位虚构角色合成干声的跨镜头音色核验，仅做复听排序")
    for name in ("lines", "voices", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--controls", nargs="+", default=[], help="排除在正片统计外的对照句编号")
    parser.add_argument("--model", type=Path, default=os.getenv("VIDEO_SHOT_CAMPPLUS"))
    args = parser.parse_args()
    if not args.model:
        parser.error("指定 --model 或设置 VIDEO_SHOT_CAMPPLUS")
    cwd = Path.cwd().resolve()
    if ("work" not in [p.lower() for p in cwd.parts[:-1]]
            or cwd.is_relative_to(Path(__file__).resolve().parents[1])):
        parser.error("Run from project/work/<job>")
    try:
        args.output = local(args.output, new=True)
        args.lines, args.voices = local(args.lines), local(args.voices)
    except ValueError as err:
        parser.error(str(err))
    rows = read_lines(args.lines, args.controls)
    source = args.voices/"manifest.json"
    if not source.is_file() or source.is_symlink():
        parser.error("Use an assembled voice folder with manifest.json")
    from voice_studio import validate, verify
    selected = json.loads(source.read_text(encoding="utf8"))
    validate(rows, selected["cast"])
    verify(source, rows, selected["cast"])
    for row, take in zip(rows, selected["lines"]):
        row.update(sha256=take["sha256"], speaker=take["speaker"], take=take.get("take", "original"))
    encode, runtime = create_encoder(args.model)
    vectors = []
    for row in rows:
        wav = (args.voices / (row["id"] + ".wav")).resolve(strict=True)
        if wav.parent != args.voices.resolve():
            parser.error(f"音频文件越出目录 {wav}")
        info, vector = encode(wav)
        row.update(info)
        vectors.append(vector)
    matrix = [[None if x is None or y is None else round(max(-1., min(1., float(x @ y))), 6)
               for x in vectors] for y in vectors]
    report = analyze(rows, matrix)
    report["runtime"] = runtime
    report["voice_manifest"] = dict(model=selected["model"], revision=selected["revision"],
                                    sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    report["interpretation"] = [
        "余弦相似度仅用于合成对白的相对复听排序，不能确证身份、性别、情绪或表演质量。",
        "active_ms 为 20 ms 分帧去直流 RMS 高于 0.001 和全句峰值帧 1% 的累计时长，含停顿误差。",
        f"活动不足 {MIN_ACTIVE_MS} ms 不打分，低于 {REFERENCE_MS} ms 仅供参考。时长规则为本工具的经验选取。",
        "all_dialogue 比较可算的全部正式句，dialogue_refs 和 control_refs 分别只用较长正式句和较长对照句。",
        "均排除本句。median_gap 为同角色中位数减另一角色中位数。较长正式句少于三句时不排离群。",
        "首中尾依清单顺序，偶数取靠后的中间句。same_text_pairs 匹配去标点后的字面文本。",
    ]
    data = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(data + "\n")
    print(f"{len(rows)} 句，报告已写入 {args.output}")


if __name__ == "__main__":
    main()
