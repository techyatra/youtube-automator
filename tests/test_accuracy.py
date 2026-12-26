"""Scripts must not send viewers to packages that don't exist, or teach a wrong setup."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from engine import accuracy


def editor(file, lines):
    return {"editor": {"file": file, "lines": lines}, "steps": [{"say": "npm install karna hoga"}]}


class PackagesTest(unittest.TestCase):
    def test_found_in_code_not_in_spoken_sentences(self):
        spec = editor(".mcp.json", ['"args": ["-y", "mcp-github"]', '"args": ["-y",', '  "@mcp/pg"]'])
        self.assertEqual(accuracy.packages(spec), {("npm", "mcp-github"), ("npm", "@mcp/pg")})

    def test_install_commands(self):
        spec = {"terminal": {"lines": [
            {"kind": "cmd", "text": "npm install -D typescript@5 eslint # tools"},
            {"kind": "cmd", "text": "pip install -r requirements.txt fastapi==0.1"},
            {"kind": "cmd", "text": "dotnet add package Serilog --version 4.0"},
            {"kind": "cmd", "text": "npx create-next-app@latest ./web"},
        ]}}
        self.assertEqual(accuracy.packages(spec), {
            ("npm", "typescript"), ("npm", "eslint"), ("pypi", "fastapi"), ("nuget", "Serilog"),
            ("npm", "create-next-app")})

    def test_missing_and_deprecated_are_refused(self):
        def fake(request, timeout=None):
            if "nothing-here" in request.full_url:
                raise urllib.error.HTTPError(request.full_url, 404, "no", {}, None)
            return io.BytesIO(json.dumps({"deprecated": "old"} if "old-one" in request.full_url else {}).encode())

        with mock.patch("urllib.request.urlopen", fake):
            self.assertIn("does not exist", accuracy.problem(editor("a.sh", ["npx nothing-here"])))
            self.assertIn("deprecated", accuracy.problem(editor("a.sh", ["npx old-one"])))
            self.assertIsNone(accuracy.problem(editor("a.sh", ["npx typescript"])))

    def test_registry_down_blocks_nothing(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            self.assertIsNone(accuracy.problem(editor("a.sh", ["npx anything"])))


class SetupTest(unittest.TestCase):
    def test_comment_in_json(self):
        self.assertIn("comments", accuracy.problem(editor("appsettings.json", ["{ // key", "}"])))
        self.assertIsNone(accuracy.problem(editor("appsettings.json", ['{ "url": "https://example.com" }'])))

    def test_claude_config_file_name(self):
        spec = {"title": "Claude Code MCP", "editor": {"file": "mcp_config.json", "lines": []}}
        self.assertIn(".mcp.json", accuracy.problem(spec))


if __name__ == "__main__":
    unittest.main()
