# Start, stop or check the local PostgreSQL/PostGIS server used by this project.
# Usage:  .\scripts\db.ps1 start   |   .\scripts\db.ps1 stop   |   .\scripts\db.ps1 status
# Paths can be changed with the HKBR_PGBIN and HKBR_PGDATA environment variables.
param(
    [ValidateSet('start', 'stop', 'status')]
    [string]$Action = 'status'
)

$bin  = if ($env:HKBR_PGBIN)  { $env:HKBR_PGBIN }  else { 'E:\projects\_tools\pgsql\bin' }
$data = if ($env:HKBR_PGDATA) { $env:HKBR_PGDATA } else { 'E:\projects\_tools\pgdata' }
$pgctl = Join-Path $bin 'pg_ctl.exe'

switch ($Action) {
    'start'  { & $pgctl -D $data -l (Join-Path $data 'server.log') -w start }
    'stop'   { & $pgctl -D $data -m fast -w stop }
    'status' { & $pgctl -D $data status }
}
