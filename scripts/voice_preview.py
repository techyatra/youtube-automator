"""Throwaway (trailer branch only): voices the channel trailer's lines in the owner's
ElevenLabs clone. Writes preview.NN.mp3, preview.words.json and report.json. Posts nothing."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import elevenlabs_voice as el  # noqa: E402

LINES = [
    "Code चल रहा है, पर app slow? Hundred database calls की जगह... सिर्फ़ एक query.",
    "यही pipeline, AI का bug पकड़ लेती... app बंद होने से पहले!",
    "अचानक लाखों users? Cloud और servers जोड़ देता है, और load balancer traffic बाँट देता है।",
]


def main() -> None:
    out = ROOT / "output" / "voice_preview"
    out.mkdir(parents=True, exist_ok=True)
    settings = json.loads((ROOT / "config" / "settings.example.json").read_text(encoding="utf-8"))
    cfg = {**(settings.get("elevenlabs") or {}), "speed": 1.06, "stability": 0.4, "style": 0.3}
    session = el.Session(cfg)
    session.ensure_credits(sum(len(el.spoken_text(x)) for x in LINES))
    words = []
    for i, line in enumerate(LINES):
        info = session.speak(line, out / f"preview.{i:02d}.mp3")
        words.append({"line": line, "seconds": info["duration_seconds"], "words": info["words"]})
    (out / "preview.words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    report = {"model": session.model_id, "characters": session.characters_used}
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
