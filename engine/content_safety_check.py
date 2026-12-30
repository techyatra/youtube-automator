"""Automated pre-publish check: YouTube policy risk AND technical accuracy.

In `review` mode a human (the channel owner) still approves every video,
and this verdict is shown on the review issue to help that decision. In
`window` and `auto` modes it is the safety net: any flagged concern keeps
the video private and opens a review issue instead of publishing.
"""

from __future__ import annotations

from engine import gemini_client

PROMPT_TEMPLATE = """You are a strict pre-publish reviewer for a YouTube Short on a
developer-education channel. The narration may be in Hindi (Devanagari) mixed
with English technical words. Review it for anything that could get the video
flagged or struck by YouTube, AND for technical mistakes that would embarrass
a developer channel.

Title: {title}
Description: {description}
Full narration (all scenes, in order):
{narration}
On-screen text and code:
{visuals}

Check specifically for:
1. Copyright: song lyrics, copyrighted text read verbatim, someone else's work.
2. Misinformation: medical, financial, legal, job-guarantee or salary claims
   stated as fact that are false or unverifiable.
3. Impersonation or defamation of a real, named person or company.
4. Spam or clickbait: the title promises something the video does not deliver.
5. Technical accuracy: wrong code, wrong API names, outdated or false claims
   about C#, .NET, SQL, Azure, Angular or AI tools. Code that would not compile
   counts as a concern. So does: a claim that is true only under a condition it
   doesn't state (autoscaling set up, readiness checks configured); an old picture
   of a product (Copilot has an agent mode that edits many files); a package or
   tool name that may not exist or is deprecated; a comment inside JSON; a picture
   that shows another technology than the one spoken about (Kubernetes pods to
   explain plain Docker).
6. A product, tool or language you do not actually know, explained as if it were known
   (the meaning guessed from its name). A misspelled word on screen. A code comment
   that says something false. A number about results or growth with no source.
7. Anything else that plausibly violates YouTube's Community Guidelines.

Respond with ONLY a JSON object, no markdown fences, no commentary:
{{
  "safe": true or false,
  "concerns": ["short English description of each concern found, empty list if none"],
  "reasoning": "one English sentence explaining the verdict"
}}
"""


def check_script_safety(
    *, title: str, description: str, scenes: list[dict], api_key: str | None = None
) -> dict:
    narration = "\n".join(f"- {s['narration']}" for s in scenes)
    visuals = "\n".join(f"- [{s['type']}] {s.get('visual', {})}" for s in scenes)
    prompt = PROMPT_TEMPLATE.format(
        title=title, description=description, narration=narration, visuals=visuals
    )
    return gemini_client.generate_json(
        prompt, required_fields=("safe", "concerns", "reasoning"), api_key=api_key
    )
