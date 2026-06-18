#!/usr/bin/env bash
# SedAlert-AB · Carga de datos de prueba (seed)
# Disponible a partir del Sprint 1 cuando el schema de TimescaleDB esté definido.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

echo "[seed] TODO: implementar en Sprint 1 junto con el schema TimescaleDB."
echo "[seed] El iot-simulator generará datos sintéticos de:"
echo "         · Turbidez (NTU) — sensores en subcuenca Sumbay"
echo "         · Nivel de agua (m) — bocatoma Aguada Blanca"
echo "         · Precipitación (mm) — pluviómetros cuenca alta"
exit 0
