"""Editorial articles, managed in the admin area (``/admin/articles``) and published at ``/articles/<slug>``.

An article is visible to the public only when ``status == 'published'`` and ``published_at <= now()``; a published
article with a future ``published_at`` is *scheduled* and appears on its own at that time (no job needed).

The body is Markdown with fenced data blocks (```` ```indiq bar ````, see ``app/articles/blocks.py``). Data blocks
are resolved through the same controlled tools as INDIQ Intelligence, and the result is kept in ``data_snapshots``
so published figures do not change silently when a dataset is revised; an editor refreshes them explicitly.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Article(TimestampMixin, Base):
    __tablename__ = "articles"
    __table_args__ = (  # migration 0005
        Index("ix_articles_status_published", "status", "published_at"),
        Index("ix_articles_category", "category"),
        Index("ix_articles_old_slugs", "old_slugs", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    # Earlier slugs of a published article: requests for them redirect (301) to the current one.
    old_slugs: Mapped[list[str]] = mapped_column(ARRAY(String(120)), default=list, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    seo_title: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(320), default="", nullable=False)  # meta description
    excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)  # the standfirst shown under the headline
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)  # Markdown with data blocks
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(48)), default=list, nullable=False)
    keywords: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list, nullable=False)
    image_url: Mapped[str | None] = mapped_column(Text)
    image_alt: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    image_caption: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    author_name: Mapped[str] = mapped_column(String(120), nullable=False)
    author_role: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    author_url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)  # draft | published
    featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # dateModified
    # Pages the editor links the article to, in addition to the regions and datasets its data blocks use.
    region_ids: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list, nullable=False)
    dataset_ids: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list, nullable=False)
    references: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)  # [{title, url, publisher?}]
    data_snapshots: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)  # block key -> resolved data
    data_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # AI-assisted drafts: what was generated, by which model, and figures the check could not trace.
    # They cannot be published until an editor confirms the review (reviewed_at).
    ai_assisted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ai_notes: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # optimistic locking for the editor
