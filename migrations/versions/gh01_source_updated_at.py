"""Separate provider revision time from discovery and publication."""

import sqlalchemy as sa
from alembic import op

revision = "gh01"
down_revision = "0015"


def upgrade() -> None:
    op.add_column(
        "job_sources", sa.Column("source_updated_at", sa.DateTime(timezone=True))
    )


def downgrade() -> None:
    op.drop_column("job_sources", "source_updated_at")
