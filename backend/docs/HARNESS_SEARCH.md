# Harness search

Harness search improves the result of one request. It runs the request on copies
of a conversation's files, improves the agent's instructions from what those runs
showed, runs the request again with the improved instructions, and offers a
result. In the web app this is "Improve this request".

It follows
[Google Research Harness²](https://github.com/google-research/harness2)
(Apache-2.0). The files under `vassilflow/harness_search/` that carry its code or
prompts keep its notice and say what changed.
[Differences from the reference](#differences-from-the-reference) lists what is
not the same, and why.

It is off by default (`harness_search.enabled: false`).

## What the user gets

- **A result for the request at hand.** Every request starts from the unmodified
  agent. The improved instructions serve that request and are not applied to
  later ones.
- **Nothing in the conversation until they accept it.** The owner compares the
  offered result with the plain agent's result, and accepts one or none.
- **A long wait.** With `k = 1` the request runs four times, and three editing
  sessions and a reflection session read those runs.
- **Only a whole result is offered.** The host checks what each run left. When no
  result passes, or the comparison fails, the experiment says so and offers
  nothing in its place.

A run sees the request text and the files, not the earlier messages of the
conversation. The request must therefore stand on its own. Nobody can answer a
run, so it cannot ask: it says in its reply what it assumed or what is missing.

## In the web app

The flask button in the composer opens the start dialog with the draft, or with
the last message when there is no draft. **Improve requests** in the sidebar
lists the experiments. An experiment's page shows its progress, then the offered
result next to the plain agent's result, with the server's checks, what is
missing or broken, and the diff of every changed file. A table shows the tokens and
model calls of each role. The technical record below them holds each session's notes
and instructions. Both entries show only while the feature is on. A chat with a
custom agent has no button, because the runs use the default agent.

The threads of the runs and sessions stay out of the chat lists. The experiment's
page links to them.

## Two profiles

| | `profile: reference` (default) | `profile: optimized` |
| --- | --- | --- |
| Follows | the published method | the same loop, changed where it lost quality |
| Candidates | the `k` finals only | every whole result, those of the unmodified agent too |
| Modes | `parallel`, `sequential` | the same, and `focused` |
| Editing sessions | the whole chat agent | file tools and a short prompt (`light_sessions`) |
| Craft notes for the kind of task | no | yes, in the editing sessions |
| Early stop, reuse of an unchanged harness | never | when the operator switches them on |

Keep the two apart when you measure: the first shows what the method does here, the
second what VassilFlow makes of it. `prompt_wording: google` in a request keeps the
published sentences where VassilFlow words them otherwise. The record names the
version of the prompts.

## One experiment

`POST /api/harness-search/experiments` with a thread the caller owns and the
request. The thread's `workspace`, `uploads` and `outputs` are copied once into a
frozen seed (at most 5,000 files or 300 MB). `k` sets the size and `mode` the kind
of recursion.

**Parallel** (`mode: parallel`, the default):

1. **Base.** `k` runs of the unmodified agent, each on a new thread with a copy
   of the seed.
2. **Propose.** `k` INV sessions (how the agent works) and `k` DOM sessions
   (what a practitioner knows). Each edits its own copy of the instructions.
3. **Probe.** One run per candidate.
4. **Compose.** `k` sessions each read every candidate and its run, and compose
   one final. One run per final.

**Sequential** (`mode: sequential`): the same base runs, then `k` rounds of one
INV, one DOM and one composition. Each round edits what the round before
composed, and reads the whole history.

Then, in both modes:

5. **Select.** The pool is every candidate of the profile that is a whole result
   (see [below](#what-counts-as-a-result)). In the reference profile with `k = 1` a
   whole final is the result by rule. Otherwise a session that sees the request, the
   source files and what each candidate produced, under shuffled anonymous ids,
   picks one. Tokens and time play no part. An unusable answer is asked for once
   more. If that fails too, the experiment ends as `selection_failed`: no result
   stands in, and the owner can compare the whole ones and take one.
6. **Reflect.** A session reads every candidate, not only the chosen one, and
   writes what each edit did and at most one lesson. A request can leave it out with
   `reflect: false`.

`selection.compared` in the record is true only when a session really read more
than one candidate. A result that is offered by rule is no evidence that the harness
behind it is better, and the library says so wherever it shows the entry.

**Focused** (`mode: focused`, optimized profile only): `k + 1` base runs. The host
works out where their results differ. Then `k` rounds of one merged editing session,
which settles those differences, and one run. That is `2k + 1` runs and `k` editing
sessions.

The other two modes take `4k` runs and `3k` editing sessions, checked by the ledger. A proposal
that breaks the rules of the surface gets one retry with the reason, and then
inherits the instructions it edited. A session that fails or cannot start is
treated the same way, so it costs its own step and not the experiment. A final can
therefore equal the unmodified agent; `harness_changed: false` says so.

Every step is an ordinary run of the requesting user on its own thread, with
that user's permissions and the deployment's `model_policy`. One experiment runs
at a time per Gateway process. `max_parallel` lets runs or sessions of one phase
overlap; a phase always ends before the next one starts.

An experiment does not resume after a Gateway restart. The next read marks it
`interrupted`. `max_experiment_seconds` bounds the whole experiment. In both cases
a run that finished before the end can still be accepted.

## What counts as a result

A finished run is not yet a result. The host sets `product` for each run:

| `product` | Meaning | Offered |
| --- | --- | --- |
| `valid` | the run ended normally and left what the request calls for | yes |
| `partial` | the run broke off, or a required file is missing or unchanged | no |
| `invalid` | a file is empty or cannot be read as its type, or the host's checks failed | no |
| `none` | no file and no answer | no |

`verified` is stricter: the host's own checks passed on the final files. Required
files come from `required_files` of the request, or from file names that the request
plainly asks for. A name next to words such as "not", "if" or "or" is not taken. A
request that asks for no file is answered by text.

`problems` lists what is wrong. The owner can still take such a result: accepting it
gives `409` with `code: result_incomplete` until the body says
`allow_incomplete: true`.

`state` is `succeeded` only when a result is offered. `outcome` gives the reason:
`completed`, `no_result`, `selection_failed`, `budget_exhausted` or `base_failed`.

## What a harness is here

| Path | Role | In context |
| --- | --- | --- |
| `guidance.md` | procedure and standing rules | on every model call |
| `memory.md` | durable facts | on every model call |
| `skills/<name>/SKILL.md` | an on-demand workflow | only when the agent reads it |
| `scripts/<name>.py` | a calculation or a check | its name; the agent runs it |
| `agents/<name>/AGENT.md` | a helper with file tools | its name and description |
| `hooks.json` | reminders and checks that the host performs | only when one fires |

`guidance.md` and `memory.md` share a 6,000-character cap. A skill needs `name:`
and `description:` frontmatter, and its name must appear in an always-on file so
that the agent knows when to read it. Validation rejects every other file.

The last three exist only when the operator lists them in
`harness_search.components`. The right to propose one is not the right to run
anything:

- **Scripts** run through `run_python` in the image that
  `harness_search.script_environment` names among the
  [`project_checks` environments](CONFIGURATION.md#offline-project-tests-and-zip-export):
  no network, no credentials, 512 MB, 64 processes, 90 seconds, and a copy of the
  chat's files that is thrown away. The printed text is all that comes back; the
  host writes it to a file below `workspace` or `outputs` when the agent asks. Without
  that image no session may write a script. Every run of the experiment gets the
  tool, the unmodified agent's too, so that a comparison stays fair.
- **Helpers** are subagents with at most `read_file`, `ls`, `glob`, `grep`,
  `write_file` and `str_replace`. They cannot start helpers of their own, and the
  deployment's limits on the number of subagents hold.
- **Hooks** choose among two actions: add a reminder to a tool result, or send the
  agent back before it ends when a file is missing or a script of the harness fails.
  Each reminder appears at most three times, and the end is held back at most twice.
  They cannot refuse a call, change its arguments or add a tool.

`components` on each run says for every part whether it was used, partly read,
failed or not used. A read request alone does not count; the part's own text must
have come back.

The lead agent receives the harness as a section at the end of its system
prompt, inside the operator's `lead_prompt_overlay`. Skills are plain files under
`/mnt/user-data/uploads/harness-skills/<name>/SKILL.md`. The Gateway pins the
harness under a server-owned run-context key at admission, so no request body can
supply one.

## What the sessions read

The prompt is a short pointer; the evidence is on disk in the session's
`workspace/context/`, complete:

- `task.md`, and `source/`: the files that every run started from.
- `rollouts/<label>.md`: the whole trajectory. It comes from the run's event feed,
  because context compaction removes messages from the thread state. Only a single
  observation above 50,000 characters is cut, with a marker. A lower limit makes a
  proposer diagnose defects that the solver never had.
- `deliverables/<label>/`: every new or changed file whole, the diff of files that
  existed before, the final answer, and the host's own checks of the run. An edit
  that touches more than 4,000 lines gets no diff, and the index says so.
- `pool/<label>/`: the same for each candidate, with its harness and the diff
  against the one being edited; `decisions/`: the notes of earlier sessions.
- `differences.md` (focused mode and comparisons): where the results disagree, worked
  out by the host.
- `library/`: earlier adopted harnesses of the project, with how each was adopted.

The host's checks (run verdict, syntax, missing references, tests) are evidence
for the sessions. They leave out a result that is not whole, and they rank nothing.
Hidden criteria, sample answers and grader code never enter a session or a run.

## Accepting a result

`POST /api/harness-search/experiments/{id}/accept` delivers the chosen result, or
the run named by `label`. Any run that left a result qualifies, a base run too; one
that is not whole needs `allow_incomplete: true`.
A result is a copy made when its run ended, so later changes to that run's thread,
or its deletion, do not alter it.

1. The conversation is locked against runs and other writes. A run in flight or a
   pending approval gives `409`.
2. A file that changed in the conversation since the seed, and differs from the
   result, gives `409` with `code: files_changed` and the list. Nothing is written.
   Files that only one side changed are no conflict.
3. The run's changes under `workspace` and `outputs` are copied, deletions
   included. What they replace is kept in the experiment's folder, under
   `replaced/<n>/` for the n-th attempt.
4. The request and the answer are added as one turn, to the agent's state and then
   to the chat. When a file or the state cannot be written, every file is put back.

If the delivery breaks off after the agent's state has the turn, the experiment
keeps `delivering: <label>`. Accepting the same result again completes it without
a second turn or a second copy; another result, or `decline`, gives `409`.

`POST .../decline` records that the owner wants none of them. Either decision is
final. A result that waits for a decision appears in the board's
[inbox](WORK_BOARD.md).

## The page

`/workspace/improve` lists the experiments that wait for a choice, then the running
one, then the finished ones. The start dialog offers two levels, which are the focused
mode of the optimized profile with `k` 1 and 2; it shows the second one only when
`harness_search.max_k` allows it. Only the first level was measured. Every other
setting is under the advanced settings. `harness_search.profile` is the default of the
API, not of the dialog.

The Gateway runs one experiment at a time. `busy` in the list says that it works on
one, which may be another user's, so that the dialog can say so before the start.

The result page compares two runs on the same file. The previews read the runs' own
threads, so they end when such a thread is deleted. The changes and the result itself
read the experiment's copies and stay.

## Deleting an experiment

`DELETE /api/harness-search/experiments/{id}` removes the record, the copies of the
results, the files under `replaced/`, and the threads of its runs and sessions. The
source conversation, accepted files and the library entry stay. An experiment that is
queued, running or being delivered gives `409`. When one of the threads cannot be
deleted, the record stays, and the same call goes on from there.

## The library

When the reflection writes a lesson with a cue and evidence, the adopted harness
and the lesson join the library of the user and the thread's project
automatically. Only the editing sessions of later experiments in that project read
it, as examples whose facts they must check again. No run starts from an entry,
and no chat receives one, so an entry needs no approval. `GET
/api/harness-search/lessons?project_id=...` lists entries and `DELETE
/api/harness-search/lessons/{id}` removes one. Threads without a project share one
library per user. An experiment reads only entries that existed when it started.
`harness_search.library_scope: setup` narrows them to the same profile, mode, `k` and
model, and `library_tag` in a request keeps a benchmark arm apart. `library: off` or
`read` leaves the library alone. An entry from a thread under a project's data policy is left out
where that policy does not apply, because it quotes that thread.

## Models, cost and caps

Six roles can have a model and a reasoning effort of their own: `executor`, `inv`,
`dom`, `compose`, `select` and `reflect`, in `harness_search.roles` or in `roles` of a
request. An unset field follows `editor_model`, then the request. The record keeps
what was asked for and what ran, and names every fallback.

`result.cost` adds up the model calls from the host's event log, each under its own
call id, for every run of the experiment, the failed and cancelled ones too. `total`
is the whole loop and `to_result` leaves out the reflection. `unlisted_tokens` is use
that only the host's run total knows, such as a subagent's. `complete: false` means
that a call reported no usage, so the numbers are a lower bound. `calls.jsonl` in the
experiment's folder has one line per call, without any message text. Tokens are not
money: cached input is cheaper with most providers.

No cap is set by default. `max_run_tokens`, `max_run_calls`, `max_experiment_tokens`
and `max_experiment_calls` set them for everyone, and `limits` in a request can only
lower them. The host looks at a running run every few seconds, so a cap can be passed
by the calls in flight. What finished before a cap can still be accepted.

## Differences from the reference

| | Reference | Here | Reason |
| --- | --- | --- | --- |
| Delivery | the chosen output is the submission | the owner accepts it first | the target is a live conversation and its files |
| Scripts | run with the agent's shell | run offline on a copy, only where the operator set an image | model-written code must not have the agent's or the Gateway's rights |
| Subagents | any tools of the solver | file tools only | the same |
| Plugins and hooks | code inside the tool loop | a choice of two host actions | the same; this part stays only partly equivalent |
| Tool guidance and constraints | files of their own | part of `guidance.md`, as in the reference's Codex adapter | one always-on text |
| Recursion modes | both modes from the same base runs, each with its own pool | one mode per experiment | cost |
| Library scope | one per run, mode and domain | one per user and project, or per setup | a project is the domain |
| A final without a result | counts as delivered above 200 characters | must pass the host's checks | "I could not make the file" is no delivery |
| A failed selector | takes the first final | offers nothing; the owner chooses | a default is no comparison |
| Frequency at `k = 1` | calls a `1/1` failure noise | weighs its evidence | one run has no frequency (`prompt_wording: google` keeps the sentence) |
| Evidence | trajectories and files | the same, and the host's checks of each run | the host has them anyway |
| Editing sessions | a separate coding agent | a VassilFlow run without a command line | the agent's shell is a deployment choice |

In the reference's ablation, the full system scores higher than the one without
scripts or without skills, so part of the published gain may not carry over.

## Measured quality

These numbers are of an earlier version, without the profiles, the host's checks and scripts.
On five made-up office tasks that the plain agent often gets partly wrong, with a small
model at low reasoning effort and no code execution, the result of one `k = 1`
experiment scored 17 points of 100 lower on average than the pick of a blind
selector among four plain runs, for about twice the tokens (one-sided p = 0.025).
It was better on the task where plain runs tended to give up, and worse where they
made calculation errors. This says nothing about other models, larger `k` or
long coding work. Compare the offered result with the plain agent's result before
you accept it. The method and numbers are in the
[plan review](../../docs/plans/2026-12-21-adaptive-harness-review.md).

## Limits

- Experiments copy files on the Gateway host and need the local sandbox. Other
  sandboxes get `409`.
- Run the Gateway as one process. The limit of one experiment, and the check that
  marks an unfinished one as interrupted, are kept in its memory.
- Runs get `run_project_tests` only when the source thread belongs to a project
  with a [test runner](CONFIGURATION.md#offline-project-tests-and-zip-export).
- Folders such as `node_modules`, `.git` and virtual environments are not copied
  into the seed.
- Each run and session keeps its own copy of the files on its thread. A large
  project multiplies that by about `7k + 2`. A start that would not leave 1 GB free
  gives `507`.
- `run_python` and hooks work in the local sandbox only. A deployment without Docker
  runs neither scripts nor the checks that use them.
- The reflection marks an edit `confounded` when one run is all that stands behind
  it.
