[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$startPath = Join-Path $PSScriptRoot 'start.ps1'
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$arguments = '-NoProfile -File "' + $startPath + '" -Unattended'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable
Register-ScheduledTask -TaskName 'JobPilot' -Action $action -Trigger $trigger -Settings $settings -User $user -Description 'Start the local JobPilot worker at logon.' -ErrorAction Stop | Out-Null
Write-Host 'JobPilot task installed for the current user.'
