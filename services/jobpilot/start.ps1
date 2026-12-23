[CmdletBinding()]
param([switch]$Unattended, [switch]$Visible, [ValidateRange(1, 65535)][int]$Port = 8765)
$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Run install.ps1 first.' }
$appPath = Join-Path $PSScriptRoot 'app.py'
$arguments = @('run', '--unattended', '--port', "$Port")
if ($Visible) { $arguments += '--visible' }
if ($Unattended) {
    $quotedApp = '"' + $appPath + '"'
    $homePath = if ($env:JOBPILOT_HOME) { $env:JOBPILOT_HOME } else { Join-Path $HOME '.jobpilot' }
    New-Item -ItemType Directory -Path $homePath -Force | Out-Null
    $stamp = [guid]::NewGuid().ToString('N')
    $stdout = Join-Path $homePath "jobpilot-$stamp.out.log"
    $stderr = Join-Path $homePath "jobpilot-$stamp.err.log"
    Start-Process -FilePath $pythonPath -ArgumentList (@($quotedApp) + $arguments) -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    Write-Host 'JobPilot started in the background. Use stop.ps1 to stop it.'
} else {
    & $pythonPath $appPath @arguments
    exit $LASTEXITCODE
}
