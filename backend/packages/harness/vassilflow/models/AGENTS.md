# Models (`vassilflow/models/`)

The model factory, the reasoning capability contract, request admission, and the
provider adapters (Claude, Codex, vLLM, MindIE, OpenAI-compatible). The managed
shared-model catalog lives in `config/managed_models.py`. For fields and
defaults see [the config guide](../config/AGENTS.md).

## Verify

```bash
cd backend
python -m pytest tests -q -k "model or provider or codex or claude or mindie or vllm or reasoning or admission"
make test-blocking-io
```

Provider tests drive the public sync and async calls through an offline HTTP
transport and check the payload.

## Factory and reasoning

- **`create_chat_model` is the one place a model is built.** All callers, the
  Gateway probe included, get the reasoning contract, admission and data
  policy. VassilMem calls `models.data_policy` itself. Code that calls a model
  outside a run enters `project_model_policy`.
- **A declared `reasoning.effort.path` is the only way effort is serialized.** A
  leftover `reasoning_effort` key on such a profile is rejected, because two
  serializations of one setting can disagree on the wire.
- **Thinking templates add or override keys and never remove one.** A null value
  counts as absent when disabling, so the native and vLLM fallbacks still apply.
- **`aliases` is presentation metadata**, stripped before provider kwargs. An explicit user model choice is authorized as given and is not
  replaced by the default when it is denied.
- **A missing provider module raises an install hint.**
- **Each event loop has its own HTTP connections** (`loop_local_client.py`),
  because a request on another loop's connection hangs.

## Request admission and retries

- **Admission is first-in, first-out across model instances, threads and event
  loops.** Taking a free permit and joining the wait queue are one decision under
  one lock, so that no new caller overtakes an older one.
- **The wait cap is an upper bound**, never a minimum poll interval, which would
  limit throughput.
- **A local `AdmissionError` is never retried**, whatever its message says.
- **A paced model retries in one layer only.** With request admission, the Claude
  and Codex wrappers and the SDK make a single attempt, and middleware retries
  re-enter admission. Log a warning when this lowers a configured attempt count.
  Unpaced models keep their own retry policy.
- **`Retry-After` goes through `utils.retry_after`.** HTTP dates are read as UTC,
  a past date means zero, and the delay is bounded. `retry_after_hint_ms` reads
  both header spellings and fractional seconds once, so every provider retry
  loop parses the same hint.
- **HTTP 429 hints extend the opted-in group's admission schedule**, including
  on the last middleware attempt. Shorter hints never shorten a pause. Keep
  FIFO, cancellation and deadlines intact; unrelated groups stay independent.
  Cover provider feedback in `tests/test_model_request_admission.py`.

## Provider wire rules

- **A non-blank tool-call ID is sent unchanged, byte for byte.** Calls and results
  are paired by that ID. A warning about a repaired ID never includes result
  content.
- **An empty `choices` list becomes `EmptyModelResponseError`** before LangChain
  indexes it. Every OpenAI-compatible adapter keeps `OpenAIEmptyChoicesMixin`.
- **A completed response with null or empty usage keeps its text.**
- **A completed Codex refusal stays visible and marked as a refusal.** Keep nonblank parts in order, set `additional_kwargs["refusal"]` and `finish_reason="refusal"`, ignore blank or malformed parts.
- **A terminal stream error returns no partial output**, so no caller takes a
  truncated answer for a finished one.
- **Cancelling a Codex async call closes its HTTP stream**, an HTTPX async
  stream, not an executor-backed request. Load TLS trust
  off-loop, keep retry sleeps cancellable, and drain the client close across
  repeated cancellation.
- **MindIE requests `stream=False` and simulates streaming**, and its XML tool
  calls and numeric arguments are parsed in the adapter.
- **Claude prompt caching copies before it marks.** The request payload shares
  blocks and tool dicts with the caller, and a `cache_control` marker written in
  place is checkpointed with the thread. Strip stored markers on every request,
  cached or not.
- **`thinking` and `redacted_thinking` blocks take no cache marker.** Anthropic
  rejects one there. Keep their content, signature and order.
- **Claude 5.5 and later bind a thinking block to its exact history.** The runtime
  rewrites earlier messages, so requests ask the API to drop such blocks instead
  of answering HTTP 400.
- **Claude OAuth betas lead any request `betas` and any `anthropic-beta` in
  `extra_headers`.** They sit in the client's default header, but request
  `betas` replace that header and `extra_headers` replace both, and Anthropic
  rejects the Bearer token without them. Build a new list and header dict,
  because the payload can hold the model's own.

## Credentials

- **CLI credential files are read per model instance**, and models are built
  fresh for each run, so a refreshed login applies to the next run. Read the JSON
  with or without a BOM.

## Managed shared models

- **The catalog is two files**: the encrypted catalog and its generated key, under
  `runtime_home()/managed-models`. A backup or a shared deployment needs both. SQL
  storage does not replicate them. A missing key or an invalid catalog fails
  closed.
- **Managed models are merged after the YAML profiles, and a YAML name wins.** The
  merge happens in `get_app_config()` and `reload_app_config()` only. Runtime-scoped
  and explicitly injected configurations are left as given, and an `AppConfig`
  that was already returned is never mutated.
- **`config/managed_model_providers.py` is the only provider registry.** Do not
  infer an adapter from a substring of the model name.
- **A full update needs the current revision**, and a response reports
  `has_api_key`, never the credential.
- **Only trusted admins create or probe a managed model.** An admin-supplied
  endpoint can address a host on the local network.
