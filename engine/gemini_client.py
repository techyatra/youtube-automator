"""Shared wrapper around the Gemini API, used by every text-generation call.

Uses the current `google-genai` SDK. The old `google-generativeai` package and
its pinned `gemini-2.0-flash` model were retired by Google (techyatra/
vyapar-track-marketing hit a live 404 on it), so this module is the one place
the model name lives. Override it without a code change by setting the
GEMINI_MODEL environment variable (or `gemini_model` in settings.json).
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_MODEL = "gemini-3.8-flash"

# The SDK already retries transient errors internally. This is a second,
# longer-patience layer: free-tier demand spikes usually clear within a
# minute, and the alternative is waiting for tomorrow's scheduled run.
# A busy model (503) gets two short retries, then the fallbacks. Longer waits made an
# upload of a finished video sit for ten minutes on a model that stayed busy.
MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = (8, 20)
# Optional second model to try when the main one stays busy (for example a
# lighter Flash model). Set GEMINI_FALLBACK_MODEL as a repository variable.
FALLBACK_ENV = "GEMINI_FALLBACK_MODEL"
# Optional second provider with its own free tier (Groq). Used only after the
# Gemini models above, and only when the GROQ_API_KEY secret is set.
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"

# Each run writes how many AI requests it made to data/usage/<day>_<run>.json,
# where <day> is the Pacific day (Gemini's free quota resets at midnight
# Pacific). The board adds today's files up. One file per run, so runs that
# overlap never touch the same file.
USAGE_DIR = Path(__file__).resolve().parent.parent / "data" / "usage"


def _pacific_day() -> str:
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _why(exc: Exception) -> str:
    """A short, plain reason for a failed AI call, shown on the board."""
    code = getattr(exc, "code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    text = str(exc).lower()
    if code in (401, 403) or "api key" in text or "api_key" in text or "unauthorized" in text:
        return "key refused"
    if code == 429 or "resource_exhausted" in text or "quota" in text:
        return "quota used up"
    if code in (500, 502, 503, 504) or "unavailable" in text:
        return "busy"
    return "failed"


def _record(model: str, ok: bool, limit: int | None = None, error: str | None = None) -> None:
    run = os.environ.get("GITHUB_RUN_ID")
    if not run:
        return
    try:
        USAGE_DIR.mkdir(parents=True, exist_ok=True)
        day = _pacific_day()
        path = USAGE_DIR / f"{day}_{run}.json"
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
            "day": day, "run": run, "workflow": os.environ.get("GITHUB_WORKFLOW", ""), "models": {}}
        m = data["models"].setdefault(model, {"ok": 0, "failed": 0})
        m["ok" if ok else "failed"] += 1
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if limit:
            m["daily_limit"] = limit
            m["limit_hit_at"] = now
        # The newest outcome, so the board can warn when a key stops working.
        m["last"] = {"at": now, "ok": ok, **({"error": error} if error and not ok else {})}
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"[gemini] could not record usage: {exc}")


def _quota_value(exc: Exception) -> int | None:
    found = re.search(r"quotaValue['\"]?\s*:\s*['\"]?(\d+)", str(exc))
    return int(found.group(1)) if found else None


def _groq(prompt: str, json_mode: bool = False) -> str | None:
    # A key pasted with a space or line break is refused (401), so trim it.
    key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if not key:
        return None
    import requests

    model = os.environ.get("GROQ_MODEL") or GROQ_DEFAULT_MODEL
    print(f"[ai] trying Groq ({model})")
    try:
        res = requests.post(GROQ_URL, timeout=120, headers={"Authorization": f"Bearer {key}"},
                            json={"model": model, "messages": [{"role": "user", "content": prompt}],
                                  **({"response_format": {"type": "json_object"}} if json_mode else {})})
        res.raise_for_status()
        text = res.json()["choices"][0]["message"]["content"]
        _record(f"groq:{model}", True)
        return text
    except Exception as exc:  # noqa: BLE001
        _record(f"groq:{model}", False, error=_why(exc))
        print(f"[ai] Groq failed too: {exc}")
        return None


def _model(model: str | None) -> str:
    return model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL


def generate(prompt: str, *, api_key: str | None = None, model: str | None = None,
             json_mode: bool = False) -> str:
    from google import genai
    from google.genai import errors as genai_errors

    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    client = genai.Client(api_key=api_key)
    # JSON mode makes the model return valid JSON (no fences, no cut-off strings).
    config = {"response_mime_type": "application/json"} if json_mode else None
    last_exc: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = client.models.generate_content(model=_model(model), contents=prompt, config=config)
            _record(_model(model), True)
            return response.text
        except genai_errors.ClientError as exc:
            # 429 means today's free quota for this model is used up. Waiting
            # won't help (it resets at midnight Pacific), so go straight to the
            # fallback model, which has its own quota.
            if getattr(exc, "code", None) != 429:
                _record(_model(model), False, error=_why(exc))
                raise
            _record(_model(model), False, _quota_value(exc), error="quota used up")
            last_exc = exc
            print(f"[gemini] {_model(model)} is out of today's quota")
            break
        except genai_errors.ServerError as exc:
            _record(_model(model), False, error="busy")
            last_exc = exc
            if attempt < MAX_ATTEMPTS - 1:
                wait = RETRY_BACKOFF_SECONDS[attempt]
                print(f"[gemini] {exc} - retrying in {wait}s ({attempt + 1}/{MAX_ATTEMPTS})")
                time.sleep(wait)
    # Fallbacks: other Gemini models (each has its own daily quota), then Groq.
    for fallback in [m.strip() for m in (os.environ.get(FALLBACK_ENV) or "").split(",") if m.strip()]:
        if fallback == _model(model):
            continue
        print(f"[gemini] {_model(model)} unavailable; trying {fallback}")
        try:
            text = client.models.generate_content(model=fallback, contents=prompt, config=config).text
            _record(fallback, True)
            return text
        except genai_errors.APIError as exc:
            _record(fallback, False, _quota_value(exc) if getattr(exc, "code", None) == 429 else None, error=_why(exc))
            print(f"[gemini] {fallback} failed too: {exc}")
    text = _groq(prompt, json_mode)
    if text is not None:
        return text
    raise last_exc  # type: ignore[misc]


JSON_ATTEMPTS = 3


def strip_json_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


def generate_json(
    prompt: str,
    *,
    required_fields: tuple[str, ...],
    api_key: str | None = None,
    model: str | None = None,
) -> dict:
    # A cut-off or broken reply used to stop the whole run. Ask again (twice at
    # most) before giving up, since the next reply is usually fine.
    last_err: Exception | None = None
    for attempt in range(JSON_ATTEMPTS):
        raw = generate(prompt, api_key=api_key, model=model, json_mode=True)
        try:
            data = json.loads(strip_json_fences(raw))
        except json.JSONDecodeError as exc:
            last_err = exc
            print(f"[ai] reply was not valid JSON ({exc}); asking again ({attempt + 1}/{JSON_ATTEMPTS})")
            continue
        if not isinstance(data, dict):
            last_err = ValueError(f"expected a JSON object, got {type(data).__name__}")
            print(f"[ai] {last_err}; asking again ({attempt + 1}/{JSON_ATTEMPTS})")
            continue
        break
    else:
        raise last_err  # type: ignore[misc]
    missing = [f for f in required_fields if f not in data]
    if missing:
        raise ValueError(f"Gemini response missing {missing}: {raw!r}")
    return data
