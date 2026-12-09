"""economic intelligence: indicator categories and indicator metadata

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09 10:00:00

The economy module reuses the existing generic indicator model (datasets -> indicators -> dataset_records)
instead of one table per metric. This migration adds what economic statistics need on top:

* ``indicator_categories``: the thematic grouping shown in navigation (economic performance, employment, ...).
* indicator metadata: price basis (current/constant), base year, the nature of the value
  (observed, survey estimate, estimated, derived), the reference-period convention (fiscal, agricultural or
  calendar year, survey round), a breakdown (e.g. sector=rural) and the source table.

Observation-level status (revision stage such as "Provisional Estimates", boundary notes) lives in
``dataset_records.attributes`` so the large observations table is not rewritten.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "indicator_categories",
        sa.Column("id", sa.String(48), primary_key=True),
        sa.Column("module", sa.String(32), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("indicators", sa.Column("category_id", sa.String(48), sa.ForeignKey("indicator_categories.id", ondelete="SET NULL"), nullable=True))
    op.add_column("indicators", sa.Column("price_basis", sa.String(16), nullable=True))
    op.add_column("indicators", sa.Column("base_year", sa.String(16), nullable=True))
    op.add_column("indicators", sa.Column("value_kind", sa.String(24), nullable=False, server_default="observed"))
    op.add_column("indicators", sa.Column("reference_period", sa.String(24), nullable=True))
    op.add_column("indicators", sa.Column("breakdown", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.add_column("indicators", sa.Column("source_table", sa.Text(), nullable=True))
    op.create_index("ix_indicators_category_id", "indicators", ["category_id"])


def downgrade() -> None:
    op.drop_index("ix_indicators_category_id", table_name="indicators")
    for col in ("source_table", "breakdown", "reference_period", "value_kind", "base_year", "price_basis", "category_id"):
        op.drop_column("indicators", col)
    op.drop_table("indicator_categories")
