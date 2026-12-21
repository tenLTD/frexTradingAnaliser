#!/usr/bin/env bash
set -euo pipefail
OUT_DIR=${1:-backups}
mkdir -p "$OUT_DIR"
TS=$(date +%Y%m%d-%H%M%S)
FILE="$OUT_DIR/trading-$TS.sql"
docker compose -f docker-compose.prod.yml exec -T db pg_dump -U "${POSTGRES_USER:-trading}" "${POSTGRES_DB:-trading}" > "$FILE"
echo "Backup created: $FILE"
