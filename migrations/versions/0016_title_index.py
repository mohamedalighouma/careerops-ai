"""Index normalized job titles for fixture search."""

from alembic import op

revision = "0016"
down_revision = "gh17"


def upgrade() -> None:
    op.execute(r"""
        CREATE FUNCTION public.normalize_title_v1(text) RETURNS text
        LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
        SET search_path = pg_catalog
        AS $$
            SELECT regexp_replace(
                regexp_replace(
                    regexp_replace(lower($1), '\mk8s\M', 'kubernetes', 'g'),
                    '\mci[- /]?cd\M', 'cicd', 'g'),
                '\margo ?cd\M', 'argocd', 'g')
        $$
    """)
    op.execute("""
        CREATE INDEX ix_jobs_title_lexical ON public.jobs USING gin
        (to_tsvector('pg_catalog.simple'::regconfig, public.normalize_title_v1(title)))
    """)


def downgrade() -> None:
    op.drop_index("ix_jobs_title_lexical", table_name="jobs")
    op.execute("DROP FUNCTION public.normalize_title_v1(text)")
