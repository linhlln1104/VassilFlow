# Write check and run verification

A run's status says how it ended. It does not say whether the work it produced
was checked: a run can end `success` with files that do not parse, and a model's
final report can claim tests passed when none ran. The write check and the run
verdict answer that second question from evidence the harness records itself.

Configuration: `write_check` in `config.yaml`, see `config.example.yaml`.
Code: `vassilflow/agents/middlewares/write_check_middleware.py` and
`vassilflow/runtime/runs/verification.py`.

## Write check

`WriteCheckMiddleware` wraps the lead agent's tool calls. It adds no graph node,
so it costs no step of `recursion_limit`.

After a successful `write_file` or `str_replace`, it reads the whole file back
through the sandbox and parses it:

| Files | Checker |
| --- | --- |
| `.py` | `ast.parse` in the Gateway process |
| `.json` | `json.loads` in the Gateway process |
| `.js`, `.mjs`, `.cjs` | `node --check` on a temporary copy, when `node` is on the Gateway host's `PATH` |

`node --check` parses the file and runs none of it. A `.js` file with top-level
`import` or `export` is parsed as a module. The check runs without
`NODE_OPTIONS` and `NODE_PATH`, with a time limit of `timeout_seconds`. When
Node.js is missing, times out or the file is larger than `max_file_bytes`, the
file is recorded as written and unchecked; it never counts as checked.

After every write of an `.html`/`.htm` page or an ES module, the local files
it refers to must exist: `<script src>`, `<link href>`, `<img>`, `<source>`,
`<iframe>`, `<audio>` and `<video>` sources, and relative `import` specifiers
with a file extension. References are resolved against the file's own folder.
Absolute URLs, root-relative paths (`/x.js`, the web root is unknown),
fragments, templated values and HTML comments are skipped. A missing file is
reported in the tool result and stays missing until a later write creates it,
or until the page is written again and the file is found. A file that cannot
be read (binary, denied) is not counted as missing.

With `write_check.api_contract: true` (default `false`), the API calls in a
written frontend file (`.js`, `.mjs`, `.cjs`, `.jsx`, `.ts`, `.tsx`, `.vue`,
`.svelte`, `.html`) are compared with the routes that the FastAPI source of the
same project declares. Nothing is run or imported: the routes come from `ast`
(`APIRouter`, `include_router` across files, decorators, `add_api_route`), and
the calls from a small script reader. The backend is looked up in the file's
top-level project folder, then in the whole `workspace` or `outputs` folder; a
file outside thread storage is not compared. A mismatch is appended to the tool
result with its line and the routes that exist under the same resource. It
clears when the call is fixed, or when a `.py` write, a `bash` call or a `task`
adds the route. Each check searches the project again, about 0.4 seconds per
frontend file on the LoGachERP project with a local sandbox.

Only a certain mismatch is reported, because a wrong report makes the model
break working code. These cases stay silent:

- a path whose first segment belongs to no known route, such as another
  service or a page address;
- a path built from too many variables, and a function that is not known to send
  requests;
- every call, when the backend registers a route in a way the source does not
  show: a computed path, a loop over routers, a mounted application, or a route
  package such as `fastapi-users`. A computed `prefix=` is accepted and treated
  as a base path.

A file that does not parse **stays written**. The error, with its line, is
appended to the tool result, and the result keeps its success status. Rejecting
the write would make the model generate a large file again from the start; the
appended note lets it fix the one line. The tool message also carries the
result in `additional_kwargs.write_check`.

The middleware also records test runs:

- a tool named in `test_tools` (default `run_project_tests`), from its
  `exit_code`. Exit code 5 of `run_project_tests` means that pytest found no
  tests, as in a JavaScript project, and is not recorded as a run;
- a `bash` command whose executable is a test runner (`pytest`, `python -m
  unittest`, `npm test`, `node --test`, `go test`, `cargo test`, and similar).
  Its outcome comes from the same output parser that checks a subagent's
  `tests_passed` criterion. An `echo pytest` or a `grep` is not a test run.

Everything is kept in the run's runtime context, which the graph and the worker
share; nothing is written to the checkpoint.

## Run verdict

When a run settles, the worker builds the verdict from that evidence and stores
it as the `run.verification` event, once per run, next to the delivery receipt.
A paused run (`waiting_for_input`) gets its verdict when it resumes and settles.

The first rule that matches decides the verdict; `reasons` lists every
defect that applies, in this order:

| Verdict | When |
| --- | --- |
| `interrupted` | The run was cancelled. |
| `waiting` | The run paused for input (API only; no event is stored). |
| `failed` | A written file's latest check failed (`syntax_errors`). |
| `failed` | A written page or module refers to a local file that does not exist (`missing_references`). |
| `failed` | A written frontend file calls an API route that the backend does not declare (`api_mismatch`; only with `write_check.api_contract`). |
| `failed` | The last test run after the last write failed (`tests_failed`). |
| `failed` | The run ended with an error that is not a budget stop (`run_error`). |
| `partial` | The run stopped at a budget or guard (`stop_reason` ending in `_capped`, or `model_stream_interrupted`) after it changed files (`stopped_early`). Without changes it is `failed`. |
| `success` | A test run after the last write passed (`tests_passed_after_last_write`), or no file changed and a test run passed (`tests_passed`). |
| `unverified` | Files changed and no test ran after the last write (`no_tests_after_last_write`), or the run changed nothing the harness can check (`no_checkable_output`). |

A fix counts: when a file that failed is written again and parses, its latest
check is the one that counts. A test run before the last write does not cover
it. The verdict lists at most 20 failing files with a bounded error each; it
holds no file contents.

## Reading the verdict

`GET /api/threads/{thread_id}/runs/{run_id}/verification` returns the stored
verdict with `recorded: true`. Without one (the run is active, predates this
feature, or had `verdict_enabled: false`), it returns `recorded: false`, a
`null` verdict while the run is active, and otherwise a verdict derived from
the status alone with the reason `no_evidence_recorded`. It never reports
`success` without stored evidence.

The web UI reads the verdict when a run finishes and shows a notice for
`failed`, `partial`, `success` and for `unverified` runs that changed files.
It stays quiet for runs that changed nothing, for cancelled runs and for runs
without a stored verdict.

### Pass rate by model

`GET /api/console/outcomes?days=30` (`runs:read`, SQL database only) counts the
verdicts of the caller's finished runs per model, for runs that started in the
window. `timezone` and `tz_offset_minutes` work as in `GET /api/console/usage`.
Each row has:

- `model`: the model the run was started with, `null` when the run names none;
- `runs` and `verdicts`: the finished runs, and how many have each verdict;
- `pass_rate`: `success / (success + failed + partial)`, `null` when nothing
  could be checked;
- `reviews`, `approved` and `approval_rate`: the decisions of the
  [work board](WORK_BOARD.md) reviewers on the results of these runs.

The **Token usage** page shows the same table. Read the rate with its counts:

- `success` needs a passing test run after the last write, but `failed` does
  not need a test. A model whose work is rarely tested therefore gets a low
  rate from few runs.
- `failed` includes runs that ended in an error, a provider failure included.
- Runs differ in difficulty. Two models compare only on similar work.
- Verdicts are counted only when `run_events.backend` is `db`.

## Coordination tasks

A coordination Worker run that ends `success` with a verdict listed in
`write_check.block_dependents_on` (default `[failed]`) settles as
`verification_failed`: the task fails and tasks that depend on it do not
start. A run that stopped at a budget already settles as `stopped`. Add
`unverified` to require a passing test run after the last write.

## Advisory judge

`verification.judge_enabled` adds one model call to a `task` delegation whose
acceptance checklist left criteria UNVERIFIED. The judge sees the criteria,
the checklist's deterministic results and the subagent's report, has no tools,
and labels each UNVERIFIED criterion `supported`, `contradicted` or
`insufficient_evidence` with a one-sentence reason. The labels are appended to
the result as advice and stored in `subagent_judge_verdict`; the checklist
leaves do not change.

`verification.judge_model_name` selects the judge model; the user's model
policy applies to it. Unset, the judge uses the subagent's own model and the
result says it is not independent. A judge that fails, times out or returns
no usable JSON leaves the result without a judge section. Durable `batch_task`
items are not judged.

## Limits

- Only the lead agent's own writes and test runs are recorded. Subagent work
  has its own acceptance checks (`subagents/acceptance_checks.py`).
- Writes made through `bash` (for example `cat > file`) are not seen.
- A syntax check proves the file parses, not that it works. Only a test run
  after the last write moves a run to `success`.
- CSS and HTML syntax is not checked; only HTML references are.
- The API comparison covers paths and methods. It does not compare the base
  path (`/api/v1`), query parameters, request bodies or response fields, and it
  knows FastAPI only. For other backends, give a subagent an
  [`api_contract:` criterion](../../docs/guide/subagents.md) with an OpenAPI file.
- The API comparison is off by default, because it has not been shown to improve
  a run. On 61 frontends that models wrote for the LoGachERP project it matched
  1,354 of 1,357 calls, left 2 undecided and found the 1 call that was wrong.
  Of the mistakes injected into those calls it reported 95% of the misspelled
  paths and 97% of the wrong methods. All of this comes from one project.
