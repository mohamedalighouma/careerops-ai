"""Track actual checkpoint coverage for export backpressure."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    op.create_table(
        "fixture_checkpoint_runs",
        sa.Column(
            "run_id", sa.UUID(), sa.ForeignKey("ingestion_runs.id"), primary_key=True
        ),
        sa.Column(
            "batch_key",
            sa.String(64),
            sa.ForeignKey("fixture_checkpoints.batch_key", ondelete="CASCADE"),
            primary_key=True,
            index=True,
        ),
    )


def downgrade() -> None:
    op.drop_table("fixture_checkpoint_runs")
