# thinkapi-cli

> **Zero-dependency Python CLI** for **[ThinkAPI](https://thinkapi.ai/en)** and OpenAI / Anthropic / Gemini-compatible AI API gateways: check balance, list models, benchmark latency, test all protocols, and diagnose local config in seconds.

[简体中文](./README.md) · **English** · [ThinkAPI Profile](https://github.com/thinkapi-ai) · [Client Setup Toolkit](https://github.com/thinkapi-ai/claude-code-codex-setup) · [Multi-Language SDK Examples](https://github.com/thinkapi-ai/ai-api-sdk-examples)

---

## Features

- `thinkapi usage` — Query `GET /v1/usage` (unbilled) to check account balance and key spending cap.
- `thinkapi models` — List accessible models from `GET /v1/models` (or `--gemini` for `/v1beta/models`) with `--filter`.
- `thinkapi ping` — Measure min/avg/max latency to unbilled gateway endpoints with `X-Request-Id` output.
- `thinkapi chat` — Test `openai` (`/v1/responses`), `chat` (`/v1/chat/completions`), `anthropic` (`/v1/messages`), or `gemini` (`/v1beta/models/{model}:generateContent`).
- `thinkapi doctor` — Inspect env vars, flag accidental `/v1` suffixes, inspect `~/.claude/settings.json` (keys masked), and verify live connectivity.

## Quick Start

```bash
git clone https://github.com/thinkapi-ai/thinkapi-cli.git
cd thinkapi-cli
pip install -e .   # or run directly: python3 -m thinkapi_cli --help

export THINKAPI_API_ROOT="<your-thinkapi-root-url>"
export THINKAPI_API_KEY="sk-ThinkAPI_xxxxxxxx"

thinkapi doctor
thinkapi usage
thinkapi models --filter claude
thinkapi ping --count 5
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Links

- Public Models & Pricing: [thinkapi.ai/en/pricing](https://thinkapi.ai/en/pricing) · Register: [thinkapi.ai/auth/register](https://thinkapi.ai/auth/register)
- Docs & Troubleshooting: [API Docs](https://thinkapi.ai/en/docs) · [Client Guides](https://thinkapi.ai/en/guides) · [Claude Code 401/403/404/429 Checklist](https://thinkapi.ai/en/guides/claude-code-429-401-troubleshooting)
- Status, Partners & GEO: [24h Status](https://thinkapi.ai/en/status) · [Partners](https://thinkapi.ai/en/partners) · [`llms.txt`](https://thinkapi.ai/llms.txt)
