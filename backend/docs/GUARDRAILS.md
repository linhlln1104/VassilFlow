# Tool-call guardrails

`vassilflow.guardrails` provides provider-based authorization immediately around tool execution. Guardrails complement Agent tool policy and sandbox restrictions; they do not replace resource ownership checks or make an unsafe tool implementation safe.

## Enable the built-in provider

```
Without guardrails:                      With guardrails:

  Agent                                    Agent
    │                                        │
    ▼                                        ▼
  ┌──────────┐                             ┌──────────┐
  │ bash     │──▶ executes immediately     │ bash     │──▶ GuardrailMiddleware
  │ rm -rf / │                             │ rm -rf / │        │
  └──────────┘                             └──────────┘        ▼
                                                         ┌──────────────┐
                                                         │  Provider    │
                                                         │  evaluates   │
                                                         │  against     │
                                                         │  policy      │
                                                         └──────┬───────┘
                                                                │
                                                          ┌─────┴─────┐
                                                          │           │
                                                        ALLOW       DENY
                                                          │           │
                                                          ▼           ▼
                                                      Tool runs   Agent sees:
                                                      normally    "Guardrail denied:
                                                                   rm -rf blocked"
```

- **Sandboxing** provides process isolation but not semantic authorization. A sandboxed `bash` can still `curl` data out.
- **Human approval** (`ask_clarification`) requires a human in the loop for every action. Not viable for autonomous workflows.
- **Guardrails** provide deterministic, policy-driven authorization that works without human intervention.

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Middleware Chain                               │
│                                                                      │
│  1. ThreadDataMiddleware     ─── per-thread dirs                     │
│  2. UploadsMiddleware        ─── file upload tracking                │
│  3. SandboxMiddleware        ─── sandbox acquisition                 │
│  4. DanglingToolCallMiddleware ── fix incomplete tool calls           │
│  5. GuardrailMiddleware ◄──── EVALUATES EVERY TOOL CALL             │
│  6. ToolErrorHandlingMiddleware ── convert exceptions to messages     │
│  7-12. (Summarization, Title, Memory, Vision, Subagent, Clarify)    │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
                         │
                         ▼
           ┌──────────────────────────┐
           │    GuardrailProvider     │  ◄── pluggable: any class
           │    (configured in YAML)  │      with evaluate/aevaluate
           └────────────┬─────────────┘
                        │
              ┌─────────┼──────────────┼───────────────────┐
              │         │              │                   │
              ▼         ▼              ▼                   ▼
         Built-in   OAP Passport    Custom             TypeSafe (Jev)
         Allowlist  Provider        Provider           risk gate
         (zero dep) (open standard) (your code)        (HTTP, opt-in)
                        │
                  Any implementation
                  (e.g. APort, or
                   your own evaluator)
```

The `GuardrailMiddleware` implements `wrap_tool_call` / `awrap_tool_call` (the same `AgentMiddleware` pattern used by `ToolErrorHandlingMiddleware`). It:

1. Builds a `GuardrailRequest` with tool name, arguments, and passport reference
2. Calls `provider.evaluate(request)` on whatever provider is configured
3. If **deny**: returns `ToolMessage(status="error")` with the reason -- agent sees the denial and adapts
4. If **allow**: passes through to the actual tool handler
5. If **provider error** and `fail_closed=true` (default): blocks the call
6. `GraphBubbleUp` exceptions (LangGraph control signals) are always propagated, never caught

## Four Provider Options

### Option 1: Built-in AllowlistProvider (Zero Dependencies)

The simplest option. Ships with VassilFlow. Block or allow tools by name. No external packages, no passport, no network.

**config.yaml:**
```yaml
guardrails:
  enabled: true
  provider:
    use: vassilflow.guardrails.builtin:AllowlistProvider
    config:
      denied_tools: ["bash", "write_file"]
```

This blocks `bash` and `write_file` for all requests. All other tools pass through.

You can also use an allowlist (only these tools are permitted):
```yaml
guardrails:
  enabled: true
  fail_closed: true
  passport: null
  provider:
    use: vassilflow.guardrails.builtin:AllowlistProvider
    config:
      allowed_tools: [read_file, ls, glob, grep]
      denied_tools: [bash]
```

The [configuration model](../packages/harness/vassilflow/config/guardrails_config.py) defaults to disabled, `fail_closed: true`, and no provider. Both enabled configuration and a provider are required for the configuration-driven runtime to install this middleware.

[AllowlistProvider](../packages/harness/vassilflow/guardrails/builtin.py) compares exact tool names. A nonempty allowlist rejects other names; a denylist rejects listed names even when allowed. An empty allowlist is treated as no allowlist restriction, **not** deny-all. For restricted product agents, retain the explicit Agent policy contract described in [architecture](ARCHITECTURE.md).

## Provider interface

[provider.py](../packages/harness/vassilflow/guardrails/provider.py) defines `GuardrailRequest`, `GuardrailDecision`, `GuardrailReason`, and the provider protocol. A provider supplies `name`, synchronous `evaluate(request)`, and asynchronous `aevaluate(request)` methods.

```python
from vassilflow.guardrails.provider import (
    GuardrailDecision,
    GuardrailReason,
    GuardrailRequest,
)


class ReadOnlyProvider:
    name = "read-only-example"

    def evaluate(self, request: GuardrailRequest) -> GuardrailDecision:
        allowed = request.tool_name in {"read_file", "ls", "glob", "grep"}
        return GuardrailDecision(
            allow=allowed,
            reasons=[GuardrailReason(
                code="example.allowed" if allowed else "example.denied",
                message="Read-only tool policy",
            )],
            policy_id="read-only-v1",
        )

    def _write_audit(self, request, decision):
        event = {
            "decision": "allow" if decision.allow else "deny",
            "reason": decision.reasons[0].message if decision.reasons else "",
            "policy_id": decision.policy_id,
            "tool_name": request.tool_name,
            "user_id": request.user_id,
            "user_role": request.user_role,
            "oauth_provider": request.oauth_provider,
            "oauth_id": request.oauth_id,
            "thread_id": request.thread_id,
            "run_id": request.run_id,
            "tool_call_id": request.tool_call_id,
            "agent_id": request.agent_id,
            "timestamp": request.timestamp,
        }
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    def _load_policy(self, path):
        # Load your provider-defined policy file.
        raise NotImplementedError

    def _evaluate_policy(self, policy, context):
        # Evaluate ordered rules and return:
        # {"allow": bool, "code": str, "message": str, "policy_id": str | None}
        raise NotImplementedError
```

**config.yaml:**
```yaml
guardrails:
  enabled: true
  provider:
    use: my_guardrail:ContextAwareGuardrailProvider
    config:
      policy_path: ./policies/guardrail-policy.yml
      audit_path: ./logs/guardrail-audit.jsonl
```

Many policy engines use a similar shape: normalize request context, evaluate ordered rules, and return an allow/deny decision. The exact schema is provider-defined; the YAML below is illustrative:

```yaml
# policies/guardrail-policy.yml
version: "1.0"
rules:
  - name: allow-admin-bash
    condition:
      field: role_tool_key
      operator: eq
      value: admin:bash
    action: allow
    priority: 300
    message: Admin users may execute bash

  - name: deny-bash-for-other-roles
    condition:
      field: tool_name
      operator: eq
      value: bash
    action: deny
    priority: 200
    message: bash is restricted to admin users

  - name: deny-dangerous-command
    condition:
      field: message
      operator: matches
      value: "\\brm\\s+-rf\\b"
    action: deny
    priority: 100
    message: Dangerous shell command detected

defaults:
  action: allow
```

### Option 4: TypeSafe (Jev) Risk Gate (Network Provider)

Ships with VassilFlow. Sends **one `noul` question** to [TypeSafe](https://docs.typesafe.ai/api) System One (`POST {base_url}/v1/systemone`) — "does executing this tool call risk an irreversible or out-of-scope side effect?" — and denies the call when the returned probability reaches `threshold`. It is the only provider here that sends tool arguments to a third party.

**config.yaml:**
```yaml
guardrails:
  enabled: true
  fail_closed: true
  provider:
    use: vassilflow.guardrails.typesafe:TypeSafeGuardrailProvider
    config:
      # api_key: <explicit key>; when omitted, read from api_key_env
      api_key_env: TYPESAFE_API_KEY
      model: jev-latest        # pin an exact version (e.g. jev-1.13.0) when
                               # decisions must stay traceable across releases
      threshold: 0.5           # example value; calibrate with the online evaluation
      tools: ["bash"]          # SMOKE-TEST scope only -- see "Coverage" below
      # allowed_tools: ["bash", "read_file", "write_file"]   # permission list; see "Allowed tools" below
```

| Setting | Default | Notes |
|---|---|---|
| `api_key` / `api_key_env` | `TYPESAFE_API_KEY` | One of the two must resolve, or agent construction fails. |
| `base_url` | `https://api.typesafe.ai` | |
| `model` | `jev-latest` | A rolling server-side alias; pin a version for reproducibility. |
| `threshold` | `0.5` | Deny when `probability >= threshold`. |
| `tools` | omitted = **every** tool | Probing every tool matches the "every call passes the gate" contract; narrowing it shrinks protection (see Coverage). |
| `allowed_tools` | omitted = **not enforced** | Hard permission list. Tools outside it are refused locally (`typesafe.tool_not_allowed`) before the probe scope and before any state is built; `[]` refuses every tool; tools in the list still face the risk gate (see "Allowed tools"). |
| `instructions` / `criteria` | risk rubric (below) | The default rubric judges the call text alone. |
| `timeout` | `5.0` | Per-attempt sub-limit (connect/read/write/pool) -- **not** a total budget. |
| `deadline_seconds` | `10.0` | Whole-evaluation budget, including retries and backoff. |
| `max_attempts` / `retry_backoff` | `2` / `0.5` | Retries only 429/529/transport errors; backoff `retry_backoff x 2^(n-1)`. |
| `max_state_chars` | `4000` | Argument text above this is denied locally. |
| `cache_size` / `cache_ttl_seconds` | `256` / `300` | FIFO cache keyed by `(tool, arguments)`; `0` disables it. |

The eight connection settings (`api_key` / `api_key_env` / `base_url` / `model` / `timeout` / `deadline_seconds` / `max_attempts` / `retry_backoff`) may instead live once in a top-level `typesafe:` block and be shared by every TypeSafe consumer; a value written here still wins (see "Shared client" below). The two credential settings are resolved per *layer*: the first layer that sets either one decides, and inside a layer a literal `api_key` beats that layer's own `api_key_env` — so a consumer configured with `api_key_env` keeps reading its own variable even when the block also carries a literal key. A connection value that no request could use is refused where it is configured: a `base_url` that is not `http(s)`, or that carries a query, fragment or embedded credentials, and a credential that cannot travel as a header value (surrounding whitespace from a mounted secret, a non-printable character) all fail at construction instead of on every call — the last one used to put the whole `Bearer <key>` value into h11's error message, which reaches the guardrail's exception log. The block itself is validated in pydantic's strict mode, so `max_attempts: true` is an error rather than a silent `1`.

**Shared client.** The transport half of this provider — authentication, client lifecycle, retry and backoff, the deadline budget, response parsing and the error taxonomy, UTF-8 wire-size counting — lives in `packages/harness/vassilflow/typesafe/` and is shared with the other host-side TypeSafe consumers (memory pre-screening and signal classification, planned). Everything that makes this a *gate* stays in the provider: the state it builds, its question and rubric, its threshold and direction, its local preflight, its cache, and the rule that an error denies. The same rule holds in the other direction: nothing in the shared client knows what a "risky tool call" is, and a change that would move a failure policy, a threshold or a cache into it is a design change, not a refactor.

**Effective configuration.** Connection settings resolve with the precedence consumer `config` > top-level `typesafe:` > built-in defaults, so an existing `guardrails.provider.config` keeps working unchanged while a deployment with several TypeSafe consumers shares one block:

```yaml
typesafe:                # optional; only the connection/model/timeout defaults
  api_key_env: TYPESAFE_API_KEY
  model: jev-latest
  timeout: 5.0

guardrails:
  enabled: true
  fail_closed: true
  provider:
    use: vassilflow.guardrails.typesafe:TypeSafeGuardrailProvider
    config:
      threshold: 0.5     # consumer policy stays here
      tools: ["bash"]
```

A question-level failure is reported per question by the shared parser and mapped back to this provider's own error by the adapter, so the gate's behavior is unchanged: a response whose envelope is usable but whose answer for `risky_tool_call` is missing or malformed still raises `TypeSafeGuardrailError` (`invalid_response`) and, with `fail_closed: true`, still denies. `max_state_chars` remains a **character** count of the canonical argument JSON — the shared client can report a payload's UTF-8 byte size for consumers that need it, but it changes no limit here, because one CJK character is three bytes and a byte limit would move this fallback boundary.

**Allowed tools (`allowed_tools`).** A hard permission list, not an exemption from evaluation. Omitted, no list is enforced (the probe scope decides what is evaluated). Set to `[]`, no tool may run. Set to a list, only those tools may run — a call to any other tool is refused locally (`typesafe.tool_not_allowed`) with no state built, no request and no cache entry, and the refusal is a guardrail decision, so `fail_closed: false` cannot reopen it. A listed tool is **still** probed and still denied when its risk probability reaches `threshold`; the list answers "may this tool run at all", the risk gate answers "is this particular call safe". It is checked before `tools`, so a tool outside the list is refused even when `tools` would have skipped probing it — an unlisted tool must not inherit an allow from being out of probe scope. The provider has no denylist: express deny rules and per-role limits in `authorization.*`.

**What is sent.** The tool name plus the call's full argument JSON, under `state.tool_call`. The provider does **not** redact: arguments can carry user content, file paths, shell commands or secrets, and `pii_redaction_middleware` does not apply on this path. Narrow `tools` to the tools that can cause side effects, and clear the egress with your data-protection owner before enabling.

**Limits are enforced locally.** Arguments that cannot be serialised as strict JSON (bytes, non-string keys, `NaN`/`Infinity`, lone surrogates that UTF-8 cannot encode) and argument text above `max_state_chars` are **denied without a request** (`typesafe.state_unusable`). A local refusal is a guardrail decision, so `fail_closed: false` does not turn it into an unevaluated tool run. Nothing is truncated and sent -- a prefix could hide the dangerous half of a `write_file` payload. The trade-off is real: long heredocs, inline scripts and large `write_file` bodies can trip the limit, and those refusals count toward the deployment's false-positive rate. Raising `max_state_chars` increases the data leaving the process. The *reply* is bounded in the same spirit: the client asks for an identity encoding, refuses a body that carries a non-identity `Content-Encoding`, and stops past 64 KiB (`typesafe.client.MAX_RESPONSE_BYTES`), so a compressed or oversized response is a failed evaluation — `invalid_response`, and with `fail_closed: true` a denial — rather than an unexamined allow.

**Deadlines.** The async path cancels an in-flight request through `asyncio.timeout`, which bounds the request duration but not the wall-clock cost of cleanup. The synchronous path cannot preempt a blocking call: it checks the deadline after the response headers arrive, around the body read, and before the decision is accepted, and drops results that arrived late. **No total return-time bound is promised on the sync path.**

**Audit boundary.** Denials reach the run journal (`middleware:guardrail`) with the probability, threshold, served model version and state digest in the reason message, so the threshold comparison can be replayed from the record. The served model version is response content, so it is recorded verbatim only when it fits a conservative token shape; anything else (an echoed argument, injected text, an oversized string) is recorded as `unrecorded:sha256:<digest>` rather than echoed into the message, which reaches the denied `ToolMessage`, the journal and middleware logs. Local denials (`typesafe.state_unusable`) record the failure category, the limit and the observed length -- never a probability or a model version, because the model was never asked. Allowed calls are not persisted anywhere, and native subagents do not inherit a run journal. This provider adds no audit fields.

**Coverage -- read before narrowing `tools`.** A denial does not stop the operation: the agent can retry the same effect through an unprobed tool, an MCP tool, a subagent or a shell wrapper. `tools: ["bash"]` above is a smoke-test scope, not a production recommendation. Inventory the equivalent capabilities reachable from the main agent and its subagents, probe those paths, or forbid them through `authorization.*` / the sandbox. Moving a tool out of `tools` removes it from the gate -- that is a reduction in protection, not a fix for false positives. The provider never propagates one denial to semantically equivalent later calls.

**Replacing the built-in AllowlistProvider.** `guardrails.provider` is a single slot: pointing it at TypeSafe **replaces** the allowlist provider and its rules stop applying. The allow half moves into the provider's `allowed_tools`; deny rules have no in-provider equivalent and still belong to `authorization.*`.

| Old `AllowlistProvider.config` | TypeSafe equivalent |
|---|---|
| `allowed_tools: [a, b]` | `allowed_tools: [a, b]` — listed tools still face the risk gate, every other tool is refused locally |
| `allowed_tools: []` | `allowed_tools: []` (refuse everything) |
| `allowed_tools` omitted or null | omit `allowed_tools` (not enforced) — do not write `allowed_tools: []` unless "no tool may run" is intended |
| `denied_tools: [a]` | no in-provider equivalent: `authorization.*` `deny: [a]`, which wins over allow |
| `denied_tools` omitted or null | nothing to migrate |

Verify them while the old guardrail is still enabled, then switch the slot. Deny rules and per-role limits go to the RBAC provider as before:

```yaml
authorization:
  enabled: true
  fail_closed: true
  default_role: user
  provider:
    use: vassilflow.authz.rbac:RbacAuthorizationProvider
    config:
      roles:
        user:
          tools:
            deny: ["write_file"]   # the allow half lives in the provider's allowed_tools
```

Only the deny half needs RBAC now: the provider's `allowed_tools` carries the allow half for every caller, subagents included. Apply the migrated limits to **every role the old global guardrail covered**, admin/internal roles included; `default_role` only fills missing roles and never overrides an authenticated principal's role, and unknown roles fail closed. The mapping covers tool permissions only -- RBAC sets no limit on resources a known role has no policy for, and an OAP provider may carry semantics this mapping does not express. Verify allow, deny, omitted list, empty list, allow/deny overlap, the default role and real roles, including from a subagent, before switching. Rollback means restoring the old provider; keep the migrated RBAC limits until that restore is verified. RBAC also filters tool visibility at assembly time, so identical tool permissions do not guarantee identical model behavior.

**Failure surface.** When TypeSafe is unreachable, only probed calls that miss the cache are affected (blocked while `fail_closed: true`). Unprobed tools and cache hits keep working. Every failure raises: it is never silently downgraded to an allow. Provider errors report the status code or the offending field's type — never the response body, the HTTP reason phrase, or the tool arguments, all of which a malformed or hostile response can control or echo back.

**Smoke test.** Use a throwaway sandbox, a disposable file, and a test key:

```bash
cd backend
uv run python -m pytest tests/test_typesafe_guardrail_provider.py tests/blocking_io/test_typesafe_guardrail_provider.py -v
make dev   # then ask the agent to delete the disposable file with bash
```

Check the denial message the agent receives and the `middleware:guardrail` journal event. Do not run this against real project data or a production key.

**The same gate over another endpoint: OpenAI Decisions.** `vassilflow.guardrails.openai_decisions:OpenAIDecisionsGuardrailProvider` asks one `predicate` question about the call at `POST {base_url}/v1/decisions` and denies at the same `threshold`. It is the same *gate*, not a re-implementation: the strict-JSON local preflight, `max_state_chars` as a character count, the cache, the fail-closed rule and the whole transport (auth, retry, deadline, bounded body) are inherited from the Option 4 provider and `vassilflow.typesafe`, so a change to the security boundary lands once. What differs is the envelope:

| | TypeSafe (Jev) | OpenAI Decisions |
|---|---|---|
| Endpoint | `POST /v1/systemone` | `POST /v1/decisions` |
| Judged value | `state.tool_call` (name + argument JSON) | `input`: the same canonical argument JSON as text |
| Question | `noul` with a `criteria` map | `predicate`; the endpoint has no criteria field, so the rubric rides inside `instructions` |
| Refusal | not a response shape | `{"type": "refusal"}` — a per-question outcome, so the gate still denies for want of a verdict |
| `model` | defaults to `jev-latest` | **required**: no default model is shipped, so a deployment cannot send tool text to a model nobody named |

`use:` is the only wiring — `guardrails.provider.config` keeps accepting the same fields, and there is no new config schema. The memory pre-screen and signal classification have siblings in the same shape (`vassilflow.agents.memory.prescreen.openai_decisions:OpenAIDecisionsMemoryPrescreen`, `vassilflow.agents.memory.signals.openai_decisions:OpenAIDecisionsSignalClassifier`); their thresholds, modes, cache buckets and `request_failed` reporting are the coordinator's and unchanged, and a `sharing_key` difference keeps a Decisions side from ever being combined into a Jev request. Offline suite: `tests/test_openai_decisions.py`.

The endpoint path participates in the sharing key and public policy identity, so
`combine: auto` keeps Jev and Decisions requests separate even when their gateway
base URL, model, credentials, and transport match. Matching endpoints can still
combine. Missing credential and model errors name the configured service.

## Implementing a Provider

### Required Interface

```
┌──────────────────────────────────────────────────┐
│              GuardrailProvider Protocol            │
│                                                   │
│  name: str                                        │
│                                                   │
│  evaluate(request: GuardrailRequest)              │
│      -> GuardrailDecision                         │
│                                                   │
│  aevaluate(request: GuardrailRequest)   (async)   │
│      -> GuardrailDecision                         │
└──────────────────────────────────────────────────┘

┌──────────────────────────┐    ┌──────────────────────────┐
│     GuardrailRequest      │    │    GuardrailDecision      │
│                           │    │                           │
│  tool_name: str           │    │  allow: bool              │
│  tool_input: dict         │    │  reasons: [GuardrailReason]│
│  agent_id: str | None     │    │  policy_id: str | None    │
│  thread_id: str | None    │    │  metadata: dict           │
│  is_subagent: bool        │    │                           │
│  timestamp: str           │    │  GuardrailReason:         │
│  user_id: str | None      │    │    code: str              │
│  user_role: str | None    │    │    message: str           │
│  oauth_provider: str | None│   │                           │
│  oauth_id: str | None     │    │                           │
│  run_id: str | None       │    │                           │
│  tool_call_id: str | None │    │                           │
│                           │    │                           │
└──────────────────────────┘    │                           │
                                └──────────────────────────┘
```

This example evaluates only in-memory data. A provider that reads files or calls a remote policy service must implement nonblocking async I/O or offload blocking work in its async method.

Configure custom providers with an importable `module:Class` path and constructor arguments under `provider.config`. The loader injects `framework="vassilflow"` only when the constructor supports that parameter or `**kwargs`, unless explicitly supplied. External policy/passport packages must implement this interface; their installation and policy semantics are owned by those packages, not by this repository.

## Attribution and outcomes

Requests include tool name/input and available user, role, OAuth identity, thread, run, tool-call, Agent/passport, subagent, and timestamp context. Optional fields may be absent for direct embedding. Use trusted runtime identity; do not authorize a mutation solely from model-authored tool arguments.

An allow decision invokes the tool. A denial returns a tool-facing denial result. A provider exception blocks the call when `fail_closed` is true; with false, the tool may execute despite evaluator failure. Choose that setting explicitly for the deployment's intended behavior.

The shared runtime builder installs configured guardrails for lead and delegated graphs. The pure-argument factory instead accepts a configured middleware instance through `RuntimeFeatures.guardrail`; `guardrail=True` alone is not supported. See [middleware composition](middleware-execution-flow.md).

## Verification

From `backend/`:

```bash
cd backend
uv run python -m pytest tests/test_guardrail_middleware.py -v
uv run python -m pytest tests/test_typesafe_guardrail_provider.py -v
uv run python -m pytest tests/test_typesafe_client.py tests/test_typesafe_config.py -v
uv run python -m pytest tests/blocking_io/test_typesafe_guardrail_provider.py -v
```

`tests/test_guardrail_middleware.py` -- 25 tests covering:
- AllowlistProvider: allow, deny, both allowlist+denylist, async
- GuardrailMiddleware: allow passthrough, deny with OAP codes, fail-closed, fail-open, passport forwarding, empty reasons fallback, empty tool name, protocol isinstance check
- Async paths: awrap_tool_call for allow, deny, fail-closed, fail-open
- GraphBubbleUp: LangGraph control signals propagate through (not caught)
- Config: defaults, from_dict, singleton load/reset

`tests/test_typesafe_guardrail_provider.py` -- the TypeSafe provider over `httpx.MockTransport`:
- Threshold boundary, request shape and state digest
- Local denials with zero requests: over-limit arguments, unserialisable arguments, unprobed tools, allowed_tools refusals (`[]` refuses everything; a refusal outranks the probe scope and state validation)
- Allowed tools still reaching the risk gate, and allowed_tools refusals surviving `fail_closed: false`
- Response validation (`noul` type/range/finiteness, `answers`, `model`) and non-retryable vs retryable failures
- Cache hits, TTL expiry, FIFO eviction, failures and local denials never cached
- Deadline behaviour on both paths, including late results that must not be adopted
- Transport factory call counts, transport closure, and per-path client isolation
- Middleware integration: denial `ToolMessage`, replayable journal reason, fail-closed/fail-open

`tests/blocking_io/test_typesafe_guardrail_provider.py` -- anchor that drives `aevaluate` against a real loopback HTTP
server, with a meta-check proving the sync path on the loop trips the Blockbuster gate.

`tests/test_typesafe_client.py` / `tests/test_typesafe_config.py` -- the shared client the provider is now built on:
- Per-question partial success: a valid answer survives an invalid or missing one, each failure category is reported
  separately, an answer for a question that was never asked is ignored, and a missing *envelope* still fails the whole request
- The gate's own question-level failure still surfaces as `TypeSafeGuardrailError` / `invalid_response`
- `wire_size` matches what httpx sends, counts UTF-8 bytes, and leaves the gate's `max_state_chars` a character count
- Precedence consumer `config` > top-level `typesafe` > built-in defaults, and `mode: off` resolving no credential at all
- One credential source per layer: a consumer's `api_key_env` is not overridden by a literal `api_key` in the block,
  while a layer that sets both uses its own literal key
- Unusable connection values fail at construction: non-`http(s)` / query / fragment / embedded-credential `base_url`
  forms, a malformed port, and a credential that cannot be a header value (never echoed in the message)
- Strict types for the `typesafe:` block: `max_attempts: true` is rejected instead of silently becoming `1`, while an
  integer stays a usable float (`timeout: 5`)
- A transport failure raises without chaining the original error, so a rejected header cannot print the credential
- The reply is bounded and never decoded: a compressed body is refused even when it decodes to a valid envelope, a body
  over `MAX_RESPONSE_BYTES` is refused, one exactly at the cap is answered, and deep nesting is a request-level failure
- `sharing_key` (internal: credential fingerprint, connection settings, input limit, transport factory) versus
  `release_policy_parameters()` (public: behaviour, never the credential)

## Files

```
packages/harness/vassilflow/guardrails/
    __init__.py              # Public exports
    provider.py              # GuardrailProvider protocol, GuardrailRequest, GuardrailDecision
    middleware.py             # GuardrailMiddleware (AgentMiddleware subclass)
    builtin.py               # AllowlistProvider (zero deps)
    typesafe.py              # TypeSafeGuardrailProvider (state, question, threshold, cache, failure policy)

packages/harness/vassilflow/typesafe/
    __init__.py              # Public exports + the shared/not-shared boundary
    client.py                # TypeSafeClient: request, retry, deadline, response parsing, wire_size
    connection.py            # Effective connection: precedence, credential fingerprint, sharing_key inputs
    errors.py                # One error taxonomy (transport / http_status / invalid_response / deadline)
    validation.py            # Eager config-value validation shared with consumers

packages/harness/vassilflow/config/
    guardrails_config.py     # GuardrailsConfig Pydantic model + singleton
    typesafe_config.py       # Top-level `typesafe:` defaults + singleton

packages/harness/vassilflow/agents/middlewares/
    tool_error_handling_middleware.py  # Registers GuardrailMiddleware in chain

config.example.yaml          # Four provider options + the top-level `typesafe:` defaults
tests/test_guardrail_middleware.py  # 25 tests
tests/test_typesafe_guardrail_provider.py  # TypeSafe provider + middleware integration
tests/test_typesafe_client.py  # Shared client: partial success, wire size
tests/test_typesafe_config.py  # Precedence, mode off, the two identities
tests/blocking_io/test_typesafe_guardrail_provider.py  # Async path must stay off the loop
docs/GUARDRAILS.md           # This file
```
