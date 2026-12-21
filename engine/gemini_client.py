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
import time

DEFAULT_MODEL = "gemini-3.8-flash"

# The SDK already retries transient errors internally. This is a second,
# longer-patience layer: free-tier demand spikes usually clear within a
# minute, and the alternative is waiting for tomorrow's scheduled run.
MAX_ATTEMPTS = 6
RETRY_BACKOFF_SECONDS = (10, 30, 60, 90, 120)
# Optional second model to try when the main one stays busy (for example a
# lighter Flash model). Set GEMINI_FALLBACK_MODEL as a repository variable.
FALLBACK_ENV = "GEMINI_FALLBACK_MODEL"


def _model(model: str | None) -> str:
    return model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL


def generate(prompt: str, *, api_key: str | None = None, model: str | None = None) -> str:
    from google import genai
    from google.genai import errors as genai_errors

    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    client = genai.Client(api_key=api_key)
    last_exc: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = client.models.generate_content(model=_model(model), contents=prompt)
            return response.text
        except genai_errors.ClientError as exc:
            # 429 means today's free quota for this model is used up. Waiting
            # won't help (it resets at midnight Pacific), so go straight to the
            # fallback model, which has its own quota.
            if getattr(exc, "code", None) != 429:
                raise
            last_exc = exc
            print(f"[gemini] {_model(model)} is out of today's quota")
            break
        except genai_errors.ServerError as exc:
            last_exc = exc
            if attempt < MAX_ATTEMPTS - 1:
                wait = RETRY_BACKOFF_SECONDS[attempt]
                print(f"[gemini] {exc} - retrying in {wait}s ({attempt + 1}/{MAX_ATTEMPTS})")
                time.sleep(wait)
    fallback = os.environ.get(FALLBACK_ENV)
    if fallback and fallback != _model(model):
        print(f"[gemini] {_model(model)} unavailable; trying {fallback}")
        try:
            return client.models.generate_content(model=fallback, contents=prompt).text
        except genai_errors.APIError as exc:
            print(f"[gemini] {fallback} failed too: {exc}")
    raise last_exc  # type: ignore[misc]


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
    raw = generate(prompt, api_key=api_key, model=model)
    data = json.loads(strip_json_fences(raw))
    missing = [f for f in required_fields if f not in data]
    if missing:
        raise ValueError(f"Gemini response missing {missing}: {raw!r}")
    return data
