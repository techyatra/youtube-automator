"""Sets the Tech Yatra logo as the channel's YouTube branding watermark.

YouTube shows it bottom right on every long video, old and new, for the whole video (it does
not show on Shorts, which carry the logo in the frame already). Run by
.github/workflows/set-watermark.yml with the YOUTUBE_* secrets. Pass --remove to take it off.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import youtube_uploader  # noqa: E402

IMAGE = ROOT / "assets" / "brand" / "youtube-branding-watermark.png"


def main() -> int:
    from googleapiclient.http import MediaFileUpload

    yt = youtube_uploader.youtube_client()
    channels = yt.channels().list(part="id,snippet", mine=True).execute().get("items", [])
    if not channels:
        print("No channel found for these credentials")
        return 1
    channel = channels[0]
    print(f"Channel: {channel['snippet']['title']} ({channel['id']})")
    if "--remove" in sys.argv:
        yt.watermarks().unset(channelId=channel["id"]).execute()
        print("Watermark removed")
        return 0
    body = {
        "timing": {"type": "offsetFromStart", "offsetMs": 0},
        "position": {"type": "corner", "cornerPosition": "bottomRight"},
    }
    yt.watermarks().set(channelId=channel["id"], body=body,
                        media_body=MediaFileUpload(str(IMAGE), mimetype="image/png")).execute()
    print("Watermark set: Tech Yatra logo, bottom right, whole video")
    return 0


if __name__ == "__main__":
    sys.exit(main())
