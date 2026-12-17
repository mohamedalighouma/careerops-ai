"""Record expected scheduled receipt identities independently of the listing rows."""

import sqlalchemy as sa
from alembic import op

revision = "gh14"
down_revision = "gh13"


def upgrade() -> None:
    op.add_column("ingestion_runs", sa.Column("receipt_digest", sa.LargeBinary()))
    op.add_column(
        "ingestion_runs", sa.Column("receipt_committed_at", sa.DateTime(timezone=True))
    )
    op.create_index(
        "ix_ingestion_runs_receipt_committed_at",
        "ingestion_runs",
        ["receipt_committed_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_ingestion_runs_receipt_committed_at", table_name="ingestion_runs")
    op.drop_column("ingestion_runs", "receipt_committed_at")
    op.drop_column("ingestion_runs", "receipt_digest")
