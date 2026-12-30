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

from engine import usage

DEFAULT_MODEL = "gemini-3.8-flash"

# The SDK already retries transient errors internally. This is a second,
# longer-patience layer: free-tier demand spikes usually clear within a
# minute, and the alternative is waiting for tomorrow's scheduled run.
# A busy model (503) gets one short retry, then the fallbacks. Longer waits made an
# upload of a finished video sit for ten minutes on a model that stayed busy, and the
# fallbacks usually answer at once. A model that stayed busy once in a run gets a single
# try (no wait) on later calls in the same run.
MAX_ATTEMPTS = 2
RETRY_BACKOFF_SECONDS = (6,)
# Each call gives up after this many seconds and moves on to the next model, so a reply
# that hangs can't hold the whole run. Override with GEMINI_TIMEOUT_SECONDS.
TIMEOUT_SECONDS = 90
# Other free Gemini models to try, in order, when the main one is used up or
# stays busy. Each model has its own free daily limit on the same key, so this
# list raises how many Shorts fit in a day. Override it with the repository
# variable GEMINI_FALLBACK_MODEL (comma-separated; "none" turns it off).
FALLBACK_ENV = "GEMINI_FALLBACK_MODEL"
DEFAULT_FALLBACK_MODELS = (
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
)
# Second provider with its own free tier (Groq). Used only after the Gemini
# models above, and only when the GROQ_API_KEY secret is set. Each Groq model
# also has its own free limit (about 100 requests a day), so these are tried in
# order. Override with the repository variable GROQ_MODEL (comma-separated).
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_DEFAULT_MODELS = (
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
)
GROQ_DEFAULT_MODEL = GROQ_DEFAULT_MODELS[0]

# Models that said "used up for today" (or don't exist for this key) during this
# run. They are skipped for the rest of the run, so later calls don't waste a
# request and a few seconds asking again.
_SKIP_THIS_RUN: set[str] = set()
# Models that stayed busy (503) through their retries during this run.
_BUSY_THIS_RUN: set[str] = set()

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


def _record(model: str, ok: bool, limit: int | None = None, error: str | None = None,
            tokens: tuple[int, int, int] | None = None, rate: dict | None = None) -> None:
    """One request in this run's usage file. tokens is (in, out, total)."""
    def change(data: dict) -> None:
        m = data["models"].setdefault(model, {"ok": 0, "failed": 0})
        m["ok" if ok else "failed"] += 1
        now = usage.now()
        if limit:
            m["daily_limit"] = limit
            m["limit_hit_at"] = now
        if tokens:
            for key, value in zip(("prompt_tokens", "output_tokens", "tokens"), tokens):
                m[key] = m.get(key, 0) + value
        if rate:
            m["rate"] = {**rate, "at": now}
        # The newest outcome, so the board can warn when a key stops working.
        m["last"] = {"at": now, "ok": ok, **({"error": error} if error and not ok else {})}
        # Kept after a later success, for the board's "last error".
        if error and not ok:
            m["last_error"] = {"at": now, "error": error}

    usage.update(change)


def _count(value) -> int:
    return value if isinstance(value, int) else 0


def _gemini_tokens(response) -> tuple[int, int, int] | None:
    meta = getattr(response, "usage_metadata", None)
    total = _count(getattr(meta, "total_token_count", None))
    if not total:
        return None
    sent = _count(getattr(meta, "prompt_token_count", None))
    return sent, total - sent, total


def _groq_tokens(body: dict) -> tuple[int, int, int] | None:
    used = body.get("usage") or {}
    total = _count(used.get("total_tokens"))
    if not total:
        return None
    return _count(used.get("prompt_tokens")), _count(used.get("completion_tokens")), total


def _groq_rate(res) -> dict | None:
    """Groq's request headers are per day: how many are left and when they refill."""
    headers = getattr(res, "headers", None) or {}
    try:
        return {"limit": int(headers["x-ratelimit-limit-requests"]),
                "remaining": int(headers["x-ratelimit-remaining-requests"]),
                "reset": str(headers.get("x-ratelimit-reset-requests", ""))}
    except (KeyError, TypeError, ValueError):
        return None


def _quota_value(exc: Exception) -> int | None:
    """The daily limit Google names in a 429. A per-minute limit is not a daily one."""
    text = str(exc)
    if "PerDay" not in text:
        return None
    found = re.search(r"quotaValue['\"]?\s*:\s*['\"]?(\d+)", text)
    return int(found.group(1)) if found else None


def _model_list(env: str, default: tuple[str, ...]) -> list[str]:
    raw = (os.environ.get(env) or "").strip()
    if raw.lower() == "none":
        return []
    names = [m.strip() for m in raw.split(",") if m.strip()] if raw else list(default)
    return list(dict.fromkeys(names))  # drop repeats, keep the order


def groq_models() -> list[str]:
    return _model_list("GROQ_MODEL", GROQ_DEFAULT_MODELS)


def fallback_models() -> list[str]:
    return _model_list(FALLBACK_ENV, DEFAULT_FALLBACK_MODELS)


def _groq(prompt: str, json_mode: bool = False) -> str | None:
    # A key pasted with a space or line break is refused (401), so trim it.
    key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if not key:
        return None
    import requests

    for model in groq_models():
        name = f"groq:{model}"
        if name in _SKIP_THIS_RUN:
            continue
        print(f"[ai] trying Groq ({model})")
        try:
            res = requests.post(GROQ_URL, timeout=120, headers={"Authorization": f"Bearer {key}"},
                                json={"model": model, "messages": [{"role": "user", "content": prompt}],
                                      **({"response_format": {"type": "json_object"}} if json_mode else {})})
            res.raise_for_status()
            body = res.json()
            text = body["choices"][0]["message"]["content"]
            _record(name, True, tokens=_groq_tokens(body), rate=_groq_rate(res))
            return text
        except Exception as exc:  # noqa: BLE001
            why = _why(exc)
            _record(name, False, error=why, rate=_groq_rate(getattr(exc, "response", None)))
            print(f"[ai] Groq {model} failed: {exc}")
            if why == "key refused":
                return None  # the same key is used for every Groq model
            code = getattr(getattr(exc, "response", None), "status_code", None)
            if why == "quota used up" or code in (400, 404):
                _SKIP_THIS_RUN.add(name)
    return None


def _timeout_ms() -> int:
    try:
        seconds = float(os.environ.get("GEMINI_TIMEOUT_SECONDS") or TIMEOUT_SECONDS)
    except ValueError:
        seconds = TIMEOUT_SECONDS
    return int(max(10.0, seconds) * 1000)


def _is_timeout(exc: Exception) -> bool:
    """True for a call that hit the time limit (httpx raises ReadTimeout, ConnectTimeout and the like)."""
    return isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower()


def _model(model: str | None) -> str:
    return model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL


def generate(prompt: str, *, api_key: str | None = None, model: str | None = None,
             json_mode: bool = False) -> str:
    from google import genai
    from google.genai import errors as genai_errors

    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    client = genai.Client(api_key=api_key, http_options={"timeout": _timeout_ms()})
    # JSON mode makes the model return valid JSON (no fences, no cut-off strings).
    config = {"response_mime_type": "application/json"} if json_mode else None
    last_exc: Exception | None = None
    main = _model(model)
    attempts = 0 if main in _SKIP_THIS_RUN else 1 if main in _BUSY_THIS_RUN else MAX_ATTEMPTS
    for attempt in range(attempts):
        try:
            response = client.models.generate_content(model=_model(model), contents=prompt, config=config)
            _record(_model(model), True, tokens=_gemini_tokens(response))
            return response.text
        except genai_errors.ClientError as exc:
            # 429 means today's free quota for this model is used up. Waiting
            # won't help (it resets at midnight Pacific), so go straight to the
            # fallback model, which has its own quota.
            code = getattr(exc, "code", None)
            if code == 404:
                # The model was retired or this key can't use it: try the others.
                _record(main, False, error="failed")
                _SKIP_THIS_RUN.add(main)
                last_exc = exc
                print(f"[gemini] {main} is not available to this key")
                break
            if code != 429:
                _record(_model(model), False, error=_why(exc))
                raise
            _record(_model(model), False, _quota_value(exc), error="quota used up")
            _SKIP_THIS_RUN.add(main)
            last_exc = exc
            print(f"[gemini] {_model(model)} is out of today's quota")
            break
        except genai_errors.ServerError as exc:
            _record(_model(model), False, error="busy")
            last_exc = exc
            if attempt < attempts - 1:
                wait = RETRY_BACKOFF_SECONDS[min(attempt, len(RETRY_BACKOFF_SECONDS) - 1)]
                print(f"[gemini] {exc} - retrying in {wait}s ({attempt + 1}/{attempts})")
                time.sleep(wait)
            else:
                _BUSY_THIS_RUN.add(main)
        except Exception as exc:  # noqa: BLE001 - only a timed-out call is handled here
            if not _is_timeout(exc):
                raise
            _record(_model(model), False, error="timed out")
            _BUSY_THIS_RUN.add(main)
            last_exc = exc
            print(f"[gemini] {main} gave no answer in {_timeout_ms() // 1000}s")
            break
    # Fallbacks: other Gemini models (each has its own daily quota), then Groq.
    for fallback in fallback_models():
        if fallback == main or fallback in _SKIP_THIS_RUN:
            continue
        print(f"[gemini] {main} unavailable; trying {fallback}")
        try:
            response = client.models.generate_content(model=fallback, contents=prompt, config=config)
            text = response.text
            _record(fallback, True, tokens=_gemini_tokens(response))
            return text
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            _record(fallback, False, _quota_value(exc) if code == 429 else None, error=_why(exc))
            print(f"[gemini] {fallback} failed too: {exc}")
            last_exc = last_exc or exc
            # Used up today, or this key can't use the model: don't ask it again this run.
            if code in (400, 404, 429):
                _SKIP_THIS_RUN.add(fallback)
        except Exception as exc:  # noqa: BLE001 - only a timed-out call is handled here
            if not _is_timeout(exc):
                raise
            _record(fallback, False, error="timed out")
            print(f"[gemini] {fallback} gave no answer in {_timeout_ms() // 1000}s")
            last_exc = last_exc or exc
    text = _groq(prompt, json_mode)
    if text is not None:
        return text
    if last_exc is None:
        raise RuntimeError("every AI model is used up for today or unavailable")
    raise last_exc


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
        if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict) \
                and all(f in data[0] for f in required_fields):
            data = data[0]  # smaller models sometimes wrap the object in a list
        elif isinstance(data, list) and len(required_fields) == 1:
            data = {required_fields[0]: data}  # a bare list of what was asked for (lite models do this)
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
