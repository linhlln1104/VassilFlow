"""Configuration for the work board: items, agent teams and the review loop."""

from pydantic import BaseModel, Field


class WorkBoardConfig(BaseModel):
    """Off by default. Starting an item runs the assigned custom agent as the user.

    Each agent step is an ordinary run of the owner on a board thread, with the
    owner's permissions and the deployment's model policy. A reviewer agent
    reads a copy of the result and approves it or sends it back, for as long as
    its points get solved: one that still holds after ``max_review_rounds`` fixes,
    or ``max_work_rounds`` runs, end the work. A team item adds one lead run that splits the
    work into subtasks for the members; the subtasks run one after another, each
    on the merged result of the ones before it, or up to ``max_parallel_subtasks``
    at a time on separate copies. When a subtask cannot be finished the lead
    changes the plan of the rest, at most ``max_replans`` times per start; the
    subtask keeps its files.
    """

    enabled: bool = Field(default=False, description="Expose the work board, agent teams, the agent roster and the inbox")
    max_review_rounds: int = Field(default=2, ge=0, le=10, description="Fixes a worker gets for one point of the reviewer before the work stops; 0 skips agent review")
    max_work_rounds: int = Field(default=6, ge=1, le=20, description="Runs of a worker on one item or subtask before the work stops, also when every point so far was solved")
    fix_later: bool = Field(
        default=True,
        description="Let work pass a review whose only faults need a coincidence, such as two windows at the same moment, and fix all of them in one round once every subtask is merged; false sends work back for each of them",
    )
    weigh_points: bool = Field(
        default=True,
        description="Before a review sends work back, ask its model once more what has to be done before each fault shows, and leave faults that need a step nobody spoke of to the owner; false sends work back for each of them",
    )
    max_subtasks: int = Field(default=8, ge=1, le=30, description="Most subtasks a team lead may create in one plan")
    max_replans: int = Field(default=3, ge=0, le=5, description="Times per start a team lead may change the plan after a subtask failed its review, its checks or its budget; 0 blocks the item at once")
    max_parallel_subtasks: int = Field(
        default=1,
        ge=1,
        le=8,
        description="Subtasks of one team item that may run at the same time, each on its own copy of the files; 1 runs them one after another. Every running subtask is one more agent on the model server",
    )
    max_concurrent_items: int = Field(default=1, ge=1, le=16, description="Items whose agents run at the same time in this Gateway; the rest wait in their column")
    step_timeout_seconds: int = Field(default=3600, ge=60, le=6 * 3600, description="Wall time for one agent run before it is cancelled and the item blocked")
    # One model call takes about 20 graph steps, so the Gateway default of 100 ends a worker after five calls.
    worker_recursion_limit: int | None = Field(default=1000, ge=50, le=5000, description="Step budget of a worker run, as in the web chat; None uses the Gateway default")
    reviewer_recursion_limit: int = Field(default=300, ge=50, le=5000, description="Step budget of a reviewer or lead run")
    keep_session_steps: bool = Field(
        default=False,
        description="Keep every step of a finished run in the agents' sessions. Each step stores the whole session again, so long work fills the database; the messages, the files and the run's events stay either way",
    )
