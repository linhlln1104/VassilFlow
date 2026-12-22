# Harness search

Harness search adapts the instructions an agent works under, using the agent's
own runs of one task as evidence. It takes its Propose, Probe and Compose steps
from [Google Research Harness²](https://github.com/google-research/harness2)
(Apache-2.0), but uses the result for another purpose; see
[Differences from the reference method](#differences-from-the-reference-method).
The files under `vassilflow/harness_search/` that carry its code
or prompts keep its notice and say what changed.

It is off by default (`harness_search.enabled: false`).

## What a harness is here

A harness is a small tree of instruction files:

| Path | Role | In context |
| --- | --- | --- |
| `scope.md` | the kind of request the harness is for | on every model call, at most 400 characters |
| `guidance.md` | procedure and standing rules | on every model call |
| `memory.md` | short facts true for every task of this kind | on every model call |
| `skills/<name>/SKILL.md` | an on-demand workflow | only when the agent reads it |

`guidance.md` and `memory.md` share a 6,000-character cap. A skill needs `name:` and
`description:` frontmatter, and its name must appear in an always-on file so
the agent knows when to read it.

A proposal that changes the harness must have a `scope.md`. The agent is told to
ignore the whole harness, skills included, when the user's request is not of
that kind. The agent makes that judgment; the host does not classify requests.
The scope is part of the content hash, so a reviewer approves it with the rest.
Entries that were approved before scopes existed have none and keep working.

A harness says how to work, never what to deliver. The prompt section tells the
agent that the request alone decides which files exist, and the proposers may
not list the parts of a finished job. The host compares the proposal with the
files that the rollouts created: when it names one, the proposer is asked once
to take it out. A name that remains does not discard the proposal; it is stored
as `names_rollout_files` in the library entry for the reviewer.

The surface is narrower than the reference one on purpose. A harness cannot
add scripts, subagents, plugins, hooks, tools or permissions, so a proposal
can change what the agent is told but never what it may do. Validation rejects
any other file.

The lead agent receives a harness as a section at the end of its system
prompt, inside the operator's `lead_prompt_overlay`. Skills are copied as plain
files to `/mnt/user-data/uploads/harness-skills/<name>/SKILL.md` and read with
the ordinary file tools. The Gateway pins the harness under a server-owned
run-context key at admission, so no request body can supply one.

## One experiment

`POST /api/harness-search/experiments` with a thread the caller owns and the
request to run. The thread's `workspace`, `uploads` and `outputs` are copied
once into a frozen seed (at most 5,000 files or 300 MB). The source thread is
never written. With `k = 1`:

1. **Base.** One rollout of the current harness: a new thread with a copy of
   the seed, running the request as an ordinary run.
2. **Propose.** Two sessions, INV (how the agent works) and DOM (what a
   practitioner knows), each edit a copy of the harness in their own
   workspace, reading the base rollout's trajectory, file diff and the host's
   verification. An invalid proposal gets one retry with the validation
   errors, then inherits the base harness.
3. **Probe.** One rollout per candidate.
4. **Compose.** One aggregation session reads both candidates, their notes and
   rollouts, and composes the final harness. One rollout of the final.
5. **Evaluate.** All rollouts are ranked by the host's own evidence: files
   delivered, clean run end, the `run.verification` verdict, then fewer failing
   syntax checks and missing local references. Among the adapted harnesses in
   the best tier, the one with the cheapest rollout is nominated. The base and
   the nominee then run `confirm_rollouts` more times each (default 3). The
   nominee is adopted when none of its runs has worse host evidence than the
   worst base run of the same request, and it either beats the base in every
   pair or uses at least 10% fewer tokens over all pairs. Otherwise the base
   stays. The rollout that earned the nomination does not count.
6. **Reflect.** When a changed harness wins, a reflection session writes what
   each edit did and at most one transferable lesson. The winning harness
   enters the project library as a `proposed` entry.

Pass `confirm_tasks` to make step 5 test reuse: up to `confirm_rollouts` other
requests of the kind the harness will serve. The pairs are spread over them.
Without them the experiment's own request is repeated. That removes luck, but
it says nothing about other requests, and the record then has
`other_requests: false`. Read this field before you approve an entry.

With `confirm_rollouts: 0` the reference method applies: only the base and the
final harness compete on one rollout each, and a selector session, which sees
the outputs under shuffled anonymous ids, decides a tie. The cost of a run then
plays no part.

That is `4k` rollouts and `3k` proposer sessions, checked by the ledger, plus
up to `2 * confirm_rollouts` confirmation rollouts and the reflection session. Every step is an ordinary run of the
requesting user on its own thread, with that user's permissions and the
deployment's `model_policy`. One experiment runs at a time per Gateway
process, and the steps run one after another, because they share the model
servers.

`GET /api/harness-search/experiments/{id}` returns the record: each rollout's
status, verdict, tokens and changed files, each stage's notes, diff and
harness, the selection with its ranking and confirmation, the ledger and the
time spent. Tokens need the SQL run store; without them a nominee can only be
adopted for better results.
`POST .../{id}/cancel` stops the current run and the experiment.

An experiment does not resume after a Gateway restart. The next read marks it
`interrupted` and keeps what it recorded. `max_experiment_seconds` bounds the
whole experiment; when it runs out the base harness is kept.

## The library

Entries are scoped to the user and the thread's project. `GET
/api/harness-search/lessons?project_id=...` lists them with their harness,
diff, lesson and evidence. `POST /api/harness-search/lessons/{id}/decision`
with `{"action": "approve", "content_hash": ...}` approves the exact harness
the reviewer read; a changed harness invalidates the hash. `revoke` withdraws
an entry. The active harness of a project is its most recently approved entry
that is not revoked, so revoking it returns to the previous approved one.

An approved harness becomes the base of the next experiment in that project.
With `harness_search.apply_approved: true` it is also applied to the project's
ordinary runs. Nothing is applied without an approval.

## Differences from the reference method

The published gains of Harness² do not carry over to this feature, because the
two answer different questions.

| | Reference | Here |
| --- | --- | --- |
| What the user gets | the output of the refined run, for the same task | nothing from the experiment itself; the harness, once approved, serves later requests |
| Start of each task | the same base harness every time; earlier harnesses are reading material for the proposers | the project's active approved harness |
| Library | grows after every task without a review | only entries a person approved |
| What decides | the composed harness is delivered at `k = 1`; a blind selector compares outputs above that; cost plays no part | host evidence, then token cost, then confirmation pairs |
| Editable parts | prompts, skills, scripts, subagents, plugins | prompts and skills |
| Tool results in the evidence | 50,000 characters each; below 10,000 is refused | 1,500 characters each, fewer in a long run |
| Task files for the proposers | copied into `context/source/` | not given |
| Produced files in the evidence | complete | a diff, cut at 12,000 characters per file |
| Recursion | parallel or sequential | parallel only, one step after another |

The first row matters most. The reference paper measures improvement on the task
that was refined and says that transfer to another task is not guaranteed. The
evaluations listed under Limits measured only transfer.

The three evidence rows are defects of this port, not choices. In the four
completed experiments on the larger sample project, 56 of 71 file reads and 31
of 92 diffs reached the proposers cut, so they could not check most facts that
they wrote down.

## Limits

- Rollouts copy files on the Gateway host, so experiments need the local
  sandbox. Other sandboxes get `409`.
- Rollouts get `run_project_tests` only when the source thread belongs to a
  project with a
  [test runner](CONFIGURATION.md#offline-project-tests-and-zip-export).
  Without a test tool no rollout can reach the verdict `success`, and selection
  falls back to weaker evidence.
- There is no web page for experiments or the library; use the API.
- Confirmation limits harm; it does not prove a benefit. Tokens of repeated runs
  vary by about 23% (root mean square over six tasks), so three pairs still let
  a harness that changes nothing pass about one time in four. Resampled from
  stored runs, three pairs on other requests would have adopted a harness that
  made runs dearer about 7% of the time and a useful one about 85% of the time.
- The reflection record marks an edit `confounded` when one rollout is all that
  stands behind it.
- The cost is real: with the local model, one rollout of a large task takes
  minutes to tens of minutes. One experiment with `k = 1` and three
  confirmation pairs is ten rollouts and three to four sessions.
- A clear benefit in ordinary runs has not been shown. Three evaluations, each
  with its rule written down first, asked for at least 20% fewer model calls or
  tokens and a gap larger than the spread of the base runs. A harness searched
  on a whole-app task and reused on single screens met it on 0 of 3 screens and
  cost more, because it listed the 16 files of that app and 6 of 9 runs built
  them all. One searched on a single screen met it on 1 of 3. One searched and
  confirmed as described here, on small API modules with another model, met it
  on 0 of 2: it cost 2% fewer tokens over six pairs, with equal quality. Both
  flags stay off by default.
