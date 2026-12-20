# Backup PostgreSQL (pgvector) from the docker compose service into ./backups
$ErrorActionPreference = "Stop"
$container = "trustworthy-rag-postgres"
$user = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "rag_user" }
$db = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "trustworthy_rag" }

New-Item -ItemType Directory -Force -Path "backups" | Out-Null
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$target = "backups/${db}_${stamp}.dump"

docker exec $container pg_dump -U $user -d $db -Fc -f "/tmp/backup.dump"
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed" }
docker cp "${container}:/tmp/backup.dump" $target
if ($LASTEXITCODE -ne 0) { throw "docker cp failed" }
docker exec $container rm -f /tmp/backup.dump
Write-Host "Backup written to $target"
