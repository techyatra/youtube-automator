"""Unattended YouTube Data API v3 calls, driven entirely by a refresh token
(no browser, no local server - safe to run in GitHub Actions).

The refresh token is minted ONCE, interactively, on your own machine via
`scripts/youtube_oauth_setup.py`, then stored as a GitHub Secret.

IMPORTANT: Google gives refresh tokens a fixed 7-day life when the OAuth app
is External and still in "Testing" status, no matter how often it is used
(https://developers.google.com/identity/protocols/oauth2#expiration). Before
minting the token, set the consent screen's publishing status to
"In production" (see README). An unverified production app only shows the
owner a one-time "Google hasn't verified this app" warning, which is fine
for a single-channel tool.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Iterable

from engine import channel, usage

SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
    # Comments: the first comment under each new video (engine/first_comment.py).
    "https://www.googleapis.com/auth/youtube.force-ssl",
    # Read-only channel analytics for the weekly report (engine/channel_report.py).
    "https://www.googleapis.com/auth/yt-analytics.readonly",
)


def _build_credentials(*, client_id: str, client_secret: str, refresh_token: str) -> Any:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        # No scopes on refresh: the token keeps whatever was granted at sign-in,
        # so a token minted before the analytics permission still uploads.
    )
    creds.refresh(Request())
    return creds


def credentials_from_env() -> Any:
    """Refreshed credentials from the YOUTUBE_* environment variables."""
    creds = _build_credentials(
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
    )
    check_login(creds)
    return creds


class WrongChannel(RuntimeError):
    """The YouTube login does not belong to the channel this run works for."""


_checked: set[str] = set()


def _login_channel_id(creds: Any) -> str:
    from googleapiclient.discovery import build

    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False, requestBuilder=_counting_request())
    items = youtube.channels().list(part="id", mine=True).execute().get("items") or []
    return items[0]["id"] if items else ""


def check_login(creds: Any) -> None:
    """Stops a run from reading or uploading to another channel's YouTube account."""
    wanted = channel.INFO.get("youtube_channel_id")
    if not wanted:
        raise WrongChannel(f"{channel.INFO['name']} has no youtube_channel_id in channels/index.json, "
                           "so nothing is read from or sent to YouTube for it.")
    if wanted in _checked:
        return
    found = _login_channel_id(creds)
    if found != wanted:
        raise WrongChannel(f"The YouTube login is for channel {found or '(none)'}, not {channel.INFO['name']} "
                           f"({wanted}). Nothing was sent.")
    _checked.add(wanted)


def youtube_client() -> Any:
    """Builds an authorized client from the YOUTUBE_* environment variables."""
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=credentials_from_env(), cache_discovery=False,
                 requestBuilder=_counting_request())


def _counting_request() -> Any:
    """A request class that counts each YouTube call once, for the board's "AI status" tab."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import HttpRequest

    class Counted(HttpRequest):
        _counted = False

        def _run(self, call, *args, **kwargs):
            if not self._counted:  # a big upload is sent in many pieces but costs one call
                self._counted = True
                usage.youtube_call(self.methodId or "")
            try:
                return call(*args, **kwargs)
            except HttpError as exc:
                usage.youtube_error("quota used up" if "quota" in str(exc).lower()
                                    else f"HTTP {exc.resp.status}")
                raise

        def execute(self, *args, **kwargs):
            return self._run(super().execute, *args, **kwargs)

        def next_chunk(self, *args, **kwargs):
            return self._run(super().next_chunk, *args, **kwargs)

    return Counted


def has_credentials() -> bool:
    return all(
        os.environ.get(k)
        for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
    )


def upload_video(
    *,
    video_path: Path,
    thumbnail_path: Path | None,
    title: str,
    description: str,
    tags: Iterable[str] | None,
    category_id: str = "28",
    privacy_status: str = "private",
    publish_at: str | None = None,
    default_language: str | None = None,
    contains_synthetic_media: bool | None = None,
    dry_run: bool = False,
) -> str | None:
    """Uploads and returns the video id.

    `publish_at` (RFC 3339, UTC) only works with privacy_status="private":
    YouTube then flips the video to public by itself at that time.
    """
    if dry_run:
        print(
            f"[dry-run] would upload `{video_path}` titled `{title[:100]}` "
            f"(privacy={privacy_status}, publish_at={publish_at})"
        )
        return None

    from googleapiclient.http import MediaFileUpload

    youtube = youtube_client()
    snippet: dict[str, Any] = {
        "title": title[:100],
        "description": description[:5000],
        "tags": list(tags or ()),
        "categoryId": str(category_id),
    }
    if default_language:
        snippet["defaultLanguage"] = default_language
        snippet["defaultAudioLanguage"] = default_language
    status: dict[str, Any] = {"privacyStatus": privacy_status, "selfDeclaredMadeForKids": False}
    if publish_at:
        status["privacyStatus"] = "private"
        status["publishAt"] = publish_at
    if contains_synthetic_media is not None:
        status["containsSyntheticMedia"] = contains_synthetic_media

    response = youtube.videos().insert(
        part="snippet,status",
        body={"snippet": snippet, "status": status},
        media_body=MediaFileUpload(str(video_path), chunksize=-1, resumable=True),
    ).execute()
    video_id = response.get("id")
    if not video_id:
        raise RuntimeError(f"YouTube upload returned no video id: {response}")

    if thumbnail_path and thumbnail_path.is_file():
        # Custom thumbnails need a phone-verified channel. A refusal here
        # should never lose the upload, so it is reported and skipped.
        try:
            youtube.thumbnails().set(
                videoId=video_id, media_body=MediaFileUpload(str(thumbnail_path))
            ).execute()
        except Exception as exc:  # noqa: BLE001
            print(f"[youtube] thumbnail not set (channel may need phone verification): {exc}")

    return str(video_id)


def set_privacy(video_id: str, privacy_status: str) -> dict:
    """Changes an uploaded video's privacy, clearing any scheduled publishAt."""
    youtube = youtube_client()
    current = youtube.videos().list(part="status", id=video_id).execute()
    items = current.get("items") or []
    if not items:
        raise RuntimeError(f"Video {video_id} not found on the channel")
    status = items[0]["status"]
    new_status = {
        "privacyStatus": privacy_status,
        "selfDeclaredMadeForKids": status.get("selfDeclaredMadeForKids", False),
    }
    if "containsSyntheticMedia" in status:
        new_status["containsSyntheticMedia"] = status["containsSyntheticMedia"]
    return youtube.videos().update(
        part="status", body={"id": video_id, "status": new_status}
    ).execute()


def fetch_video_details(video_ids: list[str]) -> dict[str, dict]:
    """Returns {video_id: {privacy, views, likes, comments}} for up to 50 ids per call."""
    if not video_ids:
        return {}
    youtube = youtube_client()
    out: dict[str, dict] = {}
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i : i + 50]
        resp = youtube.videos().list(part="statistics,status", id=",".join(batch)).execute()
        for item in resp.get("items", []):
            stats = item.get("statistics", {})
            out[item["id"]] = {
                "privacy": item.get("status", {}).get("privacyStatus"),
                "views": int(stats.get("viewCount", 0)),
                "likes": int(stats.get("likeCount", 0)),
                "comments": int(stats.get("commentCount", 0)),
            }
    return out


def video_url(video_id: str) -> str:
    return f"https://www.youtube.com/shorts/{video_id}"


def studio_url(video_id: str) -> str:
    return f"https://studio.youtube.com/video/{video_id}/edit"
