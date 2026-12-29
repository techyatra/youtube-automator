"""TEMP: say the closing line with three spellings of Tech Yatra, twice each (about 360 credits)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine import elevenlabs_voice as el  # noqa: E402

VARIANTS = {"latin": "वीडियो अच्छी लगी? तो like, share और Tech Yatra को subscribe करो!",
            "tek_ai": "वीडियो अच्छी लगी? तो like, share और टैक यात्रा को subscribe करो!",
            "tek_e": "वीडियो अच्छी लगी? तो like, share और टेक यात्रा को subscribe करो!"}
if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve(); out.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((ROOT / "config" / "settings.example.json").read_text(encoding="utf-8")).get("elevenlabs")
    for take in (1, 2):
        for name, text in VARIANTS.items():
            s = el.Session(cfg)  # fresh session: no previous_text carry-over between variants
            s.speak(text, out / f"{name}_{take}.mp3")
