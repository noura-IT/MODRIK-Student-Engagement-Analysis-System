<#
.SYNOPSIS  Checks that MODRIK is healthy. Prints PASS/FAIL per check; the exit code is the number of failed checks.
.DESCRIPTION
  - database exists, is at the current schema and passes SQLite integrity and foreign-key checks
  - a backup exists and is recent
  - the web server answers /api/v1/health (skipped with -SkipServer)
  - enough free disk space where the database lives
  Suitable for a scheduled task or a monitoring tool.
#>
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [string]$EnvFile,
    [string]$BackupDir,
    [double]$MaxBackupAgeHours = 36,
    [double]$MinFreeGB = 1,
    [switch]$SkipServer
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_common.ps1")
if (-not $EnvFile) { $EnvFile = Join-Path $PSScriptRoot "production.env" }   # ($PSScriptRoot is not available inside param() defaults in Windows PowerShell 5.1)
Set-Location (Get-ModrikRoot)
Import-ModrikEnv -EnvFile $EnvFile
$failed = 0
function Report($ok, $name, $detail) {
    $mark = if ($ok) { "PASS" } else { "FAIL" }
    Write-Host ("[{0}] {1}: {2}" -f $mark, $name, $detail)
    if (-not $ok) { $script:failed++ }
}

$s = Invoke-ModrikStatus -BackupDir $BackupDir -MaxBackupAgeHours $MaxBackupAgeHours
$dbProblems = @($s.problems | Where-Object { $_ -notmatch "^(no backup found|newest backup)" })
Report ($dbProblems.Count -eq 0) "database" $(if ($dbProblems.Count) { $dbProblems -join "; " } else { "schema $($s.schema_revision), integrity $($s.integrity), $($s.counts.students) students, $($s.counts.users) users, $($s.size_mb) MB" })
$bk = $s.newest_backup
$bkOk = ($null -ne $bk) -and ($bk.age_hours -le $MaxBackupAgeHours)
Report $bkOk "backup" $(if ($null -eq $bk) { "none found in $($s.backup_folder)" } else { "newest is $($bk.file), $($bk.age_hours) hours old (limit $MaxBackupAgeHours)" })

if (-not $SkipServer) {
    try {
        $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/v1/health" -TimeoutSec 5
        Report ($r.status -eq "ok") "server" "answers on port $Port"
    } catch { Report $false "server" "no answer on port $Port ($($_.Exception.Message))" }
}

if ($s.database) {
    $drive = (Get-Item (Split-Path $s.database -Parent)).PSDrive
    if ($drive.Free -ne $null) {
        $free = [math]::Round($drive.Free / 1GB, 1)
        Report ($free -ge $MinFreeGB) "disk" "$free GB free on drive $($drive.Name): (minimum $MinFreeGB GB)"
    }
}
Write-Host ("{0} check(s) failed." -f $failed)
exit $failed

