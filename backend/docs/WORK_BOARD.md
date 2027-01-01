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
   get solved ([when the work stops](#when-the-work-stops)). In a project with
   checks the server runs every result first
   ([the server's own check](#the-servers-own-check)).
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
`acceptance` (a result), `user` (a question or an error), `subtask` (one of its
subtasks waits for the user), or `items`
([other work](#work-that-needs-other-work) has to be accepted first).

A card shows its key (`VF-<n>`, numbered per user), the assignee, the phase
(`queued`, `working`, `checking`, `reviewing`, `planning`, `replanning`,
`subtask VF-n`, or `subtasks VF-n, VF-m` when several run at once),
the models and tokens it has used so far, and for a team item the done count of
its subtasks. Subtasks that a new plan replaced are not counted.

While an item is open, each of its unfinished subtasks is also a smaller card, in
the column of its own state. It names its item and what it waits for. The board
moves these cards; the user opens them but cannot drag them. The finished ones are
folded into the item: a bar on its card shows how far it is, and a button under it
opens them there. When the item is done or cancelled only its card stays, and the
button opens all of its subtasks. **Display > Show subtasks** turns the smaller
cards of open items off, and the browser remembers the choice. The number above a
column counts items; subtasks are counted apart. A column without cards is a
narrow strip that opens when a card is dragged over it.

## Proposals from a chat

While the board is on, the agent of a chat has three more tools:

- `propose_work` creates an item with one or more parts, or gives the whole work
  to a `team`. Each part names its agent, the parts it waits for, and a model if
  the user asked for one. The item is `blocked` and waits for `approval`. The
  tool's description lists the user's agents, their roles in teams, the teams
  with their leads and members, and the configured models. With `revises` the
  agent changes a proposal of the same chat that still waits; its new parts
  replace all old ones. `builds_on` names the items it
  [needs first](#work-that-needs-other-work).
- `check_work` reads the state of the items that came from this chat.
- `tell_work` hands what the user just wrote to an item of this chat that they
  approved before. See [words while the work goes on](#words-while-the-work-goes-on).

### Which work becomes an item

The description of `propose_work` tells the agent to decide by the kind of work:

| The request | What the agent does |
| --- | --- |
| A question, an explanation, advice, a look at something | answers |
| Does not say what will be different afterwards ("make it better") | asks |
| A clear, small change that is easy to undo and that nobody else needs to check, also the same correction in several files | does it in the chat |
| Any other change: new behaviour, a bug to investigate, a change in how a program handles money, stock, permissions or stored data, or in several of its parts | proposes an item, also when one agent can do it |

What the user says comes first: they can ask for an item for something small, or
tell the agent to do something large itself. The same holds for who does it: a
team that the user names gets the work, and when the user says how to divide the
work or which agents should share it, the agent proposes those parts. Without
such a wish the agent decides by the size of the work:

| The work | Who gets it |
| --- | --- |
| One task: a fix, a report, a small program, a new feature of a program that already exists | one agent |
| Results that can be done and checked without each other | one part each |
| A whole system of several modules | a team with the roles for it; without one, a part per module |

Every part costs a work run and a review, and a feature split into code, tests
and documentation is checked in pieces that do not work alone.

The rule is in the tool and not in the system prompt, so a chat without the
board does not pay for it. It is text for a model, so it holds most of the time
and not always. Before you change it, measure the first action of your model on
requests of each kind, including some that you did not use to write the text.
With `gpt-6-luna` and 15 requests in Vietnamese that nobody used to write the
text, three runs each, the first action was right in 39 of 45 runs, against 21
with the earlier text that asked for work "that several agents should do or
check". With `gpt-6.1-terra`, seven requests that ask for several parts got them
in 20 of 21 runs, against 8 of 14 with the text that gave every item one part.
Four requests for one feature kept one part in all runs with both texts.
A small correction in two files once became an item. With the sentence about
several files, eight small changes were done in the chat in 48 of 48 runs on
`gpt-6.1-terra` and `gpt-6-luna`, against 43 without it, and eight large ones
became items in all 48 runs with both texts.

Who gets the work was measured on 28 requests in Vietnamese, three runs each; 6
of them were written after the last change of the text. The choice was right in
84 of 84 runs on `gpt-6.1-terra` and in 79 of 84 on `gpt-6-luna`. With an
earlier text that did not name a new feature of an existing program as one task,
`gpt-6-luna` gave such features to the team.

There is no tool to approve, start, accept or delete. The user does that on the
card, so text in a file or a web page cannot make agents run. For the same
reason `propose_work` does not ask for [tool approval](CONFIGURATION.md#hitl-tool-approval).

The Gateway grants these tools per run, only for a chat that a signed-in user
runs in the browser. Runs from IM channels, schedules, extensions and API tokens
do not get them, nor do the board's own sessions, so an agent that works on an
item cannot create more work. A chat may have five proposals waiting at once.

A proposal with several parts belongs to `lead_agent`, the default agent. Its
parts are the plan, so no lead plans again before the first part starts. A
proposal with one part is an item for that part's agent. A proposal for a team
has no parts: after the approval its lead reads the goal and the user's own
words, and makes them. In the edit form the owner can give a proposal to a team
or to one agent instead; a team removes the proposed parts, because its lead
divides the work anew.

### Which model a part runs on

In this order: the agent's own model, the model of the part, the model of the
item, the first model in `config.yaml`. A proposal gets the model of its chat.

Cards and teams show the source of each model: its `provider` label, or "This
computer" for a model with `locality: local`. One team can mix sources; see
[Models from several sources](CONFIGURATION.md#models-from-several-sources).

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

### Work that needs other work

An item can build on other items of the same chat, stored as `depends_on`. The
agent names them in `builds_on` of `propose_work`. While work of the chat is
unfinished the tool refuses a proposal that leaves `builds_on` out, so that the
agent states the need or says `[]`; the server never infers one from the text.

An item can be approved at any time. While one that it builds on is unfinished it
is `blocked` with `waiting_on: "items"`: it holds no run, costs no tokens, shows
under "To do" as "Waits for VF-17" and is not in the inbox. It starts by itself
when the last of them is `done`, under the authority of the click that accepted
it, and copies the files of the chat at that moment. Its agents then read what
the user asked for and accepted before.

| The user can | What happens |
| --- | --- |
| Run it now | It starts with the files in the chat as they are |
| Drop it | It is `cancelled` |
| Let a proposal or a stopped item wait for unfinished work of the chat | The same as if the agent had named it. A stopped item that changed no file gets the new files; next to changes of its own they are merged |

When an item it waits for is dropped, deleted or closed by hand, the files never
come. The item then stops with the code `base_gone` and the user decides. Items
can wait for several others and in chains; a circle is refused.

Leads, workers and reviewers are told which other items of the chat are
unfinished, and that the board brings their files, so that none asks the user
for them.

### Words while the work goes on

The user can write in the chat what they want to add or change. The chat's agent
picks the item with `tell_work`; the server takes the user's own messages, so the
agent cannot reword them. It can add a sentence of context, which the agents see
marked as not from the owner. No approval is needed, because the user has just
said it. Files attached to the message are not handed on.

| The item | What happens |
| --- | --- |
| A team or its subtasks work | The lead reads them at once and changes the plan while the subtasks that run go on. No other subtask starts until the new plan is there |
| One agent works | The run that is on is finished, and its next round has the words. A result that lacks them is not checked or reviewed first |
| Not started, or waits for other items | The words are read at the start |
| Stopped, or asked something | The item goes on with the words |
| Waits for acceptance | The result goes back, as with notes on the card |
| Waits for approval, or is closed | `tell_work` refuses and names the way: change the proposal, or propose new work |

Words that arrive while the result is being finished wait for that result and
then send it back. Each plan and each run stores as `heard` how many notes its
prompt had, so words that come in the middle stay open until a later one has
them. An item with open words is never finished. The card in the chat lists the
words and says which are in the plan.

A subtask that runs while the lead plans stays as it is: the lead cannot change,
move or drop it. What the words change for it goes to its agent as a `note`,
which also joins its description. The agent reads the note when its current run
ends, before the server or a reviewer looks at the result. A subtask whose
result is already being finished takes no note, and the lead plans a new one
instead. When the lead gives no valid plan, the running subtasks finish and keep
their results, and then the item stops. While a subtask is blocked the words wait
for the running ones, because the lead has to decide about the blocked one too.

A file that the user changed in the chat after the work started is never
overwritten. Accepting then answers 409 with `code: files_changed` and the list
of files. With `keep_both` the user's files stay and the agents' versions go to
`outputs/<key>/` of the chat. A chat that is working on an answer refuses the
delivery until it has finished.

When the work stops and the reviewer still asks for changes, the result waits
for the user as well, with the reviewer's points on the card. The user can take
it as it is.

Under a result the card lists the rare faults and the small points that did not
send it back, and says when nobody could run the code. The user picks the points to be fixed and
sends them back with one click, or accepts the result and has them fixed in a
new item. The list comes from the last review of each subtask and of the
combined result. The reviewer of the combined result is given these points of
the subtasks and names again what still holds, so the user does not read one
fault several times, or one that a later subtask solved.

`acceptance: false` on an item skips this step: the result is delivered as soon
as the reviewer approves it. It still waits for the user when files clash, the
reviewer has open points or a rare fault is left. **Approve, accept when it passes** on a proposal sets
it together with the approval (`POST /api/work/items/{id}/start` with
`{"acceptance": false}`), so small work needs one click instead of two.

## Work that goes on from a finished item

A finished card keeps what its last result leaves, in five groups:

- **Not fixed**: points that still blocked when the user took the result or one
  of its subtasks as it was, and what broke when the user ran the checks on it.
- **Rare faults**: what shows only when things meet in time, and was still there
  after its one round.
- **Broken before this work**: tests and pages that the server's own check found
  broken before the agents started.
- **Suggestions beyond the request**: what shows only after a step that nobody
  spoke of.
- **Small points**: what the reviewer named without sending the work back.

On the board a finished card shows only how many errors are left. Suggestions and
small points are listed on the opened card, because nobody asked for them. The list is worked
out from the item's history (`app/gateway/work_follow.py`), so nothing has to
keep it up to date. Work from before reviews had points has no list. A failing
test or page leaves the list when a later run of the checks passes it. Nothing
can tell that for a reviewer's point, so one on a subtask that the user took as
it was stays listed until a note of theirs quotes it.

**Open a follow-up** creates one item for all picked points, or for a new request
without any. Only the user can do that, and the click is the approval; an agent
cannot open such an item. The form shows the exact words that the agents get.
The agent of a subtask is suggested when all points belong to that subtask, and
otherwise whoever had the finished item.

The new item stays in the same project, and a project that is archived or
deleted takes none. It starts from the chat when the result went there, and its
own result goes to the same chat. Otherwise, and when that chat is gone by the
time the work starts, it copies the session of the finished item with the data
policies of that session. When the finished item was deleted or is open again by
then, the new one stops and says so.

Both cards link to each other. A point that was given away shows the item that
has it and that item's status; the board does not call it fixed. When that item
is dropped or deleted, the point can be picked again.

Every worker, reviewer and lead of the new item also gets a section with what
the user accepted before: the finished item's request and the user's later
words, and the same for the items before it, up to 12,000 characters with the
newest first. When there is no room for all of it, the first request is cut and
not the words that corrected it. To break something of it blocks the work. What was already missing
does not, unless the new item asks for it.

## Sessions

Agents work in threads of their own. These threads belong to their item: they
are not in the chat list, the project's chats, the search or the `@` menu, and
the card links to each of them. Deleting an item deletes its subtasks, these
threads and their files. The chat the item came from stays.

An agent's run stores its whole session again at each step. When the run is over
the board keeps only the last state of it, so a session can go on, and can be
branched from the end of each run, but not from the middle of one. Messages,
run events and files are not touched. `work_board.keep_session_steps: true` keeps
every step. Neither applies with `database.checkpoint_channel_mode: delta`.

Sessions from before this was added shrink once, with the Gateway stopped:

```bash
cd backend
uv run python scripts/compact_board_sessions.py PATH/vassilflow.db                     # report only
uv run python scripts/compact_board_sessions.py PATH/vassilflow.db --write PATH/new.db
```

The tool (SQLite only) does not change the database. It writes a smaller copy,
compares it with the original, and leaves the renaming to you: keep the old file
under another name until the new one has proved itself.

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
3. runs the project's tests and opens its pages, when the item's project has
   checks. What the work broke goes back to the worker at once;
4. copies the result to a new thread bound to the reviewer, with a brief that
   holds the task, the worker's final reply, the host's own `run.verification`
   checks, what the server's check found, and every changed file with its diff;
5. reads the reviewer's points. Without one that blocks, the work ends;
   otherwise the worker gets them, and the rare faults with them, as a new run
   on the same thread.

When a run pauses for the user, ends in error, or the reviewer gives no
decision, the item goes to `blocked` with the reason. Answer on the card or in
the item's panel. The item then continues on the same home thread with your
answer, the last review's notes and anything else that a run which failed or
asked something left undone. Without a
reviewer the work ends when the worker run succeeds, unless the host's syntax
checks failed.

### The server's own check

A project's owner switches the checks on in the project's settings, under
**Run results**, by picking one of the environments that the operator allows
([configuration](CONFIGURATION.md#offline-project-tests-and-zip-export)). It
holds from the next step on. After every work run that ends well, and after
several subtasks were merged, the server then runs the result itself, without a
model:

- **Tests.** It finds the project folder of the changed files (a pytest
  configuration or a `tests` folder) and runs pytest there, on the files as they
  are now and, when something fails, on the files as they were before the work.
- **Pages**, when the operator allows a browser. It starts the program in the
  container, or serves the folder of an `index.html`, and opens up to six pages
  without signing in or clicking. It looks for script errors, a blank page, a
  missing file of the program and answers of 500 and above.

| What it finds | What happens |
| --- | --- |
| A test that passed before, or that this work wrote, fails twice | goes back to the worker with the error, and no review is spent on it |
| A page error that the files before did not have, seen twice | the same |
| A test or page that was broken before | told to the reviewer and the owner |
| A test that fails only once | the same |
| A test that is gone or skipped now | told to the reviewer, who asks whether the task is the reason |
| A failure while another subtask is still open | told, because the missing part may be the reason; the merged result is then run again |
| A failure that the container can be the reason for: no network, a missing library (the project's own modules and its folder are none), an answer that took too long, a new program whose tables a separate command makes | told with that reason, never blamed on the work |
| A failure when the files before cannot run, for example because they hang | told, because nobody knows whether it is new |
| It cannot run: no project, checks off, Docker off, too large, too slow | told on the card with the reason; the work goes on |

A test or page error that still holds after `max_review_rounds` fixes stops the
work like a point of the reviewer. With reviews off (`max_review_rounds: 0`) it
still gets one fix. An error in a subtask that the owner took as it is does not
come back later. **Run now** on a result repeats the check,
for example after you switched the checks on
(`POST /api/work/items/{id}/checks`). It changes no file and calls no model.

How the program starts is found from its code: the one FastAPI object or factory
such as `create_app`, or an `index.html`. With several programs, or another way
to start, the owner writes the entry (`app.main:app` or `static`) in the same
settings. When nothing fits, only the syntax of the changed scripts is read.

The check sees what a machine can see. That a cashier never sees the total shows
only to somebody who signs in and goes through the steps. The worker and the
reviewer therefore get the tool `try_project_page`: open, fill, click, select,
press and wait, up to 20 steps, with the errors, the visible text and a
screenshot as the answer.

### What a review can say

The reviewer sorts every point into a kind, and the host decides from the kinds:

| Kind | Meaning | What happens |
| --- | --- | --- |
| `request` | breaks something the owner asked for, quoted | goes back to the worker |
| `broken` | fails, loses, mixes up or exposes data in normal use | goes back to the worker |
| `contract` | does not fit how another part of the program calls it | goes back to the worker |
| `elsewhere` | a subtask needs a change in files it may not touch | goes to the lead as soon as no other point is open; until then the worker fixes the others |
| `later` | a true fault that shows only when things meet in time, such as two windows at the same moment, or an unclear step of a guide | is fixed in one round at the end |
| `note` | everything else, such as a function nobody asked for | is kept for the owner |
| `extra` | a `request` or `broken` point that shows only after a step nobody spoke of | is kept for the owner; the server gives this kind, never the reviewer |

The prompt asks for two looks in one review: at what the owner asked for, and at
the result in use, step by step. A reply whose points cannot be read gets one
retry. The older form, notes with an `APPROVE` or `CHANGES` verdict, is still
understood and counts as one point.

The text is in `app/gateway/work_review.py`. Before you change it, measure it on
saved reviews: how often it names a known fault, and how often it passes a
result that has only small ones.

### What goes beyond the request stays with the owner

A reviewer is told to hunt for faults, and it finds some in every round: a report
that breaks when a shop is renamed, or when the rows are sorted. Each is real, and
nobody spoke of doing that. A repair makes the result larger, and the next review
finds faults in the repair.

So before the points of a review send work back, the model that raised them gets
one more short call without tools. It sees the owner's words and the `request` and
`broken` points without their kind, and answers one question for each: what has to
be done to the result before the fault shows?

| Answer | Meaning |
| --- | --- |
| `nothing` | it shows when the result is opened, read, run or tested; also a part that is missing |
| `named` | an action that the owner's words name, or a case that they picked before |
| `offered` | what the result offers on purpose: a button, a form, a step of its guide, a reload |
| `other` | an entry that cannot be true, data that is renamed or rebuilt, a file changed behind the program's back, a helper script that nobody asked for |

The first three block as before. With `other` the point becomes `extra`:

- It is never given to the worker, also when another point sends the work back.
  When only such points are left, the work passes, and an item that is accepted
  by itself does not stop for them.
- The result lists it under **Suggestions beyond the request**, with the action
  that makes it show. A subtask's points go to the whole item. The owner picks
  those to have done, and from then on they are asked for like anything else.
- The next reviewer is told to leave it to the owner.

When the call fails or its answer cannot be read, every point blocks.
`work_board.weigh_points: false` leaves the call out.

The question asks for a fact on purpose. Asked whether a point belongs to the
request, models sided with the reviewer. Measure a change of `WEIGH_RULES` on
saved reviews too: a real fault that it drops costs the owner more than a round
that it saves.

### Rare faults wait for one round at the end

A strict reviewer finds another coincidence in almost every round, and in a team
everybody who builds on that subtask waits for it. So a `later` point does not
send work back:

- A subtask with only such points is approved and merged, and the subtasks that
  wait for it start. A rare fault whose repair would change how waiting subtasks
  call it is a `contract` point, and blocks at once.
- When every subtask is merged, those with rare faults are opened once more, side
  by side. Each agent gets its own points and the newest common files. The review
  after it reads the whole subtask again, so a serious fault that an earlier
  review missed still goes back. Then comes the review of the combined result.
- An item of one agent gets the same round after its approval.
- What is left after that round is for the owner, who picks what to fix. The
  owner's words, but nothing else, open another round.

When something else sends the work back, the worker gets the rare faults too,
because the run is spent anyway. They never count for `max_review_rounds` or
`max_replans`. `work_board.fix_later: false` sends work back for each of them,
as before.

### When the work stops

A point that still holds is raised again with its number, so the board can tell
work that gets on from work that is stuck. It stops when

- one point still holds after `work_board.max_review_rounds` fixes (default 2), or
- the worker has run `work_board.max_work_rounds` times (default 6), also when
  every point so far was solved.

Notes of the owner, a new plan of the lead and a merge clash start both counts
again.

A worker that gets points is told to fix the cause everywhere, not only at the
place that the point names. In one trial a small model fixed only the named
places, and one kind of fault, a late answer that overwrites newer data, came
back for the invoice, the report, the list and the forms, one round each.

### Whose words count

Every worker, reviewer and lead gets the owner's request in full: the item's
description, and after it everything the owner said since, with the time, the
subtask it was about and the question it answers. That includes notes for another
subtask and answers written in a worker's session. The order when they differ is
the owner's latest word, the owner's earlier words, the lead's description, the
reviewer's points. The lead can therefore leave something out without it being
lost: the reviewer checks against the request itself. The newest 24,000
characters of the later words are given.

The text of a proposal is written by the agent of the chat, and it can leave out
what the user wrote. When the user approves a proposal, the host therefore stores
the user's own messages of that chat in the item's `approved` history entry
(`said`), and every step gets them word for word after the description. It takes
at most the newest 20 messages and 24,000 characters: those from before the
proposal's last version, and after the previous approved item of the chat was
proposed. The messages stand above the agent's text. If the user edited the card
before approving it (`edited`), the card stands above the messages.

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
The lead is then asked to split by what can be built side by side: separate
modules, pages or documents become subtasks that start at once, given to
different members, and shared rules or code become one first subtask. Several
members can have the same role, so a team can have many developers. A small
item still gets one subtask. Raise `max_subtasks` together with this setting,
because every piece is one subtask.

- Every subtask still works on its own copy, so agents cannot overwrite each
  other while they work.
- An agent sees the titles of the open subtasks, and the task of each one that
  builds on its result. The lead wrote them together, so a contract that is
  written first has to use the file names that the later tasks already give.
- Results are merged one at a time. If another subtask changed one of the same
  files in the meantime, nothing is merged: the subtask's copy moves onto the
  current files, and its worker gets its own version back with the request to
  combine both. If it clashes again after two such rounds, it is blocked. The
  worker's own version stays in its session until a run has finished with it.
- When the changes of more than one subtask are merged, the reviewer checks the
  whole result before the item is done, also when the subtasks ran one after
  another. Every other review looks at one subtask, so only this one can find a
  wish that the lead gave to nobody. If it asks for changes the lead plans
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

The short second look at a review's points is no run, so `usage` leaves it out.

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
  back. The review of the whole result sees everything together.
- A test that failed before the work, and that the task does not ask to fix, does
  not send the work back either. The reviewer names it as a small point.

### What the agents can run

Before each step the board works out whether the item's agents can execute
anything, and says so in the prompt of the lead, the worker and the reviewer:

- With an isolated sandbox that offers `bash`, and approvals that let it run
  unattended, nothing is said.
- In a project with checks, or with a test runner of the operator, agents can run
  the Python tests with `run_project_tests`. With a browser configured they can
  also use the pages with `try_project_page`.
- With [`project_checks.scripts`](CONFIGURATION.md#letting-agents-run-python-of-their-own)
  they can run Python of their own with `run_python` and save the files it makes,
  also in an item without a project. The prompt names the libraries.
- Otherwise nobody can run code.

The lead then plans no subtask only to run something, and the reviewer does not
send work back for a run that no agent can do. The notes name what was not run,
and running it is up to you before you accept the result.

The card shows what the server's check found on the result as it is now. Without
such a check it says why there was none, and whether an agent ran the tests:
tests of an earlier subtask, or from before the last change to a file, say
nothing about the final files. An item without a project can get one there, and
a project without checks is one click away.

### Reviews see the last review

Every review is a new thread. Its brief holds the open points of the last review
with their numbers, its small ones, and those left to the owner. The reviewer checks the open ones first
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
  A chat whose run you stopped yourself is not listed. Each has the `run_id` of
  the question. `PUT /api/work/inbox/chats/{thread_id}/hidden` with that
  `run_id` leaves the question out until the chat asks again, and with `null`
  shows it again. The chat itself does not change;
- results of [harness search](HARNESS_SEARCH.md) that wait for a decision, when
  it is on.

## Web interface

A proposal is a card in the chat. It shows each part with its agent, model,
reviewer, order and state, and has the buttons for the current step: **Approve
and run**, **Approve, accept when it passes**, **Edit**, **Do it in this chat** and
**Drop** for a proposal, **Stop** while it runs, an answer box for a question, and **Accept result**, **Redo** and **Drop** for a result.
With points picked, a result has **Fix … now** and **Accept, fix later**, which
accepts it and opens the form of the new item. A finished item has **Open a
follow-up**.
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
  columns above for top-level items, with a search over titles, keys and
  assignees, filters for agents, teams and your own items, a project filter, the
  number of agents working, and **New item**. A card can be dragged only into
  Backlog, To do, Done or Cancelled, and not while it runs. Clicking a card opens
  its panel: the same buttons as the card in the chat, Delete, the result, the
  runs and tokens per model, the subtasks with their attempts, and the history
  with links to every worker and reviewer session.
  `?item=<id>` opens a card directly.
- **Deleting on the board**: the menu of a card, **Select** for several items, or
  the menu of the Done or Cancelled column for all items that the search and the
  filters show there. One question names the items, their subtasks and the items
  elsewhere that wait for a result from them. The browser deletes them one after
  the other with `DELETE /api/work/items/{id}`; running items stay, and an item
  that the server refuses stays in the question with the reason.
- **Agents** (`/workspace/work/agents`): the same table as `/workspace/agents`.
  Teams, current work and runs come from `GET /api/work/agents`; while the board
  is off, those columns are left out. See
  [the workspace guide](../../docs/guide/workspace.md#agents).
- **Teams** (`/workspace/work/teams`): create, edit and delete teams.
- **Inbox** (`/workspace/work/inbox`): the entries from `GET /api/work/inbox` in
  three groups: what needs your answer, results to accept, proposals to approve.
  An item opens in the same panel as on the board without leaving the inbox, and
  once it is dealt with the panel leads to the **Next item**. A stopped item is
  answered in its row; an open tool approval leads to the agent's session. The
  row's menu drops or deletes an item, and hides the question of a chat. Accepting
  and approving need the open item, so nothing is taken unseen.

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

- Workers and reviewers get `run_project_tests` and `try_project_page`, and the
  server checks a result, only when the item belongs to a project with
  [checks](CONFIGURATION.md#offline-project-tests-and-zip-export). Without
  a test tool, board work cannot reach the verdict `success`.
- The checks know Python with pytest, and pages of a FastAPI program or of plain
  HTML. The container has no network, so a page that loads a script from the
  internet cannot be judged; the card says so. WebSockets do not work there.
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
- A review by reading misses faults that only show when the code runs. Switch the
  project's checks on for work that has tests or pages.
