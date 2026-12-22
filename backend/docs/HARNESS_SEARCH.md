# Harness search

Harness search improves the result of one request. It runs the request on copies
of a conversation's files, improves the agent's instructions from what those runs
showed, runs the request again with the improved instructions, and offers that
last result. In the web app this is "Improve this request".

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

A run sees the request text and the files, not the earlier messages of the
conversation. The request must therefore stand on its own. Nobody can answer a
run, so it cannot ask: it says in its reply what it assumed or what is missing.

## In the web app

The flask button in the composer opens the start dialog with the draft, or with
the last message when there is no draft. **Improve requests** in the sidebar
lists the experiments. An experiment's page shows its progress, then the offered
result next to the plain agent's result, with the server's checks and the diff of
every changed file. The technical record below them holds each session's notes
and instructions. Both entries show only while the feature is on. A chat with a
custom agent has no button, because the runs use the default agent.

The threads of the runs and sessions stay out of the chat lists. The experiment's
page links to them.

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

5. **Select.** The pool is the `k` finals. With `k = 1` the only final is the
   result. Otherwise a session that sees the request, the source files and what
   each final produced, under shuffled anonymous ids, picks one. The base runs
   are not in the pool, and tokens or time play no part. When the selector gives
   no usable answer, the first final stands in and the record says so.
6. **Reflect.** A session reads every candidate, not only the chosen one, and
   writes what each edit did and at most one lesson. It is left out when a final
   only stood in, because then nothing says that this final is the better one.

That is `4k` runs and `3k` editing sessions, checked by the ledger. A proposal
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

## What a harness is here

| Path | Role | In context |
| --- | --- | --- |
| `guidance.md` | procedure and standing rules | on every model call |
| `memory.md` | durable facts | on every model call |
| `skills/<name>/SKILL.md` | an on-demand workflow | only when the agent reads it |

`guidance.md` and `memory.md` share a 6,000-character cap. A skill needs `name:`
and `description:` frontmatter, and its name must appear in an always-on file so
that the agent knows when to read it. Validation rejects every other file: a
proposal can change what the agent is told, but never what it may do.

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
- `library/`: earlier adopted harnesses of the project.

The host's checks (run verdict, syntax, missing references, tests) are evidence
for the sessions. They do not rank or reject a result.

## Accepting a result

`POST /api/harness-search/experiments/{id}/accept` delivers the chosen final, or
the run named by `label`. Any run that left a result qualifies, a base run too.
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

## The library

When the reflection writes a lesson with a cue and evidence, the adopted harness
and the lesson join the library of the user and the thread's project
automatically. Only the editing sessions of later experiments in that project read
it, as examples whose facts they must check again. No run starts from an entry,
and no chat receives one, so an entry needs no approval. `GET
/api/harness-search/lessons?project_id=...` lists entries and `DELETE
/api/harness-search/lessons/{id}` removes one. Threads without a project share one
library per user. An entry from a thread under a project's data policy is left out
where that policy does not apply, because it quotes that thread.

## Differences from the reference

| | Reference | Here | Reason |
| --- | --- | --- | --- |
| Delivery | the chosen output is the submission | the owner accepts it first | the target is a live conversation and its files |
| Editable parts | prompts, skills, scripts, subagents, plugins | prompts and skills | scripts and plugins are model-written code that would run with the agent's or the Gateway's rights |
| Recursion modes | both modes from the same base runs, each with its own pool | one mode per experiment | cost |
| Library scope | one per run, mode and domain | one per user and project | a project is the domain |
| Evidence | trajectories and files | the same, and the host's checks of each run | the host has them anyway |
| Editing sessions | a separate coding agent | a VassilFlow run without a command line | the agent's shell is a deployment choice |

In the reference's ablation, the full system scores higher than the one without
scripts or without skills, so part of the published gain may not carry over.

## Measured quality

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
  project multiplies that by about `7k + 2`.
- The reflection marks an edit `confounded` when one run is all that stands behind
  it.
