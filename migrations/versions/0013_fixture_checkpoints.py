"""Publish and retire small fixture archives atomically."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    op.create_table(
        "fixture_checkpoints",
        sa.Column("batch_key", sa.String(64), primary_key=True),
        sa.Column("utc_day", sa.Date, nullable=False),
        sa.Column("source_ids", sa.ARRAY(sa.UUID()), nullable=False),
        sa.Column("manifest", sa.Text, nullable=False),
        sa.Column("bronze", sa.LargeBinary, nullable=False),
        sa.Column("silver", sa.LargeBinary, nullable=False),
        sa.Column("gold", sa.LargeBinary, nullable=False),
    )
    op.execute("""
        CREATE FUNCTION purge_fixture_checkpoints() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM fixture_checkpoints c
            USING ingestion_runs r, excluded_runs e
            WHERE e.run_id = r.id AND r.source_id = ANY(c.source_ids);
            RETURN NULL;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER purge_excluded_checkpoints AFTER INSERT ON fixture_export_blocks
        REFERENCING NEW TABLE AS excluded_runs
        FOR EACH STATEMENT EXECUTE FUNCTION purge_fixture_checkpoints()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER purge_excluded_checkpoints ON fixture_export_blocks")
    op.execute("DROP FUNCTION purge_fixture_checkpoints()")
    op.drop_table("fixture_checkpoints")
