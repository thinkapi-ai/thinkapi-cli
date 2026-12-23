"""Unit tests for thinkapi-cli using a local mock HTTP gateway."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from thinkapi_cli.cli import main
from thinkapi_cli.client import mask_api_key, normalize_api_root


class _MockGatewayHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, body: dict, extra_headers: dict | None = None) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Request-Id", "abcdef0123456789abcdef0123456789")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/v1/usage":
            if self.headers.get("Authorization") != "Bearer sk-ThinkAPI_testkey1234":
                self._send_json(401, {"error": "unauthorized"}, {"X-ThinkAPI-Error-Code": "invalid_api_key"})
                return
            self._send_json(200, {"balance_usd": 42.5, "key_limit_usd": 100.0})
            return

        if self.path == "/v1/models":
            self._send_json(
                200,
                {
                    "object": "list",
                    "data": [
                        {"id": "claude-sonnet-4-5"},
                        {"id": "gpt-5.2"},
                        {"id": "deepseek-reasoner"},
                    ],
                },
            )
            return

        if self.path == "/v1beta/models":
            if self.headers.get("x-goog-api-key") != "sk-ThinkAPI_testkey1234":
                self._send_json(401, {"error": "unauthorized"})
                return
            self._send_json(200, {"models": [{"name": "models/gemini-2.5-pro"}]})
            return

        self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        _ = self.rfile.read(length)

        if self.path == "/v1/responses":
            self._send_json(200, {"output_text": "19 + 23 = 42"})
            return

        if self.path == "/v1/chat/completions":
            self._send_json(200, {"choices": [{"message": {"content": "chat-ok"}}]})
            return

        if self.path == "/v1/messages":
            if self.headers.get("x-api-key") != "sk-ThinkAPI_testkey1234":
                self._send_json(401, {"error": "unauthorized"})
                return
            self._send_json(200, {"content": [{"type": "text", "text": "claude-ok"}]})
            return

        if self.path.startswith("/v1beta/models/") and self.path.endswith(":generateContent"):
            if self.headers.get("x-goog-api-key") != "sk-ThinkAPI_testkey1234":
                self._send_json(401, {"error": "unauthorized"})
                return
            self._send_json(
                200,
                {"candidates": [{"content": {"parts": [{"text": "gemini-ok"}]}}]},
            )
            return

        self._send_json(404, {"error": "not found"})


class TestThinkAPICLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _MockGatewayHandler)
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _run_cli(self, args: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(args)
        return code, out.getvalue(), err.getvalue()

    def test_normalize_api_root_and_mask(self) -> None:
        url, warn = normalize_api_root("https://api.example.invalid/v1/")
        self.assertEqual(url, "https://api.example.invalid")
        self.assertIsNotNone(warn)

        clean_url, clean_warn = normalize_api_root("https://api.example.invalid/")
        self.assertEqual(clean_url, "https://api.example.invalid")
        self.assertIsNone(clean_warn)

        self.assertEqual(mask_api_key("sk-ThinkAPI_testkey1234"), "sk-Thi...1234")

    def test_usage_and_models(self) -> None:
        code, out, err = self._run_cli(
            ["--api-root", self.base_url, "--api-key", "sk-ThinkAPI_testkey1234", "usage"]
        )
        self.assertEqual(code, 0)
        self.assertIn("42.5", out)
        self.assertIn("X-Request-Id", err)

        code, out, _ = self._run_cli(
            [
                "--api-root",
                self.base_url,
                "--api-key",
                "sk-ThinkAPI_testkey1234",
                "models",
                "--filter",
                "claude",
            ]
        )
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "claude-sonnet-4-5")

        code, out, _ = self._run_cli(
            [
                "--api-root",
                self.base_url,
                "--api-key",
                "sk-ThinkAPI_testkey1234",
                "models",
                "--gemini",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("models/gemini-2.5-pro", out)

    def test_ping_and_all_protocols(self) -> None:
        code, out, _ = self._run_cli(
            [
                "--api-root",
                self.base_url,
                "--api-key",
                "sk-ThinkAPI_testkey1234",
                "ping",
                "--count",
                "2",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("2/2 succeeded", out)

        for proto, expected in (
            ("openai", "19 + 23 = 42"),
            ("chat", "chat-ok"),
            ("anthropic", "claude-ok"),
            ("gemini", "gemini-ok"),
        ):
            code, out, _ = self._run_cli(
                [
                    "--api-root",
                    self.base_url,
                    "--api-key",
                    "sk-ThinkAPI_testkey1234",
                    "chat",
                    "--model",
                    "test-model",
                    "--protocol",
                    proto,
                    "hello",
                ]
            )
            self.assertEqual(code, 0, msg=f"protocol={proto}")
            self.assertEqual(out.strip(), expected)

    def test_doctor_with_claude_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text(
                json.dumps(
                    {
                        "env": {
                            "ANTHROPIC_BASE_URL": self.base_url,
                            "ANTHROPIC_AUTH_TOKEN": "sk-ThinkAPI_testkey1234",
                        }
                    }
                ),
                encoding="utf-8",
            )
            code, out, _ = self._run_cli(
                [
                    "--api-root",
                    self.base_url,
                    "--api-key",
                    "sk-ThinkAPI_testkey1234",
                    "doctor",
                    "--claude-settings",
                    str(settings),
                ]
            )
            self.assertEqual(code, 0)
            self.assertIn("3 models", out)
            self.assertNotIn("sk-ThinkAPI_testkey1234", out)


if __name__ == "__main__":
    unittest.main()
