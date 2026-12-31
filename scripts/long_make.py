"""Makes one long video (explainer or coding) from a topic: script, checks, video, thumbnail and YouTube text.

    python scripts/long_make.py --topic "How UPI works" --minutes 6 [--free-voice] [--upload]

--upload sends it to YouTube as PRIVATE, only when the checks found nothing; you publish it
in YouTube Studio after watching. Everything lands in output/long/.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import long_video, long_writer, narration  # noqa: E402


THEMES = ("neon", "sky", "cream", "mint")
DOTNET = re.compile(r"c#|\.net|linq|entity framework|visual studio", re.IGNORECASE)


def pick_theme(wanted: str) -> str:
    """The colours take turns from one run to the next."""
    return wanted if wanted in THEMES else THEMES[int(os.environ.get("GITHUB_RUN_NUMBER") or 0) % len(THEMES)]


def pick_topic() -> str:
    """Without a topic: a long-video idea from the board's Ideas tab, leaving out the .NET ones."""
    data = json.loads((ROOT / "data" / "ideas.json").read_text(encoding="utf-8"))
    titles = [i["title"] for i in data.get("ideas", [])
              if i.get("best_as") == "long" and not DOTNET.search(f"{i.get('title', '')} {i.get('search_term', '')}")]
    if not titles:
        raise SystemExit("No topic given and no long-video idea to use; type a topic")
    # Each run takes the next idea, so two runs without a topic do not repeat.
    return titles[int(os.environ.get("GITHUB_RUN_NUMBER") or 0) % len(titles)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default="")
    parser.add_argument("--minutes", type=int, default=6, choices=[3, 6, 9])
    parser.add_argument("--style", default="auto", choices=("auto",) + long_writer.STYLES,
                        help="explain or coding; auto picks by topic")
    parser.add_argument("--series", default="", help='for example "Part 1 of 3"')
    parser.add_argument("--theme", default="auto", choices=("auto",) + THEMES)
    parser.add_argument("--free-voice", action="store_true", help="test with the free voice, no credits")
    parser.add_argument("--upload", action="store_true", help="upload to YouTube as private")
    args = parser.parse_args()

    out = ROOT / "output" / "long"
    out.mkdir(parents=True, exist_ok=True)
    settings = json.loads((ROOT / "config" / "settings.example.json").read_text(encoding="utf-8"))
    topic = args.topic.strip() or pick_topic()
    # The voice is checked before the AI writes anything, so missing keys fail at once.
    voice = {"name": "hi-IN-MadhurNeural", "rate": "+30%"} if args.free_voice else narration.clone(settings)
    if not args.free_voice:
        narration.open_session(voice)

    script, concerns = long_writer.write(topic, args.minutes, args.style)
    script["series"] = args.series.strip()[:30]
    script["theme"] = pick_theme(args.theme)
    (out / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")
    video = long_video.render(script, voice=voice, out_dir=out)
    thumbnail = long_video.thumbnail(script, out / "thumbnail.png")
    chapters = (out / "chapters.txt").read_text(encoding="utf-8")
    text = script["description"]
    text = "\n".join(map(str, text)) if isinstance(text, list) else str(text)
    description = f"{text}\n\n{chapters}".replace("<", "(").replace(">", ")")  # YouTube refuses < and >
    tags = [str(t) for t in script.get("tags", [])][:15]
    (out / "youtube.txt").write_text(f"{script['title']}\n\n{description}\nTags: {', '.join(tags)}\n", encoding="utf-8")

    report = [f"Topic: {topic}", f"Title: {script['title']}", ""]
    report += ["Check these before publishing:"] + [f"- {c}" for c in concerns] if concerns else ["Checks found nothing."]
    if args.upload and concerns:
        report.append("\nNot uploaded, because of the points above.")
    elif args.upload:
        from engine import youtube_uploader

        video_id = youtube_uploader.upload_video(
            video_path=video, thumbnail_path=thumbnail, title=script["title"].replace("<", "(").replace(">", ")"), description=description, tags=tags,
            category_id=str(settings.get("youtube", {}).get("category_id", "28")), privacy_status="private")
        report.append(f"\nUploaded as private: {youtube_uploader.studio_url(video_id)}")
        report.append("Upload captions.srt in Studio, watch the video, then publish.")
    (out / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()
