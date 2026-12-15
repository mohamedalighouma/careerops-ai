"""Keep domain evidence separate from company and collection authority."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.create_table(
        "domain_checks",
        sa.Column(
            "company_id", sa.UUID(), sa.ForeignKey("companies.id"), primary_key=True
        ),
        sa.Column("observed_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("registry_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("siren", sa.String(9), nullable=False),
        sa.Column("legal_name", sa.Text, nullable=False),
        sa.Column("provider", sa.Text, nullable=False),
        sa.Column("evidence", sa.JSON, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("domain", sa.Text),
        sa.CheckConstraint(
            "status IN ('verified', 'uncertain', 'conflict') AND "
            "((status = 'verified') = (domain IS NOT NULL))",
            name="ck_domain_decision",
        ),
    )


def downgrade() -> None:
    op.drop_table("domain_checks")
