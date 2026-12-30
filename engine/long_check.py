"""Runs the program a coding video shows, so the screen never shows wrong output.

The code was written by an AI, so it runs inside a throwaway container with no network and
none of this run's secrets. Python, JavaScript and C# can be run; for other languages, or
without Docker (a local run), nothing is checked here.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

CSHARP_PROJECT = """<Project Sdk="Microsoft.NET.Sdk.Web"><PropertyGroup><OutputType>Exe</OutputType>
<TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings><Nullable>disable</Nullable>
</PropertyGroup></Project>
"""
# language: (container image, file name, command)
RUNNERS = {
    "python": ("python:3.13-slim", "main.py", "cp -r /src /tmp/app && cd /tmp/app && timeout 20 python main.py"),
    "javascript": ("node:24-slim", "main.js", "cp -r /src /tmp/app && cd /tmp/app && timeout 20 node main.js"),
    "csharp": ("mcr.microsoft.com/dotnet/sdk:10.0", "Program.cs",
               "cp -r /src /tmp/app && cd /tmp/app && "
               "{ dotnet build -v q --nologo > build.log 2>&1 || { grep -m5 error build.log; exit 3; }; } && "
               "timeout 20 dotnet bin/Debug/net10.0/app.dll"),
}


def can_run(language: str) -> bool:
    return language in RUNNERS


def run(language: str, lines: list[str]) -> tuple[bool | None, list[str]]:
    """(True, output lines), (False, error lines), or (None, []) when it can't be checked here."""
    if not can_run(language) or not shutil.which("docker"):
        return None, []
    image, name, command = RUNNERS[language]
    try:
        # Fetched first, so a slow download does not count against the program's own time.
        if subprocess.run(["docker", "pull", "-q", image], capture_output=True, timeout=600).returncode != 0:
            return None, []
    except subprocess.TimeoutExpired:
        return None, []
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        if language == "csharp":
            Path(folder, "app.csproj").write_text(CSHARP_PROJECT, encoding="utf-8")
        try:
            result = subprocess.run(
                ["docker", "run", "--rm", "--network", "none", "--memory", "1g", "--pids-limit", "256",
                 "-e", "DOTNET_NOLOGO=1", "-e", "DOTNET_CLI_TELEMETRY_OPTOUT=1",
                 "-v", f"{folder}:/src:ro", image, "sh", "-c", command],
                capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return False, ["the program did not finish in time"]
    said = result.stdout if result.returncode == 0 else f"{result.stderr}\n{result.stdout}"
    out = [x.rstrip() for x in said.splitlines() if x.strip()]
    if result.returncode != 0:
        out.insert(0, f"exit code {result.returncode}")
    return result.returncode == 0, out[:8]
