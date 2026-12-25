"""One short preview in the owner's ElevenLabs voice clone (spends ElevenLabs credits).

Run by .github/workflows/preview-render.yml only while scripts/voice_preview.txt is on
the branch (its text names the sample, default story_linq_groupby, or credits-only
to check the key and credits without rendering). Writes
output/voice_preview/preview.mp4, preview-voice-only.mp3 and report.json (which voice was used, credits
before and after; never the key). Posts nothing.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import cheatsheet_renderer, elevenlabs_voice as el, narration  # noqa: E402
from scripts import sample_cheatsheets  # noqa: E402


def main() -> None:
    name = (sys.argv[1] if len(sys.argv) > 1 else "").strip() or "story_linq_groupby"
    out = ROOT / "output" / "voice_preview"
    out.mkdir(parents=True, exist_ok=True)
    settings = json.loads((ROOT / "config" / "settings.example.json").read_text(encoding="utf-8"))
    report: dict = {"sample": name,
                    "ELEVENLABS_API_KEY set": bool(os.environ.get("ELEVENLABS_API_KEY", "").strip()),
                    "ELEVENLABS_VOICE_ID set": bool(os.environ.get("ELEVENLABS_VOICE_ID", "").strip())}
    try:
        s = el.Session(settings.get("elevenlabs"))
        report["model"] = s.model_id
        report["credits_before"] = s.credits_left()
        if s.credit_error:
            report["credit_check"] = s.credit_error
        r = s.http.get(f"{el.API}/user/subscription", headers={"xi-api-key": s.key}, timeout=30)
        if r.status_code == 200:
            report["plan"] = r.json().get("tier")
    except el.Unavailable as exc:
        report["stopped"] = str(exc)
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return
    if name == "credits-only":  # checks the key and credits without spending any
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return
    spec = dict(sample_cheatsheets.ALL[name])
    voice = narration.with_clone(narration.voice_for(spec.get("language", "hinglish"), settings), settings)
    cheatsheet_renderer.render_cheatsheet(spec=spec, work_dir=out / "render", out_mp4=out / "preview.mp4",
                                          poster_png=out / "preview.png", voice=voice)
    report["voice_used"] = spec.get("voice_used")
    # The voice alone (no music), for comparing with the earlier voice sample.
    import subprocess

    clips = sorted((out / "render" / "voice").glob("*.mp3"))
    if clips:
        listing = out / "clips.txt"
        listing.write_text("".join(f"file '{c}'\n" for c in clips), encoding="utf-8")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                        "-c", "copy", str(out / "preview-voice-only.mp3")], check=False)
    report["credits_after"] = el.Session(settings.get("elevenlabs")).credits_left()
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
