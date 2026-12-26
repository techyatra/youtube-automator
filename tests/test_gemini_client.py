"""Checks the order in which the AI models are tried, without calling any real API."""

import os
import sys
import types
import unittest
from unittest import mock


class _APIError(Exception):
    def __init__(self, code: int, message: str = ""):
        super().__init__(message or f"error {code}")
        self.code = code


class _ClientError(_APIError):
    pass


class _ServerError(_APIError):
    pass


class _ReadTimeout(Exception):
    pass


def _install_fake_genai(answers: dict):
    """answers maps a model name to a list of results; an int is an error code."""
    calls: list[str] = []

    class Models:
        def generate_content(self, model, contents, config=None):
            calls.append(model)
            queue = answers.get(model, [404])
            result = queue.pop(0) if len(queue) > 1 else queue[0]
            if result == "timeout":
                raise _ReadTimeout("timed out")
            if isinstance(result, int):
                raise (_ServerError if result >= 500 else _ClientError)(result)
            return types.SimpleNamespace(text=result)

    class Client:
        def __init__(self, api_key, **kwargs):
            self.models = Models()

    errors = types.SimpleNamespace(APIError=_APIError, ClientError=_ClientError, ServerError=_ServerError)
    genai = types.ModuleType("google.genai")
    genai.Client = Client
    genai.errors = errors
    google = types.ModuleType("google")
    google.genai = genai
    errors_mod = types.ModuleType("google.genai.errors")
    errors_mod.APIError, errors_mod.ClientError, errors_mod.ServerError = _APIError, _ClientError, _ServerError
    return calls, {"google": google, "google.genai": genai, "google.genai.errors": errors_mod}


class ModelOrderTest(unittest.TestCase):
    def setUp(self):
        from engine import gemini_client
        self.gc = gemini_client
        self.gc._SKIP_THIS_RUN.clear()
        self.gc._BUSY_THIS_RUN.clear()
        self.env = mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}, clear=False)
        self.env.start()
        for name in ("GEMINI_MODEL", "GEMINI_FALLBACK_MODEL", "GROQ_MODEL", "GROQ_API_KEY", "GITHUB_RUN_ID"):
            os.environ.pop(name, None)

    def tearDown(self):
        self.env.stop()

    def run_with(self, answers, prompts=1):
        calls, modules = _install_fake_genai(answers)
        with mock.patch.dict(sys.modules, modules):
            out = [self.gc.generate("hi") for _ in range(prompts)]
        return calls, out

    def test_main_model_first(self):
        calls, out = self.run_with({"gemini-3.8-flash": ["ok"]})
        self.assertEqual(out, ["ok"])
        self.assertEqual(calls, ["gemini-3.8-flash"])

    def test_used_up_moves_to_next_model_and_remembers(self):
        calls, out = self.run_with({"gemini-3.8-flash": [429], "gemini-3.6-flash": [429],
                                    "gemini-3.5-flash-lite": ["lite"]}, prompts=2)
        self.assertEqual(out, ["lite", "lite"])
        # The second prompt skips the two used-up models instead of asking them again.
        self.assertEqual(calls, ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite",
                                 "gemini-3.5-flash-lite"])

    def test_retired_model_is_skipped(self):
        calls, out = self.run_with({"gemini-3.8-flash": [404], "gemini-3.6-flash": ["ok"]})
        self.assertEqual(out, ["ok"])

    def test_variable_overrides_the_list(self):
        os.environ["GEMINI_FALLBACK_MODEL"] = "gemini-2.5-flash-lite"
        calls, out = self.run_with({"gemini-3.8-flash": [429], "gemini-2.5-flash-lite": ["x"]})
        self.assertEqual(calls, ["gemini-3.8-flash", "gemini-2.5-flash-lite"])

    def test_groq_models_tried_in_order_after_gemini(self):
        os.environ["GROQ_API_KEY"] = "g"
        os.environ["GEMINI_FALLBACK_MODEL"] = "none"
        seen = []

        def post(url, timeout, headers, json):
            seen.append(json["model"])
            res = mock.Mock()
            if json["model"] == "openai/gpt-oss-120b":
                err = Exception("429 quota")
                err.response = types.SimpleNamespace(status_code=429)
                res.raise_for_status.side_effect = err
            else:
                res.raise_for_status.return_value = None
                res.json.return_value = {"choices": [{"message": {"content": "groq"}}]}
            return res

        requests = types.ModuleType("requests")
        requests.post = post
        with mock.patch.dict(sys.modules, {"requests": requests}):
            calls, out = self.run_with({"gemini-3.8-flash": [429]}, prompts=2)
        self.assertEqual(out, ["groq", "groq"])
        self.assertEqual(seen, ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "qwen/qwen3.8-27b"])


class BusyAndTimeoutTest(ModelOrderTest):
    def test_busy_model_gets_one_retry_then_a_single_try(self):
        with mock.patch.object(self.gc.time, "sleep") as sleep:
            calls, out = self.run_with({"gemini-3.8-flash": [503], "gemini-3.6-flash": ["ok"]}, prompts=2)
        self.assertEqual(out, ["ok", "ok"])
        self.assertEqual(calls, ["gemini-3.8-flash", "gemini-3.8-flash", "gemini-3.6-flash",
                                 "gemini-3.8-flash", "gemini-3.6-flash"])
        sleep.assert_called_once_with(6)

    def test_timeout_moves_on_to_the_next_model(self):
        with mock.patch.object(self.gc.time, "sleep") as sleep:
            calls, out = self.run_with({"gemini-3.8-flash": ["timeout"], "gemini-3.6-flash": ["timeout"],
                                        "gemini-3.5-flash-lite": ["ok"]})
        self.assertEqual(out, ["ok"])
        self.assertEqual(calls, ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"])
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
