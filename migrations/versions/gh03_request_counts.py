"""Store measured ATS request attempts separately from prepaid reservations."""

import sqlalchemy as sa
from alembic import op

revision = "gh03"
down_revision = "gh02"


def upgrade() -> None:
    for name in ("request_attempts", "request_retries", "reserved_requests"):
        op.add_column("ingestion_runs", sa.Column(name, sa.Integer))
    op.create_check_constraint(
        "ck_run_requests",
        "ingestion_runs",
        """(request_attempts IS NULL AND request_retries IS NULL AND reserved_requests IS NULL)
 OR (request_attempts IS NOT NULL AND request_retries IS NOT NULL
 AND (reserved_requests IS NULL OR (reserved_requests > 0 AND reserved_requests >= request_attempts))
 AND ((request_attempts > 0 AND request_retries >= 0 AND request_retries < request_attempts)
 OR (request_attempts = 0 AND request_retries = 0 AND reserved_requests IS NOT NULL
 AND status = 'failed' AND records_seen = 0 AND error_code IS NOT NULL
 AND error_code IN ('provider_paused', 'registration_expired'))))""",
    )


def downgrade() -> None:
    op.drop_constraint("ck_run_requests", "ingestion_runs", type_="check")
    for name in ("request_attempts", "request_retries", "reserved_requests"):
        op.drop_column("ingestion_runs", name)
