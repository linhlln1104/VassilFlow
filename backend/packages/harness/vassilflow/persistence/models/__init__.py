"""ORM model registration entry point.

Importing this module ensures all ORM models are registered with
``Base.metadata`` so Alembic autogenerate detects every table.

The actual ORM classes have moved to entity-specific subpackages:
- ``vassilflow.persistence.thread_meta``
- ``vassilflow.persistence.run``
- ``vassilflow.persistence.feedback``
- ``vassilflow.persistence.user``

``RunEventRow`` remains in ``vassilflow.persistence.models.run_event`` because
its storage implementation lives in ``vassilflow.runtime.events.store.db`` and
there is no matching entity directory.
"""

from vassilflow.persistence.agents.model import AgentRow
from vassilflow.persistence.channel_connections.model import (
    ChannelConnectionRow,
    ChannelConversationRow,
    ChannelCredentialRow,
    ChannelOAuthStateRow,
)
from vassilflow.persistence.channel_leases.model import ChannelLeaseRow
from vassilflow.persistence.channel_runtime_configs.model import ChannelRuntimeConfigRow
from vassilflow.persistence.channel_thread_bindings.model import ChannelThreadBindingRow
from vassilflow.persistence.coordination.model import CoordinationArtifactRow, CoordinationAssignmentRow, CoordinationExecutionRow, CoordinationGrantRow, CoordinationInputRow, CoordinationTaskRow
from vassilflow.persistence.extension_leases.model import ExtensionExecutionLeaseRow
from vassilflow.persistence.feedback.model import FeedbackRow
from vassilflow.persistence.login_throttle.model import LoginThrottleRow
from vassilflow.persistence.managed_subagents.model import ManagedSubagentRow
from vassilflow.persistence.mcp_agent_grants.model import McpAgentGrantRow
from vassilflow.persistence.mcp_oauth_tokens.model import McpOAuthTokenRow
from vassilflow.persistence.mcp_tasks.model import McpTaskRow
from vassilflow.persistence.models.run_event import RunEventRow, RunEventThreadSeqRow
from vassilflow.persistence.notification_deliveries.model import NotificationDeliveryRow
from vassilflow.persistence.personal_access_tokens.model import PersonalAccessTokenRow
from vassilflow.persistence.projects.model import ProjectDocumentRow, ProjectRow
from vassilflow.persistence.run.model import RunChangeClockRow, RunRow
from vassilflow.persistence.scheduled_task_events.model import ScheduledTaskEventRow
from vassilflow.persistence.scheduled_task_runs.model import ScheduledTaskRunRow
from vassilflow.persistence.scheduled_tasks.model import ScheduledTaskRow
from vassilflow.persistence.skill_mutations.model import SkillAssetRow, SkillOperationRow, SkillOwnerRow, SkillProposalRow
from vassilflow.persistence.subagent_batches.model import SubagentBatchItemRow, SubagentBatchRow
from vassilflow.persistence.thread_meta.model import ThreadMetaRow
from vassilflow.persistence.thread_reads.model import ThreadReadMarkerRow, ThreadReadVersionRow
from vassilflow.persistence.thread_shares.model import ShareArtifactRow, ThreadShareRow
from vassilflow.persistence.tool_approvals.model import ToolApprovalRow
from vassilflow.persistence.user.im_notifications import ImNotificationPreferenceRow
from vassilflow.persistence.user.model import UserPreferenceRow, UserRow
from vassilflow.persistence.webhook_delivery.model import WebhookDeliveryRow
from vassilflow.persistence.work_board.model import AgentTeamRow, WorkItemRow

__all__ = [
    "AgentTeamRow",
    "WorkItemRow",
    "ShareArtifactRow",
    "ThreadShareRow",
    "ToolApprovalRow",
    "ExtensionExecutionLeaseRow",
    "AgentRow",
    "ChannelConnectionRow",
    "ChannelConversationRow",
    "ChannelCredentialRow",
    "ChannelLeaseRow",
    "ChannelOAuthStateRow",
    "ChannelRuntimeConfigRow",
    "ChannelThreadBindingRow",
    "CoordinationArtifactRow",
    "CoordinationAssignmentRow",
    "CoordinationExecutionRow",
    "CoordinationGrantRow",
    "CoordinationInputRow",
    "CoordinationTaskRow",
    "FeedbackRow",
    "LoginThrottleRow",
    "McpAgentGrantRow",
    "McpOAuthTokenRow",
    "McpTaskRow",
    "ManagedSubagentRow",
    "NotificationDeliveryRow",
    "PersonalAccessTokenRow",
    "ProjectDocumentRow",
    "ProjectRow",
    "RunEventRow",
    "RunEventThreadSeqRow",
    "RunChangeClockRow",
    "RunRow",
    "SkillAssetRow",
    "SkillOperationRow",
    "SkillOwnerRow",
    "SkillProposalRow",
    "ScheduledTaskEventRow",
    "ScheduledTaskRow",
    "ScheduledTaskRunRow",
    "SubagentBatchRow",
    "SubagentBatchItemRow",
    "ThreadMetaRow",
    "ThreadReadMarkerRow",
    "ThreadReadVersionRow",
    "UserPreferenceRow",
    "ImNotificationPreferenceRow",
    "UserRow",
    "WebhookDeliveryRow",
]
