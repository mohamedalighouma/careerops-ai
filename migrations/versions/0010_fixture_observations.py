"""Record scheduled fixture listing evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    op.create_table(
        "fixture_observations",
        sa.Column(
            "run_id", sa.UUID(), sa.ForeignKey("ingestion_runs.id"), primary_key=True
        ),
        sa.Column("external_id", sa.Text, primary_key=True),
        sa.Column("job_id", sa.UUID(), sa.ForeignKey("jobs.id"), nullable=False),
        sa.Column("committed_at", sa.DateTime(timezone=True), index=True),
    )


def downgrade() -> None:
    op.drop_table("fixture_observations")
