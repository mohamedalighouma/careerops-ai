"""Require explicit fixture export deadlines and retire earlier grants."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"


def _exclude_existing() -> None:
    op.execute("""
        INSERT INTO fixture_export_blocks (run_id)
        SELECT DISTINCT run_id FROM fixture_observations
        ON CONFLICT (run_id) DO NOTHING
    """)


def upgrade() -> None:
    op.add_column(
        "sources", sa.Column("fixture_export_until", sa.DateTime(timezone=True))
    )
    op.execute("""
        CREATE TRIGGER expire_fixture_grant
        AFTER UPDATE OF fixture_export_until ON sources FOR EACH ROW
        WHEN (OLD.kind = 'lever' AND OLD.fixture_export_until IS DISTINCT FROM NEW.fixture_export_until)
        EXECUTE FUNCTION block_fixture_exports()
    """)
    _exclude_existing()


def downgrade() -> None:
    _exclude_existing()
    op.execute("DROP TRIGGER expire_fixture_grant ON sources")
    op.drop_column("sources", "fixture_export_until")
