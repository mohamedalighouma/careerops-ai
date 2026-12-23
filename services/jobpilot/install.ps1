[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) {
        & $launcher.Source -3.12 -c "import sys; assert sys.version_info >= (3, 11)"
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required by the Windows installer.' }
        & $launcher.Source -3.12 -m venv .venv
    } else {
        $python = Get-Command python -ErrorAction Stop
        & $python.Source -c "import sys; assert sys.version_info >= (3, 11)"
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 or newer is required.' }
        & $python.Source -m venv .venv
    }
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
    $pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    & $pythonPath -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    & $pythonPath -m playwright install chromium
    if ($LASTEXITCODE -ne 0) { throw 'Chromium installation failed.' }
    & $pythonPath app.py setup
    if ($LASTEXITCODE -ne 0) { throw 'Setup failed.' }
    & $pythonPath -m unittest discover -v
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
    & $pythonPath app.py doctor
    if ($LASTEXITCODE -ne 0) { throw 'Health checks failed.' }
    Write-Host 'Installed. Configure the private profile, then run .\start.ps1 -Unattended'
} finally {
    Pop-Location
}
