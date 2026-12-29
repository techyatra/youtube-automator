"""Narration in the owner's ElevenLabs voice clone, with word timings for captions.

Needs two secrets: ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID. Each spoken line
(one paragraph) is one call to the "with-timestamps" endpoint, which returns the
audio and when every character is said; that becomes the same word list edge-tts
gives, so captions follow this voice exactly.

Before every call the remaining credits are checked. Anything that stops the
clone (no keys, too few credits, a failed call) raises Unavailable, and no video
is made: there is no other voice.

Settings (config/settings.json -> "elevenlabs", all optional):
  enabled      true
  model        "eleven_multilingual_v2" (default), "auto" (Eleven v4 if the account has it)
               or another model id. Only v2 takes a speed.
  stability    0.5     similarity  0.75
  style        0.0     speaker_boost true     speed 0.95   (Multilingual v2 only)
  output_format "mp3_44100_192" (falls back to 128 kbps if the plan refuses 192)
  say_as       {"Kubernetes": "kubernetes"}  extra spellings for the voice
"""

from __future__ import annotations

import base64
import os
import re
from pathlib import Path
from typing import Any

import requests

from engine import usage

API = "https://api.elevenlabs.io/v1"
FALLBACK_MODEL = "eleven_multilingual_v2"
TIMEOUT = 90


class Unavailable(RuntimeError):
    """The clone can't voice this video. `reason` is a short code for the board."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


# ---------------------------------------------------------------- spoken text

# Spelled the way the clone should say them (from the owner's voice review).
SAY_AS = {
    "ASP.NET": "A S P dot net",
    ".NET": "dot net",
    "C#": "C sharp",
    "F#": "F sharp",
    "LINQ": "link",
    "APIs": "A P Is",
    "API": "A P I",
    "CI/CD": "C I C D",
    "URL": "U R L",
    "UI": "U I",
    "AWS": "A W S",
    "JWT": "J W T",
    "npm": "N P M",
    "NuGet": "new get",
    "IoC": "I o C",
    "kubectl": "cube control",
    "nginx": "engine X",
    # Heard wrong in the Dec 29 review: "null" as "nool", "Core" as "ko".
    "null": "नल",
    "Core": "कोर",
}

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
         "fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    if n < 1000:
        rest = n % 100
        return _ONES[n // 100] + " hundred" + ("" if rest == 0 else " " + number_words(rest))
    if n < 1_000_000:
        rest = n % 1000
        return number_words(n // 1000) + " thousand" + ("" if rest == 0 else " " + number_words(rest))
    return " ".join(_ONES[int(d)] for d in str(n))


def _numbers(text: str) -> str:
    def one(m: re.Match) -> str:
        whole, frac = m.group(1), m.group(2)
        out = number_words(int(whole)) if len(whole) <= 6 else " ".join(_ONES[int(d)] for d in whole)
        if frac:
            out += " point " + " ".join(_ONES[int(d)] for d in frac)
        return out

    return re.sub(r"(?<![\w.])(\d+)(?:\.(\d+))?(?![\w])", one, text)


def _code_words(text: str) -> str:
    """Code names as a person reads them aloud: "app.Use()" -> "app dot Use", "GroupBy" -> "Group By"."""
    text = text.replace("()", "")
    text = re.sub(r"(?<=\w)<(\w+)>", r" of \1", text)  # List<Order>
    text = re.sub(r"(?<=[A-Za-z]{2})\.(?=[A-Za-z]{2})", " dot ", text)  # Task.Run, but not "e.g."
    text = re.sub(r"(?<=[A-Za-z])[/_](?=[A-Za-z])", " ", text)  # I/O, async/await, user_id
    # GroupBy -> Group By, IEnumerable -> I Enumerable; plurals such as IDs and URLs stay whole.
    return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z]{2})", " ", text)


def _terms(text: str, table: dict[str, str]) -> str:
    for term in sorted(table, key=len, reverse=True):
        # Whole terms only: "API" but not "RAPID"; ".NET" may follow a letter-free edge.
        pattern = (r"(?<![\w])" if term[0].isalnum() else "") + re.escape(term) + (r"(?![\w])" if term[-1].isalnum() or term[-1] == "#" else "")
        text = re.sub(pattern, table[term], text)
    return text


def spoken_text(text: str, extra: dict[str, str] | None = None) -> str:
    """Tech terms spelled out, code names split and numbers as words, so a voice says them right."""
    table = {**SAY_AS, **(extra or {})}
    # Listed terms first, so "ASP.NET" keeps its own spelling; again for a term inside a split name (WebAPI).
    text = _terms(_code_words(_terms(text, table)), table)
    from engine import voice_text  # short names it doesn't know: MCP -> "M C P"

    return re.sub(r"\s{2,}", " ", _numbers(voice_text.terms(text))).strip()


# ---------------------------------------------------------------- timings

def words_from_alignment(alignment: dict[str, Any]) -> list[dict[str, Any]]:
    """Character timings -> [{"text", "start", "end"}] like edge-tts WordBoundary."""
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    words: list[dict[str, Any]] = []
    cur, s, e = "", None, None
    for ch, a, b in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append({"text": cur, "start": s, "end": e})
            cur, s = "", None
            continue
        if s is None:
            s = float(a)
        cur += ch
        e = float(b)
    if cur:
        words.append({"text": cur, "start": s, "end": e})
    return words


# ---------------------------------------------------------------- the API

def _record_balance(sub: dict) -> None:
    usage.voice_balance(int(sub.get("character_count", 0)), int(sub.get("character_limit", 0)),
                        sub.get("next_character_count_reset_unix"))


# Keys whose subscription read was refused in this run. A key without the "User: read"
# permission is refused every time, and one run opens many sessions (each video, each
# remake, each voice check), so it is asked once per run instead of 7 or 8 times.
_REFUSED: dict[str, str] = {}


def refresh_balance(http=None) -> str:
    """Reads this month's characters for the board. Makes no voice and costs nothing."""
    key = (os.environ.get("ELEVENLABS_API_KEY") or "").strip()
    if not key:
        return "ElevenLabs: no key set"
    r = (http or requests).get(f"{API}/user/subscription", headers={"xi-api-key": key}, timeout=TIMEOUT)
    if r.status_code != 200:
        usage.voice_error("no_permission" if "user_read" in r.text else "balance_unreadable")
        return f"ElevenLabs: balance not readable (HTTP {r.status_code})"
    _record_balance(r.json())
    return "ElevenLabs: balance saved"

class Session:
    """One video's worth of calls: one model, one voice, credits checked each time."""

    def __init__(self, cfg: dict | None = None, http=None):
        self.cfg = cfg or {}
        self.key = (os.environ.get("ELEVENLABS_API_KEY") or "").strip()
        self.voice_id = (os.environ.get("ELEVENLABS_VOICE_ID") or "").strip()
        missing = [n for n, v in (("ELEVENLABS_API_KEY", self.key), ("ELEVENLABS_VOICE_ID", self.voice_id)) if not v]
        if missing:
            raise Unavailable("missing_keys", " and ".join(missing) + " not set")
        self.http = http or requests
        self.model_id = self._pick_model()
        self.output_format = self.cfg.get("output_format", "mp3_44100_192")
        self.previous_text = ""
        self.credits_checked = True
        self.credit_error = ""
        self.characters_used = 0

    def _get(self, path: str) -> requests.Response:
        return self.http.get(f"{API}{path}", headers={"xi-api-key": self.key}, timeout=TIMEOUT)

    def _pick_model(self) -> str:
        wanted = str(self.cfg.get("model", FALLBACK_MODEL))
        if wanted != "auto":
            return wanted
        try:
            r = self._get("/models")
            if r.status_code == 200:
                ids = [m.get("model_id", "") for m in r.json() if m.get("can_do_text_to_speech", True)]
                for mid in ids:
                    if re.fullmatch(r"eleven_v4(_\w+)?", mid) and "flash" not in mid and "turbo" not in mid:
                        return mid
        except Exception:  # noqa: BLE001 - fall back to the known model
            pass
        return FALLBACK_MODEL

    def credits_left(self) -> int | None:
        """Characters left this month, or None if the key may not read the subscription."""
        if self.credit_error:
            return None  # already refused once this run: asking again before every line only adds calls
        if self.key in _REFUSED:  # another session in this run was already refused
            self.credits_checked = False
            self.credit_error = _REFUSED[self.key]
            return None
        r = self._get("/user/subscription")
        if "invalid_api_key" in r.text:
            raise Unavailable("bad_key", "ElevenLabs refused the API key (it should start with sk_)")
        if r.status_code != 200:
            # Usually the key lacks the "User: read" permission. Carry on: a call with no
            # credits left fails with a quota error, and then no video is made.
            self.credits_checked = False
            self.credit_error = f"HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code in (401, 403):
                _REFUSED[self.key] = self.credit_error
            print(f"[voice] could not read ElevenLabs credits ({self.credit_error}); not asking again this run. "
                  "To see credits, give the key the \"User: read\" permission in ElevenLabs.")
            usage.voice_error("no_permission" if "user_read" in r.text else "balance_unreadable")
            return None
        sub = r.json()
        _record_balance(sub)
        return int(sub.get("character_limit", 0)) - int(sub.get("character_count", 0))

    def ensure_credits(self, characters: int) -> int | None:
        left = self.credits_left()
        if left is not None and left < characters:
            raise Unavailable("low_credits", f"{left} credits left, this needs {characters}")
        return left

    def _settings(self) -> dict[str, Any]:
        c = self.cfg
        s: dict[str, Any] = {"stability": float(c.get("stability", 0.5)),
                             "similarity_boost": float(c.get("similarity", 0.75))}
        if self.model_id == FALLBACK_MODEL:
            s.update(style=float(c.get("style", 0.0)), use_speaker_boost=bool(c.get("speaker_boost", True)),
                     speed=float(c.get("speed", 0.95)))
        return s

    def _post(self, text: str) -> requests.Response:
        body: dict[str, Any] = {"text": text, "model_id": self.model_id, "voice_settings": self._settings()}
        if self.previous_text and self.model_id == FALLBACK_MODEL:
            body["previous_text"] = self.previous_text  # keeps the tone steady between paragraphs
        return self.http.post(
            f"{API}/text-to-speech/{self.voice_id}/with-timestamps",
            params={"output_format": self.output_format},
            headers={"xi-api-key": self.key, "Content-Type": "application/json"},
            json=body, timeout=TIMEOUT,
        )

    def speak(self, text: str, out_mp3: Path) -> dict[str, Any]:
        text = spoken_text(text, self.cfg.get("say_as"))
        if not text:
            raise Unavailable("error", "empty line")
        self.ensure_credits(len(text))
        r = self._post(text)
        if r.status_code in (400, 403, 422) and "output_format" in r.text and self.output_format != "mp3_44100_128":
            self.output_format = "mp3_44100_128"  # 192 kbps needs a higher plan
            r = self._post(text)
        if r.status_code in (400, 422) and self.model_id != FALLBACK_MODEL and not self.characters_used:
            self.model_id = FALLBACK_MODEL  # e.g. the newer model has no timestamps yet
            r = self._post(text)
        if r.status_code == 401 and "quota" in r.text.lower():
            usage.voice_error("low_credits")
            raise Unavailable("low_credits", "ElevenLabs says the quota is used up")
        if r.status_code != 200:
            usage.voice_error(f"HTTP {r.status_code}")
            raise Unavailable("error", f"ElevenLabs HTTP {r.status_code}: {r.text[:200]}")
        # ElevenLabs names the cost in a response header; the text length is the fallback.
        try:
            cost = int((getattr(r, "headers", None) or {}).get("character-cost"))
        except (TypeError, ValueError):
            cost = len(text)
        usage.voice_call(cost)
        data = r.json()
        audio = base64.b64decode(data.get("audio_base64") or "")
        words = words_from_alignment(data.get("alignment") or {})
        if not audio or not words:
            raise Unavailable("error", "ElevenLabs returned no audio or no timings")
        out_mp3.parent.mkdir(parents=True, exist_ok=True)
        out_mp3.write_bytes(audio)
        self.previous_text = text
        self.characters_used += len(text)
        from engine import voice_level
        from engine.voice_generator import _probe_duration_seconds

        cut = voice_level.even(out_mp3)  # the same loudness for every line, no silence of its own
        for w in words:
            w["start"], w["end"] = max(0.0, w["start"] - cut), max(0.0, w["end"] - cut)
        return {"duration_seconds": _probe_duration_seconds(out_mp3), "words": words}

    def synth(self, *, text: str, voice: str = "", out_mp3: Path, rate: str = "") -> dict[str, Any]:
        """Same signature as voice_generator.generate_scene_audio."""
        return self.speak(text, out_mp3)


if __name__ == "__main__":
    print(refresh_balance())
