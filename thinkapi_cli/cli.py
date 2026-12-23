"""Command-line interface for ThinkAPI."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import __version__
from .client import (
    GatewayResponse,
    ThinkAPIClient,
    extract_reply_text,
    mask_api_key,
    normalize_api_root,
)


def _resolve_config(args: argparse.Namespace) -> tuple[str, str]:
    api_root = getattr(args, "api_root", None) or os.environ.get("THINKAPI_API_ROOT", "")
    api_key = getattr(args, "api_key", None) or os.environ.get("THINKAPI_API_KEY", "")
    if not api_root:
        raise SystemExit(
            "Error: THINKAPI_API_ROOT is not set. Pass --api-root or export THINKAPI_API_ROOT "
            "(copy from https://thinkapi.ai/app/keys)."
        )
    if not api_key:
        raise SystemExit(
            "Error: THINKAPI_API_KEY is not set. Pass --api-key or export THINKAPI_API_KEY."
        )
    normalized, warning = normalize_api_root(api_root)
    if warning:
        print(f"Warning: {warning}", file=sys.stderr)
    return normalized, api_key


def _print_gateway_meta(resp: GatewayResponse) -> None:
    parts = [f"HTTP {resp.status}", f"{resp.elapsed_ms:.0f} ms"]
    if resp.request_id:
        parts.append(f"X-Request-Id: {resp.request_id}")
    if "x-thinkapi-error-code" in resp.headers:
        parts.append(f"Error-Code: {resp.headers['x-thinkapi-error-code']}")
    if "x-should-retry" in resp.headers:
        parts.append(f"Should-Retry: {resp.headers['x-should-retry']}")
    print(" | ".join(parts), file=sys.stderr)


def _cmd_usage(args: argparse.Namespace) -> int:
    api_root, api_key = _resolve_config(args)
    client = ThinkAPIClient(api_root, api_key, timeout=args.timeout)
    resp = client.get_usage()
    if args.json:
        print(json.dumps({"status": resp.status, "elapsed_ms": round(resp.elapsed_ms, 2), "headers": resp.headers, "data": resp.data}, ensure_ascii=False, indent=2))
        return 0 if resp.ok else 1

    _print_gateway_meta(resp)
    if resp.data is not None:
        print(json.dumps(resp.data, ensure_ascii=False, indent=2))
    else:
        print(resp.raw_text)
    return 0 if resp.ok else 1


def _extract_model_ids(data: Any, gemini: bool) -> List[str]:
    if not isinstance(data, dict):
        return []
    if gemini:
        models = data.get("models") or []
        return [str(m.get("name", "")) for m in models if isinstance(m, dict) and m.get("name")]
    models = data.get("data") or []
    return [str(m.get("id", "")) for m in models if isinstance(m, dict) and m.get("id")]


def _cmd_models(args: argparse.Namespace) -> int:
    api_root, api_key = _resolve_config(args)
    client = ThinkAPIClient(api_root, api_key, timeout=args.timeout)
    resp = client.list_models(gemini=args.gemini)

    if args.json:
        print(json.dumps({"status": resp.status, "elapsed_ms": round(resp.elapsed_ms, 2), "headers": resp.headers, "data": resp.data}, ensure_ascii=False, indent=2))
        return 0 if resp.ok else 1

    _print_gateway_meta(resp)
    if not resp.ok:
        print(resp.raw_text, file=sys.stderr)
        return 1

    model_ids = _extract_model_ids(resp.data, gemini=args.gemini)
    if args.filter:
        needle = args.filter.lower()
        model_ids = [m for m in model_ids if needle in m.lower()]

    for mid in sorted(model_ids):
        print(mid)
    print(f"\nTotal: {len(model_ids)} model(s)", file=sys.stderr)
    return 0


def _cmd_ping(args: argparse.Namespace) -> int:
    api_root, api_key = _resolve_config(args)
    client = ThinkAPIClient(api_root, api_key, timeout=args.timeout)
    results = client.ping(endpoint=args.endpoint, count=args.count)
    latencies: List[float] = []
    ok_count = 0
    for idx, resp in enumerate(results, start=1):
        latencies.append(resp.elapsed_ms)
        if resp.ok:
            ok_count += 1
        req_id = f"  X-Request-Id={resp.request_id}" if resp.request_id else ""
        print(f"#{idx}  /{args.endpoint}  HTTP {resp.status}  {resp.elapsed_ms:.1f} ms{req_id}")

    if latencies:
        avg = sum(latencies) / len(latencies)
        print(
            f"\nSummary: {ok_count}/{len(results)} succeeded | "
            f"min={min(latencies):.1f} ms  avg={avg:.1f} ms  max={max(latencies):.1f} ms"
        )
    return 0 if ok_count == len(results) else 1


def _cmd_chat(args: argparse.Namespace) -> int:
    api_root, api_key = _resolve_config(args)
    client = ThinkAPIClient(api_root, api_key, timeout=args.timeout)
    prompt = " ".join(args.prompt)
    resp = client.chat(
        model=args.model,
        prompt=prompt,
        protocol=args.protocol,
        max_tokens=args.max_tokens,
    )

    if args.json:
        print(json.dumps({"status": resp.status, "elapsed_ms": round(resp.elapsed_ms, 2), "headers": resp.headers, "data": resp.data}, ensure_ascii=False, indent=2))
        return 0 if resp.ok else 1

    _print_gateway_meta(resp)
    if not resp.ok:
        print(resp.raw_text, file=sys.stderr)
        return 1

    reply = extract_reply_text(resp.data, args.protocol)
    print(reply if reply else resp.raw_text)
    return 0


def _inspect_claude_settings(path: Path) -> Dict[str, Any]:
    report: Dict[str, Any] = {"path": str(path), "exists": path.exists()}
    if not path.exists():
        return report
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
        env = parsed.get("env", {}) if isinstance(parsed, dict) else {}
        base_url = env.get("ANTHROPIC_BASE_URL")
        token = env.get("ANTHROPIC_AUTH_TOKEN")
        report["base_url"] = base_url
        report["token_masked"] = mask_api_key(str(token)) if token else None
        if isinstance(base_url, str):
            _, warn = normalize_api_root(base_url)
            if warn:
                report["warning"] = warn
    except Exception as exc:  # noqa: BLE001
        report["error"] = str(exc)
    return report


def _cmd_doctor(args: argparse.Namespace) -> int:
    raw_root = getattr(args, "api_root", None) or os.environ.get("THINKAPI_API_ROOT", "")
    raw_key = getattr(args, "api_key", None) or os.environ.get("THINKAPI_API_KEY", "")
    has_issue = False

    print("ThinkAPI Environment Doctor")
    print("=" * 36)
    if raw_root:
        normalized, warn = normalize_api_root(raw_root)
        print(f"[OK]   THINKAPI_API_ROOT = {normalized}")
        if warn:
            print(f"[WARN] {warn}")
            has_issue = True
    else:
        print("[MISS] THINKAPI_API_ROOT is not set (get it from https://thinkapi.ai/app/keys)")
        has_issue = True

    if raw_key:
        print(f"[OK]   THINKAPI_API_KEY  = {mask_api_key(raw_key)}")
    else:
        print("[MISS] THINKAPI_API_KEY is not set")
        has_issue = True

    claude_path = Path(args.claude_settings).expanduser()
    claude_info = _inspect_claude_settings(claude_path)
    if claude_info["exists"]:
        print(f"[INFO] Claude settings   = {claude_info['path']}")
        if claude_info.get("base_url"):
            print(f"       ANTHROPIC_BASE_URL   = {claude_info['base_url']}")
        if claude_info.get("token_masked"):
            print(f"       ANTHROPIC_AUTH_TOKEN = {claude_info['token_masked']}")
        if claude_info.get("warning"):
            print(f"[WARN] Claude settings: {claude_info['warning']}")
            has_issue = True
        if claude_info.get("error"):
            print(f"[ERR]  Could not parse Claude settings: {claude_info['error']}")
            has_issue = True
    else:
        print(f"[INFO] Claude settings   = not found ({claude_info['path']})")

    if raw_root and raw_key:
        client = ThinkAPIClient(raw_root, raw_key, timeout=args.timeout)
        try:
            usage_resp = client.get_usage()
            status_tag = "OK" if usage_resp.ok else "FAIL"
            if not usage_resp.ok:
                has_issue = True
            print(f"[{status_tag}]   GET /v1/usage  -> HTTP {usage_resp.status} ({usage_resp.elapsed_ms:.0f} ms)")
            models_resp = client.list_models()
            m_tag = "OK" if models_resp.ok else "FAIL"
            if not models_resp.ok:
                has_issue = True
            model_count = len(_extract_model_ids(models_resp.data, gemini=False)) if models_resp.ok else 0
            print(f"[{m_tag}]   GET /v1/models -> HTTP {models_resp.status} ({models_resp.elapsed_ms:.0f} ms, {model_count} models)")
        except urllib.error.URLError as exc:
            print(f"[FAIL] Network error: {exc.reason}")
            has_issue = True

    print("\nDocs: https://thinkapi.ai/zh/docs/troubleshooting | Status: https://thinkapi.ai/zh/status")
    return 1 if has_issue else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="thinkapi",
        description="Zero-dependency CLI for ThinkAPI & OpenAI/Anthropic/Gemini-compatible gateways.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--api-root", help="ThinkAPI root URL (or env THINKAPI_API_ROOT)")
    parser.add_argument("--api-key", help="ThinkAPI API key (or env THINKAPI_API_KEY)")
    parser.add_argument("--timeout", type=float, default=30.0, help="HTTP timeout in seconds (default: 30)")

    sub = parser.add_subparsers(dest="command", required=True)

    p_usage = sub.add_parser("usage", help="Check account balance & key spending cap (unbilled)")
    p_usage.add_argument("--json", action="store_true", help="Output structured JSON")
    p_usage.set_defaults(func=_cmd_usage)

    p_models = sub.add_parser("models", help="List available models for this key (unbilled)")
    p_models.add_argument("--filter", help="Case-insensitive substring filter")
    p_models.add_argument("--gemini", action="store_true", help="Query GET /v1beta/models with x-goog-api-key")
    p_models.add_argument("--json", action="store_true", help="Output structured JSON")
    p_models.set_defaults(func=_cmd_models)

    p_ping = sub.add_parser("ping", help="Measure latency to unbilled gateway endpoints")
    p_ping.add_argument("--count", type=int, default=3, help="Number of requests (default: 3)")
    p_ping.add_argument("--endpoint", choices=("usage", "models"), default="usage", help="Endpoint to probe")
    p_ping.set_defaults(func=_cmd_ping)

    p_chat = sub.add_parser("chat", help="Send a test prompt via OpenAI, Anthropic, or Gemini protocol")
    p_chat.add_argument("--model", required=True, help="Model ID from `thinkapi models`")
    p_chat.add_argument(
        "--protocol",
        choices=("openai", "chat", "anthropic", "gemini"),
        default="openai",
        help="Protocol: openai (/v1/responses), chat (/v1/chat/completions), anthropic (/v1/messages), gemini (/v1beta)",
    )
    p_chat.add_argument("--max-tokens", type=int, default=256, help="Max output tokens (default: 256)")
    p_chat.add_argument("--json", action="store_true", help="Output raw structured JSON")
    p_chat.add_argument("prompt", nargs="+", help="Prompt text")
    p_chat.set_defaults(func=_cmd_chat)

    p_doctor = sub.add_parser("doctor", help="Diagnose env vars, Claude Code settings, and gateway connectivity")
    p_doctor.add_argument(
        "--claude-settings",
        default="~/.claude/settings.json",
        help="Path to Claude Code settings.json (default: ~/.claude/settings.json)",
    )
    p_doctor.set_defaults(func=_cmd_doctor)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except urllib.error.URLError as exc:
        print(f"Network error: {exc.reason}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
