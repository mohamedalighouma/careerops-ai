"""Retain provider charges across expired and replaced leases."""

import sqlalchemy as sa
from alembic import op

revision = "gh04"
down_revision = "gh03"


def upgrade() -> None:
    op.create_table(
        "scan_reservations",
        sa.Column("fingerprint", sa.LargeBinary, primary_key=True),
        sa.Column(
            "source_id", sa.UUID(), sa.ForeignKey("sources.id", ondelete="SET NULL")
        ),
        sa.Column("provider", sa.Text, nullable=False),
        sa.Column("reserved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reserved_requests", sa.Integer, nullable=False),
        sa.Column("reserved_credits", sa.Integer, nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "run_id",
            sa.UUID(),
            sa.ForeignKey("ingestion_runs.id", ondelete="SET NULL"),
            unique=True,
        ),
        sa.CheckConstraint(
            "reserved_requests > 0 AND reserved_credits >= 0 AND octet_length(fingerprint)=32",
            name="ck_reservation_charge",
        ),
        sa.CheckConstraint(
            "run_id IS NULL OR completed_at IS NOT NULL", name="ck_reservation_run"
        ),
    )
    op.create_index(
        "ix_reservation_window", "scan_reservations", ["provider", "reserved_at"]
    )


def downgrade() -> None:
    op.drop_table("scan_reservations")
