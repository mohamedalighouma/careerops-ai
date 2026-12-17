"""Retain the public commune and import provenance of each site."""

import sqlalchemy as sa
from alembic import op

revision = "gh17"
down_revision = "gh14"


def upgrade() -> None:
    op.add_column("establishments", sa.Column("commune", sa.String(5)))
    op.add_column("establishments", sa.Column("registry_run_id", sa.UUID()))
    op.create_foreign_key(
        "fk_site_registry_run",
        "establishments",
        "ingestion_runs",
        ["registry_run_id"],
        ["id"],
    )
    op.create_index(
        "ix_establishments_commune_run",
        "establishments",
        ["commune", "registry_run_id", "company_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_establishments_commune_run", table_name="establishments")
    op.drop_constraint("fk_site_registry_run", "establishments", type_="foreignkey")
    op.drop_column("establishments", "registry_run_id")
    op.drop_column("establishments", "commune")
