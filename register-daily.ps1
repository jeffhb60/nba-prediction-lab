# Windows PowerShell 5.1. Opt-in registration for the current Windows user.
[CmdletBinding(SupportsShouldProcess)]
param(
    [switch]$AllowLocalCandidate,
    [ValidatePattern('^(?:[01][0-9]|2[0-3]):[0-5][0-9]$')]
    [string]$At = '09:00',
    [switch]$Replace
)
$ErrorActionPreference = 'Stop'
if (-not $AllowLocalCandidate) { throw 'Specify -AllowLocalCandidate to schedule local forecasts.' }
$python = (Resolve-Path (Join-Path $PSScriptRoot '.venv\Scripts\python.exe')).Path
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot 'daily.py')).Path
$name = 'NBA Prediction Lab Daily'
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$existing = Get-ScheduledTask -TaskPath '\' -TaskName $name -ErrorAction SilentlyContinue
if ($existing -and -not $Replace) {
    throw 'Task already exists. Use -Replace to update this task.'
}
if ($existing -and $existing.State -eq 'Running') {
    throw 'Wait for the current daily task to finish before replacing it.'
}
$action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $PSScriptRoot -Argument ('"{0}" --execute --allow-local-candidate --publish current --start-gui --scheduled' -f $scriptPath)
$time = [DateTime]::ParseExact($At, 'HH:mm', [System.Globalization.CultureInfo]::InvariantCulture)
$trigger = New-ScheduledTaskTrigger -Daily -At $time
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
if ($PSCmdlet.ShouldProcess($name, "Register complete daily task at $At local time")) {
    Register-ScheduledTask -TaskPath '\' -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force:$Replace
}
