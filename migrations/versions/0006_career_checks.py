"""Store offline career link evidence without enabling sources."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.create_table(
        "career_checks",
        sa.Column("company_id", sa.UUID(), primary_key=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("domain_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("career_url", sa.Text),
        sa.Column("board_url", sa.Text),
        sa.Column("provider", sa.Text),
        sa.Column("tenant", sa.Text),
        sa.Column("owner_siren", sa.String(9)),
        sa.Column("reason", sa.Text, nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id", "domain_at"],
            ["domain_checks.company_id", "domain_checks.observed_at"],
        ),
        sa.CheckConstraint("observed_at >= domain_at", name="ck_career_chronology"),
    )


def downgrade() -> None:
    op.drop_table("career_checks")
