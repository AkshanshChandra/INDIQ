"""INDIQ Intelligence conversations and Report Studio reports.

There are no user accounts on the public site. Ownership is a SHA-256 hash of a random client id that the browser
keeps (``owner_key``); every query filters on it, so one browser cannot read another's conversations or reports.
No API keys, credentials or raw client ids are stored.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, utcnow


class AIConversation(TimestampMixin, Base):
    __tablename__ = "ai_conversations"
    __table_args__ = (Index("ix_ai_conversations_owner_updated", "owner_key", "updated_at"),)  # migration 0004

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    # Running summary of turns that no longer fit in the model context, and entities (regions, indicators) seen so far,
    # so follow-up questions ("now compare their agriculture") resolve without asking again.
    summary: Mapped[str | None] = mapped_column(Text)
    context: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    message_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class AIMessage(Base):
    __tablename__ = "ai_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), default="complete", nullable=False)  # complete | error
    # Charts, tables and maps built from tool results (never from model text), follow-up suggestions,
    # tool trace (names, arguments, row counts; no raw rows) and the figure check.
    artifacts: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    follow_ups: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    tool_trace: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    grounding: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    model: Mapped[str | None] = mapped_column(String(64))
    usage: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIMessageSource(Base):
    """One dataset an assistant message drew on: what, from whom, which period and which stored version."""

    __tablename__ = "ai_message_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("ai_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id: Mapped[str] = mapped_column(String(80), nullable=False)
    dataset_title: Mapped[str] = mapped_column(String(240), nullable=False)
    publisher: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    license_name: Mapped[str | None] = mapped_column(String(160))
    indicator_ids: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list, nullable=False)
    region_ids: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list, nullable=False)
    periods: Mapped[list[str]] = mapped_column(ARRAY(String(48)), default=list, nullable=False)
    value_kinds: Mapped[list[str]] = mapped_column(ARRAY(String(48)), default=list, nullable=False)
    coverage: Mapped[str | None] = mapped_column(Text)
    last_updated: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version_number: Mapped[int | None] = mapped_column(Integer)


class Report(TimestampMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (Index("ix_reports_owner_created", "owner_key", "created_at"),)  # migration 0004

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    request_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    template: Mapped[str] = mapped_column(String(32), nullable=False)
    depth: Mapped[str] = mapped_column(String(16), nullable=False)  # summary | standard | detailed
    category: Mapped[str] = mapped_column(String(32), nullable=False)  # economic | environmental | development | comparison | general
    scope_label: Mapped[str] = mapped_column(String(240), nullable=False)
    plan: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False, index=True)  # queued|running|succeeded|failed|cancelled|expired
    stage: Mapped[str | None] = mapped_column(String(32))
    stages: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)  # [{stage, at, detail}] as they happen
    narrative: Mapped[str | None] = mapped_column(String(16))  # gemini | data_only
    error: Mapped[str | None] = mapped_column(Text)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(64))
    file_bytes: Mapped[int | None] = mapped_column(Integer)
    page_count: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReportGenerationJob(Base):
    """One attempt to build a report, claimed by a worker (Postgres queue, FOR UPDATE SKIP LOCKED)."""

    __tablename__ = "report_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False, index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


class ReportDatasetReference(Base):
    __tablename__ = "report_dataset_refs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id: Mapped[str] = mapped_column(String(80), nullable=False)
    dataset_title: Mapped[str] = mapped_column(String(240), nullable=False)
    publisher: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    version_number: Mapped[int | None] = mapped_column(Integer)
    indicator_ids: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list, nullable=False)
    periods: Mapped[list[str]] = mapped_column(ARRAY(String(48)), default=list, nullable=False)
    last_updated: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
