"""Posting a finished Short to LinkedIn and Instagram through Buffer.

Needs one secret, BUFFER_API_KEY. A run only ever posts to the Buffer pages named
in this channel's "buffer_pages" in channels/index.json, so one channel's video
can never land on the other channel's pages.

The video file is uploaded to Buffer itself, so it never needs a public address.
API: https://developers.buffer.com
"""

from __future__ import annotations

import base64
import os
import re
import time
from pathlib import Path

import requests

from engine import channel

API = "https://api.buffer.com"
UPLOADS = "https://uploads.buffer.com/uploads"
SERVICES = ("linkedin", "instagram")
MAX_BYTES = 100 * 1024 * 1024  # more than this has to be sent in parts


def configured() -> bool:
    return bool(os.environ.get("BUFFER_API_KEY"))


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {os.environ['BUFFER_API_KEY']}"}


def _query(query: str, variables: dict | None = None) -> dict:
    resp = requests.post(API, headers=_auth(), json={"query": query, "variables": variables or {}}, timeout=30)
    if resp.status_code == 401:
        raise RuntimeError("Buffer refused the key (401). Make a new one in Buffer under Settings > API "
                           "and update the BUFFER_API_KEY secret.")
    if resp.status_code >= 400:
        raise RuntimeError(f"Buffer failed {resp.status_code}: {resp.text[:400]}")
    data = resp.json()
    if data.get("errors"):
        raise RuntimeError(f"Buffer: {'; '.join(str(e.get('message')) for e in data['errors'])[:400]}")
    return data["data"]


def _plain(name: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def pages() -> dict[str, dict]:
    """{"linkedin": page, "instagram": page} for this channel's own pages only."""
    mine = {_plain(n) for n in channel.INFO.get("buffer_pages", [])}
    if not mine:
        return {}
    found: dict[str, dict] = {}
    for org in _query("query { account { organizations { id } } }")["account"]["organizations"]:
        listed = _query(
            "query($id: OrganizationId!) { channels(input: {organizationId: $id}) "
            "{ id name displayName service isDisconnected } }",
            {"id": org["id"]},
        )["channels"]
        for page in listed:
            if page["service"] in SERVICES and {_plain(page.get("name")), _plain(page.get("displayName"))} & mine:
                found[page["service"]] = {**page, "organization_id": org["id"]}
    return found


def upload(video_path: Path, organization_id: str) -> str:
    """Sends the file to Buffer and returns its asset id."""
    size = video_path.stat().st_size
    if size > MAX_BYTES:
        raise RuntimeError(f"The video is {size // (1024 * 1024)} MB; Buffer posting handles up to 100 MB.")
    metadata = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}"
                        for k, v in (("filename", video_path.name), ("organizationId", organization_id)))
    with open(video_path, "rb") as fh:
        resp = requests.post(
            UPLOADS,
            headers={**_auth(), "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
                     "Upload-Length": str(size), "Upload-Metadata": metadata},
            data=fh,
            timeout=600,
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"Buffer upload failed {resp.status_code}: {resp.text[:400]}")
    asset_id = (resp.json() or {}).get("id")
    if not asset_id:
        raise RuntimeError(f"Buffer upload returned no file id: {resp.text[:400]}")
    return asset_id


CREATE_POST = """mutation($input: CreatePostInput!) {
  createPost(input: $input) {
    ... on PostActionSuccess { post { id } }
    ... on MutationError { message }
  }
}"""


def post_video(*, page: dict, video_path: Path, text: str) -> str:
    """Publishes the video on one page now and returns Buffer's post id."""
    if page.get("isDisconnected"):
        raise RuntimeError(f"{page.get('name')} is disconnected in Buffer: reconnect it there.")
    post = {
        "channelId": page["id"],
        "text": text,
        "assets": [{"video": {"id": upload(video_path, page["organization_id"])}}],
        "mode": "shareNow",
        "schedulingType": "automatic",
        "needsApproval": False,
    }
    if page["service"] == "instagram":
        post["metadata"] = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    for wait in (10, 20, 40, 0):
        result = _query(CREATE_POST, {"input": post})["createPost"]
        if result.get("post"):
            return result["post"]["id"]
        message = str(result.get("message"))
        if "still processing" not in message or not wait:
            raise RuntimeError(f"Buffer would not post: {message[:400]}")
        time.sleep(wait)
    raise AssertionError("unreachable")
