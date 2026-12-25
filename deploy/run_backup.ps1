<#
.SYNOPSIS  Makes a backup, verifies it, removes backups older than -KeepDays (never the newest 3), and logs the result.
.DESCRIPTION
  This is what the scheduled "MODRIK Backup" task runs. Exit code 0 = backup made and verified; anything else = failure.
  Keep OutDir on a DIFFERENT drive or machine than the database, otherwise one failing disk loses both.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [Parameter(Mandatory = $true)][int]$KeepDays,
    [string]$EnvFile
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_common.ps1")
if (-not $EnvFile) { $EnvFile = Join-Path $PSScriptRoot "production.env" }   # ($PSScriptRoot is not available inside param() defaults in Windows PowerShell 5.1)
if ($KeepDays -lt 1) { throw "KeepDays must be at least 1." }
$root = Get-ModrikRoot; Set-Location $root
$py = Get-ModrikPython
Import-ModrikEnv -EnvFile $EnvFile
$logDir = Join-Path $root "data\logs"; New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir "backup.log"; Rotate-ModrikLog $log -MaxMB 2 -Keep 3
function Log($m) { $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m; Add-Content $log $line; Write-Host $line }

try {
    New-Item -ItemType Directory -Force $OutDir | Out-Null
    $out = (& $py -m modrik.cli backup --out $OutDir 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0) { throw "backup failed: $out" }
    $info = $out | ConvertFrom-Json
    $v = (& $py -m modrik.cli verify-backup $info.path 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0) { throw "verification failed: $v" }
    $p = (& $py -m modrik.cli prune-backups --dir $OutDir --keep-days $KeepDays 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0) { throw "pruning failed: $p" }
    $pr = $p | ConvertFrom-Json
    Log "OK  $($info.path)  $([math]::Round($info.size_bytes / 1MB, 1)) MB  students=$($info.counts.students)  kept=$($pr.kept.Count) removed=$($pr.removed.Count)"
    exit 0
} catch {
    Log "FAILED  $($_.Exception.Message)"
    exit 1
}

