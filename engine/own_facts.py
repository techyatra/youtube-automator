"""True facts for a video about this channel's own automation.

Without them the writer invents a project: a queued long video described a C# pipeline
with made-up results, while the pipeline is written in Python."""

from __future__ import annotations

import re

_MINE = re.compile(r"\b(maine|mera|meri|apna|apne|apni|hamara|hamari|my|our|how i)\b", re.I)
_PROJECT = re.compile(r"\b(channel|pipeline|youtube|automation|automate)\b", re.I)

FACTS = """
This video is about the owner's own project. These are the only facts about it; say nothing else about it:
- It is written in Python and runs on GitHub Actions. There is no C#, .NET or React in it.
- An AI model (Gemini, with Groq as the spare) writes the scripts. A check reads each script for wrong facts before it is used.
- The voice is the owner's own clone on ElevenLabs.
- Videos are drawn as web pages with Playwright and put together with ffmpeg.
- A web board on GitHub Pages shows the queue; uploads use the YouTube Data API.
No results, costs, growth, retention or time-saved numbers: none have been measured for a video.
"""


def about(topic: str) -> str:
    """The facts when the topic is about the owner's own project, else ""."""
    return FACTS if _MINE.search(topic or "") and _PROJECT.search(topic or "") else ""
