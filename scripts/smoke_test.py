"""Smoke test for the render pipeline with a hand-written Hinglish sample.
No Gemini key and no YouTube account needed.

    python scripts/smoke_test.py               # silent placeholder audio, no network
    python scripts/smoke_test.py --real-voice  # real Hindi voice from edge-tts (needs network)
    python scripts/smoke_test.py --cheatsheets # also render the grid and spotlight samples

Writes output/_smoke_test.mp4, a thumbnail, and a few still frames to check by eye.
"""

from __future__ import annotations

import argparse
import copy
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import thumbnail_generator  # noqa: E402
from engine.scene_renderer import render_video  # noqa: E402

VOICE = "hi-IN-MadhurNeural"

SAMPLE_SCENES = [
    {
        "type": "title_card",
        "narration": "Interview में ये सवाल लगभग हर fresher से पूछा जाता है, और ज़्यादातर लोग गलत जवाब देते हैं।",
        "visual": {"title": "Task.Result vs await", "subtitle": "Interview mein zaroor poocha jata hai"},
    },
    {
        "type": "code_snippet",
        "narration": "अगर आप async method पर dot Result लगाते हो, तो आपका thread वहीं block हो जाता है।",
        "visual": {"code": "var data = GetDataAsync()\n    .Result; // thread block!", "language": "csharp"},
    },
    {
        "type": "comparison",
        "narration": "सही तरीका है await. इससे thread free हो जाता है और app hang नहीं होता।",
        "visual": {
            "left_label": "GALAT",
            "left_text": ".Result thread ko rok deta hai",
            "right_label": "SAHI",
            "right_text": "await thread ko free rakhta hai",
        },
    },
    {
        "type": "stat_card",
        "narration": "ASP.NET Core में ये छोटी सी गलती पूरे server को slow कर सकती है।",
        "visual": {"stat": "1 line", "label": "pura server slow"},
    },
    {
        "type": "outro_card",
        "narration": "ऐसे ही practical dot NET और AI tricks के लिए Tech Yatra को subscribe करो।",
        "visual": {"title": "Subscribe karo", "subtitle": "Roz ek practical .NET + AI trick"},
    },
]


def make_silent_audio(out_mp3: Path, seconds: float) -> None:
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(seconds), "-q:a", "9", str(out_mp3)],
        check=True,
        capture_output=True,
    )


def fake_words(text: str, seconds: float) -> list[dict]:
    words = text.split()
    step = seconds / max(1, len(words))
    return [{"text": w, "start": i * step, "end": (i + 1) * step} for i, w in enumerate(words)]


def render_cheatsheet_samples(only: list[str] | None = None) -> None:
    from engine import narration
    from engine.cheatsheet_renderer import render_cheatsheet, spec_duration
    from scripts.sample_cheatsheets import ALL

    out_dir = Path("output")
    stills = out_dir / "_smoke_frames"
    stills.mkdir(parents=True, exist_ok=True)
    for seed, (name, spec) in enumerate(ALL.items()):
        if only and name not in only:
            continue
        voice = narration.voice_for(spec.get("language", "english")) if narration.has_lines(spec) else None
        work = out_dir / f"_cs_{name}"
        out = render_cheatsheet(
            spec=spec,
            work_dir=work,
            out_mp4=out_dir / f"_{name}.mp4",
            seed=seed,
            poster_png=stills / f"{name}_poster.png",
            voice=voice,
        )
        if spec.get("format") == "story":
            # Full-size stills across the story: hook, each step settled, outro.
            from engine.cheatsheet_renderer import probe_seconds
            total = probe_seconds(out)
            for k, frac in enumerate((0.04, 0.22, 0.38, 0.52, 0.66, 0.8, 0.97)):
                subprocess.run(
                    ["ffmpeg", "-y", "-ss", f"{total * frac:.2f}", "-i", str(out), "-frames:v", "1",
                     "-vf", "scale=540:-1", str(stills / f"{name}_s{k}.png")],
                    check=True, capture_output=True,
                )
        # One sharp still, plus a strip of 6 moments across the video to check the motion.
        subprocess.run(
            ["ffmpeg", "-y", "-ss", "1.6", "-i", str(out), "-frames:v", "1", "-vf", "scale=540:-1",
             str(stills / f"{name}_1.6.png")],
            check=True, capture_output=True,
        )
        from engine.cheatsheet_renderer import probe_seconds
        seconds = probe_seconds(out)
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(out), "-vf", f"fps=6/{seconds:.2f},scale=270:-1,tile=6x1",
             "-frames:v", "1", str(stills / f"{name}_strip.png")],
            check=True, capture_output=True,
        )
        print(f"OK: rendered {out} ({out.stat().st_size} bytes)")


def reach_previews() -> None:
    """Long-video thumbnails from real draft videos, and the series opening line on a rendered
    sample, as stills in output/_smoke_frames (reach review fixes, Jan 2027)."""
    import json

    from engine import long_video, series

    frames = Path("output") / "_smoke_frames"
    frames.mkdir(parents=True, exist_ok=True)
    samples = json.loads((Path(__file__).parent / "samples" / "long_thumbs.json").read_text(encoding="utf-8"))
    for name, script in samples.items():
        long_video.thumbnail(script, frames / f"long_thumb_{name}.png")
    made = sorted(p for p in Path("output").glob("_*.mp4") if "_series" not in p.name)
    if made:
        copy_mp4 = Path("output") / "series_preview.mp4"
        shutil.copy(made[0], copy_mp4)
        if series.stamp_opening(copy_mp4, {"name": "Tech Samjho", "episode": 3}):
            for t in (1.0, 3.2, 4.5):
                subprocess.run(["ffmpeg", "-y", "-ss", str(t), "-i", str(copy_mp4), "-frames:v", "1", "-vf", "scale=540:-1",
                                str(frames / f"series_opening_{t:.1f}s.png")], check=True, capture_output=True)
        copy_mp4.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--real-voice", action="store_true")
    parser.add_argument("--cheatsheets", action="store_true")
    parser.add_argument("--only-cheatsheets", action="store_true")
    parser.add_argument("--only", default="", help="comma-separated sample names to render")
    args = parser.parse_args()
    if args.cheatsheets or args.only_cheatsheets:
        render_cheatsheet_samples([n.strip() for n in args.only.split(",") if n.strip()] or None)
        reach_previews()
        if args.only_cheatsheets:
            return

    out_dir = Path("output")
    work_dir = out_dir / "_smoke_work"
    scenes = copy.deepcopy(SAMPLE_SCENES)
    if args.real_voice:
        from engine import voice_generator

        voice_generator.generate_all_scene_audio(
            scenes=scenes, voice=VOICE, rate="+8%", work_dir=work_dir / "audio"
        )
    else:
        for i, scene in enumerate(scenes):
            seconds = max(3.0, len(scene["narration"].split()) / 2.5)
            audio = work_dir / f"placeholder_{i:02d}.mp3"
            make_silent_audio(audio, seconds)
            scene.update(audio_path=str(audio), duration_seconds=seconds, words=fake_words(scene["narration"], seconds))

    out = render_video(
        scenes=scenes,
        work_dir=work_dir / "render",
        out_mp4=out_dir / "_smoke_test.mp4",
        brand="Tech Yatra",
    )
    thumbnail_generator.generate_thumbnails(
        variant_texts=["Task.Result vs await"], out_dir=out_dir / "_smoke_frames", badge="Tech Yatra"
    )
    # A few stills so the result can be checked without playing the video.
    starts = [0.0]
    for s in scenes[:-1]:
        starts.append(starts[-1] + float(s["duration_seconds"]) + 0.35)
    for i, t in enumerate(starts):
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t + 1.2:.2f}", "-i", str(out), "-frames:v", "1",
             "-vf", "scale=540:-1", str(out_dir / "_smoke_frames" / f"scene_{i:02d}.png")],
            check=True,
            capture_output=True,
        )
    print(f"OK: rendered {out} ({out.stat().st_size} bytes), stills in {out_dir / '_smoke_frames'}")


if __name__ == "__main__":
    main()
