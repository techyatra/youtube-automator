"""Renders a long-video script to output/long_sample/. Uploads and queues nothing.

    python scripts/long_sample.py                         # free Microsoft voice, no credits
    python scripts/long_sample.py --clone                 # your ElevenLabs voice (uses credits)
    python scripts/long_sample.py --script my.json --look dark
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import long_video, looks, narration  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", default=str(ROOT / "scripts" / "samples" / "long_azure_deploy.json"))
    parser.add_argument("--look", choices=list(looks.LOOKS), default="indigo")
    parser.add_argument("--clone", action="store_true", help="speak with the ElevenLabs voice clone")
    args = parser.parse_args()

    settings = json.loads((ROOT / "config" / "settings.example.json").read_text(encoding="utf-8"))
    voice = narration.clone(settings) if args.clone else {"name": "hi-IN-MadhurNeural", "rate": "+10%"}
    script = json.loads(Path(args.script).read_text(encoding="utf-8"))
    out = long_video.render(script, voice=voice, out_dir=ROOT / "output" / "long_sample", look=args.look)
    print(out)


if __name__ == "__main__":
    main()
