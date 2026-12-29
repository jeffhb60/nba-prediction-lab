[CmdletBinding()]
param(
    [switch]$Setup,
    [switch]$Viewer,
    [ValidateSet("normal", "stale", "unavailable", "missing-model", "empty")]
    [string]$Scenario = "normal",
    [ValidateSet("synthetic", "live")]
    [string]$Provider = "synthetic",
    [string]$Date,
    [int]$Seed = 42,
    [ValidateRange(1024, 65535)]
    [int]$Port = 8502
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

if (!(Test-Path (Join-Path $frontend "dist/index.html"))) {
    throw "Frontend missing. Run .\gui\start.ps1 -Setup first."
}

$oldProvider = $env:NBA_LAB_DATA_PROVIDER
try {
    $env:NBA_LAB_DATA_PROVIDER = $Provider
    $launch = @("run", "--project", $gui, "--locked", "python", "-m", "nba_lab_gui",
        "--port", "$Port", "--scenario", $Scenario, "--seed", "$Seed")
    if ($Viewer) { $launch += "--viewer" }
    if ($Date) { $launch += @("--date", $Date) }
    & $uv @launch
    if ($LASTEXITCODE -ne 0) { throw "GUI exited with code $LASTEXITCODE" }
} finally {
    if ($null -eq $oldProvider) {
        Remove-Item Env:NBA_LAB_DATA_PROVIDER -ErrorAction SilentlyContinue
    } else {
        $env:NBA_LAB_DATA_PROVIDER = $oldProvider
    }
}
