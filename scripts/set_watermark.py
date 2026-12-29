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
    # Plain HTTP calls: googleapiclient's httplib2 fails to read the empty answer these two
    # endpoints give ("range() arg 3 must not be zero"), even when the call worked.
    import json
    import uuid

    from google.auth.transport.requests import AuthorizedSession

    http = AuthorizedSession(youtube_uploader.credentials_from_env())
    r = http.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "id,snippet", "mine": "true"})
    r.raise_for_status()
    channels = r.json().get("items", [])
    if not channels:
        print("No channel found for these credentials")
        return 1
    channel = channels[0]
    print(f"Channel: {channel['snippet']['title']} ({channel['id']})")
    if "--remove" in sys.argv:
        r = http.post("https://www.googleapis.com/youtube/v3/watermarks/unset", params={"channelId": channel["id"]})
        print(f"Unset answered HTTP {r.status_code} {r.text[:300]}")
        return 0 if r.ok else 1
    body = {
        "timing": {"type": "offsetFromStart", "offsetMs": 0},
        "position": {"type": "corner", "cornerPosition": "bottomRight"},
    }
    boundary = uuid.uuid4().hex
    payload = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(body)}\r\n"
               f"--{boundary}\r\nContent-Type: image/png\r\n\r\n").encode() + IMAGE.read_bytes() + f"\r\n--{boundary}--".encode()
    r = http.post("https://www.googleapis.com/upload/youtube/v3/watermarks/set",
                  params={"channelId": channel["id"], "uploadType": "multipart"}, data=payload,
                  headers={"Content-Type": f"multipart/related; boundary={boundary}", "Accept-Encoding": "identity"})
    print(f"Set answered HTTP {r.status_code} {r.text[:300]}")
    if not r.ok:
        return 1
    print("Watermark set: Tech Yatra logo, bottom right, whole video")
    return 0


if __name__ == "__main__":
    sys.exit(main())
