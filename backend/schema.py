"""PostgreSQL tables shared by persistence and Alembic autogeneration."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

metadata = sa.MetaData()


def identifier() -> sa.Column:
    return sa.Column(
        "id", sa.UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")
    )


def timestamp(name: str, *, optional: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=optional)


sources = sa.Table(
    "sources",
    metadata,
    identifier(),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("url", sa.Text, nullable=False, unique=True),
    sa.Column("policy", sa.Text),
    timestamp("fixture_export_until", optional=True),
    timestamp("last_success_at", optional=True),
    sa.Column("cursor", sa.Text),
    sa.Column("priority", sa.Integer),
)

companies = sa.Table(
    "companies",
    metadata,
    identifier(),
    sa.Column("siren", sa.String(9), unique=True),
    sa.Column("legal_name", sa.Text, nullable=False),
    sa.Column("normalized_name", sa.Text),
    sa.Column("naf_code", sa.Text),
    sa.Column("active", sa.Boolean),
    sa.Column("domain", sa.Text),
    sa.Column("employer_type", sa.Text),
    sa.Column("evidence", sa.Text),
    timestamp("last_seen_at"),
    sa.CheckConstraint("siren ~ '^[0-9]{9}$'", name="ck_company_siren"),
)

establishments = sa.Table(
    "establishments",
    metadata,
    identifier(),
    sa.Column("siret", sa.String(14), nullable=False, unique=True),
    sa.Column("company_id", sa.ForeignKey("companies.id"), nullable=False, index=True),
    sa.Column("city", sa.Text),
    sa.Column("postal_code", sa.Text),
    sa.Column("sirene_snapshot", sa.Date),
    sa.Column("commune", sa.String(5)),
    sa.Column("registry_run_id", sa.UUID(), sa.ForeignKey("ingestion_runs.id")),
    sa.Index(
        "ix_establishments_commune_run", "commune", "registry_run_id", "company_id"
    ),
    sa.Column("latitude", sa.Float),
    sa.Column("longitude", sa.Float),
    sa.CheckConstraint("siret ~ '^[0-9]{14}$'", name="ck_establishment_siret"),
    sa.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_latitude"),
    sa.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_longitude"),
)

jobs = sa.Table(
    "jobs",
    metadata,
    identifier(),
    sa.Column("company_id", sa.ForeignKey("companies.id"), index=True),
    sa.Column("title", sa.Text, nullable=False),
    sa.Column("description", sa.Text),
    sa.Column("contract", sa.Text),
    sa.Column("location", sa.Text),
    sa.Column("remote_type", sa.Text),
    sa.Column("salary_min", sa.Numeric(14, 2)),
    sa.Column("salary_max", sa.Numeric(14, 2)),
    sa.Column("currency", sa.String(3)),
    timestamp("posted_at", optional=True),
    timestamp("first_seen_at"),
    timestamp("last_seen_at"),
    sa.Column("status", sa.Text),
    sa.Column("match_score", sa.Numeric(5, 2)),
    sa.CheckConstraint("last_seen_at >= first_seen_at", name="ck_job_seen_order"),
    sa.CheckConstraint(
        "salary_min <= salary_max AND salary_min >= 0 AND salary_max >= 0",
        name="ck_salary",
    ),
    sa.CheckConstraint("match_score BETWEEN 0 AND 100", name="ck_match_score"),
)

title_vector = postgresql.to_tsvector(
    sa.text("'simple'::regconfig"),
    sa.func.normalize_title_v1(jobs.c.title),
)
sa.Index("ix_jobs_title_lexical", title_vector, postgresql_using="gin")

job_sources = sa.Table(
    "job_sources",
    metadata,
    sa.Column("source_id", sa.ForeignKey("sources.id"), primary_key=True),
    sa.Column("external_id", sa.Text, primary_key=True),
    sa.Column("job_id", sa.ForeignKey("jobs.id"), nullable=False, index=True),
    sa.Column("url", sa.Text, nullable=False),
    sa.Column("content_hash", sa.Text, nullable=False),
    timestamp("observed_at"),
    sa.Column("apply_url", sa.Text),
    timestamp("source_created_at", optional=True),
    timestamp("source_updated_at", optional=True),
    timestamp("source_discovered_at", optional=True),
    timestamp("missing_since", optional=True),
    sa.Column("missing_scans", sa.Integer, nullable=False, server_default="0"),
    timestamp("closed_at", optional=True),
    sa.CheckConstraint("btrim(external_id) <> ''", name="ck_external_id"),
)

ingestion_runs = sa.Table(
    "ingestion_runs",
    metadata,
    identifier(),
    sa.Column("source_id", sa.ForeignKey("sources.id"), nullable=False, index=True),
    timestamp("started_at"),
    timestamp("finished_at", optional=True),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("records_seen", sa.Integer, nullable=False, server_default="0"),
    sa.Column("error_code", sa.Text),
    sa.Column("receipt_digest", sa.LargeBinary()),
    sa.Column("receipt_committed_at", sa.DateTime(timezone=True), index=True),
    sa.Column("scheduled_observed_at", sa.DateTime(timezone=True), index=True),
    sa.Column("request_attempts", sa.Integer),
    sa.Column("request_retries", sa.Integer),
    sa.Column("reserved_requests", sa.Integer),
    sa.CheckConstraint(
        """(request_attempts IS NULL AND request_retries IS NULL AND reserved_requests IS NULL)
 OR (request_attempts IS NOT NULL AND request_retries IS NOT NULL
 AND (reserved_requests IS NULL OR (reserved_requests > 0 AND reserved_requests >= request_attempts))
 AND ((request_attempts > 0 AND request_retries >= 0 AND request_retries < request_attempts)
 OR (request_attempts = 0 AND request_retries = 0 AND reserved_requests IS NOT NULL
 AND status = 'failed' AND records_seen = 0 AND error_code IS NOT NULL
 AND error_code IN ('provider_paused', 'registration_expired'))))""",
        name="ck_run_requests",
    ),
    sa.CheckConstraint("records_seen >= 0", name="ck_records_seen"),
    sa.CheckConstraint("finished_at >= started_at", name="ck_run_order"),
)

domain_checks = sa.Table(
    "domain_checks",
    metadata,
    sa.Column("company_id", sa.ForeignKey("companies.id"), primary_key=True),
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

career_checks = sa.Table(
    "career_checks",
    metadata,
    sa.Column("company_id", sa.UUID(), primary_key=True),
    sa.Column("observed_at", sa.DateTime(timezone=True), primary_key=True),
    sa.Column("domain_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("career_url", sa.Text),
    sa.Column("board_url", sa.Text, index=True),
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

source_registrations = sa.Table(
    "source_registrations",
    metadata,
    sa.Column("company_id", sa.UUID(), primary_key=True),
    sa.Column("career_at", sa.DateTime(timezone=True), primary_key=True),
    sa.Column(
        "source_id", sa.UUID(), sa.ForeignKey("sources.id"), nullable=False, index=True
    ),
    sa.ForeignKeyConstraint(
        ["company_id", "career_at"],
        ["career_checks.company_id", "career_checks.observed_at"],
    ),
)

scan_quotas = sa.Table(
    "scan_quotas",
    metadata,
    sa.Column("provider", sa.Text, primary_key=True),
    sa.Column("requests", sa.Integer, nullable=False),
    sa.Column("credits", sa.Integer, nullable=False),
    timestamp("retry_until", optional=True),
    sa.Column("suspended", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("cursor", sa.Integer, nullable=False, server_default="0"),
    sa.CheckConstraint(
        "requests >= 0 AND credits >= 0 AND cursor BETWEEN 0 AND 9",
        name="ck_scan_quota",
    ),
)
scan_queue = sa.Table(
    "scan_queue",
    metadata,
    sa.Column("source_id", sa.ForeignKey("sources.id"), primary_key=True),
    sa.Column("provider", sa.ForeignKey("scan_quotas.provider"), nullable=False),
    sa.Column("tier", sa.Integer, nullable=False),
    sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("token", sa.UUID()),
    sa.Column("expires_at", sa.DateTime(timezone=True)),
    sa.CheckConstraint("tier BETWEEN 0 AND 3", name="ck_scan_tier"),
    sa.CheckConstraint("(token IS NULL) = (expires_at IS NULL)", name="ck_scan_lease"),
)
sa.Index(
    "ix_scan_due",
    scan_queue.c.provider,
    scan_queue.c.tier,
    scan_queue.c.due_at,
    scan_queue.c.source_id,
)

feed_windows = sa.Table(
    "feed_windows",
    metadata,
    sa.Column("source_id", sa.UUID(), sa.ForeignKey("sources.id"), primary_key=True),
    sa.Column("scope", sa.String(64), primary_key=True),
    sa.Column("through", sa.DateTime(timezone=True), primary_key=True),
    sa.Column(
        "run_id",
        sa.UUID(),
        sa.ForeignKey("ingestion_runs.id"),
        nullable=False,
        unique=True,
    ),
    sa.Column("pages", sa.Integer, nullable=False),
    sa.Column("records", sa.Integer, nullable=False),
    sa.CheckConstraint(
        "pages BETWEEN 1 AND 100 AND records BETWEEN 0 AND 10000", name="ck_feed_usage"
    ),
)

fixture_observations = sa.Table(
    "fixture_observations",
    metadata,
    sa.Column(
        "run_id", sa.UUID(), sa.ForeignKey("ingestion_runs.id"), primary_key=True
    ),
    sa.Column("external_id", sa.Text, primary_key=True),
    sa.Column("job_id", sa.UUID(), sa.ForeignKey("jobs.id"), nullable=False),
    sa.Column("committed_at", sa.DateTime(timezone=True), index=True),
)

republication_candidates = sa.Table(
    "republication_candidates",
    metadata,
    sa.Column(
        "run_id", sa.UUID(), sa.ForeignKey("ingestion_runs.id"), primary_key=True
    ),
    sa.Column("new_external_id", sa.Text, primary_key=True),
    sa.Column("previous_external_id", sa.Text, nullable=False),
    sa.Column("previous_job_id", sa.UUID(), sa.ForeignKey("jobs.id"), nullable=False),
    sa.Column("new_job_id", sa.UUID(), sa.ForeignKey("jobs.id"), nullable=False),
    sa.Column("title_sha256", sa.String(64), nullable=False),
    sa.CheckConstraint(
        "previous_job_id <> new_job_id", name="ck_republication_distinct"
    ),
)

fixture_export_blocks = sa.Table(
    "fixture_export_blocks",
    metadata,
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

fixture_checkpoints = sa.Table(
    "fixture_checkpoints",
    metadata,
    sa.Column("batch_key", sa.String(64), primary_key=True),
    sa.Column("utc_day", sa.Date, nullable=False),
    sa.Column("source_ids", sa.ARRAY(sa.UUID()), nullable=False),
    sa.Column("manifest", sa.Text, nullable=False),
    sa.Column("bronze", sa.LargeBinary, nullable=False),
    sa.Column("silver", sa.LargeBinary, nullable=False),
    sa.Column("gold", sa.LargeBinary, nullable=False),
)

fixture_checkpoint_runs = sa.Table(
    "fixture_checkpoint_runs",
    metadata,
    sa.Column(
        "run_id", sa.UUID(), sa.ForeignKey("ingestion_runs.id"), primary_key=True
    ),
    sa.Column(
        "batch_key",
        sa.String(64),
        sa.ForeignKey("fixture_checkpoints.batch_key", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
)


scan_reservations = sa.Table(
    "scan_reservations",
    metadata,
    sa.Column("fingerprint", sa.LargeBinary, primary_key=True),
    sa.Column("source_id", sa.ForeignKey("sources.id", ondelete="SET NULL")),
    sa.Column("provider", sa.Text, nullable=False),
    sa.Column("reserved_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("company_id", sa.UUID()),
    sa.Column("career_at", sa.DateTime(timezone=True)),
    sa.CheckConstraint(
        "(company_id IS NULL) = (career_at IS NULL)", name="ck_reservation_registration"
    ),
    sa.Column("reserved_requests", sa.Integer, nullable=False),
    sa.Column("reserved_credits", sa.Integer, nullable=False),
    sa.Column("completed_at", sa.DateTime(timezone=True)),
    sa.Column(
        "run_id", sa.ForeignKey("ingestion_runs.id", ondelete="SET NULL"), unique=True
    ),
    sa.CheckConstraint(
        "reserved_requests > 0 AND reserved_credits >= 0 AND octet_length(fingerprint)=32",
        name="ck_reservation_charge",
    ),
    sa.CheckConstraint(
        "run_id IS NULL OR completed_at IS NOT NULL", name="ck_reservation_run"
    ),
)
sa.Index(
    "ix_reservation_window",
    scan_reservations.c.provider,
    scan_reservations.c.reserved_at,
)


digest_receipts = sa.Table(
    "fixture_digest_receipts",
    metadata,
    sa.Column("subscription_id", sa.UUID(), primary_key=True),
    sa.Column("job_id", sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True),
    sa.Column(
        "recorded_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
    ),
)
