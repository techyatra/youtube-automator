"""In a Hinglish video the voice is Hinglish but the text on screen is English.

The prompt asks for that, and any Hindi that still gets through is translated."""

from __future__ import annotations

import json
import re

from engine import gemini_client

RULE = """ON-SCREEN TEXT IS ENGLISH. This overrides any line above that asks for Hinglish text:
every title, subtitle, caption, label, point, note, meaning and cta shown on screen is simple
English with no Hindi words. Only "say", "hook", "narration", "outro" and the voice fields are Hinglish.
"""

# What is spoken (and shown as spoken-word captions), the YouTube listing, and values that are not text.
_SKIP = {"say", "voice", "hook", "hook_voice", "narration", "narration_voice", "outro", "outro_voice",
         "title", "description", "tags", "cue", "cues", "lines", "code", "anim", "kind", "do", "id",
         "format", "layout", "look", "language", "subject", "topic", "brand"}
# Common Hindi words that are not also English words.
_HINDI = re.compile(
    r"\b(hai|hain|ka|ki|ke|ko|se|mein|aur|kya|nahi|bahut|bohot|karo|karein|karna|karta|karti|hota|hoti|"
    r"wala|wali|liye|sirf|kaise|kab|kyun|yeh|ye|sabhi|bada|bade|chota|chote|lamba|apne|aapka|bana|gaya|"
    r"hua|raha|sakta|par|jab|phir|bina|seekho|lagao)\b", re.I)


def _hindi_fields(value, found: list, key: str = "") -> None:
    """(container, key or index) of every on-screen string that has Hindi in it."""
    pairs = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for k, v in pairs:
        name = k if isinstance(k, str) else key
        if name in _SKIP or str(name).startswith("_"):
            continue
        if isinstance(v, str):
            if _HINDI.search(v):
                found.append((value, k))
        else:
            _hindi_fields(v, found, name)


def to_english(spec: dict, api_key: str | None = None) -> dict:
    found: list = []
    _hindi_fields(spec, found)
    if not found:
        return spec
    texts = [box[k] for box, k in found]
    prompt = ("Translate these on-screen labels of a coding video from Hinglish to short, simple English. "
              "Keep technical terms and commands unchanged, and keep each one no longer than the original.\n"
              f"{json.dumps(texts, ensure_ascii=False)}\n"
              'Respond with ONLY a JSON object: {"english": ["...", ...]} with the same number of entries in the same order.')
    try:
        english = gemini_client.generate_json(prompt, required_fields=("english",), api_key=api_key)["english"]
    except Exception as exc:  # noqa: BLE001 - a label in Hinglish is better than no video
        print(f"[script] could not translate the on-screen text: {exc}")
        return spec
    if len(english) == len(found):
        for (box, k), text in zip(found, english):
            if isinstance(text, str) and text.strip():
                box[k] = text.strip()
    return spec
