"""Hooks fired before summarization removes messages from state."""

from __future__ import annotations

from vassilflow.agents.memory import get_memory_manager
from vassilflow.agents.memory.locale import with_memory_locale
from vassilflow.agents.memory.manager import conversation_may_enter_memory
from vassilflow.agents.middlewares.memory_middleware import redact_queued_messages
from vassilflow.agents.middlewares.summarization_middleware import SummarizationEvent
from vassilflow.config.memory_config import get_memory_config
from vassilflow.config.pii_redaction_config import PiiRedactionConfig
from vassilflow.runtime.user_context import resolve_runtime_user_id
from vassilflow.utils.messages import own_messages_for_memory


def memory_flush_hook(event: SummarizationEvent, pii_redaction_config: PiiRedactionConfig | None = None) -> None:
    """Flush messages about to be summarized into the memory queue.

    Thin, backend-agnostic entry: only the ``enabled`` + ``thread_id`` gate
    and ``user_id`` resolution live here. The backend (via
    ``manager.add_nowait``) does the filtering, human/AI validation, and
    correction/reinforcement detection. The queued payload is redacted at
    this boundary (#3190 vector 5): compaction removes these messages from
    state right after, so the later after-agent redaction cannot repair a
    raw batch queued here. History imported from another person's
    conversation is left out, as in ``MemoryMiddleware``.
    """
    if not get_memory_config().enabled or not event.thread_id:
        return

    messages = own_messages_for_memory(list(event.messages_to_summarize), event.imported_history)
    if not messages:
        return
    user_id = resolve_runtime_user_id(event.runtime)
    manager = get_memory_manager()
    if not conversation_may_enter_memory(manager, getattr(event.runtime, "context", None)):
        return
    manager.add_nowait(
        event.thread_id,
        with_memory_locale(redact_queued_messages(messages, pii_redaction_config), getattr(event.runtime, "context", None)),
        agent_name=event.agent_name,
        user_id=user_id,
    )
