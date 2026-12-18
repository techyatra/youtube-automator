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


def ensure_label(name: str, color: str, description: str) -> None:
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


def create_issue(*, title: str, body: str, labels: list[str]) -> int:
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


def comment(issue: int, body: str) -> None:
    _check(
        requests.post(
            _repo_url(f"/issues/{issue}/comments"), headers=_headers(), json={"body": body}, timeout=30
        ),
        "comment",
    )


def close_issue(issue: int, reason: str = "completed") -> None:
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
