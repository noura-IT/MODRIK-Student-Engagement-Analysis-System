# Shared helpers for the MODRIK deployment scripts (dot-source this file). Windows PowerShell 5.1 compatible, ASCII only.

function Get-ModrikRoot { Split-Path $PSScriptRoot -Parent }

function Get-ModrikPython {
    $py = Join-Path (Get-ModrikRoot) ".venv\Scripts\python.exe"
    if (-not (Test-Path $py)) { throw "Python environment not found at $py. Follow docs\01_INSTALLATION_AND_OPERATION.md section 2 first." }
    return $py
}

function Import-ModrikEnv {
    param([string]$EnvFile)
    # Reads KEY=VALUE lines (blank lines and lines starting with # are ignored). Values already set in the environment win.
    if ($EnvFile -and (Test-Path $EnvFile)) {
        foreach ($line in Get-Content $EnvFile) {
            $t = $line.Trim()
            if ($t -eq "" -or $t.StartsWith("#")) { continue }
            $i = $t.IndexOf("=")
            if ($i -lt 1) { throw "Bad line in ${EnvFile}: $line" }
            $k = $t.Substring(0, $i).Trim(); $v = $t.Substring($i + 1).Trim().Trim('"')
            if (-not [Environment]::GetEnvironmentVariable($k, "Process")) { [Environment]::SetEnvironmentVariable($k, $v, "Process") }
        }
    }
    if (-not $env:MODRIK_ENV) { $env:MODRIK_ENV = "production" }
    if ($env:MODRIK_AUTH_MODE -eq "dev_header" -and $env:MODRIK_ENV -eq "production") {
        throw "MODRIK_AUTH_MODE=dev_header is not allowed in production. Remove it from the environment."
    }
}

function Rotate-ModrikLog {
    param([string]$Path, [int]$MaxMB = 10, [int]$Keep = 5)
    # Size-based rotation: modrik.log -> modrik.log.1 -> ... -> modrik.log.<Keep> (oldest deleted).
    if (-not (Test-Path $Path)) { return }
    if ((Get-Item $Path).Length -lt ($MaxMB * 1MB)) { return }
    for ($i = $Keep; $i -ge 1; $i--) {
        $src = if ($i -eq 1) { $Path } else { "$Path.$($i - 1)" }
        $dst = "$Path.$i"
        if (Test-Path $src) { if (Test-Path $dst) { Remove-Item $dst -Force }; Move-Item $src $dst }
    }
}

function Invoke-ModrikStatus {
    param([string]$BackupDir, [double]$MaxBackupAgeHours = 36)
    $py = Get-ModrikPython
    $args = @("-m", "modrik.cli", "status", "--max-backup-age-hours=$MaxBackupAgeHours")
    if ($BackupDir) { $args += @("--backup-dir", $BackupDir) }
    $raw = & $py @args 2>&1 | Out-String
    try { return ($raw | ConvertFrom-Json) } catch { throw "Could not read the status report: $raw" }
}
