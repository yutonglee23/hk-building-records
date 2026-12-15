# Start, stop or check the local PostgreSQL/PostGIS server used by this project.
# Usage:  .\scripts\db.ps1 start   |   .\scripts\db.ps1 stop   |   .\scripts\db.ps1 status
# Paths can be changed with the HKBR_PGBIN and HKBR_PGDATA environment variables.
param(
    [ValidateSet('start', 'stop', 'status')]
    [string]$Action = 'status'
)

# Default: a _tools folder next to the repository (..\_tools\pgsql, ..\_tools\pgdata).
$tools = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) '_tools'
$bin  = if ($env:HKBR_PGBIN)  { $env:HKBR_PGBIN }  else { Join-Path $tools 'pgsql\bin' }
$data = if ($env:HKBR_PGDATA) { $env:HKBR_PGDATA } else { Join-Path $tools 'pgdata' }
$pgctl = Join-Path $bin 'pg_ctl.exe'

switch ($Action) {
    'start'  { & $pgctl -D $data -l (Join-Path $data 'server.log') -w start }
    'stop'   { & $pgctl -D $data -m fast -w stop }
    'status' { & $pgctl -D $data status }
}
