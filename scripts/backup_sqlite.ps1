param(
  [string]$DbPath = "backend\data\local\trading.db",
  [string]$OutDir = "backups"
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
if (!(Test-Path $DbPath)) { throw "DB not found: $DbPath" }
$ts = Get-Date -Format "yyyyMMdd-HHmmss"
$dest = Join-Path $OutDir "trading-$ts.db"
Copy-Item $DbPath $dest
Write-Host "Backup created: $dest"
