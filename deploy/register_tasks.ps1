<#
.SYNOPSIS  Registers Windows scheduled tasks for MODRIK: a daily backup, and optionally "start at sign-in".
.DESCRIPTION
  Nothing is registered unless you run this script. Use -DryRun first to see the exact commands.
  The tasks run as YOU, only while you are signed in (no password is stored).
  -BackupDir  where backups go (use another drive or a network share)
  -KeepDays   how long to keep regular backups (the newest 3 are always kept)
  Remove the tasks with unregister_tasks.ps1.
.EXAMPLE   .\deploy\register_tasks.ps1 -BackupDir E:\modrik-backups -KeepDays 30 -DryRun
.EXAMPLE   .\deploy\register_tasks.ps1 -BackupDir E:\modrik-backups -KeepDays 30 -BackupTime 02:30 -StartAtLogon
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$BackupDir,
    [Parameter(Mandatory = $true)][int]$KeepDays,
    [string]$BackupTime = "02:00",
    [switch]$StartAtLogon,
    [switch]$DryRun
)
$ErrorActionPreference = "Stop"
if ($KeepDays -lt 1) { throw "KeepDays must be at least 1." }
if ($BackupTime -notmatch "^([01]\d|2[0-3]):[0-5]\d$") { throw "BackupTime must look like 02:00 (24-hour clock)." }
$deploy = $PSScriptRoot
$ps = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File"
$backupCmd = "$ps `"$deploy\run_backup.ps1`" -OutDir `"$BackupDir`" -KeepDays $KeepDays"
$startCmd = "$ps `"$deploy\start_modrik.ps1`" -Background"
$cmds = @("schtasks /Create /F /SC DAILY /ST $BackupTime /TN `"MODRIK Backup`" /TR `"$($backupCmd.Replace('"', '\"'))`"")
if ($StartAtLogon) { $cmds += "schtasks /Create /F /SC ONLOGON /TN `"MODRIK Server`" /TR `"$($startCmd.Replace('"', '\"'))`"" }
foreach ($c in $cmds) {
    if ($DryRun) { Write-Host "[dry run] $c" } else { Write-Host "Running: $c"; Invoke-Expression $c; if ($LASTEXITCODE -ne 0) { throw "schtasks failed" } }
}
if ($DryRun) { Write-Host "Dry run only: nothing was registered." }
else { Write-Host "Registered. List them with: schtasks /Query /TN `"MODRIK Backup`"   Remove them with unregister_tasks.ps1" }
