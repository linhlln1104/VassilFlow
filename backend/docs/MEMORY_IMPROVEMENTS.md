# Persistent memory

Memory stores user context, historical summaries, and individual facts for later conversations. It is separate from thread checkpoints and from conversation summarization. The implementation is in [agents/memory](../packages/harness/vassilflow/agents/memory/) and [MemoryMiddleware](../packages/harness/vassilflow/agents/middlewares/memory_middleware.py).

## Configuration

```yaml
memory:
  enabled: true
  injection_enabled: true
  storage_path: ""
  storage_class: vassilflow.agents.memory.storage.FileMemoryStorage
  debounce_seconds: 30
  model_name: null
  max_facts: 100
  fact_confidence_threshold: 0.7
  max_injection_tokens: 2000
  token_counting: tiktoken
  guaranteed_categories: [correction]
  guaranteed_token_budget: 500
  staleness_review_enabled: true
  staleness_age_days: 90
  staleness_min_candidates: 3
  staleness_max_removals_per_cycle: 10
  staleness_protected_categories: [correction]
```

See [MemoryConfig](../packages/harness/vassilflow/config/memory_config.py) for exact field names and validation limits. A null memory model selects the runtime's default model; unlike title generation, memory extraction can therefore make model calls without an explicitly named memory model.

## Storage and scope

Authenticated default-agent memory is `{runtime_home}/users/{user_id}/memory.json`. Personal-agent memory is under that user's `agents/{agent_name}/memory.json`. Legacy direct calls without user context can use a global file. An absolute `storage_path` overrides the normal user memory file and can share data across users; use the default owner-scoped path unless sharing is intentional.

`FileMemoryStorage` caches by user/agent and file modification time, and saves through a temporary file followed by replacement. Its interface is `load`, `reload`, and `save`, with an explicit `user_id` keyword. A custom storage class must implement `MemoryStorage`; an invalid class configuration falls back to the file implementation with an error log.

## Extraction and queueing

## Extraction cost gate (opt-in, off by default)

`memory.prescreen` decides whether a batch of new conversation is worth paying
for the extraction LLM call; `memory.signal_classification` adds model hint
labels (and, in one narrow case, vetoes a skip). Both are off by default, and
`off` resolves no class path, constructs no provider and validates no credential.

Modes:

| Setting | Modes | Effect |
|---|---|---|
| `memory.prescreen.mode` | `off` / `shadow` / `enforce` | `shadow` records the verdict and extracts as usual; `enforce` lets a low-probability batch skip the call **and advance the watermark** (that batch is then consumed as "nothing durable here") |
| `memory.signal_classification.mode` | `off` / `shadow` / `hints` | `hints` merges `reinforcement` / `correction` labels into the extraction hint text and, only while the pre-screen is `enforce`, vetoes a skip |
| `memory.signal_classification.combine` | `auto` / `always` / `never` | Whether the two sides share one request. `auto` shares only when every effective client setting matches (model, base URL, credential fingerprint, timeouts, retries, `max_state_chars`, cache settings); `always` fails at construction on a mismatch; `never` always splits |

Both `mode` values are written quoted in `config.example.yaml` (`mode: "off"`).
Unquoted `off` is still accepted — YAML parses it as a boolean and both fields
normalize that back to `off` — but a quoted value says what an operator means.

Failure direction is always extraction: an error, timeout, unusable response,
missing verdict, provider exception, or an over-limit batch extracts as usual.
Nothing is truncated to fit a limit. A skip changes **no** post-extraction gate
(confidence, scope, durability, authority, dedup, capacity eviction) and is not a
safety boundary.

Batches that are never judged: no judge configured; the emergency
(pre-summarization) flush; the shutdown drain (`flush_sync`, whose budget belongs
to persistence); batches with a **deterministic** signal anywhere in the batch (a
positive signal outranks a model negative — the veto scans the whole batch, since
a skip consumes all of it, while the extraction hint keeps `detect_signals`' own
6-message window); and any batch while
`staleness_review_enabled` (default **true**) or `consolidation_enabled` is on,
because a skip would also skip that batch's maintenance review. With the shipped
defaults the pre-screen therefore sees no batches until `staleness_review_enabled`
is turned off — do that deliberately, with the evaluation below.

**Egress.** The formatted conversation text (user plus final assistant turns, which
may contain file paths or credentials) is sent to the TypeSafe API: a second
destination beyond the deployment's own extraction model. Existing memory, fact
ids and tool arguments are never sent. `pii_redaction_middleware` does not cover
this path. `mode: "off"` is the rollback — no request, no behavior change, no data
migration; the unquoted `mode: off` a hand-edit may type is accepted too.

**Before `enforce`.** Run the shadow evaluation and publish its gates:
`miss_rate` (a skip on a batch whose extraction would have been accepted) at or
below 1% **and** its one-sided 95% upper bound at or below that target — a sample
that only meets the point estimate is reported `INSUFFICIENT`, so the answer is
more skips rather than a smaller number to quote — zero misses on the identity /
preference / correction strata, at least 200 reviewed skips whose manual review
confirms none was worth remembering, and the recorded savings evidence — calls and
tokens saved, their p50/p95 verdict latency, and the no-network heuristic baseline
on the same data, with a positive incremental saving over that baseline measured on
the same records — the comparison must cover the scored skips, so a run that
annotates only a subset is reported `INSUFFICIENT` rather than crediting the model
for batches the heuristic never saw. If the heuristic already captures the savings
(it saves as many calls as the model), the third-party call is not justified and the
gate fails. `scripts/eval_memory_prescreen.py` reads
shadow records and reports those populations and gates, and reports a gate that
lacks evidence as `INSUFFICIENT` rather than passing it. `skip_threshold` (0.2)
and `hint_threshold` (0.5) are provisional and unmeasured.

**Online `hints` is a different gate.** The signal-classification design §6
requires its own independently human-reviewed dataset, a pre-registered maximum
allowed increase δ with a confidence upper bound and per-stratum sample sizes,
and a `veto_recovered_facts` benefit reading built on human-confirmed recovered
facts. The pre-screen evaluation above measures none of that, so its gates
approve `enforce` only; `hints` stays `off`/`shadow` until that evidence exists.

## Known Gap

The queue is best effort: it is not a durable job queue, and a process crash can lose pending extraction. A completed chat response does not establish that memory has already been saved. Inspect `/api/memory/status` when validating extraction.

The extraction prompt distinguishes user context, historical summaries, and categorized facts, including explicit corrections. Uploaded-file context is filtered so ephemeral upload paths do not become persistent memory. Model-proposed stale removals pass the configured age, candidate, removal, and protected-category checks.

## Prompt injection

[format_memory_for_injection()](../packages/harness/vassilflow/agents/memory/backends/vassilmem/vassilmem/core/prompt.py) formats sections and selects facts under token budgets. Fact selection uses confidence ordering; it does not implement semantic retrieval or query-specific vector search.

Guaranteed categories are selected first within their own budget. They normally displace regular facts within the ordinary budget, and the final truncation protects the selected facts block. The effective ceiling can be additive when guaranteed content exceeds the ordinary limit; `max_injection_tokens` is not an unconditional hard cap on all injected text.

`tiktoken` counting uses a lazy cache and falls back when encoding is unavailable; `char` uses estimation. Token estimates and model billing are different measurements.

## Management APIs

The authenticated memory API supports read, clear, reload, fact create/update/delete, import/export, effective configuration, and queue/status inspection. Use [API.md](API.md) and the running OpenAPI schema for bodies and scope parameters. Clearing or importing memory affects persisted state; use an isolated account for UI review.

See [settings validation](MEMORY_SETTINGS_REVIEW.md), the [sample fixture](memory-settings-sample.json).
