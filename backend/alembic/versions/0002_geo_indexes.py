"""indexes for map queries

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08 10:00:00

* Snapshot lookups ("latest period at or before t" for an indicator) scan dataset_records by
  (indicator_id, period_start); the existing composite index leads with region_id after indicator_id.
* Label points and viewport queries on region centroids already use the GiST index from 0001.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_dataset_records_indicator_period", "dataset_records", ["indicator_id", "period_start"])


def downgrade() -> None:
    op.drop_index("ix_dataset_records_indicator_period", table_name="dataset_records")
