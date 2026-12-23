# thinkapi-cli

> **零依赖 Python 命令行工具** —— 面向 **[ThinkAPI](https://thinkapi.ai/zh)** 及兼容 OpenAI / Anthropic / Gemini 协议的 AI 大模型 API 中转站：一键查余额、列可用模型、测延迟、多协议连通性测试与本地环境体检。

<p>
  <a href="https://thinkapi.ai/auth/register"><img src="https://img.shields.io/badge/ThinkAPI-%E7%AB%8B%E5%8D%B3%E6%B3%A8%E5%86%8C-315cf5?style=flat-square" alt="ThinkAPI" /></a>
  <a href="https://thinkapi.ai/zh/docs"><img src="https://img.shields.io/badge/Docs-%E6%8E%A5%E5%85%A5%E6%96%87%E6%A1%A3-1e293b?style=flat-square" alt="Docs" /></a>
  <a href="https://thinkapi.ai/zh/status"><img src="https://img.shields.io/badge/Status-24h%20%E5%AE%9E%E6%97%B6%E7%8A%B6%E6%80%81-10b981?style=flat-square" alt="Status" /></a>
  <img src="https://img.shields.io/badge/Python-3.9%2B%20(%E9%9B%B6%E4%BE%9D%E8%B5%96)-0ea5e9?style=flat-square" alt="Python 3.9+" />
  <img src="https://img.shields.io/badge/License-MIT-64748b?style=flat-square" alt="MIT License" />
</p>

**简体中文** · [English](./README.en.md) · [ThinkAPI 主页](https://github.com/thinkapi-ai) · [Claude Code / Codex 接入工具](https://github.com/thinkapi-ai/claude-code-codex-setup) · [多语言 SDK 示例](https://github.com/thinkapi-ai/ai-api-sdk-examples)

---

## 核心功能

- **`thinkapi usage`** — 调用免费接口 `GET /v1/usage`，秒查账户余额与当前 Key 消费上限（不计费）。
- **`thinkapi models`** — 调用免费接口 `GET /v1/models`（或 `--gemini` 调用 `/v1beta/models`），支持 `--filter` 按关键词筛选模型。
- **`thinkapi ping`** — 多次探测中转网关响应延迟（min / avg / max ms）并输出每次请求的 `X-Request-Id`。
- **`thinkapi chat`** — 一条命令验证四大协议：`openai`（`/v1/responses`）、`chat`（`/v1/chat/completions`）、`anthropic`（`/v1/messages`）、`gemini`（`/v1beta/models/{model}:generateContent`），自动打印 `X-Request-Id` 与错误码，方便排错。
- **`thinkapi doctor`** — 全面体检环境变量、Base URL 是否误带 `/v1`、`~/.claude/settings.json`（自动脱敏密钥）及中转接口连通性。

---

## 安装与使用

仅依赖 Python 3.9+ 标准库，无需安装任何第三方包：

```bash
git clone https://github.com/thinkapi-ai/thinkapi-cli.git
cd thinkapi-cli

# 方式一：本地可编辑安装（获得 `thinkapi` 命令）
pip install -e .

# 方式二：零安装直接运行
python3 -m thinkapi_cli --help
```

### 配置环境变量

在 [ThinkAPI 工作台 → API 密钥](https://thinkapi.ai/app/keys) 复制你的专属 **API 连接地址** 与密钥：

```bash
export THINKAPI_API_ROOT="<你的-thinkapi-根地址>"
export THINKAPI_API_KEY="sk-ThinkAPI_xxxxxxxx"
```

### 常用命令示例

```bash
# 1. 一键环境体检（检查环境变量、Claude Code 配置与接口连通性）
thinkapi doctor

# 2. 查询账户余额与密钥额度（免费不计费）
thinkapi usage

# 3. 列出并筛选可用模型（免费不计费）
thinkapi models --filter claude
thinkapi models --gemini

# 4. 测试中转延迟（默认探测 3 次）
thinkapi ping --count 5

# 5. 验证四种接口协议
thinkapi chat --model <model-id> --protocol openai "19 + 23 等于多少？"
thinkapi chat --model <model-id> --protocol chat "Hello!"
thinkapi chat --model <model-id> --protocol anthropic "Hello Claude!"
thinkapi chat --model <model-id> --protocol gemini "Hello Gemini!"
```

---

## 运行单元测试

```bash
python3 -m unittest discover -s tests -v
```

---

## 相关资源

- **公开模型目录与价格（免登录）**：[thinkapi.ai/zh/pricing](https://thinkapi.ai/zh/pricing) · [注册与获取密钥](https://thinkapi.ai/auth/register)
- **接口、客户端与排障文档**：[Endpoints](https://thinkapi.ai/zh/docs/endpoints) · [客户端接入指南](https://thinkapi.ai/zh/guides) · [Claude Code 401/403/404/429 排障](https://thinkapi.ai/zh/guides/claude-code-429-401-troubleshooting) · [Troubleshooting](https://thinkapi.ai/zh/docs/troubleshooting)
- **实时状态与 AI 机读索引**：[24h 服务状态](https://thinkapi.ai/zh/status) · [邀请返利与合作计划](https://thinkapi.ai/zh/partners) · [`llms.txt`](https://thinkapi.ai/llms.txt)
- **社区与支持**：邮箱 `support@thinkapi.ai` · QQ 群 `1121735697` · 微信 `_OnlyAppleCanDo`
