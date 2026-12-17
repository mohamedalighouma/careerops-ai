"""Retain the observation clock of scheduled scans without guessing prior values."""

import sqlalchemy as sa
from alembic import op

revision = "gh13"
down_revision = "gh12"


def upgrade() -> None:
    op.add_column(
        "ingestion_runs", sa.Column("scheduled_observed_at", sa.DateTime(timezone=True))
    )
    op.create_index(
        "ix_ingestion_runs_scheduled_observed_at",
        "ingestion_runs",
        ["scheduled_observed_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ingestion_runs_scheduled_observed_at", table_name="ingestion_runs"
    )
    op.drop_column("ingestion_runs", "scheduled_observed_at")
