"""Store per-search checkpoint and fixture quota evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    op.add_column(
        "job_sources", sa.Column("source_discovered_at", sa.DateTime(timezone=True))
    )
    op.create_table(
        "feed_windows",
        sa.Column(
            "source_id", sa.UUID(), sa.ForeignKey("sources.id"), primary_key=True
        ),
        sa.Column("scope", sa.String(64), primary_key=True),
        sa.Column("through", sa.DateTime(timezone=True), primary_key=True),
        sa.Column(
            "run_id",
            sa.UUID(),
            sa.ForeignKey("ingestion_runs.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("pages", sa.Integer, nullable=False),
        sa.Column("records", sa.Integer, nullable=False),
        sa.CheckConstraint(
            "pages BETWEEN 1 AND 100 AND records BETWEEN 0 AND 10000",
            name="ck_feed_usage",
        ),
    )


def downgrade() -> None:
    op.drop_table("feed_windows")
    op.drop_column("job_sources", "source_discovered_at")
