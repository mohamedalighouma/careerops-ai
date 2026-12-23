[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Run install.ps1 first.' }
& $pythonPath (Join-Path $PSScriptRoot 'app.py') stop
if ($LASTEXITCODE -ne 0) { throw 'Could not stop the worker.' }
Write-Host 'Stop requested. An in-flight submission may require reconciliation.'
