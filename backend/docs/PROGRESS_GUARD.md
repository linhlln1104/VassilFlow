# Progress guard

`ProgressGuardMiddleware` (`packages/harness/vassilflow/agents/middlewares/progress_guard_middleware.py`)
protects long lead-agent runs against three failure modes that loop detection
does not see. It is configured by the `progress_guard` section of `config.yaml`
and is enabled by default. Each part has its own switch.

The guard implements only `wrap_model_call` and `wrap_tool_call`. LangGraph turns
every `before_model` and `after_model` hook into a graph node, so a hook-based
guard would itself spend the step budget it watches. Notices are added to the
outgoing request only and are never written to thread state or checkpoints.

## Why it exists

A LoGachERP run on a local Qwen model recorded 83 model calls, 37 compactions,
51 file reads, 29 searches and 8 writes, and ended with `recursion_capped`.
Three causes were confirmed in code:

1. `recursion_limit` counts LangGraph supersteps. With the lead chain, one model
   call costs about 12 steps, so a limit of 1000 allows about 83 model calls.
   Nothing told the model how much budget remained, and the run ended with an
   error instead of a report.
2. Compaction fired on almost every call (see the re-arm hysteresis in
   [summarization](summarization.md)), discarding what the agent had just read.
   Re-reading is then rational, so counting reads alone would blame the model
   for a harness problem.
3. Different reads and searches in a row never match the identical-call detector
   in [loop detection](LOOP_DETECTION.md).

## Step budget (`progress_guard.step_budget`)

At each model call the guard reads `recursion_limit` and `langgraph_step` from the
runnable config, keyed by thread, run and graph invocation
(`vassilflow_graph_invocation_id`). It measures the average number of steps
between model calls and does nothing until it has measured one, because the step
cost of a call depends on the middleware chain and a guessed cost could cut a short
run that has a small limit. A retry of the same call runs at the same step and
is counted once.

`langgraph_step` keeps counting over every run of a checkpointed thread, while
`recursion_limit` applies to one invocation. The guard therefore takes the step at
which this invocation stops from LangGraph's task scratchpad, the source of its
`RemainingSteps` value, and counts within the invocation. Comparing the raw step
with the limit would stop every run of a long chat at its second model call.

The guard counts from the start of the invocation and keeps two margins.
The first is one call's worth of steps, because the last call still runs its
after-model hooks. The second is the number of steps before the first model
call, because every after-agent hook runs once after the last call. The guard
cannot measure the after-agent hooks, and the steps before the first call
already include every before-agent hook. Without the second margin, a long hook
chain with a limit of a few hundred steps wrote its report and then still ended
in a recursion error.

The guard leaves a budget alone when the whole limit fits fewer than twice
`wrap_up_model_calls` model calls. Such a budget is short by intent, such as a
test, a scripted run or a tool-approval flow that resumes in a new invocation, so
it keeps the plain recursion limit.

- When `wrap_up_model_calls` or fewer calls remain, the request carries a notice
  asking the model to finish the change in progress and prepare a report that
  separates verified work, unverified work and remaining work.
- When `final_model_calls` remain, the request carries a final-report notice,
  and any tool call in the response is removed with
  `clone_ai_message_with_tool_calls`, so the graph ends on that reply. Tools stay
  bound to the request, because some providers reject a history that contains
  tool calls when no tools are declared.
- The run records `stop_reason=step_budget_capped` in `runtime.context` unless an
  earlier guard already set a stop reason. The worker finishes it with status
  `success` and the stop reason, so the derived thread status is `stopped`, not
  `completed`. Todo completion reminders are suppressed for this stop reason,
  because another call no longer fits.

If the estimate is wrong and the graph still reaches its limit, the existing
`recursion_capped` handling applies unchanged.

## Research stall (`progress_guard.research_stall`)

Tools named in `explore_tools` (reads, listings, searches, history lookups)
extend a streak. Tools in `neutral_tools` (`write_todos`, `task_note`,
`tool_search`) neither extend nor end it. Any other tool call (a write, an edit, a
command, a delegation, a presentation) ends it. Within a run the guard keeps the
content hash of each exploration call's result, keyed by tool name and arguments
without `description`; an identical later result is an unchanged re-read.

- Level 1 at `nudge_after` consecutive exploration calls, or earlier at
  `redundant_reads_nudge` unchanged re-reads. The notice lists up to three
  re-read targets and asks the model to act, report a blocker, or summarize
  findings if the request is research only.
- Level 2 at `escalate_after`. The notice asks the model to stop exploring and
  either change something, delegate one narrow research question, or report.

Each level is announced once per streak. `mode: observe` records the levels
without notices, which is how thresholds should be calibrated against real runs.
The guard never stops a run on a research stall: a read that finds the right API
is progress, and the thresholds are hypotheses to tune.

## Degenerate argument repetition (`progress_guard.argument_repetition`)

Before a tool runs, every string argument of at least `min_chars` characters is
checked for a periodic tail: one unit of at most `max_period` characters repeated
at least `min_repeats` times and covering at least `min_coverage` of the
argument. A tail cut in the middle of a unit, as an output limit leaves it, still
matches. A unit with fewer than `min_distinct_chars` distinct non-space characters
is ignored, so separator lines and padding pass. A matching call is answered with
a `ToolMessage` with `status="error"` and
`additional_kwargs.progress_guard.reason = "degenerate_argument_repetition"`, and
the tool is not executed. The message asks the model to regenerate the call or
to produce intentionally repeated content with a script.

## Observability

Every transition is journaled as `middleware:progress_guard` (see
[run event stream](RUN_EVENT_STREAM.md)) and streamed live as a custom event with
`type: "progress_guard"`. The `kind` is `step_budget_wrap_up`,
`step_budget_final`, `research_stall` or `argument_repetition`. Payloads hold
counts only; arguments, paths and results are not persisted.

## Rollback

Set `progress_guard.enabled: false`, or disable one part. No state, schema or
checkpoint format depends on the guard, so turning it off takes effect on the
next run and leaves existing threads readable.

## Verify

```bash
cd backend
python -m pytest tests/test_progress_guard_middleware.py tests/test_summarization_middleware.py -q
```

`test_a_real_graph_ends_with_a_report_instead_of_a_recursion_error` drives a real
`create_agent` graph whose model never stops calling tools and checks that the
run ends with a tool-free reply and `step_budget_capped` instead of
`GraphRecursionError`.
