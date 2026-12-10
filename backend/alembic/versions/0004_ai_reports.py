"""INDIQ Intelligence conversations and Report Studio reports

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10 12:00:00

Adds conversations, messages and their dataset sources (AI analyst), and reports, report generation jobs and the
datasets each report used (Report Studio). Ownership is a hash of a browser-held client id (``owner_key``).
Nothing here stores API keys or credentials. Existing tables are untouched.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_key", sa.String(64), nullable=False, index=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("context", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )
    op.create_index("ix_ai_conversations_owner_updated", "ai_conversations", ["owner_key", "updated_at"])
    op.create_table(
        "ai_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("conversation_id", sa.String(32), sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="complete"),
        sa.Column("artifacts", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("follow_ups", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("tool_trace", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("grounding", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("model", sa.String(64)),
        sa.Column("usage", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_table(
        "ai_message_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("ai_messages.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("dataset_id", sa.String(80), nullable=False),
        sa.Column("dataset_title", sa.String(240), nullable=False),
        sa.Column("publisher", sa.String(200), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column("license_name", sa.String(160)),
        sa.Column("indicator_ids", postgresql.ARRAY(sa.String(64)), nullable=False, server_default="{}"),
        sa.Column("region_ids", postgresql.ARRAY(sa.String(80)), nullable=False, server_default="{}"),
        sa.Column("periods", postgresql.ARRAY(sa.String(48)), nullable=False, server_default="{}"),
        sa.Column("value_kinds", postgresql.ARRAY(sa.String(48)), nullable=False, server_default="{}"),
        sa.Column("coverage", sa.Text()),
        sa.Column("last_updated", TS),
        sa.Column("version_number", sa.Integer()),
    )
    op.create_table(
        "reports",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_key", sa.String(64), nullable=False, index=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("request_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("template", sa.String(32), nullable=False),
        sa.Column("depth", sa.String(16), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("scope_label", sa.String(240), nullable=False),
        sa.Column("plan", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued", index=True),
        sa.Column("stage", sa.String(32)),
        sa.Column("stages", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("narrative", sa.String(16)),
        sa.Column("error", sa.Text()),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("file_name", sa.String(64)),
        sa.Column("file_bytes", sa.Integer()),
        sa.Column("page_count", sa.Integer()),
        sa.Column("started_at", TS),
        sa.Column("finished_at", TS),
        sa.Column("expires_at", TS),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )
    op.create_index("ix_reports_owner_created", "reports", ["owner_key", "created_at"])
    op.create_table(
        "report_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("report_id", sa.String(32), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued", index=True),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("started_at", TS),
        sa.Column("finished_at", TS),
        sa.Column("error", sa.Text()),
    )
    op.create_table(
        "report_dataset_refs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("report_id", sa.String(32), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("dataset_id", sa.String(80), nullable=False),
        sa.Column("dataset_title", sa.String(240), nullable=False),
        sa.Column("publisher", sa.String(200), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column("version_number", sa.Integer()),
        sa.Column("indicator_ids", postgresql.ARRAY(sa.String(64)), nullable=False, server_default="{}"),
        sa.Column("periods", postgresql.ARRAY(sa.String(48)), nullable=False, server_default="{}"),
        sa.Column("last_updated", TS),
    )


def downgrade() -> None:
    for t in ("report_dataset_refs", "report_jobs", "reports", "ai_message_sources", "ai_messages", "ai_conversations"):
        op.drop_table(t)
