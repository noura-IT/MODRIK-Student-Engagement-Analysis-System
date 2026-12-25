<#
.SYNOPSIS  Removes the MODRIK scheduled tasks created by register_tasks.ps1 (if they exist).
#>
foreach ($name in "MODRIK Backup", "MODRIK Server") {
    schtasks /Query /TN $name 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { schtasks /Delete /F /TN $name | Out-Null; Write-Host "Removed task: $name" }
    else { Write-Host "Task not found (nothing to remove): $name" }
}
