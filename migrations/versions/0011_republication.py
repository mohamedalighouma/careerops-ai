"""Store review evidence without changing vacancy identity."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    op.create_table(
        "republication_candidates",
        sa.Column(
            "run_id", sa.UUID(), sa.ForeignKey("ingestion_runs.id"), primary_key=True
        ),
        sa.Column("new_external_id", sa.Text, primary_key=True),
        sa.Column("previous_external_id", sa.Text, nullable=False),
        sa.Column(
            "previous_job_id", sa.UUID(), sa.ForeignKey("jobs.id"), nullable=False
        ),
        sa.Column("new_job_id", sa.UUID(), sa.ForeignKey("jobs.id"), nullable=False),
        sa.Column("title_sha256", sa.String(64), nullable=False),
        sa.CheckConstraint(
            "previous_job_id <> new_job_id", name="ck_republication_distinct"
        ),
    )


def downgrade() -> None:
    op.drop_table("republication_candidates")
