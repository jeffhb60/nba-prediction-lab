[CmdletBinding()]
param(
    [switch]$Setup,
    [switch]$ExportLive,
    [switch]$Viewer,
    [ValidateSet("normal", "stale", "unavailable", "missing-model", "empty")]
    [string]$Scenario,
    [ValidateSet("synthetic", "live")]
    [string]$Provider,
    [string]$Date,
    [int]$Seed,
    [ValidateRange(1024, 65535)]
    [int]$Port,
    [string]$StateDir,
    [string]$TlsCert,
    [string]$TlsKey,
    [switch]$Ephemeral,
    [switch]$NoPrompt
)
$ErrorActionPreference = "Stop"
$gui = $PSScriptRoot
$frontend = Join-Path $gui "frontend"
$uv = (Get-Command uv -ErrorAction Stop).Source

if ($Setup) {
    & $uv sync --project $gui --locked --python 3.12
    if ($LASTEXITCODE -ne 0) { throw "GUI environment setup failed" }
    $npm = (Get-Command npm.cmd -ErrorAction Stop).Source
    Push-Location $frontend
    try {
        & $npm ci
        if ($LASTEXITCODE -ne 0) { throw "Frontend dependency setup failed" }
        & $npm run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
    } finally {
        Pop-Location
    }
}

if ($ExportLive) {
    if ($Provider -ne "live") { throw "-ExportLive requires -Provider live." }
    $researchPython = Join-Path (Split-Path $gui -Parent) ".venv/Scripts/python.exe"
    if (!(Test-Path $researchPython)) { throw "Existing research interpreter required; no environment changes made." }
    & $researchPython (Join-Path $gui "export_live.py")
    if ($LASTEXITCODE -ne 0) { throw "Live projection export failed; run a fresh Phase 4 cycle." }
}

if (!(Test-Path (Join-Path $frontend "dist/index.html"))) {
    throw "Frontend missing. Run .\gui\start.ps1 -Setup first."
}

$launch = @("run", "--project", $gui, "--locked", "python", "-m", "nba_lab_gui")
foreach ($name in @("Port", "Scenario", "Seed", "Provider", "Date", "StateDir", "TlsCert", "TlsKey")) {
    if ($PSBoundParameters.ContainsKey($name)) {
        $flag = "--" + ([regex]::Replace($name, '(?<!^)[A-Z]', '-$0')).ToLowerInvariant()
        $launch += @($flag, [string](Get-Variable -Name $name -ValueOnly))
    }
}
if ($Viewer) { $launch += "--viewer" }
if ($Ephemeral) { $launch += "--ephemeral" }
if ($NoPrompt) { $launch += "--no-prompt" }
& $uv @launch
if ($LASTEXITCODE -ne 0) { throw "GUI exited with code $LASTEXITCODE" }
