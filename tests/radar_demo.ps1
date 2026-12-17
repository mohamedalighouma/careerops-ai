# Isolated fixture application. Run from the repository root in a fresh shell.
param([switch]$Test)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$project='radarweb'+[guid]::NewGuid().ToString('N')
$env:POSTGRES_PASSWORD=[guid]::NewGuid().ToString('N')
$env:POSTGRES_USER='careerops'
$env:POSTGRES_DB='careerops'
function Invoke-RadarCompose {
    docker compose -p $project -f compose.yaml -f compose.radar.yaml @args
    if ($LASTEXITCODE) {throw 'Radar Compose failed'}
}
try {
    Invoke-RadarCompose up --build -d radar-web
    if ($Test) {
        $ready=$false
        for ($i=0;$i -lt 30;$i++) {
            try {
                $null=Invoke-RestMethod -Uri 'http://127.0.0.1:4173/api/radar' -Method Post -Headers @{Origin='http://127.0.0.1:4173'} -ContentType 'application/json' -Body '{"query":"DevOps","days":7,"direct":true}'
                $ready=$true
                break
            } catch { Start-Sleep -Seconds 1 }
        }
        if (!$ready) { Invoke-RadarCompose logs --tail 15 radar-api; throw 'Fixture not ready' }
        node --test frontend/radar.test.mjs
        if ($LASTEXITCODE) {throw 'Browser test failed'}
    } else {
        Write-Output 'Open http://127.0.0.1:4173 and press Ctrl+C to stop.'
        Invoke-RadarCompose logs -f radar-web
    }
} finally {
    Invoke-RadarCompose down --volumes
}
