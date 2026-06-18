#!/usr/bin/env bash
# SedAlert-AB · Ejecutar simulación SWAT+ para la cuenca alta del Chili
# Uso: ./run_swat.sh [--synthetic] [--dry-run]
#
# Con datos reales: requiere project SWAT+ configurado (ver docs/methodology/swat-calibration.md)
# Sin datos reales: usar --synthetic para demo inmediato

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Cargar config
CONFIG_FILE="${SCRIPT_DIR}/config.env"
if [[ -f "$CONFIG_FILE" ]]; then
    set -a; source "$CONFIG_FILE"; set +a
else
    echo "⚠  config.env no encontrado. Usando defaults (ver config.env.example)"
fi

# Defaults
SWAT_BINARY="${SWAT_BINARY:-swatplus}"
SWAT_PROJECT_DIR="${SWAT_PROJECT_DIR:-/data/swat_project}"
SWAT_OUTPUT_DIR="${SWAT_OUTPUT_DIR:-$SWAT_PROJECT_DIR}"
SIM_START="${SIM_START:-2021-01-01}"
SIM_END="${SIM_END:-2023-12-31}"
SYNTHETIC=false
DRY_RUN=false

# Parsear argumentos
while [[ $# -gt 0 ]]; do
    case "$1" in
        --synthetic)  SYNTHETIC=true ;;
        --dry-run)    DRY_RUN=true ;;
        --start)      shift; SIM_START="$1" ;;
        --end)        shift; SIM_END="$1" ;;
        *) echo "Argumento desconocido: $1"; exit 1 ;;
    esac
    shift
done

echo "=========================================="
echo " SedAlert-AB · SWAT+ chili-upper"
echo " Período: $SIM_START → $SIM_END"
echo "=========================================="

if [[ "$SYNTHETIC" == "true" ]]; then
    echo "Modo sintético (demo sin proyecto SWAT+ real)"
    docker compose run --rm swat-plus \
        generate-synthetic \
        --start "$SIM_START" \
        --end   "$SIM_END" \
        --output-dir /data/outputs
else
    # Verificar que el proyecto SWAT+ existe
    if [[ ! -f "$SWAT_PROJECT_DIR/file.cio" ]]; then
        echo "Error: No se encontró file.cio en $SWAT_PROJECT_DIR"
        echo "Configura el proyecto SWAT+ manualmente."
        echo "Ver: docs/methodology/swat-calibration.md"
        exit 1
    fi

    if [[ "$DRY_RUN" == "true" ]]; then
        echo "Dry-run: saltando ejecución SWAT+"
    else
        echo "Ejecutando SWAT+ ..."
        docker compose run --rm swat-plus \
            run \
            --project-dir "$SWAT_PROJECT_DIR" \
            --binary "$SWAT_BINARY"
    fi
fi

echo ""
echo "Siguiente paso: ./export_to_db.sh"
