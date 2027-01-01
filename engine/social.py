"""Cross-posting a finished Short to LinkedIn, Facebook and Instagram.

Every platform is optional: if its secrets are not set, it is skipped and
reported as "skipped", never as a failure. A failure on one platform never
stops the others. X/Twitter is left out on purpose: its posting API is paid.

Video files are uploaded directly to Meta (no public hosting needed):
- Facebook Page: multipart upload to graph-video.facebook.com/{page}/videos
- Instagram Reel: resumable upload via rupload.facebook.com
LinkedIn gets a link post pointing at the YouTube Short, which keeps all
views counting on YouTube.

With BUFFER_API_KEY set, LinkedIn and Instagram go through Buffer instead
(engine/buffer.py), for every page of this channel that is connected there.
"""

from __future__ import annotations

import os
import re
import time
from datetime import date
from pathlib import Path
from typing import Any

import requests

from engine import buffer, channel, gemini_client

GRAPH_VERSION = os.environ.get("META_GRAPH_VERSION", "v21.0")
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"
GRAPH_VIDEO_BASE = f"https://graph-video.facebook.com/{GRAPH_VERSION}"
RUPLOAD_BASE = f"https://rupload.facebook.com/ig-api-upload/{GRAPH_VERSION}"


def _linkedin_version() -> str:
    """LinkedIn retires each monthly API version after about a year, so a
    hard-coded version silently breaks. Default to three months back, which
    is always live; override with LINKEDIN_API_VERSION if needed."""
    if os.environ.get("LINKEDIN_API_VERSION"):
        return os.environ["LINKEDIN_API_VERSION"]
    today = date.today()
    month = today.month - 3
    year = today.year
    if month <= 0:
        month += 12
        year -= 1
    return f"{year}{month:02d}"


# --------------------------------------------------------------------------- captions

DEFAULT_ABOUT = "a developer-education\nchannel for Hindi-speaking students and junior developers in India"

CAPTION_PROMPT = """You write social posts for "{channel}", {about}.

A new YouTube Short just went live:
Title: {title}
Description: {description}
What it says (narration, in order):
{narration}

Write one post for each platform. Keep every technical claim exactly as in the
video; do not add new claims. Never write a link, web address or handle: the real
link to the Short is added after your text.

- linkedin: 3-5 short lines in simple English (a few Hindi words are fine),
  starting with a one-line hook about the problem, then what the viewer will
  learn, then "Watch the 50-second Short:" (the link is added after your text).
  2-4 hashtags at the end. No emoji spam (at most 2).
- instagram: 2-4 short lines in Hinglish (Roman script), hook first, then
  "Full channel: {channel} on YouTube", then 8-12 relevant hashtags.
- facebook: 2-3 short lines in Hinglish (Roman script), hook first, then a
  question that invites comments.

Respond with ONLY a JSON object, no markdown fences:
{{"linkedin": "...", "instagram": "...", "facebook": "..."}}
"""


# Made-up links (reach review, Jan 2027): captions once carried links the AI invented. The
# pipeline adds the one real link itself, so every link in a caption goes.
_URL = re.compile(r"(?:https?://|www\.)[^\s)\]>\"']+", re.I)
_LINK_TLDS = ("com", "in", "io", "dev", "ai", "app", "co", "org", "net", "me", "ly", "gl", "link", "xyz", "site",
              "tech", "info", "page", "gg", "to", "be", "cc")
# Bare domains like techyatra.dev/course or lnkd.in/abc; lower case only, so ASP.NET stays.
_BARE = re.compile(r"(?<![\w@.])(?:[a-z0-9-]+\.)+(?:" + "|".join(_LINK_TLDS) + r")(?:/[^\s)\]>\"']*)?(?![\w.])")
_SAFE_WORDS = {"asp.net", "ado.net", "vb.net", "node.js", "next.js", "vue.js", "react.js"}


def strip_links(text: str) -> tuple[str, list[str]]:
    """(text without any link, the links taken out). A line that holds a link goes whole;
    a link in brackets takes only its brackets with it."""
    removed: list[str] = []

    def cut(m: re.Match) -> str:
        if m.group(0).lower() in _SAFE_WORDS:
            return m.group(0)
        removed.append(m.group(0).rstrip(".,;:!?"))
        tail = m.group(0)[len(m.group(0).rstrip(".,;:!?")):]
        return tail

    def cut_all(part: str) -> str:
        _BARE.sub(cut, _URL.sub(cut, part))  # records the links
        return ""

    def has_link(part: str) -> bool:
        return any(m.group(0).lower() not in _SAFE_WORDS for m in _BARE.finditer(part)) or bool(_URL.search(part))

    out = []
    for line in (text or "").splitlines():
        # A bracket that holds a link goes whole: "(details at www.x.com)".
        new = re.sub(r"\s*[(\[][^()\[\]]*[)\]]", lambda m: cut_all(m.group(0)) if has_link(m.group(0)) else m.group(0), line)
        if has_link(new):
            cut_all(new)
            continue  # a line built around a link reads wrong without it, so it goes whole
        if new != line:
            new = re.sub(r"\s+([.,!?])", r"\1", re.sub(r"[ \t]{2,}", " ", new)).rstrip()
        out.append(new)
    return "\n".join(out).strip(), removed


def no_made_up_links(captions: dict[str, str]) -> dict[str, str]:
    clean = {}
    for name, text in (captions or {}).items():
        clean[name], gone = strip_links(str(text))
        if gone:
            print(f"[captions] {name}: took out made-up link(s) {gone}")
    return clean


def write_captions(*, script: dict, channel_name: str, api_key: str | None = None) -> dict[str, str]:
    narration = "\n".join(f"- {s['narration']}" for s in script["scenes"])
    return no_made_up_links(gemini_client.generate_json(
        CAPTION_PROMPT.format(
            channel=channel_name,
            about=channel.INFO.get("about") or DEFAULT_ABOUT,
            title=script["title"],
            description=script["description"],
            narration=narration,
        ),
        required_fields=("linkedin", "instagram", "facebook"),
        api_key=api_key,
    ))


# --------------------------------------------------------------------------- LinkedIn

def linkedin_configured() -> bool:
    return bool(os.environ.get("LINKEDIN_ACCESS_TOKEN") and os.environ.get("LINKEDIN_PERSON_URN"))


def post_linkedin(*, text: str, link: str, title: str) -> str:
    resp = requests.post(
        "https://api.linkedin.com/rest/posts",
        headers={
            "Authorization": f"Bearer {os.environ['LINKEDIN_ACCESS_TOKEN']}",
            "LinkedIn-Version": _linkedin_version(),
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json",
        },
        json={
            "author": os.environ["LINKEDIN_PERSON_URN"],
            "commentary": f"{text.rstrip()}\n{link}",
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "content": {"article": {"source": link, "title": title[:200]}},
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        },
        timeout=30,
    )
    if resp.status_code == 401:
        raise RuntimeError(
            "LinkedIn refused the token (401). LinkedIn access tokens last 60 days: "
            "run scripts/linkedin_oauth_setup.py again and update LINKEDIN_ACCESS_TOKEN."
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"LinkedIn post failed {resp.status_code}: {resp.text[:500]}")
    return resp.headers.get("x-restli-id", "posted")


# --------------------------------------------------------------------------- Meta

def facebook_configured() -> bool:
    return bool(os.environ.get("META_PAGE_ACCESS_TOKEN") and os.environ.get("META_PAGE_ID"))


def instagram_configured() -> bool:
    return bool(os.environ.get("META_PAGE_ACCESS_TOKEN") and os.environ.get("META_IG_USER_ID"))


def _raise_for_graph(resp: requests.Response, what: str) -> dict:
    try:
        data = resp.json()
    except ValueError:
        data = {"raw": resp.text[:500]}
    if resp.status_code >= 400 or "error" in data:
        raise RuntimeError(f"{what} failed {resp.status_code}: {data}")
    return data


def post_facebook_video(*, video_path: Path, description: str, title: str) -> str:
    with open(video_path, "rb") as fh:
        resp = requests.post(
            f"{GRAPH_VIDEO_BASE}/{os.environ['META_PAGE_ID']}/videos",
            data={
                "access_token": os.environ["META_PAGE_ACCESS_TOKEN"],
                "description": description,
                "title": title[:250],
            },
            files={"source": (video_path.name, fh, "video/mp4")},
            timeout=600,
        )
    return str(_raise_for_graph(resp, "Facebook video upload")["id"])


def _wait_for_ig_container(container_id: str, token: str, max_wait: int = 600) -> None:
    waited = 0
    while waited < max_wait:
        data = _raise_for_graph(
            requests.get(
                f"{GRAPH_BASE}/{container_id}",
                params={"fields": "status_code,status", "access_token": token},
                timeout=30,
            ),
            "Instagram container status",
        )
        code = data.get("status_code")
        if code in ("FINISHED", "PUBLISHED"):
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the Reel: {data}")
        time.sleep(10)
        waited += 10
    raise RuntimeError(f"Instagram Reel was still processing after {max_wait}s")


def post_instagram_reel(*, video_path: Path, caption: str, share_to_feed: bool = True) -> str:
    token = os.environ["META_PAGE_ACCESS_TOKEN"]
    ig_user = os.environ["META_IG_USER_ID"]
    create = _raise_for_graph(
        requests.post(
            f"{GRAPH_BASE}/{ig_user}/media",
            data={
                "media_type": "REELS",
                "upload_type": "resumable",
                "caption": caption[:2200],
                "share_to_feed": "true" if share_to_feed else "false",
                "access_token": token,
            },
            timeout=30,
        ),
        "Instagram Reel container",
    )
    container_id = create["id"]
    data = video_path.read_bytes()
    upload = requests.post(
        f"{RUPLOAD_BASE}/{container_id}",
        headers={
            "Authorization": f"OAuth {token}",
            "offset": "0",
            "file_size": str(len(data)),
        },
        data=data,
        timeout=600,
    )
    _raise_for_graph(upload, "Instagram Reel upload")
    _wait_for_ig_container(container_id, token)
    publish = _raise_for_graph(
        requests.post(
            f"{GRAPH_BASE}/{ig_user}/media_publish",
            data={"creation_id": container_id, "access_token": token},
            timeout=60,
        ),
        "Instagram Reel publish",
    )
    return str(publish["id"])


# --------------------------------------------------------------------------- orchestration

def crosspost(
    *,
    video_path: Path | None,
    youtube_url: str,
    script: dict,
    captions: dict[str, str],
    enabled: dict[str, bool],
    dry_run: bool = False,
) -> dict[str, dict[str, Any]]:
    """Returns {platform: {"status": posted|skipped|failed, "id"|"reason"|"error": ...}}."""
    results: dict[str, dict[str, Any]] = {}
    captions = no_made_up_links(captions)  # saved captions from before the check get it too

    pages: dict[str, dict] = {}
    lookup_error: Exception | None = None
    if buffer.configured() and not dry_run and any(enabled.get(n, True) for n in buffer.SERVICES):
        try:
            pages = buffer.pages()
        except Exception as exc:  # noqa: BLE001 - reported per platform, so the next sweep retries
            lookup_error = exc

    def attempt(name: str, configured: bool, needs_file: bool, fn) -> None:
        if not enabled.get(name, True):
            results[name] = {"status": "skipped", "reason": "turned off in settings"}
            return
        if name in pages:
            text = captions.get(name, "")
            if name == "linkedin":
                text = f"{text.rstrip()}\n{youtube_url}".strip()
            configured, needs_file = True, True
            fn = lambda: buffer.post_video(page=pages[name], video_path=video_path, text=text[:2200])  # noqa: E731
        elif lookup_error and name in buffer.SERVICES:
            # Never fall back to the direct API here: Buffer may be the only way meant for this page.
            results[name] = {"status": "failed", "error": str(lookup_error)[:800]}
            return
        if not configured:
            results[name] = {"status": "skipped", "reason": "secrets not set"}
            return
        if needs_file and (video_path is None or not video_path.is_file()):
            results[name] = {"status": "skipped", "reason": "video file not available"}
            return
        if dry_run:
            results[name] = {"status": "skipped", "reason": "dry run"}
            return
        try:
            results[name] = {"status": "posted", "id": fn()}
        except Exception as exc:  # noqa: BLE001
            results[name] = {"status": "failed", "error": str(exc)[:800]}

    attempt(
        "linkedin",
        linkedin_configured(),
        False,
        lambda: post_linkedin(text=captions["linkedin"], link=youtube_url, title=script["title"]),
    )
    attempt(
        "facebook",
        facebook_configured(),
        True,
        lambda: post_facebook_video(
            video_path=video_path,  # type: ignore[arg-type]
            description=f"{captions['facebook'].rstrip()}\n\n{youtube_url}",
            title=script["title"],
        ),
    )
    attempt(
        "instagram",
        instagram_configured(),
        True,
        lambda: post_instagram_reel(video_path=video_path, caption=captions["instagram"]),  # type: ignore[arg-type]
    )
    return results
