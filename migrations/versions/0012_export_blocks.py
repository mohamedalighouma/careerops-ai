"""Exclude prior fixture runs permanently from archive replay after revocation."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    op.create_table(
        "fixture_export_blocks",
        sa.Column(
            "run_id", sa.UUID(), sa.ForeignKey("ingestion_runs.id"), primary_key=True
        ),
        sa.Column(
            "blocked_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    # Pre-migration receipts lack a verifiable policy history. This also keeps
    # a downgrade followed by an upgrade from resurrecting excluded runs.
    op.execute("""
        INSERT INTO fixture_export_blocks (run_id)
        SELECT DISTINCT run_id FROM fixture_observations
    """)
    op.execute("""
        CREATE FUNCTION block_fixture_exports() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO fixture_export_blocks (run_id)
            SELECT r.id FROM ingestion_runs r
            WHERE r.source_id = OLD.id
              AND EXISTS (SELECT 1 FROM fixture_observations f WHERE f.run_id = r.id)
            ON CONFLICT (run_id) DO NOTHING;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER block_revoked_fixture_exports
        AFTER UPDATE OF policy, kind, url ON sources FOR EACH ROW
        WHEN (OLD.kind = 'lever' AND (
            OLD.policy IS DISTINCT FROM NEW.policy OR
            OLD.kind IS DISTINCT FROM NEW.kind OR OLD.url IS DISTINCT FROM NEW.url
        ))
        EXECUTE FUNCTION block_fixture_exports()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER block_revoked_fixture_exports ON sources")
    op.execute("DROP FUNCTION block_fixture_exports()")
    op.drop_table("fixture_export_blocks")
