"""Rules that keep scripts true, and a check that the packages they name exist.

A viewer types what the video shows. A package name that is not on npm, PyPI or
NuGet can be registered by anyone, so a script naming one is written again."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

# Added to every script prompt.
ACCURACY_RULES = """
Accuracy (a viewer will copy what the video shows):
- Name only packages, commands, files and settings you are sure exist today. Never invent
  a package name. If you are not sure, leave the name out.
- JSON shown on screen has no comments.
- When something happens only under a condition, say the condition: Kubernetes scales pods
  on its own only when autoscaling is set up; an update has zero downtime only with working
  readiness checks.
- Each picture shows only the thing being talked about. Plain Docker means containers on one
  host: no pods, no Services, no second node (those are Kubernetes).
- Describe tools as they are today. GitHub Copilot has an agent mode that edits many files
  and runs commands; it is not limited to the open file.
- Claude Code: a project's MCP servers are in .mcp.json (claude mcp add --scope project).
  The npm packages @modelcontextprotocol/server-github and server-postgres are deprecated;
  GitHub's own server is at https://api.githubcopilot.com/mcp/ (--transport http).
  An MCP server is a program you choose to trust, not a "free plugin".
"""

# Spoken or descriptive fields: a sentence here is not a command line.
_PROSE = {"say", "voice", "hook", "hook_voice", "narration", "narration_voice", "outro", "outro_voice",
          "description", "tags", "title", "caption", "note", "meaning", "subtitle", "cta", "point"}

_SCOPED = re.compile(r"(?<![\w/.])@[a-z0-9][\w.-]*/[a-z0-9][\w.-]*")
_LOCAL_ALIASES = ("@app/", "@core/", "@shared/", "@env/", "@features/")  # TypeScript path aliases, not packages
_NPX = re.compile(r"""(?:\bnpx\s+(?:-y\s+|--yes\s+)?|["']-y["']\s*,\s*["'])(@?[a-z0-9][\w./-]*)""")
_INSTALL = {
    "npm": re.compile(r"\b(?:npm (?:install|i|add)|yarn add|pnpm add)[ \t]+([^\n#;&|]+)"),
    "pypi": re.compile(r"\bpip3? install[ \t]+([^\n#;&|]+)"),
    "nuget": re.compile(r"\bdotnet add(?: \S+\.csproj)? package[ \t]+(\S+)"),
}
_TAKES_VALUE = {"-r", "-c", "-e", "-t", "--requirement", "--index-url", "--prefix", "--version", "-v"}
_URLS = {
    "npm": "https://registry.npmjs.org/{}/latest",
    "pypi": "https://pypi.org/pypi/{}/json",
    "nuget": "https://api.nuget.org/v3-flatcontainer/{}/index.json",
}


def _strings(value: Any, prose: bool, key: str = ""):
    if isinstance(value, str):
        if prose or key not in _PROSE:
            yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, prose, str(k))
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v, prose, key)


def packages(spec: dict) -> set[tuple[str, str]]:
    """(registry, name) for every package the script tells the viewer to use."""
    everything = "\n".join(_strings(spec, prose=True))
    code = "\n".join(_strings(spec, prose=False))
    found = {("npm", name) for name in _SCOPED.findall(everything) if not name.startswith(_LOCAL_ALIASES)}
    found |= {("npm", name) for name in _NPX.findall(code)}
    for registry, pattern in _INSTALL.items():
        for args in pattern.findall(code):
            skip = False
            for token in args.split():
                token = token.strip("\"'`,()")
                if skip or token.startswith("-"):
                    skip = token in _TAKES_VALUE
                    continue
                found.add((registry, token))
    cleaned = set()
    for registry, name in found:
        name = re.split(r"(?<=.)[@=<>~!\[]", name, maxsplit=1)[0].rstrip(".")  # drop the version
        is_path = name.startswith((".", "/")) or ("/" in name and not name.startswith("@"))
        if name and not is_path and not name.endswith((".txt", ".tgz", ".whl")) and re.fullmatch(r"@?[\w./-]+", name):
            cleaned.add((registry, name))
    return cleaned


def lookup(registry: str, name: str) -> str | None:
    """What is wrong with this package, or None. A registry that can't be reached
    never blocks a video."""
    url = _URLS[registry].format(name.lower() if registry == "nuget" else name)
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "script-check"})
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        return f"the {registry} package {name} does not exist" if exc.code == 404 else None
    except (OSError, ValueError):
        return None
    if registry == "npm" and data.get("deprecated"):
        return f"the npm package {name} is deprecated"
    return None


def problem(spec: dict) -> str | None:
    """Why this script would teach something wrong, or None."""
    problems = []
    text = "\n".join(_strings(spec, prose=True))
    if "mcp_config.json" in text and re.search(r"\bclaude\b", text, re.I):
        problems.append("Claude Code's project file is .mcp.json, not mcp_config.json")
    editor = spec.get("editor") or {}
    if str(editor.get("file", "")).lower().endswith(".json"):
        bare = (re.sub(r'"(?:\\.|[^"\\])*"', '""', str(line)) for line in editor.get("lines") or [])
        if any("//" in line or "/*" in line for line in bare):
            problems.append("JSON cannot have comments, remove them from the editor lines")
    problems += [p for p in (lookup(*package) for package in sorted(packages(spec))) if p]
    return "; ".join(problems) or None
