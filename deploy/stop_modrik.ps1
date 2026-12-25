<#
.SYNOPSIS  Stops a MODRIK server that was started with start_modrik.ps1 -Background (the whole process tree).
#>
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_common.ps1")
$pidFile = Join-Path (Get-ModrikRoot) "data\modrik.pid"
if (-not (Test-Path $pidFile)) { Write-Host "No MODRIK process recorded (data\modrik.pid not found)."; exit 0 }
$id = [int](Get-Content $pidFile)
$proc = Get-Process -Id $id -ErrorAction SilentlyContinue
if ($proc -and $proc.ProcessName -match "^(cmd|python)") {
    taskkill /PID $id /T /F | Out-Null
    Write-Host "Stopped MODRIK (process $id and its children)."
} else {
    Write-Host "Process $id is not running (or is not a MODRIK process); nothing stopped."
}
Remove-Item $pidFile -Force
