# Restore a pg_dump custom-format backup into the docker compose PostgreSQL service.
# Usage: ./scripts/restore_postgres.ps1 -BackupFile backups/trustworthy_rag_YYYYMMDD_HHMMSS.dump
param(
    [Parameter(Mandatory = $true)][string]$BackupFile
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupFile)) { throw "Backup file not found: $BackupFile" }

$container = "trustworthy-rag-postgres"
$user = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "rag_user" }
$db = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "trustworthy_rag" }

docker cp $BackupFile "${container}:/tmp/restore.dump"
if ($LASTEXITCODE -ne 0) { throw "docker cp failed" }
docker exec $container pg_restore -U $user -d $db --clean --if-exists --no-owner /tmp/restore.dump
if ($LASTEXITCODE -ne 0) { throw "pg_restore failed" }
docker exec $container rm -f /tmp/restore.dump
Write-Host "Restore completed from $BackupFile"
