<#
.SYNOPSIS  Proves that the installation instructions work from zero, on a clean COPY of the project in a temporary folder.
.DESCRIPTION
  Copies the project (without .venv, data, backups, screenshots), then follows docs\01_INSTALLATION_AND_OPERATION.md exactly:
  new virtual environment, install, init-db, import the dataset, create the first administrator, start the server with the
  deployment scripts, use it over HTTP, health check, backup, verify, restore drill, stop, and run the whole test suite.
  Nothing in the real project or database is touched. Exit code 0 = every step passed.
.EXAMPLE   .\tools\fresh_install_rehearsal.ps1 -Dataset "D:\data\Students Performance Dataset.csv"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Dataset,
    [int]$Port = 8785,
    [switch]$KeepFolder
)
$ErrorActionPreference = "Stop"
$src = Split-Path $PSScriptRoot -Parent
$work = Join-Path $env:TEMP ("modrik_rehearsal_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
$steps = @(); $failed = 0
function Step($name, [scriptblock]$body) {
    Write-Host "`n=== $name"
    try { & $body; $script:steps += "PASS  $name" } catch { $script:steps += "FAIL  $name :: $($_.Exception.Message)"; $script:failed++; Write-Host "FAILED: $($_.Exception.Message)" -ForegroundColor Red }
}
function Run($exe, $argList) {
    # native tools write progress and warnings to stderr; that must not abort the step, only a non-zero exit code does
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    try { $out = & $exe @argList 2>&1 | Out-String; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $prev }
    if ($code -ne 0) { throw "exit code $code`n$out" }
    return $out
}
function RunScript($file, $argList) {
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    try { $out = & powershell -NoProfile -File $file @argList 2>&1 | Out-String; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $prev }
    Write-Host $out
    if ($code -ne 0) { throw "$file exited with $code" }
}

Step "1. copy the project to $work (no .venv, data, backups, screenshots)" {
    New-Item -ItemType Directory -Force $work | Out-Null
    robocopy $src $work /E /XD .venv data __pycache__ screenshots .git /XF *.pyc *.db /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE)" }
    $global:LASTEXITCODE = 0
    if (Test-Path (Join-Path $work "data")) { throw "data folder was copied" }
}
Set-Location $work
$py = Join-Path $work ".venv\Scripts\python.exe"
Step "2. python -m venv .venv and pip install -r requirements-dev.txt" {
    Run "python" @("-m", "venv", ".venv") | Out-Null
    Run $py @("-m", "pip", "install", "--quiet", "-r", "requirements-dev.txt") | Out-Null
    Run $py @("-m", "pip", "check")
}
Step "3. init-db" { $o = Run $py @("-m", "modrik.cli", "init-db"); if ($o -notmatch '"configuration_created": true') { throw $o } }
Step "4. import-dataset (hash check, 5,000 rows, verification)" {
    $o = Run $py @("-m", "modrik.cli", "import-dataset", $Dataset) | ConvertFrom-Json
    if ($o.students_inserted -ne 5000 -or -not $o.verified_levels_match -or $o.levels_in_database.Low -ne 502 -or $o.recommendations_created -ne 5596) { throw ($o | ConvertTo-Json -Depth 5) }
}
$temp = $null
Step "5. create the first administrator (temporary password shown once)" {
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"      # the command prints a reminder to stderr
    try { $raw = (& $py -m modrik.cli create-user rehearsal_admin administrator "Rehearsal Administrator" 2>$null | Out-String); $code = $LASTEXITCODE } finally { $ErrorActionPreference = $prev }
    if ($code -ne 0) { throw "create-user failed: $raw" }
    $script:temp = ($raw | ConvertFrom-Json).temporary_password
    if (-not $temp -or $temp.Length -lt 16) { throw "no temporary password" }
}
$env:MODRIK_ENV = "production"; Remove-Item Env:MODRIK_AUTH_MODE -ErrorAction SilentlyContinue; Remove-Item Env:MODRIK_DATABASE_URL -ErrorAction SilentlyContinue
Step "6. start the server with deploy\start_modrik.ps1 -Background" {
    RunScript "deploy\start_modrik.ps1" @("-Background", "-Port", "$Port")
    Start-Sleep -Seconds 6
}
Step "7. use it over HTTP (sign-in, forced password change, statistics, role menu)" {
    $o = Run $py @("tools\rehearsal_http.py", "http://127.0.0.1:$Port", "rehearsal_admin", $temp); Write-Host $o
    if ($o -notmatch "ALL PASSED") { throw $o }
}
Step "8. daily backup script, then the health check (all checks must pass)" {
    RunScript "deploy\run_backup.ps1" @("-OutDir", (Join-Path $work "backups_offdisk"), "-KeepDays", "30")
    RunScript "deploy\healthcheck.ps1" @("-Port", "$Port", "-BackupDir", (Join-Path $work "backups_offdisk"))
}
Step "9. stop the server, then a restore drill (damage the database, restore, compare)" {
    RunScript "deploy\stop_modrik.ps1" @()
    Start-Sleep -Seconds 2
    $bk = (Get-ChildItem (Join-Path $work "backups_offdisk") -Filter "modrik-backup-*.db" | Select-Object -First 1).FullName
    Run $py @("-c", "import sqlite3; c=sqlite3.connect(r'data/modrik.db'); c.execute('DELETE FROM recommendations'); c.execute('UPDATE students SET attendance=1'); c.commit(); c.close()") | Out-Null
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"; & $py -m modrik.cli restore $bk 2>&1 | Out-Null; $code = $LASTEXITCODE; $ErrorActionPreference = $prev
    if ($code -ne 2) { throw "restore without --yes should exit with 2, got $code" }
    Run $py @("-m", "modrik.cli", "restore", $bk, "--yes") | Out-Null
    $s = Run $py @("-m", "modrik.cli", "status", "--backup-dir", (Join-Path $work "backups_offdisk")) | ConvertFrom-Json
    if ($s.counts.recommendations -ne 5596 -or $s.integrity -ne "ok" -or $s.problems.Count -ne 0) { throw ($s | ConvertTo-Json -Depth 5) }
    $a = Run $py @("-c", "import sqlite3; c=sqlite3.connect(r'data/modrik.db'); print(c.execute('select min(attendance) from students').fetchone()[0])")
    if ([double]$a.Trim() -lt 50) { throw "attendance not restored: $a" }
}
Step "10. the complete test suite in the clean copy" {
    $o = Run $py @("-m", "unittest", "discover", "-s", "tests", "-t", ".")
    $line = ($o -split "`n" | Select-String "^Ran|^OK" ) -join " "; Write-Host $line
    if ($o -notmatch "(?m)^OK") { throw $o }
}
Set-Location $src
Write-Host "`n================ REHEARSAL SUMMARY ================"
$steps | ForEach-Object { Write-Host $_ }
Write-Host ("{0} step(s) failed." -f $failed)
if (-not $KeepFolder) { try { Remove-Item $work -Recurse -Force } catch { Write-Host "Could not delete $work (delete it by hand)" } }
exit $failed


