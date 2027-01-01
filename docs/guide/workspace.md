# Workspace UI

## Interface language

**Settings > Appearance > Language** offers English, 简体中文 and Tiếng Việt.
Without a saved choice, the workspace follows the browser language: `zh*`
selects Chinese, `vi*` selects Vietnamese, and anything else selects English.
The documentation and blog exist in English and Chinese only, so the Vietnamese
interface links to the English docs.

This setting does not choose the language of the answers. The agent answers in
the language of your latest message, or in the one you ask for. It uses the
interface language only when your messages show no language, for example when a
chat starts with a file and no text.

## Token usage dashboard

Open **Token usage** in the workspace sidebar (`/workspace/usage`) to review
your recorded tokens over the last 7 or 30 days, daily input/output totals,
cache-hit input tokens by model, and paginated run history with failure filters.
Run history covers all dates independently of the selected chart period.
**Pass rate by model** counts how the finished runs of the period ended,
according to VassilFlow's own checks and the work board's reviewers;
[Run verification](../../backend/docs/RUN_VERIFICATION.md#pass-rate-by-model)
explains how to read it.
Conversation links use each run's recorded assistant to open the default or
matching custom-agent chat.
Periods with no recorded runs show an empty message without a date axis or
zero-filled daily details; runs with zero reported tokens still show details.

Reporting requires `runs:read` permission and a SQLite or PostgreSQL database;
it is unavailable in the static demo. Counts reflect persisted provider usage,
may be incomplete during active runs or when providers omit usage, and are not
a provider bill. Cache hits count toward input tokens. Before adding calls to
each model's totals, VassilFlow caps each call's cache hits at its input count.
The reporting window and daily totals follow your browser's time zone,
including daylight saving changes. Each run counts toward the local date it
started. If the browser's time zone is missing or unrecognized, the dashboard
uses the current UTC offset for the entire period.
The page reuses the existing `/api/console` APIs; their optional cost and currency
fields and server-side pricing configuration remain supported.
See [dashboard behavior and design](../../frontend/docs/token-usage-dashboard.md).

## Workspace

The workspace keeps a collapsed icon sidebar visible on narrow screens. Its
toggle opens the full navigation drawer; closing the drawer returns to the icon
bar without changing your saved desktop sidebar preference. Navigating to another
page also closes the mobile drawer and preserves the destination page's focus.
Dismissing the drawer returns keyboard focus to the control that opened it.
On narrow screens the chat header uses the sidebar's existing toggle when
the icon bar is visible. Chat actions wrap so you can reach **Export** and
the [side panel](#side-panel) alongside the token count.

After branching from a completed reply, you can edit the last inherited
prompt and choose **Update and rerun** immediately. This replaces the turn
in the branch and leaves the original chat intact.
Open or download inherited files individually when they are available in
the branch. A ZIP download requires a verified delivery of multiple files
by a run in the current chat.

Screen readers announce the main chat button as **Send** when composing a
message and **Stop current task** while a response is streaming, in the
workspace language. Use the separate **Send update** button to queue or steer
a running task when those controls are available.
A steer pending at the final check before tool dispatch sends the agent back
to the model with the new input so it can reconsider the planned actions.

If a chat cannot reconnect to a running task's live output, it keeps checking
the task's status. When the task ends, the chat stops showing it as running and
loads its final messages without a page reload.

Reopening a side chat shows the latest messages immediately. If the saved
history arrives after the panel opens, the view stays on those messages.

When follow-up suggestions are enabled, they can appear after a successful
reply even if the settings finish loading later. Stopped or failed replies
do not trigger suggestions. Switching chats discards pending suggestions.

Fill in selected template fields before sending, appending a follow-up, or
using **Send update**. You can send bracketed text you type yourself, including
a replacement of an entire field with the same spelling. An edit that covers
only part of the field and preserves its text keeps the field unfinished.
A partially changed field becomes unfinished again if consecutive edits in
the same spot restore its original text. For example, delete the closing bracket
and the following comma, then retype the bracket in place. Dragging the field
to another position within the same draft keeps it unfinished.

Drafts keep unfinished fields across reloads and reference edits. Undo and
redo restore the corresponding send check, including after pasting into a draft
with references. A draft restored by undo survives an older send of identical
text. Polishing preserves the field or keeps the original draft if the rewrite
cannot identify it. Choosing a new template cancels the current polish request.
**Polish input** asks the model to keep the draft's language regardless of
the workspace language. Use **Undo polish** to restore the original text.
If the model adds, removes, duplicates or changes a protected reference,
the composer keeps your original draft.

### Side panel

The button at the top right of a chat opens a panel beside it. The panel holds
several tabs, and each chat remembers its own. **+** adds a tab. The buttons on
the right give the panel the whole window, open the tab in a window of its own,
or close the panel. On a narrow screen the panel covers the chat. Files that
the agent opens itself share one tab, whose name is in italics, and wait in the
background while you look at another tab.

| Tab | Content |
| --- | --- |
| **Changes** | The lines that the newest request changed. The list at the top selects an earlier request or all of them. |
| **Try it** | A program or page of this chat, running, for you to use. |
| **Files** | The files in the chat's `workspace` and `outputs` folders, and below them those that an agent deleted. |
| **Activity** | Each step of the agent with its command, its edit and what came back. |

Side chats, the agent's browser, step details and background workers open as
tabs too. When a request changed files, a card below the answer lists them and
leads to **Changes** and **Try it**.

An agent deletes one file at a time, and in Ask mode you approve each. **Files**
keeps them under **Deleted** until you delete the chat; **Restore** puts a file
back where it was, unless another file has its name now.

To ask for a change, click the number of a line in **Changes**, or use the
pointer button in **Try it** and click the place on the page. Write what
should change and choose **Add to chat**. You can collect several remarks before
you send the message.

**Try it** starts a copy of the program on the server, without a network and
with an empty database. You see its page as a picture and can click, type,
scroll and copy text. What you enter is gone when the run ends. When the agent
changes the files later, the tab says so and offers the newest version. The
bar also has the address, phone width, what the program printed, and stop. Press
F6 to leave the page with the keyboard. The run ends when you close its tab, or
after 15 minutes without use.

It runs Python ASGI programs (FastAPI, Starlette, Litestar, Quart) and plain HTML
pages. Programs that need Node.js, a network or a library that the environment
lacks do not start. WebSockets, server-sent events, uploads and downloads do not
work in the page, and fonts from the internet are replaced. An administrator sets
it up under
[`project_checks`](../../backend/docs/CONFIGURATION.md#running-a-program-from-a-chat).

### Run status in the sidebar

Set the top-level `sidebar_run_status` key to `true` in `config.yaml` and
refresh the workspace to show these markers. It is off by default. Turning it
off preserves the original unread indicators and does not affect scheduling.

Recent chats and chats grouped under projects have one status slot on the right.
Hover over a marker for its label; screen readers can read the label too.

| Marker | Meaning |
| --- | --- |
| Thin rotating ring | A chat run is queued or a run is in progress. Hover to distinguish the two; with reduced motion enabled the ring stays still. |
| Small gray clock | A scheduled task is waiting to run. |
| Amber question bubble | Waiting for your answer or approval. Open the chat to respond. |
| Solid blue dot | Completed. |
| Solid red dot | Failed or timed out. |
| Solid amber dot | The scheduled goal was not met or could not be checked. Hover to distinguish them. |

Chat-created schedules appear on their chat's row. Schedules without a chat
stay on the Scheduled Tasks page. A chat's origin clock stays visible regardless
of its run status. Once the open chat displays a result, its result dot clears in
this browser even with the sidebar closed. The original unread dot is controlled
separately by the server. Once a result is viewed, a recurring task with a next
run in the same chat returns to the waiting clock on the right unless the
original unread dot is shown. A manual pause has no run marker. An automatic
pause after three missed goals preserves the last amber outcome. A browser shows
new results from when it first uses the feature, including runs it saw in progress,
without reviving historical results. Runs stopped
from the composer have no status marker.

Only structured requests show the reply marker. Older runs recorded as
successful before this feature are not backfilled.

### Background workers

The background worker panel shows progress and artifacts and lets you review
tool approvals. In the panel or the full worker conversation, answer the
current clarification card or use
**Reply to worker** when the worker pauses for a text answer. Each question
has its own reply draft. Your unfinished follow-up returns after the pause.
Use **Continue this worker** in the panel to write a follow-up. Sending a
follow-up to a completed or failed worker reopens it. In the full worker
conversation, use **Queue** to send a text update while it is running.

If a background worker’s authorization expires, select **Renew authorization**
in its panel or full conversation to resume sending messages and replying to
requests.

## Agents

**Agents** lists every agent in one table, with its teams, model, current work
and runs. Filter by words, team, model or state. **To check** marks an agent
without a description, with a model that is no longer configured, or whose last
three runs all failed. The menu of a row edits, copies, pins, exports or deletes
the agent. Built-in agents can only be viewed, pinned and used.

**New Agent** opens a form: name, short description, instructions, model and
team. The description matters most, because a team lead and the chat agent read
it to choose who gets a task. You can start from a role, or write one sentence
and press **Fill in**: one model call fills the fields, and nothing is saved
until you create the agent. The identifier is made from the name and cannot
change later. **Identical copies** creates several agents of the same kind that
work side by side; **Copy** in a row menu does the same for an agent you have.
**Create by chat** opens the guided conversation instead.

Tick several agents to change their model, add them to a team, export or delete
them together. Agents that could not be changed are listed with the reason.

Deleting an agent removes its instructions and everything it remembers; its
chats stay. An agent with unfinished work, or one that leads a team or reviews
for it, is kept: finish the work or give that role to another agent first.

When custom agent management is disabled, you can still browse available
agents. An empty list explains why you cannot create or import one.

## Work items

When the operator turns on the [work board](../../backend/docs/WORK_BOARD.md),
you can hand work to your agents and decide at two points.

1. **Ask in a chat.** Questions and small edits are done right there. For a
   change that someone should check, such as a new feature or a bug that needs
   investigation, the agent shows a card with the work, who does it, on which
   model, and in which order. Nothing runs yet. Approve it, edit it, drop it, or
   tell the agent what to change. **Approve, accept when it passes** saves you
   the second decision, and **Do it in this chat** drops the card and lets the
   chat's agent do the work now. You can always say "make a task for this" or
   "do it yourself, no task".
2. **Watch or leave.** Agents work on their own copy of the chat's files, and a
   reviewer agent checks every part. The card shows each attempt and why a
   reviewer sent it back. Their sessions stay inside the work item and do not
   appear in your chat list. All agents read what you asked for in your own
   words, also what you add later.
3. **Decide on the result.** Accept it to put the files into the chat, send it
   back with a note, or drop it. Small points that the reviewer noticed are
   listed under the result, and so are suggestions beyond your request: faults
   that show only when somebody does what you never spoke of, with the action
   that makes them show. Tick the ones you want fixed. If you changed one of the
   files meanwhile, you are told first: your version stays, and you can save the
   agents' version next to it.

When a part gets stuck, its card says why, what is solved and what is still open.
Write what the agent should do and it goes on with everything it has, or press
**Take as it is**: the part is used with its open points, and the rest goes on.

**Work** in the sidebar shows all items as a board. The unfinished parts of an
open item are smaller cards that move through the columns on their own; **Display >
Show subtasks** hides them. The finished parts open with the button under the
item's card. Everything that needs you is in the column **Waiting for you** and in
**Inbox**: proposals, results, questions and errors.

The **Inbox** lists first what an agent stands still for. Type the answer below its
question and press **Send and continue**. A result or a proposal opens on the same
page; once you have dealt with it, **Next item** leads on. A chat that asked
something you do not want to answer leaves the list with **Hide from inbox** in
the menu of its row, and comes back when it asks something new.

To delete an item, open the menu on its card. For several, press **Select**, click
the cards and press **Delete**. The menu above **Done** and **Cancelled** deletes
all items that the column shows, so a search or a filter limits it. Deleting an
item also deletes its subtasks and its agents' sessions with their files, and
cannot be undone; the chat stays. An item that runs has to be stopped first.

To give work without a chat, type it at the top of the board and press **Assign
and run**. It starts at once. Choose a chat under **Files from** when the agent
needs that chat's files; otherwise it starts with an empty folder and you read
the result in the item's panel.

For more choices create an item with **New item**. Turn off **Wait for me to
accept the result** there if it may go into the chat without your approval.

## Customize the sidebar menu

Open the **More** entry in the sidebar and choose **Customize menu**. Drag the
handle beside an entry to reorder it within its group, or drag it between the
menu and **More**. While a dragged entry is over the other group, a line marks
where it will land. Releasing the pointer outside both groups cancels the drag.
The arrow button on each row moves an entry between the two
groups without dragging, and the dialog saves every change immediately.

**New chat** sits above the main menu and cannot be moved; **Search** and
**Chats** are ordinary entries in the shipped order, Search first. Entries the
current user cannot see, such as
**Token usage** without `runs:read`, are not offered in the dialog. An entry
whose feature is switched off, such as **Agents** when the agents API is
disabled, stays visible and can be rearranged, but remains inert and is greyed
out with a "feature not enabled" reason in the menu, in **More**, and in the
customization dialog. A server state that still leaves the page usable does not
grey the entry: while the scheduler is paused, **Scheduled tasks** stays a
normal link and the page explains that automatic runs are off. Moving an entry
into **More** changes only the sidebar, not the page's route or its permissions.
**Search** can be collapsed into **More**, and **⌘K / Ctrl+K** continues to
open search.

The layout is saved in this browser, not on the account: accounts signed in to
the same browser share it, and another browser or device keeps its own menu.
Cleared storage or an unreadable layout falls back to the shipped order, and
entries added in a newer version are inserted at the position their default
order implies even when an older saved layout does not mention them. A saved
entry whose visible neighbors are all hidden stays at the end of its group.

## Search conversations and messages

Use **Search** in the sidebar or **⌘K / Ctrl+K** to find conversation titles and
visible user/assistant message text, including code. Filter by conversations or
messages and include archived chats. Results show matching excerpts; selecting a
message opens its historical context, with earlier/later navigation and a **Return
to latest messages** button. Type `>` for new chat, settings and keyboard commands.
Title search is built in. Enable message search with the packaged
[workspace search extension](../../examples/vassilflow-extension-workspace-search/README.md).
Install from the VassilFlow checkout root, then follow the extension's configuration
instructions and restart Gateway.

```bash
make extension-install SOURCE="$PWD/examples/vassilflow-extension-workspace-search"
```

Its first search backfills existing history and shows progress while indexing.

### PostgreSQL upgrade

When upgrading from a version that predates serialized index refreshes, stop
every Gateway process sharing the workspace search index and wait for them all
to exit. Then start the upgraded processes. Use the same sequence when rolling
back across this change. Mixed versions can deadlock refreshes and repeatedly
rebuild the same index.

After upgrading the workspace search extension, each user's first message search
rebuilds any PostgreSQL thread indexes created before concurrent refreshes were
serialized. This clears duplicate hits even for conversations that have not changed.

## Export a conversation

Choose **Export** in a regular or agent chat, or open the chat's sidebar menu
and select **Export**. Markdown and JSON use the same saved conversation
history, including messages outside the current view. Markdown shows the
creation time in your local time zone. JSON preserves the original
`created_at` timestamp. If the creation time is unavailable, Markdown shows
`Unknown` and the JSON file omits the missing field.

To keep export history across Gateway restarts, use persistent event storage.
The example configuration uses `run_events.backend: db` with a persistent
database. A chat can still appear from its latest checkpoint after an
in-memory event store has been cleared.

## Chat Archive

Deleting a chat from the sidebar requires confirmation showing its title. Deletion removes the conversation and its files and cannot be undone.

Use **Archive chat** in a recent chat's sidebar menu to hide completed work while keeping its messages, files, and original link. The success message offers **Undo**. Open **Chats → Archived** to find archived conversations and restore them individually; an open archived conversation also shows a restore button in its header. Search filters the titles of loaded conversations, with **Load more** for older entries.

Archive and restore preserve the chat's activity time and pinned state. Archiving does not stop a running task or pause its schedules, and new activity does not automatically restore it. Use the existing Delete action when you intend to remove a conversation and its files.
