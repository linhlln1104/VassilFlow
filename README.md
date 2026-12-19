# VassilFlow

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](backend/pyproject.toml)
[![Node.js](https://img.shields.io/badge/Node.js-22%2B-339933?logo=node.js&logoColor=white)](Makefile)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

VassilFlow is an open-source **super agent harness** that orchestrates **sub-agents**, **memory**, and **sandboxes** to do almost anything — powered by **extensible skills**.

> [!NOTE]
> Runtime configuration uses `VASSILFLOW_*` environment variables, `.vassilflow` state directories, and `vassilflow.db` by default.

---

## One-Line Agent Setup

If you use Claude Code, Codex, Cursor, Windsurf, or another coding agent, you can hand it the setup instructions in one sentence:

```text
Help me bootstrap this VassilFlow checkout for local development. Follow the setup flow in README.md, use Docker if available, and stop with the exact keys or config values I still need to fill.
```

That prompt is intended for coding agents. It tells the agent to clone the repo if needed, choose Docker when available, and stop with the exact next command plus any missing config the user still needs to provide.

## Quick Start

```bash
git clone https://github.com/linhlln1104/VassilFlow.git
cd VassilFlow
make setup          # interactive wizard: writes config.yaml and .env (about 2 minutes)
```

Then start VassilFlow with Docker (recommended) or run it locally:

```bash
# Docker
make docker-init    # pull the sandbox image (once, or when the image updates)
make docker-start   # start services
```

```bash
# Local development
make check          # verifies Node.js 22+, pnpm, uv, nginx
make install
make dev
```

The local commands use the pnpm version pinned in `frontend/package.json`. If a
different global pnpm is on `PATH`, they use Corepack when available; otherwise
they report the version mismatch before installing frontend dependencies.

Run `make doctor` after setting model credentials. It reports obvious placeholder
API keys as incomplete configuration; replace them with real keys before testing
model calls.

Open http://localhost:2026.

- All configuration options, providers and manual setup: [Configuration](docs/guide/configuration.md)
- Docker details, sizing, upgrades, startup modes and production deployment: [Running the Application](docs/guide/deployment.md)
- Upgrading a custom Redis checkpoint cache prefix: [Redis checkpoint history cache upgrade](docs/guide/deployment.md#redis-checkpoint-history-cache-upgrade)
- Running on a server or exposing it beyond localhost: read the [Security Notice](docs/guide/security.md) first

## VassilFlow as a Super Agent Harness

VassilFlow is built as a super agent harness: a runtime that gives long-horizon agents the infrastructure to actually get work done. It combines sub-agents, memory, sandbox-aware execution, skills, file operations, model routing, streaming, tracing, and user-scoped runtime state.

The goal is to make VassilFlow useful as both an application and a programmable foundation. You can run it as a full web product, drive it through the Gateway API, or embed the Python client in your own agent systems without depending on another product's names or runtime paths.

VassilFlow 2.0 is batteries included and extensible. Built on LangGraph and LangChain, it ships with the pieces an agent needs out of the box: a filesystem, memory, skills, sandbox-aware execution, and the ability to plan and spawn sub-agents for complex, multi-step tasks.

Use it as-is. Or tear it apart and make it yours.

## Reusable RAG and Agent Foundation

Read the [foundation and domain adaptation guide](backend/docs/FOUNDATION.md)
for the source structure, shared responsibilities and a complete HR policy RAG example.

For smaller projects across different domains, start with
[`vassilflow-core`](backend/packages/core/README.md) and copy the
[RAG/agent project template](templates/rag-agent/README.md). The independent
`vassilflow_core` Python namespace provides agent composition, bounded subagent
delegation and cited RAG with an explicitly supplied model and retriever.
OpenAI and Anthropic providers are optional extras; domain prompts, tools, data
and application interfaces remain in each project.

The template includes a persistent SQLite FTS5 **lexical** retriever and an
offline demo that exercises ingestion, RAG and delegation without model keys.
It can be installed from a built core wheel; publication to a package index is
not required. See the linked guides for installation and domain customization.

The full application below remains available with its existing dependencies.
Gateway, UI, channels, memory and sandbox features remain in the full stack.
Maintainers can validate a wheel and copied template outside the checkout with
[`scripts/check_core_distribution.py`](scripts/check_core_distribution.py),
using a disposable environment containing only `vassilflow-core[test]` and its
dependencies. The check installs the template into that environment.

See [hardening contracts](backend/docs/HARDENING.md) for delegation deadlines,
citations, application consistency, authentication and client-cache behavior.

## Reusable Agent Extensions

VassilFlow ships the general agent runtime and personal Agent support, with no
built-in product Agents. Reuse the model, tools, skills, middleware, memory,
sandbox, and streaming components when building a specialized agent.

Server-owned capability adapters, Action provenance, thread lifecycle events,
and operational repository contracts remain available for domain extensions.
A product can register its own tools and workflows without adding domain logic
to the generic runtime. See the [architecture guide](backend/docs/EXTENSION_CONTRACTS.md).

## Guides

Each guide is the full reference for its topic. Open the one you need.

| Topic | Guide |
| --- | --- |
| Models, providers, `config.yaml`, environment variables | [Configuration](docs/guide/configuration.md) |
| DeepSeek web search, thinking mode and citation excerpts | [DeepSeek Web Search](backend/docs/CONFIGURATION.md#deepseek-web-search) |
| DDG web search source filters | [DuckDuckGo source filters](backend/docs/CONFIGURATION.md#duckduckgo-source-filters) |
| Docker, local development, upgrades, production deployment | [Running the Application](docs/guide/deployment.md) |
| Workspace file tools, isolated shell providers, uploads and outputs | [Sandbox](docs/guide/sandbox.md) |
| boxd machines, bounded output copies and cleanup retries | [boxd sandbox provider](backend/packages/harness/vassilflow/community/boxd_sandbox/README.md) |
| BytePlus veFaaS cloud sandboxes, SigV4 control plane and optional TOS mounts | [veFaaS sandbox provider](backend/packages/harness/vassilflow/community/vefaas_sandbox/README.md) |
| Skills, built-in tools, script workflows, Claude Code integration | [Skills & Tools](docs/guide/skills-and-tools.md) |
| MCP servers and model-specific image handling | [MCP Server](docs/guide/mcp.md), [Image results](backend/docs/MCP_SERVER.md#image-results-and-model-capabilities) |
| Sub-agents, task delegation and optional SQLite checkpoint history | [Sub-Agents](docs/guide/subagents.md), [Inspect one thread's child history](docs/guide/subagents.md#inspect-one-threads-child-history), [Tool restrictions](docs/guide/subagents.md#tool-restrictions) |
| Published extensions and installation | [Extension directory](examples/README.md#published-extensions) |
| Agent teams, SQLite/PostgreSQL persistence and shutdown behavior | [Agent teams extension](examples/vassilflow-extension-agent-teams/README.md) |
| Long-term memory | [Long-Term Memory](docs/guide/memory.md) |
| OpenViking memory backend and OpenViking SuperAgent runtime | [OpenViking Integration](docs/OPENVIKING.md) |
| Session goals, context compaction, todo counters, task notes, evidence-based decisions | [Context, Goals and Agent Decisions](docs/guide/context.md) |
| Private knowledge retrieval (RAGFlow) | [Private Knowledge Retrieval](docs/guide/knowledge-retrieval.md) |
| Agentic browser control | [Agentic Browser Control](docs/guide/browser-control.md) |
| Projects, instructions, document shelf | [Projects](docs/guide/projects.md) |
| Scheduled tasks | [Scheduled Tasks](docs/guide/scheduled-tasks.md) |
| Feishu, Slack, Telegram, Discord, DingTalk and other IM channels | [IM Channels](docs/guide/im-channels.md) |
| GitHub webhooks and tool setup | [GitHub Event-Driven Agents](backend/docs/GITHUB_AGENTS.md) |
| File attachments, downloads and Office previews | [File Previews](docs/guide/file-previews.md) |
| Token usage dashboard, workspace, chat archive | [Workspace UI](docs/guide/workspace.md) |
| Terminal workbench | [Terminal Workbench (TUI)](docs/guide/tui.md) |
| Personal access tokens, stream actions, embedded Python client | [API Access and Python Client](docs/guide/api-and-client.md) |
| Trace correlation, LangSmith, Langfuse, Monocle | [Tracing and Observability](docs/guide/observability.md) |
| Deployment risks, admin model, security recommendations | [Security Notice](docs/guide/security.md) |

Memory extraction uses one worker at a time. Updates received during extraction
are coalesced into a follow-up batch using the latest debounce deadline; an
explicit flush makes that batch immediate. Pending extraction remains in memory
and is not durable across process shutdown.

## Recommended Models

VassilFlow is model-agnostic — it works with any LLM that implements the OpenAI-compatible API. That said, it performs best with models that support:

- **Long context windows** (100k+ tokens) for deep research and multi-step tasks
- **Reasoning capabilities** for adaptive planning and complex decomposition
- **Multimodal inputs** for image understanding and video comprehension
- **Strong tool-use** for reliable function calling and structured outputs

## More Documentation

- [Install.md](Install.md) - Setup instructions written for coding agents
- [Configuration Reference](backend/docs/CONFIGURATION.md) - Every `config.yaml` option
- [Backend Architecture](backend/README.md) - Backend architecture and API reference
- [Conversation Sharing](docs/guide/sharing.md) - Expiring snapshots, file links and previews, and workspace copies
- [Architecture Overview](docs/ARCHITECTURE.md) - How the services fit together
- [Contributing Guide](CONTRIBUTING.md) - Development environment, workflow and tests
- [Changelog](CHANGELOG.md) - Release notes

## ⚠️ Security Notice

VassilFlow can execute commands and read and write files. It is designed to run in a local trusted environment, and a Gateway admin account is equivalent to code execution on the host. Before you deploy it on a server or expose it to a network, read the full [Security Notice](docs/guide/security.md) and [SECURITY.md](SECURITY.md).

Runtime tool approval is disabled by default. The Gateway warns at startup when it is disabled. See [Skills & Tools](docs/guide/skills-and-tools.md) for configuration.

## Contributing

We welcome contributions! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, workflow, and guidelines.

## License

This project is open source and available under the [MIT License](LICENSE).

## Acknowledgments

VassilFlow builds on the broader open-source community. We are grateful to the projects and contributors whose efforts make this harness possible.

We would like to extend our sincere appreciation to the following projects:

- **[LangChain](https://github.com/langchain-ai/langchain)**: Their exceptional framework powers our LLM interactions and chains, enabling seamless integration and functionality.
- **[LangGraph](https://github.com/langchain-ai/langgraph)**: Their innovative approach to multi-agent orchestration has been instrumental in enabling VassilFlow's sophisticated workflows.

These projects exemplify the transformative power of open-source collaboration, and we are proud to build upon their foundations.
