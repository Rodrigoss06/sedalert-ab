#!/usr/bin/env bash
# SedAlert-AB · Backup de PostgreSQL
# Uso: ./scripts/backup-postgres.sh [directorio_destino]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

source .env

BACKUP_DIR="${1:-./data/backups}"
mkdir -p "$BACKUP_DIR"

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="${BACKUP_DIR}/sedalert_db_${TIMESTAMP}.dump"

echo "[backup] Iniciando backup de ${POSTGRES_DB}..."
docker compose exec -T postgres \
    pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -Fc \
    > "$BACKUP_FILE"

SIZE=$(du -sh "$BACKUP_FILE" | cut -f1)
echo "[backup] Backup guardado: ${BACKUP_FILE} (${SIZE})"

# Conservar solo los últimos 7 backups
find "$BACKUP_DIR" -name "sedalert_db_*.dump" -type f | sort -r | tail -n +8 | xargs -r rm -f
echo "[backup] Limpieza: se conservan máximo 7 backups."
