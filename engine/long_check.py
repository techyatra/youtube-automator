"""Compiles and runs the C# that a long video shows, so the screen never shows wrong output.

The code was written by an AI, so it runs inside a throwaway container with no network and
none of this run's secrets. Without Docker (a local run) the code is left unchecked.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

IMAGE = "mcr.microsoft.com/dotnet/sdk:10.0"
PROJECT = """<Project Sdk="Microsoft.NET.Sdk.Web"><PropertyGroup><OutputType>Exe</OutputType>
<TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings><Nullable>disable</Nullable>
</PropertyGroup></Project>
"""
SCRIPT = ("cp -r /src /tmp/app && cd /tmp/app && "
          "{ dotnet build -v q --nologo > build.log 2>&1 || { grep -m5 error build.log; exit 3; }; } && "
          "timeout 20 dotnet bin/Debug/net10.0/app.dll")


def run_csharp(lines: list[str]) -> tuple[bool | None, list[str]]:
    """(True, output lines), (False, error lines), or (None, []) when it can't be checked here."""
    if not shutil.which("docker"):
        return None, []
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "app.csproj").write_text(PROJECT, encoding="utf-8")
        Path(folder, "Program.cs").write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            result = subprocess.run(
                ["docker", "run", "--rm", "--network", "none", "--memory", "1g", "--pids-limit", "256",
                 "-e", "DOTNET_NOLOGO=1", "-e", "DOTNET_CLI_TELEMETRY_OPTOUT=1",
                 "-v", f"{folder}:/src:ro", IMAGE, "sh", "-c", SCRIPT],
                capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return False, ["the program did not finish in time"]
    said = result.stdout if result.returncode == 0 else f"{result.stderr}\n{result.stdout}"
    out = [x.rstrip() for x in said.splitlines() if x.strip()]
    if result.returncode != 0:
        out.insert(0, f"exit code {result.returncode}")
    return result.returncode == 0, out[:8]
