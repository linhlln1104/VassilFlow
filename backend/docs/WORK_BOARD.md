# Work board

The work board lets a user hand work items to their agents and agent teams, and
see where each item stands. The agent of a chat can propose such an item. A
reviewer agent checks every result, and the user accepts it before it counts as
done. It is off by default (`work_board.enabled: false`) and needs the database
and the local sandbox.

An item from a chat goes this way:

1. The agent of the chat proposes the item with its parts, on a card. Nothing
   runs.
2. The user approves, edits or drops it.
3. Each part is done by its agent and checked by the reviewer, on a private copy
   of the chat's files. The reviewer sends a part back for as long as its points
   get solved ([when the work stops](#when-the-work-stops)).
4. The user accepts the result, sends it back with notes, or drops it. Only an
   accepted result changes the files of the chat.

## Columns

| Column | Who moves a card there |
| --- | --- |
| `backlog`, `todo` | the user |
| `in_progress` | the board, while an agent works or a lead plans |
| `in_review` | the board, while the reviewer agent reads the result |
| `blocked` ("Waiting for you") | the board, when the item needs the user |
| `done` | the board when the user accepts the result, or the user |
| `cancelled` | the user, also by dropping a proposal or a result |

`waiting_on` says what a blocked item waits for: `approval` (a proposal),
`acceptance` (a result), `user` (a question or an error), or `subtask` (one of
its subtasks waits for the user).

A card shows its key (`VF-<n>`, numbered per user), the assignee, the phase
(`queued`, `working`, `reviewing`, `planning`, `replanning`, `subtask VF-n`, or
`subtasks VF-n, VF-m` when several run at once),
the models and tokens it has used so far, and for a team item the done count of
its subtasks. Subtasks that a new plan replaced are not counted.

While an item is open, each of its subtasks is also a smaller card, in the column
of its own state. It names its item and what it waits for. The board moves these
cards; the user opens them but cannot drag them. When the item is done or
cancelled only the item's card stays, with a button under it that opens its
subtasks in the same column. **Show subtasks** turns the smaller cards of open
items off, and the browser remembers the choice.

## Proposals from a chat

While the board is on, the agent of a chat has two more tools:

- `propose_work` creates an item with one or more parts. Each part names its
  agent, the parts it waits for, and a model if the user asked for one. The item
  is `blocked` and waits for `approval`. The tool's description lists the user's
  agents, their roles in teams, and the configured models. With `revises` the
  agent changes a proposal of the same chat that still waits; its new parts
  replace all old ones.
- `check_work` reads the state of the items that came from this chat.

### Which work becomes an item

The description of `propose_work` tells the agent to decide by the kind of work:

| The request | What the agent does |
| --- | --- |
| A question, an explanation, advice, a look at something | answers |
| Does not say what will be different afterwards ("make it better") | asks |
| A clear, small change that is easy to undo and that nobody else needs to check | does it in the chat |
| Any other change: new behaviour, a bug to investigate, a change in how a program handles money, stock, permissions or stored data, or in several of its parts | proposes an item, also when one agent can do it |

What the user says comes first: they can ask for an item for something small, or
tell the agent to do something large itself. One item has one part unless its
parts can be done and checked without each other, because every part costs a work
run and a review, and a feature split into code, tests and documentation is
checked in pieces that do not work alone.

The rule is in the tool and not in the system prompt, so a chat without the
board does not pay for it. It is text for a model, so it holds most of the time
and not always. Before you change it, measure the first action of your model on
requests of each kind, including some that you did not use to write the text.
With `gpt-6-luna` and 15 requests in Vietnamese that nobody used to write the
text, three runs each, the first action was right in 39 of 45 runs, against 21
with the earlier text that asked for work "that several agents should do or
check".

There is no tool to approve, start, accept or delete. The user does that on the
card, so text in a file or a web page cannot make agents run. For the same
reason `propose_work` does not ask for [tool approval](CONFIGURATION.md#hitl-tool-approval).

The Gateway grants these tools per run, only for a chat that a signed-in user
runs in the browser. Runs from IM channels, schedules, extensions and API tokens
do not get them, nor do the board's own sessions, so an agent that works on an
item cannot create more work. A chat may have five proposals waiting at once.

A proposal with several parts belongs to `lead_agent`, the default agent. Its
parts are the plan, so no lead plans again before the first part starts. A
proposal with one part is an item for that part's agent.

### Which model a part runs on

In this order: the agent's own model, the model of the part, the model of the
item, the first model in `config.yaml`. A proposal gets the model of its chat.

## The user accepts the result

A finished item waits for `acceptance`. The user can:

- **accept** it. The changed files go into the chat the item came from, and the
  chat's agent gets a note with these files and the agents' reports. Files that
  VassilFlow keeps for itself, such as stored tool outputs, are not part of a
  result. An item without a chat, or whose chat was deleted, only becomes `done`.
- **send it back with notes**. The notes reach the agent and the reviewer, and
  the review rounds start from zero. For an item with subtasks the lead plans
  subtasks for the notes; the finished ones stay. If a subtask is what waits, the
  notes go to that subtask.
- **drop** it. The item is `cancelled` and the chat stays as it is.

A file that the user changed in the chat after the work started is never
overwritten. Accepting then answers 409 with `code: files_changed` and the list
of files. With `keep_both` the user's files stay and the agents' versions go to
`outputs/<key>/` of the chat. A chat that is working on an answer refuses the
delivery until it has finished.

When the work stops and the reviewer still asks for changes, the result waits
for the user as well, with the reviewer's points on the card. The user can take
it as it is.

Under a result the card lists the small points that did not send it back, and
says when nobody could run the code. The user picks the points to be fixed and
sends them back with one click; the others stay on the list. The list comes from
the last review of each subtask and of the combined result.

`acceptance: false` on an item skips this step: the result is delivered as soon
as the reviewer approves it. It still waits for the user when files clash or the
reviewer has open points. **Approve, accept when it passes** on a proposal sets
it together with the approval (`POST /api/work/items/{id}/start` with
`{"acceptance": false}`), so small work needs one click instead of two.

## Sessions

Agents work in threads of their own. These threads belong to their item: they
are not in the chat list, the project's chats, the search or the `@` menu, and
the card links to each of them. Deleting an item deletes its subtasks, these
threads and their files. The chat the item came from stays.

## One item, one agent

Assign the item to an agent and optionally a reviewer agent, and
optionally name a source thread whose files the work starts from. Starting the
item:

1. creates the item's home thread, bound to the assigned agent, with a copy of
   the source thread's `workspace`, `uploads` and `outputs` (at most 5,000
   files or 300 MB). The source thread is not written before the user accepts
   the result. A frozen copy of the start stays on the host, so every review
   sees the whole change since then;
2. runs the agent there with the item's title and description;
3. copies the result to a new thread bound to the reviewer, with a brief that
   holds the task, the worker's final reply, the host's own `run.verification`
   checks, and every changed file with its diff;
4. reads the reviewer's points. Without one that blocks, the work ends;
   otherwise the worker gets the blocking ones as a new run on the same thread.

When a run pauses for the user, ends in error, or the reviewer gives no
decision, the item goes to `blocked` with the reason. Answer on the card or in
the item's panel. The item then continues on the same home thread with your
answer, the last review's notes and anything else that a run which failed or
asked something left undone. Without a
reviewer the work ends when the worker run succeeds, unless the host's syntax
checks failed.

### What a review can say

The reviewer sorts every point into a kind, and the host decides from the kinds:

| Kind | Meaning | What happens |
| --- | --- | --- |
| `request` | breaks something the owner asked for, quoted | goes back to the worker |
| `broken` | fails, loses, mixes up or exposes data in normal use | goes back to the worker |
| `contract` | does not fit how another part of the program calls it | goes back to the worker |
| `elsewhere` | a subtask needs a change in files it may not touch | goes to the lead at once |
| `note` | everything else, such as a function nobody asked for | is kept for the owner |

The prompt asks for two looks in one review: at what the owner asked for, and at
the result in use, step by step. A reply whose points cannot be read gets one
retry. The older form, notes with an `APPROVE` or `CHANGES` verdict, is still
understood and counts as one point.

The text is in `app/gateway/work_review.py`. Before you change it, measure it on
saved reviews: how often it names a known fault, and how often it passes a
result that has only small ones.

### When the work stops

A point that still holds is raised again with its number, so the board can tell
work that gets on from work that is stuck. It stops when

- one point still holds after `work_board.max_review_rounds` fixes (default 2), or
- the worker has run `work_board.max_work_rounds` times (default 6), also when
  every point so far was solved.

Notes of the owner, a new plan of the lead and a merge clash start both counts
again.

### Whose words count

Every worker, reviewer and lead gets the owner's request in full: the item's
description, and after it everything the owner said since, with the time, the
subtask it was about and the question it answers. That includes notes for another
subtask and answers written in a worker's session. The order when they differ is
the owner's latest word, the owner's earlier words, the lead's description, the
reviewer's points. The lead can therefore leave something out without it being
lost: the reviewer checks against the request itself. The newest 24,000
characters of the later words are given.

## Teams

A team has a lead, an optional reviewer, and members with a role each. A team
item's home thread is bound to the lead. Starting it runs the lead once to
split the item into at most `work_board.max_subtasks` subtasks, each given to
a member. Every subtask costs a work run and a review, so the lead is asked to
use as few as the item needs. A plan that is not a valid `subtasks` block gets one retry.

By default the subtasks run one after another. Each starts from a copy of the
parent's files at that moment, goes through the work and review loop above, and
when approved its changed files are copied back into the parent. The next
subtask therefore builds on the merged result, and two subtasks never edit the
same files at once.

### Subtasks in parallel

With `work_board.max_parallel_subtasks` above 1 the lead also says which
subtasks each subtask must wait for, and up to that many run at the same time.
A subtask for which the lead gives no answer waits for all earlier ones.

- Every subtask still works on its own copy, so agents cannot overwrite each
  other while they work.
- Results are merged one at a time. If another subtask changed one of the same
  files in the meantime, nothing is merged: the subtask's copy moves onto the
  current files, and its worker gets its own version back with the request to
  combine both. If it clashes again after two such rounds, it is blocked. The
  worker's own version stays in its session until a run has finished with it.
- When a result was merged onto work it had not seen, the reviewer checks the
  combined result before the item is done. If it asks for changes the lead plans
  subtasks for them, which counts as a new plan (`max_replans`).
- When one subtask is blocked no other starts, and the running ones finish, so
  their approved work is kept.

Each running subtask is one more agent on the model server. Keep the value at or
below the number of requests your server handles at once.

### When a subtask cannot be finished

The lead plans the rest of the item again when the subtask itself failed:

- the work stopped at the review, as above;
- the reviewer found something the subtask may not change itself (`elsewhere`);
- there is no reviewer and the host's checks failed on the written files;
- the run used up its step or token budget, or `step_timeout_seconds`;
- its changes kept clashing with those of other subtasks.

The lead sees why the subtask stopped, the points still open before that, the
worker's last reply, the files it changed, what is finished and what has not
started. Everything finished is merged into the lead's files first. The lead then
changes the plan instead of starting over:

- The stopped subtask stays the same card with its files, its session and its
  history. The lead can change its description, title or agent. Another agent
  gets the files in a session of its own, with the last reply of the first.
- A new subtask can go before it, for example for a file that the stopped one may
  not change. When the stopped one goes on, its copy first moves onto the files
  merged in the meantime. A file that both changed is handled like a clash of
  parallel subtasks.
- Subtasks that have not started stay unless the lead changes them.
- A subtask is given up only with a reason, which its card shows. What waited for
  it then waits for the new subtasks, and for what it waited for itself.

A plan that does not say what happens to the stopped subtask, or in which
subtasks wait for each other, is refused with one retry.

The lead does this at most `work_board.max_replans` times per start (default 3).
After that, or with `0`, the subtask blocks the parent. The user can then

- write what to do: the subtask goes on with these notes and all its files;
- **take the part as it is** (`POST /api/work/items/{id}/take` on the subtask):
  it is merged with its open points noted, the item goes on, and later reviews are
  told that these points are settled. This is possible right after the work was
  judged, not for a part that asks something, whose run failed, or that a restart
  of the Gateway interrupted: its files may be half changed;
- start the item again without notes, for one more run and review.

If only the user can help, the lead asks instead of planning. The item is then
blocked with the question. Answer it on the card: the lead plans first, with the
question, your answer and the item's description in front of it.

Other blocks always wait for the user, because other subtasks would meet the
same problem: an agent that asked a question, a provider error, a cancelled
run, or a reviewer that gave no decision.

A worker that asks a question ends its run without doing the work, so the board
blocks the item with that question and skips the review. Answer on the card: the
answer reaches the worker and the reviewer, also when a subtask asked. You can
also answer in the worker's session and then start the item again; the reviewer
is shown what you wrote there. In the session the agent goes on like in any
chat, so it may ask for tool approvals: settle them before you start the item.
When a run fails, the blocked reason names the model it ran on and the error.

## Models and tokens

`GET /api/work/items` and `GET /api/work/items/{id}` return `usage` for each
item: `runs`, `total_tokens`, and `models` with the runs and tokens of each. It
counts every run in the item's home thread and its review threads, so a run you
start there yourself is included. A parent includes its subtasks. The item
detail also adds `model` and `total_tokens` to the history entries that name a
run.

A run counts for the model it was started with. If its subagents used another
model, their tokens are in that same row.

### What a step costs

Every model call of a step sends the agent's prompt and the schemas of its
tools again, so the number of calls and the size of that fixed part decide the
cost. The board therefore runs its agents in a reduced form:

- Worker steps go without the tools that only a chat needs, such as
  `present_files`. Lead and reviewer steps also go without `write_file`,
  `str_replace`, `image_search` and `ask_clarification`: they read, run the
  project's tests, and answer. A lead that needs the user says so in its plan.
- Agents see the names of their skills and load a description when they need it,
  whatever `skills.deferred_discovery` says.
- The prompts list the agent's files, up to 80 of the workspace and 20 each of
  the uploads and outputs. The reviewer's prompt lists the changed files, so that an agent opens what it needs in its first turn.
- Workers change project files in place. The board takes over every change, so
  a copy in `outputs` is not needed.
- The worker and the reviewer of a subtask see which subtasks are still open. A
  test that fails only because another subtask is missing does not send the work
  back. The review of the last open subtask, or of the combined result, sees
  everything together.
- A test that failed before the work, and that the task does not ask to fix, does
  not send the work back either. The reviewer names it as a small point.

### What the agents can run

Before each step the board works out whether the item's agents can execute
anything, and says so in the prompt of the lead, the worker and the reviewer:

- With an isolated sandbox that offers `bash`, and approvals that let it run
  unattended, nothing is said.
- With a test runner granted for the item's project, agents can run the Python
  tests with `run_project_tests` and nothing else.
- Otherwise nobody can run code. This is the case for every item without a
  project on `LocalSandboxProvider`.

The lead then plans no subtask only to run something, and the reviewer does not
send work back for a run that no agent can do. Such a result was only read: the
notes name what was not run, and running it is up to you before you accept it.

### Reviews see the last review

Every review is a new thread. Its brief holds the open points of the last review
with their numbers, and its small ones. The reviewer checks the open ones first
and raises again what still holds. This also holds when you start a blocked item
again without changing anything.

A chat that you open on a board thread has the agent's normal tools.

## Agents and inbox

`GET /api/work/agents` lists the user's custom agents with their run count,
running and failed runs, last activity, token total, current items and team
roles. `GET /api/work/inbox` lists what waits on the user:

- blocked items, each with the thread that holds the question; for a parent that
  waits for a subtask this is the subtask's thread;
- chats whose last run ended on a question (`waiting_for_input`) or on a tool
  approval (`approval`), among the 200 most recent chats that are not archived.
  A chat whose run you stopped yourself is not listed;
- results of [harness search](HARNESS_SEARCH.md) that wait for a decision, when
  it is on.

## Web interface

A proposal is a card in the chat. It shows each part with its agent, model,
reviewer, order and state, and has the buttons for the current step: **Approve
and run**, **Approve, accept when it passes**, **Edit**, **Do it in this chat** and
**Drop** for a proposal, **Stop** while it runs, an answer box for a question, and **Accept result**, **Redo** and **Drop** for a result.
A part that stopped says why in the user's language, how many points are solved
and which are open. The history entry `blocked` holds the same facts in `stop`,
with a `code`; an unknown code falls back to the text in `blocked_reason`.
Every attempt can be opened to read the reviewer's notes and to go to the
session. The card reads its state from the board, so it stays current without a
model call. A board session has a link back to its item. **Do it in this chat**
drops the proposal and sends the chat's agent a message to do the work itself.

When `features.work_board` is true the sidebar shows **Work** and **Inbox**.
The work pages share four tabs:

- **Board** (`/workspace/work`): a line to give work without a chat, and the
  columns above for top-level items, with
  filters for agents, teams and your own items, a project filter, the number of
  agents working, and **New item**. A card can be dragged only into Backlog,
  To do, Done or Cancelled, and not while it runs. Clicking a card opens its
  panel: the same buttons as the card in the chat, Delete, the result, the runs
  and tokens per model, the subtasks with their attempts, and the history with
  links to every worker and reviewer session.
  `?item=<id>` opens a card directly.
- **Agents** (`/workspace/work/agents`): the roster from `GET /api/work/agents`.
- **Teams** (`/workspace/work/teams`): create, edit and delete teams.
- **Inbox** (`/workspace/work/inbox`): the entries from `GET /api/work/inbox`,
  each linked to its card, its thread, or both.

**Assign and run** creates an item from the text and starts it at once: the
user's own words are the approval, so there is no second click. The default agent
does the work and the default agent reviews it, unless the user picks another
agent or a team, which brings its own reviewer. Without a chat under **Files
from** the agent starts with an empty folder and the result stays in the item's
panel; with one it works on a copy of that chat's files and delivers there. The
work runs on the model that the user chats with until they pick another one here,
which the browser remembers. When the item is created but cannot start, it stays
in To do and the message names it, so the text is not sent twice.

The board refreshes every five seconds while any item is running, and otherwise
every 15 seconds, so an item that a chat proposes shows up by itself.

## Limits

- Workers and reviewers get `run_project_tests` only when the item belongs to a
  project with a
  [test runner](CONFIGURATION.md#offline-project-tests-and-zip-export). Without
  a test tool, board work cannot reach the verdict `success`.
- Steps run in the Gateway process, `work_board.max_concurrent_items` items at
  a time. After a restart, the first board read marks the items that were
  running `blocked`; start them again to continue.
- When the database rejects the last write of a step, the card still says that it
  runs although nothing drives it. **Stop** puts such an item and its open
  subtasks back to To do.
- With [tool approval](CONFIGURATION.md#hitl-tool-approval) on, agents edit their
  private copy and run the project's tests without asking. A step cannot wait for
  an answer, so any other reviewed tool, such as a web search, an MCP tool or a
  write to a host mount, is refused and the agent goes on without it. The item's
  history names the refused tools, and the reviewer sees those of the worker. List
  a tool in `hitl_approval.allow_tools` to let agents use it unattended.
- A stopped run can need a moment to end, for example while a command finishes.
  An item that is started again waits up to one minute for that run to release its
  thread, and is blocked only after that. Files the old run still writes stay in
  the same private copy, so the next review sees them.
- A started item keeps its assignee, because its workspace is bound to that
  agent. Create a new item to reassign the work. Its subtasks that have not
  started can still be reassigned.
- A reviewer cannot write a test of its own. It can run the project's tests.
- Every step is an ordinary run of the owner with the owner's permissions and
  the deployment's `model_policy`. A review round costs one more run of the
  reviewer, and a new plan costs one more run of the lead plus the new subtasks.
- A review by reading misses faults that only show when the code runs.
