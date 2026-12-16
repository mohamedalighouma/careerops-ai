# Run in a new PowerShell process. Only this invocation's disposable project is used.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$project = 'restore' + [guid]::NewGuid().ToString('N')
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
$env:POSTGRES_DB = 'careerops'
$env:POSTGRES_USER = 'careerops'

function Invoke-FixtureCompose {
    docker compose -f compose.yaml --project-name $project @args
    if ($LASTEXITCODE) { throw 'Fixture Compose step failed' }
}

try {
    Invoke-FixtureCompose --profile test build --quiet checks migrate
    Invoke-FixtureCompose run --rm migrate
    Invoke-FixtureCompose run --rm --no-deps -e POSTGRES_PASSWORD -e POSTGRES_USER -e POSTGRES_HOST=postgres -e POSTGRES_DB -e CHECKPOINT_STEP=publish checks python -m pytest -q -p no:cacheprovider tests/checkpoint_recovery.py::test_publish
    $key = Invoke-FixtureCompose exec -T postgres psql -X -U careerops -d careerops -Atc 'SELECT batch_key FROM fixture_checkpoints'
    if ($key -isnot [string] -or $key -cnotmatch '^[0-9a-f]{64}$') { throw 'Missing single checkpoint' }
    Invoke-FixtureCompose exec -T postgres pg_dump --no-owner --no-acl -U careerops -d careerops -f /tmp/before.sql
    Invoke-FixtureCompose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U careerops -d careerops -c 'UPDATE sources SET policy = NULL'
    $remaining = Invoke-FixtureCompose exec -T postgres psql -X -U careerops -d careerops -Atc 'SELECT count(*) FROM fixture_checkpoints'
    if ($remaining -ne '0') { throw 'Source revocation failed' }
    Invoke-FixtureCompose exec -T postgres createdb -U careerops -T template0 fixture_restore
    # Simulate a failure after loading the dump but before policy checks.
    $fault = docker compose -f compose.yaml --project-name $project exec -T postgres psql -X -q -v ON_ERROR_STOP=1 -1 -U careerops -d fixture_restore -f /tmp/before.sql -c 'SELECT 1 / 0' 2>&1
    if ($LASTEXITCODE -eq 0 -or ($fault -join ' ') -notmatch 'division by zero') { throw 'Expected a psql script error' }
    $tables = Invoke-FixtureCompose exec -T postgres psql -X -U careerops -d fixture_restore -Atc "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
    if ($tables -ne '0') { throw 'Interrupted restore left committed tables' }
    Write-Output 'Interrupted restore rolled back'
    Invoke-FixtureCompose cp tests/quarantine_restore.sql postgres:/tmp/quarantine.sql
    Invoke-FixtureCompose exec -T postgres psql -X -q -v ON_ERROR_STOP=1 -1 -U careerops -d fixture_restore -f /tmp/before.sql -f /tmp/quarantine.sql
    Invoke-FixtureCompose run --rm --no-deps -e POSTGRES_PASSWORD -e POSTGRES_USER -e POSTGRES_HOST=postgres -e POSTGRES_DB=fixture_restore -e CHECKPOINT_STEP=quarantine -e "OLD_BATCH_KEY=$key" checks python -m pytest -q -p no:cacheprovider tests/checkpoint_recovery.py::test_quarantine
} finally {
    Invoke-FixtureCompose down --volumes
}
