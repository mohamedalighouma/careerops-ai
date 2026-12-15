"""Add disabled fixture schedules and fenced reservations."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    op.create_table(
        "scan_quotas",
        sa.Column("provider", sa.Text, primary_key=True),
        sa.Column("requests", sa.Integer, nullable=False),
        sa.Column("credits", sa.Integer, nullable=False),
        sa.Column("cursor", sa.Integer, nullable=False, server_default="0"),
        sa.CheckConstraint(
            "requests >= 0 AND credits >= 0 AND cursor BETWEEN 0 AND 9",
            name="ck_scan_quota",
        ),
    )
    op.create_table(
        "scan_queue",
        sa.Column(
            "source_id", sa.UUID(), sa.ForeignKey("sources.id"), primary_key=True
        ),
        sa.Column(
            "provider", sa.Text, sa.ForeignKey("scan_quotas.provider"), nullable=False
        ),
        sa.Column("tier", sa.Integer, nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("token", sa.UUID()),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("tier BETWEEN 0 AND 3", name="ck_scan_tier"),
        sa.CheckConstraint(
            "(token IS NULL) = (expires_at IS NULL)", name="ck_scan_lease"
        ),
    )
    op.create_index(
        "ix_scan_due", "scan_queue", ["provider", "tier", "due_at", "source_id"]
    )


def downgrade() -> None:
    op.drop_table("scan_queue")
    op.drop_table("scan_quotas")
