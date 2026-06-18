#!/usr/bin/env bash
# SedAlert-AB · Bootstrap inicial del entorno de desarrollo
# Uso: ./scripts/setup.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# ── Colores ───────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
log()   { echo -e "${GREEN}[setup]${NC} $1"; }
warn()  { echo -e "${YELLOW}[warn]${NC}  $1"; }
error() { echo -e "${RED}[error]${NC} $1" >&2; exit 1; }
info()  { echo -e "${CYAN}[info]${NC}  $1"; }

echo -e "${CYAN}"
echo "  ╔══════════════════════════════════════════╗"
echo "  ║  SedAlert-AB · Bootstrap Sprint 0        ║"
echo "  ║  Cuenca Quilca-Chili · Arequipa, Perú    ║"
echo "  ╚══════════════════════════════════════════╝"
echo -e "${NC}"

# ── 1. Dependencias ───────────────────────────────────────────────────
log "Verificando dependencias..."
command -v docker  &>/dev/null || error "Docker no encontrado. Instalar: https://docs.docker.com/engine/install/"
docker compose version &>/dev/null || error "Docker Compose v2 no encontrado."
command -v mkcert  &>/dev/null || error "mkcert no encontrado. Arch: pacman -S mkcert | Ubuntu: apt install mkcert | Mac: brew install mkcert"
command -v curl    &>/dev/null || warn "curl no encontrado — algunos health checks pueden fallar."
log "Dependencias OK."

# ── 2. Archivo .env ───────────────────────────────────────────────────
if [[ ! -f .env ]]; then
    log "Creando .env desde .env.example..."
    cp .env.example .env
    warn "Se creó .env con valores de ejemplo."
    warn "Para producción, edita .env con contraseñas reales antes de continuar."
    echo ""
    read -rp "  Presiona ENTER para continuar con los valores de ejemplo → " _
fi

set -o allexport
source .env
set +o allexport

# ── 3. Certificados TLS (mkcert) ──────────────────────────────────────
CERT_DIR="infrastructure/traefik/certs"
mkdir -p "$CERT_DIR"

log "Instalando CA raíz de mkcert en el sistema..."
mkcert -install

log "Generando certificados TLS para *.${BASE_DOMAIN:-sedalert.local}..."
mkcert \
    -cert-file "${CERT_DIR}/sedalert.local.pem" \
    -key-file  "${CERT_DIR}/sedalert.local-key.pem" \
    "${BASE_DOMAIN:-sedalert.local}" \
    "*.${BASE_DOMAIN:-sedalert.local}"

log "Certificados generados en ${CERT_DIR}/"

# ── 4. Entradas en /etc/hosts ─────────────────────────────────────────
DOMAINS=(
    "${BASE_DOMAIN:-sedalert.local}"
    "traefik.${BASE_DOMAIN:-sedalert.local}"
    "minio.${BASE_DOMAIN:-sedalert.local}"
    "s3.${BASE_DOMAIN:-sedalert.local}"
    "dashboard.${BASE_DOMAIN:-sedalert.local}"
    "api.${BASE_DOMAIN:-sedalert.local}"
)

log "Configurando /etc/hosts (puede pedir contraseña sudo)..."
HOSTS_ADDED=0
for domain in "${DOMAINS[@]}"; do
    if ! grep -q "^127\.0\.0\.1[[:space:]]*${domain}" /etc/hosts 2>/dev/null; then
        echo "127.0.0.1 ${domain}" | sudo tee -a /etc/hosts > /dev/null
        info "  Añadido: 127.0.0.1 ${domain}"
        HOSTS_ADDED=$((HOSTS_ADDED + 1))
    else
        info "  Ya existe: ${domain}"
    fi
done
[[ $HOSTS_ADDED -gt 0 ]] && log "Hosts añadidos: ${HOSTS_ADDED}" || log "/etc/hosts ya estaba al día."

# ── 5. Levantar servicios de infraestructura ──────────────────────────
log "Levantando Traefik, PostgreSQL, Redis y MinIO..."
docker compose up -d traefik postgres redis minio
log "Construyendo imágenes de ml-engine, iot-simulator y dashboard..."
docker compose build ml-engine iot-simulator dashboard

# ── 6. Esperar PostgreSQL ─────────────────────────────────────────────
log "Esperando PostgreSQL..."
RETRIES=30
until docker compose exec -T postgres pg_isready -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" &>/dev/null; do
    RETRIES=$((RETRIES - 1))
    [[ $RETRIES -eq 0 ]] && error "PostgreSQL no arrancó a tiempo. Ver: docker compose logs postgres"
    sleep 2
done
log "PostgreSQL listo."

# ── 7. Verificar extensiones PostgreSQL ──────────────────────────────
log "Verificando extensiones PostgreSQL..."
EXTENSIONS=$(docker compose exec -T postgres \
    psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -tAc \
    "SELECT extname FROM pg_extension WHERE extname IN ('postgis','timescaledb','uuid-ossp') ORDER BY extname;" 2>/dev/null || echo "")

for ext in postgis timescaledb uuid-ossp; do
    if echo "$EXTENSIONS" | grep -q "$ext"; then
        info "  ✓ ${ext}"
    else
        warn "  ✗ ${ext} — puede tardar unos segundos en registrarse"
    fi
done

# ── 8. Esperar MinIO ──────────────────────────────────────────────────
log "Esperando MinIO..."
RETRIES=30
until curl -sf "http://localhost:${MINIO_API_PORT:-9000}/minio/health/live" &>/dev/null; do
    RETRIES=$((RETRIES - 1))
    [[ $RETRIES -eq 0 ]] && error "MinIO no arrancó a tiempo. Ver: docker compose logs minio"
    sleep 2
done
log "MinIO listo."

# ── 9. Crear buckets en MinIO ─────────────────────────────────────────
log "Inicializando buckets MinIO..."
docker compose --profile init run --rm minio-init
log "Buckets creados: rasters, models, exports, raw-data"

# ── 10. Levantar servicios de Sprint 1 ───────────────────────────────
log "Levantando ml-engine, dashboard e iot-simulator..."
docker compose up -d ml-engine dashboard
log "Esperando ml-engine..."
RETRIES=30
until curl -sf "http://localhost:8000/health" &>/dev/null; do
    RETRIES=$((RETRIES - 1))
    [[ $RETRIES -eq 0 ]] && warn "ml-engine no respondió a tiempo — ver: docker compose logs ml-engine"
    sleep 2
done
docker compose up -d iot-simulator

# ── Resumen ───────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}╔══════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║  ✓  Setup completado — Sprint 0 listo                ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  ${CYAN}Traefik Dashboard${NC}  → https://traefik.${BASE_DOMAIN:-sedalert.local}"
echo -e "  ${CYAN}MinIO Console${NC}      → https://minio.${BASE_DOMAIN:-sedalert.local}"
echo -e "  ${CYAN}Dashboard${NC}          → https://dashboard.${BASE_DOMAIN:-sedalert.local}"
echo -e "  ${CYAN}API (FastAPI)${NC}      → https://api.${BASE_DOMAIN:-sedalert.local}/docs"
echo ""
echo -e "  ${YELLOW}Credenciales MinIO:${NC} ${MINIO_ROOT_USER} / ${MINIO_ROOT_PASSWORD}"
echo -e "  ${YELLOW}PostgreSQL:${NC}         ${POSTGRES_USER}@localhost:${POSTGRES_PORT:-5432}/${POSTGRES_DB}"
echo ""
echo -e "  Próximo paso: ${CYAN}make logs${NC}  |  ${CYAN}make ps${NC}"
echo ""
