#!/usr/bin/env bash
# SedAlert-AB · Reset completo del entorno (borra TODOS los datos)
# PELIGROSO: elimina volúmenes Docker y datos locales
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'

echo -e "${RED}"
echo "  ╔════════════════════════════════════════════════╗"
echo "  ║  ADVERTENCIA: Reset completo del entorno       ║"
echo "  ║  Se eliminarán TODOS los datos y volúmenes     ║"
echo "  ╚════════════════════════════════════════════════╝"
echo -e "${NC}"
echo -e "${YELLOW}Esto borrará:${NC}"
echo "  · Todos los datos de PostgreSQL"
echo "  · Todos los datos de MinIO (rasters, modelos, exports)"
echo "  · Todos los datos de Redis"
echo "  · Volúmenes Docker de este proyecto"
echo ""
read -rp "  Escribe 'RESET' para confirmar: " confirm

if [[ "$confirm" != "RESET" ]]; then
    echo "Cancelado."
    exit 0
fi

echo ""
echo "Deteniendo servicios..."
docker compose --profile init down --volumes --remove-orphans

echo "Limpiando datos locales..."
rm -rf data/*

echo ""
echo "Reset completo. Ejecuta 'make setup' para volver a inicializar."
