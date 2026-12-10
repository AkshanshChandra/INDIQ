"""Editorial articles managed in the admin area

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-10 18:00:00

Adds ``articles``: drafts, publication and scheduling, SEO fields, category and tags, featured image, author,
linked regions and datasets, references, data-block snapshots and AI-drafting notes. Existing tables are untouched;
articles previously kept as JSON files can be imported with ``python -m app.cli import-articles``.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "articles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("old_slugs", postgresql.ARRAY(sa.String(120)), nullable=False, server_default="{}"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("seo_title", sa.String(120)),
        sa.Column("description", sa.String(320), nullable=False, server_default=""),
        sa.Column("excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("tags", postgresql.ARRAY(sa.String(48)), nullable=False, server_default="{}"),
        sa.Column("keywords", postgresql.ARRAY(sa.String(80)), nullable=False, server_default="{}"),
        sa.Column("image_url", sa.Text()),
        sa.Column("image_alt", sa.String(300), nullable=False, server_default=""),
        sa.Column("image_caption", sa.String(300), nullable=False, server_default=""),
        sa.Column("author_name", sa.String(120), nullable=False),
        sa.Column("author_role", sa.String(160), nullable=False, server_default=""),
        sa.Column("author_url", sa.Text()),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("featured", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("published_at", TS),
        sa.Column("content_updated_at", TS),
        sa.Column("region_ids", postgresql.ARRAY(sa.String(80)), nullable=False, server_default="{}"),
        sa.Column("dataset_ids", postgresql.ARRAY(sa.String(80)), nullable=False, server_default="{}"),
        sa.Column("references", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("data_snapshots", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("data_refreshed_at", TS),
        sa.Column("ai_assisted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ai_notes", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("reviewed_at", TS),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("slug", name="uq_articles_slug"),
        sa.CheckConstraint("status IN ('draft', 'published')", name="ck_articles_status"),
    )
    op.create_index("ix_articles_status_published", "articles", ["status", "published_at"])
    op.create_index("ix_articles_category", "articles", ["category"])
    op.create_index("ix_articles_old_slugs", "articles", ["old_slugs"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_table("articles")
