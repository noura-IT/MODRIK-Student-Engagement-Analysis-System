<#
.SYNOPSIS  Starts MODRIK in production mode after checking that the database is healthy.
.DESCRIPTION
  1. Loads settings from deploy\production.env if it exists (see production.env.example).
  2. Refuses to start if the development login shortcut is enabled in production.
  3. Runs the read-only status check: the database must exist, be at the current schema and pass its integrity check.
     A missing or old backup only produces a warning.
  4. Rotates the logs (10 MB, 5 files) and starts the server on 127.0.0.1 by default.
  Foreground (default): output goes to data\logs\modrik.log; stop with Ctrl+C.
  -Background: starts a hidden process, records its id in data\modrik.pid; stop it with stop_modrik.ps1.
  Both modes write the server's output (access lines and errors together) to data\logs\modrik.log.
.EXAMPLE   .\deploy\start_modrik.ps1 -Background
#>
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1",
    [string]$EnvFile,
    [switch]$Background
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_common.ps1")
if (-not $EnvFile) { $EnvFile = Join-Path $PSScriptRoot "production.env" }   # ($PSScriptRoot is not available inside param() defaults in Windows PowerShell 5.1)
$root = Get-ModrikRoot
Set-Location $root
$py = Get-ModrikPython
Import-ModrikEnv -EnvFile $EnvFile

$status = Invoke-ModrikStatus
$fatal = @($status.problems | Where-Object { $_ -notmatch "^(no backup found|newest backup)" })
foreach ($p in $status.problems) { if ($fatal -notcontains $p) { Write-Warning $p } }
if ($fatal.Count -gt 0) { throw "Not starting: $($fatal -join '; ')" }
if ($status.counts.users -eq 0) { Write-Warning "The database has no user accounts yet. Create the first administrator: .venv\Scripts\python.exe -m modrik.cli create-user <name> administrator `"<full name>`"" }

if ($BindHost -ne "127.0.0.1" -and $BindHost -ne "localhost") {
    Write-Warning "MODRIK is listening on $BindHost. Put an HTTPS reverse proxy in front of it and block direct access (docs\07_DEPLOYMENT.md)."
}

$logDir = Join-Path $root "data\logs"
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir "modrik.log"; $err = Join-Path $logDir "modrik.err.log"
Rotate-ModrikLog $log; Rotate-ModrikLog $err
$pidFile = Join-Path $root "data\modrik.pid"
if (Test-Path $pidFile) {
    $old = [int](Get-Content $pidFile)
    if (Get-Process -Id $old -ErrorAction SilentlyContinue) { throw "MODRIK already appears to be running (process $old). Stop it with stop_modrik.ps1." }
    Remove-Item $pidFile -Force
}
$serveArgs = @("-m", "modrik.cli", "serve", "--host", $BindHost, "--port", "$Port")
if ($Background) {
    # A hidden cmd.exe runs the server and appends its output to the log. It is started through the shell (no redirected
    # handles), so it does not keep the caller's console or pipe open. The process id recorded is cmd's; stop_modrik.ps1
    # ends the whole tree.
    $inner = "`"`"$py`" -m modrik.cli serve --host $BindHost --port $Port >> `"$log`" 2>&1`""
    $proc = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", $inner -WorkingDirectory $root -WindowStyle Hidden -PassThru
    Set-Content $pidFile $proc.Id
    Write-Host "MODRIK started in the background (process $($proc.Id)) on http://${BindHost}:$Port/app/"
    Write-Host "Log: $log   Check: .\deploy\healthcheck.ps1 -Port $Port   Stop: .\deploy\stop_modrik.ps1"
} else {
    Write-Host "Starting MODRIK on http://${BindHost}:$Port/app/  (Ctrl+C to stop). Log: $log"
    cmd /c "`"$py`" -m modrik.cli serve --host $BindHost --port $Port >> `"$log`" 2>&1"
}

