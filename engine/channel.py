"""Which YouTube channel this run works for.

The CHANNEL environment variable (or main.py --channel) picks it; channels/index.json
lists the channels. Tech Yatra, the default, keeps its config/ and data/ at the top of
the repository, so its scheduled runs and history stay where they always were. Every
other channel has its own channels/<id>/config and channels/<id>/data.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT = "tech-yatra"


def all_channels() -> list[dict]:
    return json.loads((REPO / "channels" / "index.json").read_text(encoding="utf-8"))["channels"]


def _find(channel_id: str) -> dict:
    for c in all_channels():
        if c["id"] == channel_id:
            return c
    # Never fall back to another channel: a typo must not post to Tech Yatra.
    raise SystemExit(f"Unknown channel {channel_id!r}. Channels are listed in channels/index.json.")


ID = (os.environ.get("CHANNEL") or "").strip() or DEFAULT
INFO = _find(ID)
IS_DEFAULT = ID == DEFAULT
ROOT = REPO if IS_DEFAULT else REPO / "channels" / ID
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
