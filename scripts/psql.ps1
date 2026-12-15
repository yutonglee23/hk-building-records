# Open psql on the project database with the connection values from .env.
# Usage:  .\scripts\psql.ps1                      (interactive)
#         .\scripts\psql.ps1 -c "SELECT count(*) FROM core.building;"
$root = Split-Path $PSScriptRoot -Parent
Get-Content (Join-Path $root '.env') | ForEach-Object {
    if ($_ -match '^\s*([A-Za-z_]+)\s*=\s*(.*)$') { Set-Item -Path "Env:$($matches[1])" -Value $matches[2] }
}
$tools = Join-Path (Split-Path $root -Parent) '_tools'
$bin = if ($env:HKBR_PGBIN) { $env:HKBR_PGBIN } else { Join-Path $tools 'pgsql\bin' }
& (Join-Path $bin 'psql.exe') -X @args
