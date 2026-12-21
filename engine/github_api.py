"""Small GitHub REST helpers used by the workflows: review issues and
fetching a rendered video back from an earlier run's artifact.

Needs GITHUB_TOKEN and GITHUB_REPOSITORY, which GitHub Actions sets for every
run. Outside Actions these helpers are skipped (has_github() is False).
"""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import requests

API = "https://api.github.com"


def has_github() -> bool:
    return bool(os.environ.get("GITHUB_TOKEN") and os.environ.get("GITHUB_REPOSITORY"))


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _repo_url(path: str) -> str:
    return f"{API}/repos/{os.environ['GITHUB_REPOSITORY']}{path}"


def _check(resp: requests.Response, what: str) -> requests.Response:
    if resp.status_code >= 400:
        raise RuntimeError(f"GitHub {what} failed {resp.status_code}: {resp.text[:400]}")
    return resp


# GitHub emails the owner about every issue and comment the pipeline writes.
# With ISSUES_ON False (settings "github_issues": false, the default) the
# pipeline writes none: the board shows everything instead, and messages that
# would have been comments are printed to the run log.
ISSUES_ON = False


def ensure_label(name: str, color: str, description: str) -> None:
    if not ISSUES_ON:
        return
    resp = requests.get(_repo_url(f"/labels/{name}"), headers=_headers(), timeout=30)
    if resp.status_code == 404:
        _check(
            requests.post(
                _repo_url("/labels"),
                headers=_headers(),
                json={"name": name, "color": color, "description": description},
                timeout=30,
            ),
            "create label",
        )


def create_issue(*, title: str, body: str, labels: list[str]) -> int | None:
    if not ISSUES_ON:
        return None
    resp = _check(
        requests.post(
            _repo_url("/issues"),
            headers=_headers(),
            json={"title": title[:250], "body": body, "labels": labels},
            timeout=30,
        ),
        "create issue",
    )
    return int(resp.json()["number"])


def comment(issue: int | None, body: str) -> None:
    if not ISSUES_ON or not issue:
        print(f"[note] {body}")
        return
    _check(
        requests.post(
            _repo_url(f"/issues/{issue}/comments"), headers=_headers(), json={"body": body}, timeout=30
        ),
        "comment",
    )


def close_issue(issue: int | None, reason: str = "completed") -> None:
    if not ISSUES_ON or not issue:
        return
    _check(
        requests.patch(
            _repo_url(f"/issues/{issue}"),
            headers=_headers(),
            json={"state": "closed", "state_reason": reason},
            timeout=30,
        ),
        "close issue",
    )


def download_artifact_file(*, artifact_name: str, file_name: str, dest_dir: Path) -> Path | None:
    """Fetches `file_name` out of the newest non-expired artifact called
    `artifact_name`. Returns None when it has expired or never existed."""
    resp = _check(
        requests.get(
            _repo_url("/actions/artifacts"),
            headers=_headers(),
            params={"name": artifact_name, "per_page": 10},
            timeout=30,
        ),
        "list artifacts",
    )
    artifacts = [a for a in resp.json().get("artifacts", []) if not a.get("expired")]
    if not artifacts:
        return None
    archive = _check(
        requests.get(artifacts[0]["archive_download_url"], headers=_headers(), timeout=300),
        "download artifact",
    )
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(archive.content)) as zf:
        for member in zf.namelist():
            if Path(member).name == file_name:
                out = dest_dir / file_name
                out.write_bytes(zf.read(member))
                return out
    return None


def update_issue(issue: int, *, title: str | None = None, body: str | None = None,
                 labels: list[str] | None = None) -> None:
    if not ISSUES_ON or not issue:
        return
    data = {k: v for k, v in {"title": title and title[:250], "body": body, "labels": labels}.items() if v is not None}
    _check(requests.patch(_repo_url(f"/issues/{issue}"), headers=_headers(), json=data, timeout=30), "update issue")


def get_issue(issue: int) -> dict:
    return _check(requests.get(_repo_url(f"/issues/{issue}"), headers=_headers(), timeout=30), "get issue").json()


# ---------------------------------------------------------------- draft releases
# The upload queue keeps each waiting video in a draft release. Drafts are only
# visible to people with write access to the repository, so queued videos stay
# private even though the repository is public.

def list_releases() -> list[dict]:
    out: list[dict] = []
    for page in range(1, 11):
        resp = _check(
            requests.get(_repo_url("/releases"), headers=_headers(), params={"per_page": 100, "page": page}, timeout=30),
            "list releases",
        )
        batch = resp.json()
        out += batch
        if len(batch) < 100:
            break
    return out


def create_draft_release(*, tag: str, name: str, body: str) -> dict:
    return _check(
        requests.post(
            _repo_url("/releases"),
            headers=_headers(),
            json={"tag_name": tag, "name": name[:120], "body": body, "draft": True},
            timeout=30,
        ),
        "create release",
    ).json()


def update_release(release_id: int, *, name: str | None = None, body: str | None = None) -> dict:
    data = {k: v for k, v in {"name": name and name[:120], "body": body}.items() if v is not None}
    return _check(
        requests.patch(_repo_url(f"/releases/{release_id}"), headers=_headers(), json=data, timeout=30),
        "update release",
    ).json()


def delete_release(release_id: int) -> None:
    resp = requests.delete(_repo_url(f"/releases/{release_id}"), headers=_headers(), timeout=30)
    if resp.status_code not in (204, 404):
        _check(resp, "delete release")


def upload_release_asset(release: dict, path: Path, name: str | None = None) -> dict:
    name = name or path.name
    for asset in release.get("assets", []):
        if asset["name"] == name:
            requests.delete(_repo_url(f"/releases/assets/{asset['id']}"), headers=_headers(), timeout=30)
    url = release["upload_url"].split("{", 1)[0]
    ctype = {".mp4": "video/mp4", ".png": "image/png", ".json": "application/json"}.get(path.suffix, "application/octet-stream")
    with path.open("rb") as fh:
        return _check(
            requests.post(url, headers={**_headers(), "Content-Type": ctype}, params={"name": name}, data=fh, timeout=600),
            "upload release asset",
        ).json()


def download_release_asset(asset: dict, dest: Path) -> Path:
    resp = _check(
        requests.get(
            _repo_url(f"/releases/assets/{asset['id']}"),
            headers={**_headers(), "Accept": "application/octet-stream"},
            timeout=600,
        ),
        "download release asset",
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(resp.content)
    return dest
