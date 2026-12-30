#!/usr/bin/env python3
"""Measures one video for the video-editor-review skill. Read-only: it never changes the video.

    python measure.py VIDEO --kind short|long --out DIR [--transcribe] [--model large-v3]

Writes into DIR:
  measures.json     length, size, bitrate, loudness, peaks, silences, black/frozen parts, cuts
  sheet_*.jpg       contact sheets (Shorts: 1 frame a second; long: 1 every 5 s), small, for a first look
  hook_sheet.jpg    the first 3 seconds at 4 frames a second (the hook)
  frames/*.jpg      larger single frames at the start, the end and every cut, for a close look
  transcript.json   word-level transcript with times and confidence (only with --transcribe)

Needs ffmpeg and ffprobe. --transcribe also needs `pip install faster-whisper`.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.stdout + p.stderr


def probe(video: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video)])
    data = json.loads(out[out.find("{"):])
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), {})
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    return {
        "seconds": round(float(data["format"].get("duration", 0)), 2),
        "width": v.get("width"), "height": v.get("height"),
        "fps": round(float(num) / float(den or 1), 2) if float(den or 1) else None,
        "video_codec": v.get("codec_name"),
        "video_kbps": round(int(v.get("bit_rate") or data["format"].get("bit_rate") or 0) / 1000),
        "audio_codec": a.get("codec_name"), "sample_rate": a.get("sample_rate"),
        "channels": a.get("channels"), "has_audio": bool(a),
    }


def loudness(video: Path) -> dict:
    out = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-map", "0:a:0?",
               "-af", "ebur128=peak=true", "-f", "null", "-"])
    tail = out[out.rfind("Summary:"):] if "Summary:" in out else ""
    def grab(label: str):
        m = re.search(label + r":\s*(-?[\d.]+|-inf)", tail)
        return None if not m or m.group(1) == "-inf" else float(m.group(1))
    vol = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-map", "0:a:0?",
               "-af", "volumedetect", "-f", "null", "-"])
    mx = re.search(r"max_volume:\s*(-?[\d.]+)", vol)
    return {"integrated_lufs": grab("I"), "range_lu": grab("LRA"), "true_peak_dbtp": grab("Peak"),
            "sample_peak_db": float(mx.group(1)) if mx else None}


def silences(video: Path, min_len: float) -> list[dict]:
    out = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-map", "0:a:0?",
               "-af", f"silencedetect=noise=-40dB:d={min_len}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", out)]
    return [{"start": round(s, 2), "end": round(e, 2), "seconds": round(e - s, 2)} for s, e in zip(starts, ends)]


def black_and_frozen(video: Path, freeze_len: float) -> dict:
    out = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-an",
               "-vf", f"blackdetect=d=0.2:pix_th=0.10,freezedetect=n=0.003:d={freeze_len}", "-f", "null", "-"])
    black = [{"start": float(a), "end": float(b)} for a, b in
             re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", out)]
    fs = [float(x) for x in re.findall(r"freeze_start:\s*([\d.]+)", out)]
    fe = [float(x) for x in re.findall(r"freeze_end:\s*([\d.]+)", out)]
    return {"black": black, "frozen": [{"start": s, "end": e} for s, e in zip(fs, fe)]}


def cuts(video: Path) -> list[float]:
    out = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-an",
               "-vf", "select='gt(scene,0.30)',showinfo", "-f", "null", "-"])
    return [round(float(t), 2) for t in re.findall(r"pts_time:([\d.]+)", out)]


def sheets(video: Path, out: Path, kind: str, seconds: float) -> list[str]:
    every, scale, tile = (1, "216:384", "10x3") if kind == "short" else (5, "384:216", "5x4")
    per = 30 if kind == "short" else 20
    made = []
    for i, start in enumerate(range(0, int(seconds) + 1, every * per)):
        name = out / f"sheet_{i + 1:02d}.jpg"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(start), "-t", str(every * per), "-i", str(video),
             "-vf", f"fps=1/{every},scale={scale},drawtext=text='%{{pts\\:hms}}':x=4:y=4:fontsize=14:"
                    f"fontcolor=yellow:box=1:boxcolor=black@0.6,tile={tile}",
             "-frames:v", "1", "-q:v", "4", str(name)])
        if name.exists():
            made.append(name.name)
    hook = out / "hook_sheet.jpg"
    run(["ffmpeg", "-y", "-loglevel", "error", "-t", "3", "-i", str(video),
         "-vf", f"fps=4,scale={scale},tile=6x2", "-frames:v", "1", "-q:v", "4", str(hook)])
    return made + (["hook_sheet.jpg"] if hook.exists() else [])


def frames(video: Path, out: Path, kind: str, seconds: float, cut_times: list[float]) -> list[str]:
    fdir = out / "frames"
    fdir.mkdir(exist_ok=True)
    scale = "540:960" if kind == "short" else "960:540"
    times = sorted({0.0, 1.0, 2.5, max(0.0, seconds - 3), max(0.0, seconds - 0.5),
                    *[min(seconds - 0.1, t + 0.4) for t in cut_times[:25]]})
    names = []
    for t in times:
        name = fdir / f"t{t:07.2f}.jpg"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video),
             "-frames:v", "1", "-vf", f"scale={scale}", "-q:v", "3", str(name)])
        if name.exists():
            names.append(f"frames/{name.name}")
    return names


def transcribe(video: Path, out: Path, model_name: str) -> dict:
    from faster_whisper import WhisperModel  # optional

    wav = out / "audio16k.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-ac", "1", "-ar", "16000", str(wav)])
    model = WhisperModel(model_name, device="auto", compute_type="int8")
    segs, info = model.transcribe(str(wav), language="hi", word_timestamps=True, beam_size=5, vad_filter=False)
    words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2), "p": round(w.probability, 2)}
             for s in segs for w in (s.words or [])]
    wav.unlink(missing_ok=True)
    result = {"model": model_name, "text": " ".join(x["w"] for x in words), "words": words,
              "low_confidence": [x for x in words if x["p"] < 0.5]}
    (out / "transcript.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"words": len(words), "low_confidence": len(result["low_confidence"])}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--kind", choices=["short", "long"], required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--transcribe", action="store_true")
    ap.add_argument("--model", default="large-v3")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    info = probe(a.video)
    m: dict = {"video": a.video.name, "kind": a.kind, **info}
    if info["has_audio"]:
        m["loudness"] = loudness(a.video)
        m["silences"] = silences(a.video, 0.8 if a.kind == "short" else 1.5)
    m.update(black_and_frozen(a.video, 2.5 if a.kind == "short" else 8))
    m["cuts"] = cuts(a.video)
    m["cuts_per_minute"] = round(len(m["cuts"]) / max(info["seconds"] / 60, 0.01), 1)
    m["sheets"] = sheets(a.video, a.out, a.kind, info["seconds"])
    m["frames"] = frames(a.video, a.out, a.kind, info["seconds"], m["cuts"])
    if a.transcribe and info["has_audio"]:
        try:
            m["transcript"] = transcribe(a.video, a.out, a.model)
        except ImportError:
            m["transcript"] = {"error": "faster-whisper is not installed"}
    (a.out / "measures.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
    print(json.dumps({k: m[k] for k in ("video", "seconds", "width", "height") if k in m}
                     | {"lufs": (m.get("loudness") or {}).get("integrated_lufs"), "cuts": len(m["cuts"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
