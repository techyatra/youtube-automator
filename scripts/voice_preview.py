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
    "AI ने code लिख दिया... और आपका app बंद! अब?",
    "AI पूरे भरोसे से ग़लत जवाब देता है। क्यों? क्योंकि Model अगला शब्द guess करता है।",
    "Solution? RAG. पहले उसे सही documents दो, फिर जवाब लो।",
    "Chatbot सिर्फ़ बातें करता है। AI Agent काम करता है! Plan... tool... check... और दोबारा।",
    "Code चल रहा है, पर app slow? सौ database calls की जगह... सिर्फ़ एक query.",
    "\"मेरे laptop पर तो चलता था!\" Docker, app को उसके पूरे environment के साथ pack करता है।",
    "और DevOps pipeline... test भी खुद, deploy भी खुद।",
    "अचानक लाखों users? Cloud नए servers जोड़ता है, और load balancer traffic बाँट देता है।",
    "हर problem की वजह, और उसका solution. अंदर से, animation के साथ, आसान Hinglish में।",
    "मैं निशांत, और यह है टैक यात्रा। Subscribe कीजिए!",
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
