"""Keep application links and missing evidence for each provider alias."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.add_column("job_sources", sa.Column("apply_url", sa.Text))
    for name in ("source_created_at", "missing_since", "closed_at"):
        op.add_column("job_sources", sa.Column(name, sa.DateTime(timezone=True)))
    op.add_column(
        "job_sources",
        sa.Column("missing_scans", sa.Integer, nullable=False, server_default="0"),
    )


def downgrade() -> None:
    for name in (
        "missing_scans",
        "closed_at",
        "missing_since",
        "source_created_at",
        "apply_url",
    ):
        op.drop_column("job_sources", name)
