# Windows PowerShell 5.1. Opt-in registration for the current Windows user.
[CmdletBinding(SupportsShouldProcess)]
param([switch]$AllowLocalCandidate)
$ErrorActionPreference = 'Stop'
if (-not $AllowLocalCandidate) { throw 'Specify -AllowLocalCandidate to schedule local forecasts.' }
$python = (Resolve-Path (Join-Path $PSScriptRoot '.venv\Scripts\python.exe')).Path
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot 'daily.py')).Path
$name = 'NBA Prediction Lab Daily'
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $PSScriptRoot -Argument ('"{0}" --execute --allow-local-candidate' -f $scriptPath)
$trigger = New-ScheduledTaskTrigger -Daily -At '9:00AM'
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
if ($PSCmdlet.ShouldProcess($name, 'Register daily task at 9 AM local time')) {
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal
}
