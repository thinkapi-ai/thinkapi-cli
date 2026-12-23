"""HTTP client helpers for ThinkAPI & multi-protocol AI gateways (stdlib only)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


GATEWAY_HEADER_NAMES = (
    "x-request-id",
    "x-thinkapi-error-code",
    "x-thinkapi-error-action",
    "x-should-retry",
    "retry-after",
)


@dataclass
class GatewayResponse:
    status: int
    elapsed_ms: float
    data: Any
    raw_text: str
    headers: Dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def request_id(self) -> Optional[str]:
        return self.headers.get("x-request-id")


def normalize_api_root(raw_url: str) -> Tuple[str, Optional[str]]:
    """Normalize a ThinkAPI root URL and flag accidental /v1 or /v1beta suffixes."""
    cleaned = raw_url.strip().rstrip("/")
    warning: Optional[str] = None
    for suffix in ("/v1beta", "/v1"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].rstrip("/")
            warning = (
                f"Removed trailing '{suffix}' from API root. "
                f"ThinkAPI root URLs should not include '{suffix}' "
                "(only OpenAI-compatible SDK base_url needs '/v1')."
            )
            break
    return cleaned, warning


def mask_api_key(key: str) -> str:
    """Mask an API key for safe display in terminal logs."""
    key = key.strip()
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:6]}...{key[-4:]}"


def _extract_gateway_headers(raw_headers: Any) -> Dict[str, str]:
    extracted: Dict[str, str] = {}
    if raw_headers is None:
        return extracted
    for name in GATEWAY_HEADER_NAMES:
        val = raw_headers.get(name)
        if val is not None:
            extracted[name] = str(val)
    return extracted


class ThinkAPIClient:
    """Lightweight stdlib client supporting OpenAI, Anthropic, and Gemini protocols."""

    def __init__(self, api_root: str, api_key: str, timeout: float = 30.0) -> None:
        normalized, _ = normalize_api_root(api_root)
        self.api_root = normalized
        self.api_key = api_key.strip()
        self.timeout = timeout

    def _request(
        self,
        method: str,
        path: str,
        headers: Optional[Dict[str, str]] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> GatewayResponse:
        url = f"{self.api_root}{path}"
        req_headers = {"User-Agent": "thinkapi-cli/0.1.0"}
        if headers:
            req_headers.update(headers)

        body: Optional[bytes] = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")

        req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                raw_text = resp.read().decode("utf-8", errors="replace")
                gw_headers = _extract_gateway_headers(resp.headers)
                status = getattr(resp, "status", resp.getcode())
        except urllib.error.HTTPError as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            raw_text = exc.read().decode("utf-8", errors="replace")
            gw_headers = _extract_gateway_headers(exc.headers)
            status = exc.code

        try:
            data = json.loads(raw_text) if raw_text.strip() else None
        except json.JSONDecodeError:
            data = None

        return GatewayResponse(
            status=status,
            elapsed_ms=elapsed_ms,
            data=data,
            raw_text=raw_text,
            headers=gw_headers,
        )

    def get_usage(self) -> GatewayResponse:
        return self._request(
            "GET",
            "/v1/usage",
            headers={"Authorization": f"Bearer {self.api_key}"},
        )

    def list_models(self, gemini: bool = False) -> GatewayResponse:
        if gemini:
            return self._request(
                "GET",
                "/v1beta/models",
                headers={"x-goog-api-key": self.api_key},
            )
        return self._request(
            "GET",
            "/v1/models",
            headers={"Authorization": f"Bearer {self.api_key}"},
        )

    def ping(self, endpoint: str = "usage", count: int = 3) -> List[GatewayResponse]:
        results: List[GatewayResponse] = []
        for _ in range(max(1, count)):
            if endpoint == "models":
                results.append(self.list_models())
            else:
                results.append(self.get_usage())
        return results

    def chat(
        self,
        model: str,
        prompt: str,
        protocol: str = "openai",
        max_tokens: int = 256,
    ) -> GatewayResponse:
        proto = protocol.lower()
        if proto == "openai":
            return self._request(
                "POST",
                "/v1/responses",
                headers={"Authorization": f"Bearer {self.api_key}"},
                payload={
                    "model": model,
                    "input": prompt,
                    "max_output_tokens": max_tokens,
                },
            )
        if proto == "chat":
            return self._request(
                "POST",
                "/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                payload={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": max_tokens,
                },
            )
        if proto == "anthropic":
            return self._request(
                "POST",
                "/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                },
                payload={
                    "model": model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
        if proto == "gemini":
            encoded_model = urllib.parse.quote(model, safe="")
            return self._request(
                "POST",
                f"/v1beta/models/{encoded_model}:generateContent",
                headers={"x-goog-api-key": self.api_key},
                payload={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"maxOutputTokens": max_tokens},
                },
            )
        raise ValueError(
            f"Unsupported protocol '{protocol}'. Expected one of: openai, chat, anthropic, gemini."
        )


def extract_reply_text(data: Any, protocol: str) -> str:
    """Extract assistant reply text across OpenAI, Anthropic, and Gemini payloads."""
    if not isinstance(data, dict):
        return ""

    proto = protocol.lower()
    if proto == "openai":
        if isinstance(data.get("output_text"), str):
            return data["output_text"]
        parts: List[str] = []
        for item in data.get("output", []) or []:
            if isinstance(item, dict):
                for content in item.get("content", []) or []:
                    if isinstance(content, dict) and isinstance(content.get("text"), str):
                        parts.append(content["text"])
        return "".join(parts)

    if proto == "chat":
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            if isinstance(msg.get("content"), str):
                return msg["content"]
        return ""

    if proto == "anthropic":
        parts = []
        for block in data.get("content", []) or []:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts)

    if proto == "gemini":
        candidates = data.get("candidates") or []
        if candidates and isinstance(candidates[0], dict):
            content = candidates[0].get("content") or {}
            parts = [
                str(p.get("text", ""))
                for p in (content.get("parts") or [])
                if isinstance(p, dict) and "text" in p
            ]
            return "".join(parts)
        return ""

    return ""
