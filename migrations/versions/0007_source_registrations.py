"""Record offline registrations against exact career evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.create_index("ix_career_checks_board_url", "career_checks", ["board_url"])
    op.create_table(
        "source_registrations",
        sa.Column("company_id", sa.UUID(), primary_key=True),
        sa.Column("career_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column(
            "source_id",
            sa.UUID(),
            sa.ForeignKey("sources.id"),
            nullable=False,
            index=True,
        ),
        sa.ForeignKeyConstraint(
            ["company_id", "career_at"],
            ["career_checks.company_id", "career_checks.observed_at"],
        ),
    )


def downgrade() -> None:
    op.drop_table("source_registrations")
    op.drop_index("ix_career_checks_board_url", table_name="career_checks")
