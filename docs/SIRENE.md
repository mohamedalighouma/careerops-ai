# CO-003 · Local SIRENE snapshot import

Use a matched pair of StockUniteLegale and StockEtablissement Parquet files
from the same snapshot. No downloads, network adapter or scheduler are included.
Only synthetic data has been tested. Before using real records, verify permission,
the [current diffusion rules and file documentation](https://www.data.gouv.fr/datasets/base-sirene-des-entreprises-et-de-leurs-etablissements-siren-siret),
retention, and current status. Never commit stock files.

## Local verification

From the repository root, with the development dependencies installed, run
`python -m pytest -q tests/test_sirene.py`. The synthetic fixture has six units
and eleven sites. For department 34, one legal entity and two sites qualify.
A site with a Paris commune code and a misleading 34000 postal code is excluded.
CI explicitly runs `tests/sirene_integration.py` after the schema tests on a
fresh database. It replays the sample, verifies mappings and audit records,
rejects an older snapshot, checks rollback on a bad version and updates the
same company with a newer snapshot.

## Run on a disposable development database

Set a random local database password as described in README. Place only the two
authorized input files in a dedicated local directory named data. In a POSIX shell:

```sh
docker compose build migrate
docker compose run --rm migrate alembic upgrade head
docker compose run --rm -v "$PWD/data:/input:ro" migrate python -m backend.import_sirene \
  /input/units.parquet /input/sites.parquet --department 34 --snapshot 2026-01-01
```

Replace the example date with the actual stock date. The result is a JSON count
of distinct selected companies and sites, including existing matches. Counts
do not represent vacancies or recruiting employers. A nonzero exit indicates
failure. No raw records are printed.

## Contract and limitations

- The required text columns are listed in backend/sirene.py. Extra fields are
  ignored. DuckDB joins on SIREN, filters both statuses to A and both diffusion
  flags to O, and requires a legal denomination. Missing and partial diffusion
  are excluded. No individual names or street addresses are selected.
- Selection uses the INSEE commune code prefix, default Hérault (34), not a
  radius. SIRET must start with the nine-digit SIREN. The legal unit's NAFRev2
  version and any supplied activity code are validated on selected rows.
  [INSEE's NAF transition](https://www.insee.fr/fr/information/9019311) requires a
  separate reviewed mapping before NAF 2025 is accepted.
- DuckDB uses two threads, a 512 MB memory setting and batches of 2,000.
  Provide private scratch space for potential disk spills. No national-scale
  throughput or memory guarantee has been established.
- PostgreSQL COPY streams into a transaction-local staging table. The department
  source row serializes imports. Its URL identifies the dataset and department,
  its cursor the last successful stock date. The run count measures accepted
  sites. Replaying a snapshot adds a run without duplicating companies or sites.
  Revision 0003 tracks the latest stock date per SIRET. An older stock from
  another department still counts as seen but cannot replace the address.
  Existing rows start with an unknown date. Replay the latest trusted stocks
  first when upgrading a database used with the pre-release importer.
  Failed transactions leave no run or cursor change. The importer does not
  store original files, per-row history or source file hashes.
- This is an upsert, not a deletion or suppression feed. Existing records that
  disappear, close or become restricted are not automatically removed. Do not
  publish or reuse an earlier snapshot without a current diffusion check.
  Use an empty disposable database for evaluation. Back up before any approved
  persistent import. Roll back a committed import by restoring that backup,
  never by downgrading the schema.
