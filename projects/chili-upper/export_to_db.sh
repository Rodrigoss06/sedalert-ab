#!/usr/bin/env bash
# SedAlert-AB · Parsear outputs SWAT+ e importar a PostgreSQL
# Uso: ./export_to_db.sh [--output-dir <dir>] [--run-name <nombre>] [--synthetic]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

CONFIG_FILE="${SCRIPT_DIR}/config.env"
if [[ -f "$CONFIG_FILE" ]]; then
    set -a; source "$CONFIG_FILE"; set +a
fi

SWAT_OUTPUT_DIR="${SWAT_OUTPUT_DIR:-/data/outputs}"
DATABASE_URL="${DATABASE_URL:-postgresql://sedalert:sedalert@postgres:5432/sedalert_db}"
RUN_NAME="${RUN_NAME:-chili_upper_$(date +%Y%m%d_%H%M%S)}"
SYNTHETIC=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --output-dir) shift; SWAT_OUTPUT_DIR="$1" ;;
        --run-name)   shift; RUN_NAME="$1" ;;
        --synthetic)  SYNTHETIC=true ;;
        *) echo "Argumento desconocido: $1"; exit 1 ;;
    esac
    shift
done

SYN_FLAG=""
if [[ "$SYNTHETIC" == "true" ]]; then
    SYN_FLAG="--synthetic"
fi

echo "=========================================="
echo " SedAlert-AB · Import SWAT+ → PostgreSQL"
echo " Output dir: $SWAT_OUTPUT_DIR"
echo " Run name:   $RUN_NAME"
echo "=========================================="

docker compose run --rm \
    -e DATABASE_URL="$DATABASE_URL" \
    swat-plus \
    import-db \
        --output-dir "$SWAT_OUTPUT_DIR" \
        --run-name   "$RUN_NAME" \
        --project    chili-upper \
        $SYN_FLAG

echo ""
echo "✓ Import completado."
echo "Ver resultados: pestaña SWAT en el dashboard"
echo "SQL: SELECT * FROM swat_latest_run ORDER BY fecha, subbasin_id LIMIT 20;"
