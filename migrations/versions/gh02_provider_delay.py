"""Remember explicit provider throttling between fixture workers."""

import sqlalchemy as sa
from alembic import op

revision = "gh02"
down_revision = "gh01"


def upgrade() -> None:
    op.add_column("scan_quotas", sa.Column("retry_until", sa.DateTime(timezone=True)))
    op.add_column(
        "scan_quotas",
        sa.Column("suspended", sa.Boolean, nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("scan_quotas", "suspended")
    op.drop_column("scan_quotas", "retry_until")
