# Harness search

Harness search adapts the instructions an agent works under, using the agent's
own runs of one task as evidence. It follows the Propose, Probe, Compose and
Evaluate method of [Google Research Harness²](https://github.com/google-research/harness2)
(Apache-2.0). The files under `vassilflow/harness_search/` that carry its code
or prompts keep its notice and say what changed.

It is off by default (`harness_search.enabled: false`).

## What a harness is here

A harness is a small tree of instruction files:

| Path | Role | In context |
| --- | --- | --- |
| `guidance.md` | procedure and standing rules | on every model call |
| `memory.md` | short facts true for every task of this kind | on every model call |
| `skills/<name>/SKILL.md` | an on-demand workflow | only when the agent reads it |

The two always-on files share a 6,000-character cap. A skill needs `name:` and
`description:` frontmatter, and its name must appear in an always-on file so
the agent knows when to read it.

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
5. **Evaluate.** The base and final rollouts are ranked by the host's own
   evidence: files delivered, clean run end, the `run.verification` verdict,
   then fewer failing syntax checks and missing local references. A single
   best rollout wins outright. A tie goes to a selector session that sees the
   outputs under shuffled anonymous ids and may pick the base; an unusable
   answer keeps the base.
6. **Reflect.** When a changed harness wins, a reflection session writes what
   each edit did and at most one transferable lesson. The winning harness
   enters the project library as a `proposed` entry.

That is `4k` rollouts and `3k` proposer sessions, checked by the ledger, plus
the selection and reflection sessions. Every step is an ordinary run of the
requesting user on its own thread, with that user's permissions and the
deployment's `model_policy`. One experiment runs at a time per Gateway
process, and the steps run one after another, because they share the model
servers.

`GET /api/harness-search/experiments/{id}` returns the record: each rollout's
status, verdict and changed files, each stage's notes, diff and harness, the
selection with its ranking, the ledger and the time spent.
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

## Limits

- Rollouts copy files on the Gateway host, so experiments need the local
  sandbox. Other sandboxes get `409`.
- Rollouts get `run_project_tests` only when the source thread belongs to a
  project with a
  [test runner](CONFIGURATION.md#offline-project-tests-and-zip-export).
  Without a test tool no rollout can reach the verdict `success`, and selection
  falls back to weaker evidence.
- There is no web page for experiments or the library; use the API.
- Selection compares outputs, not edits. One rollout per candidate is weak
  evidence; the reflection record marks such rows `confounded`.
- The cost is real: with the local model, one rollout of a large task takes
  minutes to tens of minutes, and one experiment is several rollouts.
- A harness helps only on work like the task it was searched on. Measured with
  a local Qwen model on one project: a harness searched on a whole-app task and
  reused on single-screen tasks cost more tokens on all three screens, and one
  searched on a single-screen task reduced model calls and re-reads on three
  unseen screens, clearly on one of them. Run-to-run variance was large, so
  judge a harness on several runs. Both flags stay off by default.
