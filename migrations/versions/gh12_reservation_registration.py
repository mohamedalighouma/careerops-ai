"""Preserve the employer and career revision selected for each new lease."""

import sqlalchemy as sa
from alembic import op

revision = "gh12"
down_revision = "gh04"


def upgrade() -> None:
    op.add_column("scan_reservations", sa.Column("company_id", sa.UUID()))
    op.add_column(
        "scan_reservations", sa.Column("career_at", sa.DateTime(timezone=True))
    )
    op.create_check_constraint(
        "ck_reservation_registration",
        "scan_reservations",
        "(company_id IS NULL) = (career_at IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_reservation_registration", "scan_reservations", type_="check"
    )
    op.drop_column("scan_reservations", "career_at")
    op.drop_column("scan_reservations", "company_id")
