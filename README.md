<div align="center">

<img src="frontend/public/images/vassilflow-mark.svg" alt="" width="88" height="88" />

# VassilFlow

### Hand over the work. Keep the final say.

An open-source workspace where AI agents plan, build and check each other's work.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](backend/pyproject.toml)
[![Node.js](https://img.shields.io/badge/Node.js-22%2B-339933?logo=node.js&logoColor=white)](frontend/package.json)
[![LangGraph](https://img.shields.io/badge/Built%20on-LangGraph-1C3C3C)](https://github.com/langchain-ai/langgraph)

[Quick start](#quick-start) · [Features](#features) · [Architecture](#architecture) · [Documentation](#documentation) · [Contributing](#contributing)

<a href="docs/images/demo/vassilflow-demo.mp4">
  <img src="docs/images/demo/vassilflow-demo.gif" alt="A chat request becomes a proposal, a team of agents builds it in parts, and the finished app runs beside the chat" width="100%" />
</a>

<sub>Recorded in the real app, waiting time shortened. <a href="docs/images/demo/vassilflow-demo.mp4">Watch the full video</a>.</sub>

</div>

Brief VassilFlow the way you would brief a colleague. Agents turn the request
into a plan, build the parts side by side, review each other, and hand you a
result that you can open and try. You see every step and decide what is kept.

It runs on your own machine. Use it as an application, through its API, or as a
Python client.

## Features

### Brief a team

Say what you need in a chat. You get a proposal first, and the team starts when
you approve it. A lead splits the work, agents build the parts in parallel, and a
reviewer sends back what is not good enough. The outcome reaches your files after
you accept it.

![The work board with subtasks waiting, in progress and in review](docs/images/demo/work-board.png)

### Mix models in one team

Every agent has its own model, so one team can use several sources: GPT plans,
Claude builds and reviews, and a model on your own computer writes the tests.
The board shows who did each part and the tokens it used.
[Copy the configuration](backend/docs/CONFIGURATION.md#models-from-several-sources).

![A team whose agents use OpenAI, Anthropic and local models](docs/images/demo/team-models.png)

### Try it, point, and ask for changes

**Try it** runs the program next to the conversation. Point at a place on the
page, say what should change, and the agent fixes it. The side panel shows the
files, every step, and the exact lines that each request changed.

![The loan desk running beside the chat after an edit](docs/images/demo/try-it.png)

### What the agents work with

| Part | What it does |
| --- | --- |
| **Agents and teams** | Agents with their own instructions, skills and tools, grouped into teams with a lead and a reviewer. |
| **Skills and tools** | 22 bundled skills for research, data analysis, documents and design. Add your own, or connect MCP servers. |
| **Sub-agents** | The lead agent delegates parts of a long task and joins the results. |
| **Memory and context** | Long-term memory per user, session goals, and compaction for long conversations. |
| **Isolated workspaces** | Every chat has its own files. Run commands in local, container or cloud sandboxes. |
| **Improve a request** | Run a request several times, learn from the runs, and compare the best result with the plain one. Follows [Harness²](https://github.com/google-research/harness2) from Google Research. |
| **Schedules and channels** | Run tasks on a schedule, or talk to your agents from Slack, Telegram, Discord, Feishu, DingTalk and more. |
| **Control** | Tool approvals, token usage per run and per model, tracing, and an interface in English, Vietnamese and Chinese. |

> [!NOTE]
> The work board, **Try it**, **Improve a request**, schedules and approvals are off by
> default. [Turn on optional features](#turn-on-optional-features) shows how to
> enable them.

## Quick start

You need Python 3.12+, Node.js 22+, [pnpm](https://pnpm.io),
[uv](https://docs.astral.sh/uv/) and nginx for a local setup, or Docker. You also
need an API key for a model provider, or a local model with an OpenAI-compatible
API.

```bash
git clone https://github.com/linhlln1104/VassilFlow.git
cd VassilFlow
make setup          # interactive wizard: writes config.yaml and .env
```

Then choose one way to run it.

**Docker (recommended)**

```bash
make docker-init    # pull the sandbox image, once
make docker-start
```

**Local development**

```bash
make check          # verify the required tools
make install
make dev
```

Open <http://localhost:2026> and create the administrator account.

If something does not start, run `make doctor`: it reports missing settings and
placeholder API keys. [Running the Application](docs/guide/deployment.md) covers
production, upgrades and sizing.

<details>
<summary><b>Let a coding agent set it up</b></summary>

Give this to Claude Code, Codex, Cursor or another coding agent:

```text
Help me bootstrap this VassilFlow checkout for local development. Follow the setup flow in README.md, use Docker if available, and stop with the exact keys or config values I still need to fill.
```

[Install.md](Install.md) holds the same steps written for agents.

</details>

### Choose a model

VassilFlow works with OpenAI-compatible APIs and has dedicated support for
several providers; see [Configuration](docs/guide/configuration.md). Agent work
goes best with strong tool calling and a context of 100k tokens or more.

### Turn on optional features

Set these in `config.yaml` and restart the Gateway:

```yaml
work_board:
  enabled: true        # proposals, teams, reviews and the board
harness_search:
  enabled: true        # "Improve this request"
hitl_approval:
  enabled: true        # ask before risky tools run
```

**Try it** also needs a container image that you name yourself. See
[Running a program from a chat](backend/docs/CONFIGURATION.md#running-a-program-from-a-chat).

## Architecture

```mermaid
flowchart LR
    U["Browser"] --> N["Nginx :2026"]
    C["Slack, Telegram,<br/>Discord, Feishu…"] --> G
    N --> F["Frontend :3000<br/>Next.js"]
    N --> G["Gateway :8001<br/>FastAPI + agent runtime"]
    P["Python client<br/>Terminal UI"] --> H
    G --> H["Harness<br/>LangGraph"]
    H --> M["Model providers"]
    H --> S["Sandboxes"]
    H --> T["Skills, MCP tools,<br/>extensions"]
    H --> D[("SQLite or<br/>PostgreSQL")]
```

| Path | Content |
| --- | --- |
| `backend/packages/harness/` | The agent framework, package `vassilflow-harness` |
| `backend/packages/extension-api/` | The public contract for extensions |
| `backend/app/` | The Gateway API and the chat channels |
| `frontend/` | The web interface |
| `skills/public/` | The bundled skills |
| `examples/` | Installable extensions |
| `docker/`, `deploy/helm/` | Compose files and the Helm chart |

The [architecture overview](docs/ARCHITECTURE.md) explains how a run moves through
these parts.

## Build on it

- **Extensions** add tools, middleware, API routes and pages without changing the
  core. Browse the [published extensions](examples/README.md#published-extensions)
  or read the [extension contracts](backend/docs/EXTENSION_CONTRACTS.md).
- **The Python client** runs the same agents inside your own program, without the
  Gateway. See [API Access and Python Client](docs/guide/api-and-client.md).
- **`vassilflow-core`**, a small RAG and agent library, and the [RAG/agent template](templates/rag-agent/README.md)
  are a lighter start, with an offline demo. Read the
  [foundation guide](backend/docs/FOUNDATION.md) and the
  [hardening contracts](backend/docs/HARDENING.md).

## Documentation

**Start here**

| Topic | Guide |
| --- | --- |
| Models, providers, `config.yaml`, `VASSILFLOW_*` variables | [Configuration](docs/guide/configuration.md), [every option](backend/docs/CONFIGURATION.md) |
| Docker, local development, upgrades, production | [Running the Application](docs/guide/deployment.md), [Redis checkpoint history cache upgrade](docs/guide/deployment.md#redis-checkpoint-history-cache-upgrade) |
| Deployment risks, admin model, recommendations | [Security Notice](docs/guide/security.md) |
| Side panel, agents, token usage, chat archive | [Workspace UI](docs/guide/workspace.md) |

**Agents and work**

| Topic | Guide |
| --- | --- |
| Work items, teams, reviews and acceptance | [Work board](backend/docs/WORK_BOARD.md) |
| Improve a request with several runs | [Harness search](backend/docs/HARNESS_SEARCH.md) |
| Checks on the result of a run | [Run verification](backend/docs/RUN_VERIFICATION.md) |
| Delegation, child history, tool restrictions | [Sub-Agents](docs/guide/subagents.md), [Inspect one thread's child history](docs/guide/subagents.md#inspect-one-threads-child-history), [Tool restrictions](docs/guide/subagents.md#tool-restrictions) |
| Agents that coordinate as a team in one run | [Agent teams extension](examples/vassilflow-extension-agent-teams/README.md) |
| Goals, context compaction, task notes | [Context, Goals and Agent Decisions](docs/guide/context.md) |
| Long-term memory | [Long-Term Memory](docs/guide/memory.md), [OpenViking](docs/OPENVIKING.md) |
| Projects, instructions, document shelf | [Projects](docs/guide/projects.md) |
| Scheduled tasks | [Scheduled Tasks](docs/guide/scheduled-tasks.md) |

**Tools and integrations**

| Topic | Guide |
| --- | --- |
| Skills, built-in tools, tool approvals, Claude Code | [Skills & Tools](docs/guide/skills-and-tools.md) |
| MCP servers and image results | [MCP Server](docs/guide/mcp.md), [Image results](backend/docs/MCP_SERVER.md#image-results-and-model-capabilities) |
| Extensions | [Extension directory](examples/README.md#published-extensions), [Extension contracts](backend/docs/EXTENSION_CONTRACTS.md) |
| File tools, isolated shells, uploads and outputs | [Sandbox](docs/guide/sandbox.md), [boxd](backend/packages/harness/vassilflow/community/boxd_sandbox/README.md), [veFaaS](backend/packages/harness/vassilflow/community/vefaas_sandbox/README.md) |
| Web search options | [DeepSeek](backend/docs/CONFIGURATION.md#deepseek-web-search), [DuckDuckGo filters](backend/docs/CONFIGURATION.md#duckduckgo-source-filters) |
| Browser control | [Agentic Browser Control](docs/guide/browser-control.md) |
| Private knowledge (RAGFlow) | [Private Knowledge Retrieval](docs/guide/knowledge-retrieval.md) |
| Slack, Telegram, Discord, Feishu, DingTalk and others | [IM Channels](docs/guide/im-channels.md) |
| GitHub webhooks | [GitHub Event-Driven Agents](backend/docs/GITHUB_AGENTS.md) |
| Attachments and Office previews | [File Previews](docs/guide/file-previews.md) |

**Development and operations**

| Topic | Guide |
| --- | --- |
| How the services fit together | [Architecture](docs/ARCHITECTURE.md), [Backend](backend/README.md) |
| Access tokens, streaming API, Python client | [API Access and Python Client](docs/guide/api-and-client.md) |
| Terminal interface | [Terminal Workbench](docs/guide/tui.md) |
| LangSmith, Langfuse, Monocle, trace IDs | [Tracing and Observability](docs/guide/observability.md) |
| Shared conversations | [Conversation Sharing](docs/guide/sharing.md) |
| Releases | [Changelog](CHANGELOG.md) |

## Security

VassilFlow can run commands and change files. It is made for a trusted local
environment: services listen on your machine by default, and a Gateway
administrator can run code on the host. Read the
[Security Notice](docs/guide/security.md) before you deploy it, and
[SECURITY.md](SECURITY.md) to report a vulnerability.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) covers setup, tests and the workflow. New features usually start as an
extension: open an
[extension proposal](https://github.com/linhlln1104/VassilFlow/issues/new?template=extension-proposal.yml)
first.

## License

VassilFlow is available under the [MIT License](LICENSE). Bundled components keep
their own notices next to their code.

## Acknowledgments

VassilFlow stands on
[LangGraph](https://github.com/langchain-ai/langgraph),
[LangChain](https://github.com/langchain-ai/langchain) and the ideas of
[Harness²](https://github.com/google-research/harness2).
