# PostgreSQL schema · revision 0003

Use `backend/schema.py` for SQLAlchemy Core queries. Alembic revisions contain
their own DDL so future metadata edits cannot change an older migration.
PostgreSQL generates UUIDs. All timestamps use TIMESTAMPTZ. Supply aware values
and use UTC for reads. The database preserves the instant, not the original offset.

| Table | Identity and relationships |
| --- | --- |
| companies | UUID, required legal name and last observation. Unique nine-digit SIREN when known. Multiple companies can have unknown SIRENs. |
| establishments | UUID, required company and unique fourteen-digit SIRET. Text identifiers preserve leading zeros. Coordinates and address fields can be unknown. |
| sources | UUID and unique feed URL. Policy, priority, cursor and last success can be unknown. Never store credentials in URLs or cursors. |
| jobs | UUID and required title and observation interval. Employer, posting time, salary, status and match score can be unknown. |
| job_sources | Composite primary key (source_id, external_id). Each alias points to one job and retains the latest URL, hash and observation time. Multiple aliases can point to the same job. |
| ingestion_runs | UUID and required source, start time and status. Finish time and sanitized error code are optional. Count defaults to zero. |

Foreign keys prevent deleting referenced parents. SIREN/SIRET checks cover shape
and uniqueness only. Registry validation belongs to the importer.

## Replay

Resolve the job before calling `backend.provenance.record_observation` inside
a transaction. The atomic upsert ignores repeated or older observations and
attempts to move a known alias to a different job. Newer evidence updates the
same alias. Job matching, conflicting identity resolution, historical snapshots
and cursor advancement are outside this helper.

## Verification and rollback

Use a fresh disposable Compose project with a generated POSTGRES_PASSWORD exported
in the shell and the default database name and user. Run from the repository root.

```sh
docker compose build checks migrate
docker compose run --rm migrate alembic upgrade head
docker compose run --rm migrate alembic check
docker compose run --rm -e POSTGRES_PASSWORD -e POSTGRES_HOST=postgres -e POSTGRES_DB=careerops -e POSTGRES_USER=careerops checks python -m pytest -q -p no:cacheprovider tests/schema_integration.py
```

Revision 0003 adds the nullable DATE `establishments.sirene_snapshot`. Downgrading
to 0002 preserves addresses but drops their freshness dates. Replaying the latest
trusted stocks is necessary to restore those dates after re-upgrade.

**Downgrade to 0001 drops all six tables and their data.** Stop writers first.
Only use the following on a disposable database. A populated environment would
require separate authorization, backup and a verified restore plan. Upgrading
again recreates empty tables.

```sh
docker compose run --rm migrate alembic downgrade 0001
docker compose run --rm migrate alembic current
docker compose run --rm migrate alembic upgrade head
docker compose run --rm migrate alembic check
docker compose down
```
