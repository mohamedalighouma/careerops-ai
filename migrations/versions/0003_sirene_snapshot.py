"""Track the latest SIRENE snapshot per establishment."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.add_column("establishments", sa.Column("sirene_snapshot", sa.Date))


def downgrade() -> None:
    op.drop_column("establishments", "sirene_snapshot")
