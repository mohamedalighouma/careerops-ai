# Disposable synthetic database only. Run in a new PowerShell process.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$env:COMPOSE_PROJECT_NAME = 'legacy' + [guid]::NewGuid().ToString('N')
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
$env:POSTGRES_DB = 'careerops'
$env:POSTGRES_USER = 'careerops'
function Get-CheckpointFingerprint {
    $query = "SELECT batch_key, encode(sha256(convert_to(manifest,'UTF8')),'hex'), encode(sha256(bronze),'hex'), encode(sha256(silver),'hex'), encode(sha256(gold),'hex') FROM fixture_checkpoints"
    $row = docker compose -f compose.yaml -p $env:COMPOSE_PROJECT_NAME exec -T postgres psql -X -U careerops -d careerops -Atc $query
    if ($LASTEXITCODE -or $row -isnot [string] -or $row -cnotmatch '^[0-9a-f]{64}(\|[0-9a-f]{64}){4}$') {
        throw 'Expected one fixture checkpoint'
    }
    return $row
}

try {
    docker compose -f compose.yaml -p $env:COMPOSE_PROJECT_NAME --profile test build checks migrate
    if ($LASTEXITCODE) { throw 'Build failed' }
    docker compose -f compose.yaml -p $env:COMPOSE_PROJECT_NAME run --rm migrate
    if ($LASTEXITCODE) { throw 'Migration failed' }
    docker compose -f compose.yaml -p $env:COMPOSE_PROJECT_NAME run --rm --no-deps -e POSTGRES_PASSWORD -e POSTGRES_HOST=postgres -e POSTGRES_DB -e POSTGRES_USER -e CHECKPOINT_STEP=publish checks python -m pytest -s -q -p no:cacheprovider tests/checkpoint_recovery.py::test_publish
    if ($LASTEXITCODE) { throw 'Publish failed' }
    $original = Get-CheckpointFingerprint
    foreach ($step in 'downgrade 0014','upgrade 0015','upgrade head','check') {
        $params = $step.Split(' ')
        docker compose -f compose.yaml -p $env:COMPOSE_PROJECT_NAME run --rm --no-deps migrate alembic @params
        if ($LASTEXITCODE) { throw 'Migration check failed' }
        if ((Get-CheckpointFingerprint) -cne $original) { throw 'Checkpoint changed during migration' }
    }
    docker compose -f compose.yaml -p $env:COMPOSE_PROJECT_NAME run --rm --no-deps -e POSTGRES_PASSWORD -e POSTGRES_HOST=postgres -e POSTGRES_DB -e POSTGRES_USER -e CHECKPOINT_STEP=legacy checks python -m pytest -s -q -p no:cacheprovider tests/legacy_checkpoint.py::test_legacy_checkpoint
    if ($LASTEXITCODE) { throw 'Coverage verification failed' }
    if ((Get-CheckpointFingerprint) -cne $original) { throw 'Checkpoint changed during indexing' }
} finally {
    docker compose -f compose.yaml -p $env:COMPOSE_PROJECT_NAME down --volumes
}
