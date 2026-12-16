-- Apply only after a trusted fixture dump, inside the same psql transaction.
-- pg_dump clears search_path. Resolve the fixture triggers in the trusted schema.
SET LOCAL search_path = pg_catalog, public;
DO $guard$
BEGIN
    IF current_database() <> 'fixture_restore' OR
       (SELECT version_num FROM public.alembic_version) IS DISTINCT FROM 'gh02' THEN
        RAISE EXCEPTION 'Unexpected recovery target or schema';
    END IF;
END
$guard$;

UPDATE public.scan_queue SET enabled = false, token = NULL, expires_at = NULL;
UPDATE public.scan_quotas SET requests = 0, credits = 0;
UPDATE public.sources SET policy = NULL, fixture_export_until = NULL;
INSERT INTO public.fixture_export_blocks (run_id)
SELECT DISTINCT run_id FROM public.fixture_observations
ON CONFLICT (run_id) DO NOTHING;
DELETE FROM public.fixture_checkpoints;

DO $check$
BEGIN
    IF EXISTS (SELECT 1 FROM public.fixture_checkpoints)
       OR EXISTS (SELECT 1 FROM public.scan_queue WHERE enabled OR token IS NOT NULL OR expires_at IS NOT NULL)
       OR EXISTS (SELECT 1 FROM public.scan_quotas WHERE requests IS DISTINCT FROM 0 OR credits IS DISTINCT FROM 0)
       OR EXISTS (SELECT 1 FROM public.sources WHERE policy IS NOT NULL OR fixture_export_until IS NOT NULL)
       OR EXISTS (SELECT 1 FROM public.fixture_observations f
                  WHERE NOT EXISTS (SELECT FROM public.fixture_export_blocks b
                                    WHERE b.run_id = f.run_id)) THEN
        RAISE EXCEPTION 'Incomplete fixture quarantine';
    END IF;
END
$check$;
