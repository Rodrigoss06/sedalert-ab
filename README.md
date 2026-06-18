# 🌊 SedAlert-AB

**Sistema Inteligente de Alerta Temprana para la Sedimentación del Embalse Aguada Blanca**

II Aquathón "Juntos por el Agua" 2026 · Reto 1 (Cuenca Alta) · Cuenca Quilca-Chili, Arequipa, Perú

---

## Demo rápida (para el pitch — 8–10 min)

```bash
# 1. Levantar el stack completo
docker compose up -d

# 2. Esperar ~60s a que los servicios estén healthy, luego cargar datos demo
./scripts/seed-catalog.sh   # 12 soluciones en el catálogo
./scripts/seed-demo.sh      # 6 meses de datos + alertas + fichas + intervención

# 3. Abrir el dashboard
open http://localhost:8501   # o https://dashboard.sedalert.local
```

### Guión de demo (8 min)

| Min | Paso | Pestaña / URL | Mensaje clave |
|-----|------|---------------|---------------|
| 0:00–0:30 | Contexto | — | "El embalse Aguada Blanca abastece a 1M de personas en Arequipa. Ha perdido el 32% de su capacidad por sedimentación. La compuerta de flushing lleva inoperativa desde 1989." |
| 0:30–1:30 | Monitoreo en tiempo real | **📊 Operativo** | Mostrar 3 métricas IoT (turbidez, nivel, precipitación). Señalar alerta ROJO sin reconocer. |
| 1:30–2:30 | Pronóstico | **🔮 Pronóstico** | Seleccionar subcuenca 5 (Bocatoma). Mostrar banda p10–p90 a 7 días. KPIs VEAS + T_arr. |
| 2:30–3:30 | Clasificación + Recomendaciones | **🧭 Recomendaciones** | Seleccionar Zona 4 Crítica. Generar Ficha de Decisión. Desplegar **"Horizontes del Plan"**: Inmediato / Ventana Seca / Cuenca. Señalar sello RN-19. |
| 3:30–4:30 | Alertas y notificaciones | **🔔 Alertas** | Mostrar historial: 2 ROJO + 3 AMARILLO. Clic en "🧪 Alerta de prueba" → mostrar ntfy push + email en Mailpit (localhost:8025). |
| 4:30–5:30 | Consulta en lenguaje natural | **💬 Consulta** | Escribir: *"¿Cuál es el pronóstico de sedimentación en los próximos 7 días para la zona de la bocatoma y qué intervenciones recomienda el sistema?"* → mostrar respuesta combinada §7.4. |
| 5:30–6:30 | KPIs Estratégicos | **📈 Estratégico** | Recorrer los 9 KPIs en 3 grupos. Señalar SROI 1:4, Costo Evitado, +8 años de vida útil. Hover sobre fórmulas. |
| 6:30–7:30 | Calendario ENSO | **📅 Calendario ENSO** | Mostrar timeline 2015–2030. Señalar El Niño 2023 y ventana estratégica 2027-2028 (La Niña proyectada = momento óptimo para obras). |
| 7:30–8:30 | Observabilidad Grafana | http://localhost:3000 | Dashboard "SedAlert-AB · Visión General". Señalar time-series de turbidez con picos ROJO. admin / sedalert2026 |
| 8:30–10:00 | Cierre | — | "Stack 100% open-source, self-hosted, ejecutable en cualquier laptop con Docker. Extensible a datos reales SENAMHI/AUTODEMA. Ahorro estimado: más de USD 200M en decisiones mejor fundamentadas." |

---

## Arranque rápido completo

### Requisitos

| Herramienta | Versión mínima | Arch Linux | Ubuntu/Debian | macOS |
|---|---|---|---|---|
| Docker | 26+ | `pacman -S docker` | `apt install docker.io` | Docker Desktop |
| Docker Compose | v2 | incluido | `apt install docker-compose-v2` | incluido |
| mkcert | cualquier | `pacman -S mkcert` | `apt install mkcert` | `brew install mkcert` |

RAM mínima recomendada: **8 GB** (16 GB para el stack completo).

### Primer arranque

```bash
# 1. Clonar
git clone <repo-url> sedalert-ab && cd sedalert-ab

# 2. Bootstrap (una sola vez)
make setup

# 3. Levantar
make up

# 4. Datos demo
./scripts/seed-catalog.sh
./scripts/seed-demo.sh

# 5. Verificar
make ps
```

### Comandos del día a día

```bash
make up             # Levantar todos los servicios
make down           # Detener servicios
make logs           # Ver todos los logs
make ps             # Estado de contenedores
make backup         # Backup PostgreSQL
make reset          # ⚠️  Borrar TODO y empezar de cero

./scripts/seed-demo.sh --reset   # Reset + recarga de datos demo
```

---

## URLs del sistema

| Servicio | URL local | Traefik (local HTTPS) | Credenciales |
|---|---|---|---|
| Dashboard | http://localhost:8501 | https://dashboard.sedalert.local | — |
| ML Engine API | http://localhost:8000 | https://api.sedalert.local | — |
| Recommendation API | http://localhost:8011 | https://rec.sedalert.local | — |
| Notifications | http://localhost:8002 | — | — |
| Grafana | http://localhost:3000 | https://grafana.sedalert.local | admin / sedalert2026 |
| Prometheus | http://localhost:9090 | https://prometheus.sedalert.local | — |
| MLflow | http://localhost:5000 | https://mlflow.sedalert.local | — |
| MinIO Console | http://localhost:9001 | https://minio.sedalert.local | ver .env |
| ntfy (push) | http://localhost:8082 | https://ntfy.sedalert.local | — |
| Mailpit (email dev) | http://localhost:8025 | https://mail.sedalert.local | — |
| Traefik Dashboard | — | https://traefik.sedalert.local | ver .env |

---

## Arquitectura

```
Navegador / app móvil
        │  HTTPS (mkcert TLS local)
        ▼
  ┌───────────┐
  │  Traefik  │  reverse proxy + TLS
  └─────┬─────┘
        │ routing por Host header
   ┌────┴──────────────────────────────────────────┐
   │                                               │
   ▼                                               ▼
┌─────────────┐   ┌──────────────┐   ┌────────────────────┐
│  Dashboard  │   │  ML Engine   │   │ Rec. Engine        │
│  Streamlit  │   │  FastAPI     │   │ FastAPI            │
│  :8501      │   │  :8000       │   │ :8001              │
│  10 tabs    │   │ /ingest      │   │ /decision-sheets   │
└─────────────┘   │ /nl/query    │   │ /scenarios/A-D     │
                  │ /forecast    │   │ /interventions     │
                  │ /classify    │   │ /catalog           │
                  │ /kpis/nivel2 │   └────────────────────┘
                  └──────┬───────┘
                         │
   ┌─────────────────────┼──────────────────────────┐
   ▼                     ▼                          ▼
┌────────────┐  ┌─────────────────┐  ┌─────────────────────┐
│ PostgreSQL │  │     MinIO       │  │  Notifications      │
│ +TimescaleDB│  │  rasters/models │  │  :8002             │
│ +PostGIS   │  │  :9000/:9001   │  │  ntfy + Mailpit    │
└────────────┘  └─────────────────┘  └─────────────────────┘

Observabilidad: Grafana :3000 ← Prometheus :9090 + PostgreSQL
```

---

## Sprints completados

| Sprint | Objetivo | Estado |
|---|---|---|
| **0** | Infraestructura base (Traefik, PG, Redis, MinIO) | ✅ |
| **1** | Slice vertical IoT → DB → API → dashboard | ✅ |
| **2** | Capa geo: DEM, factor LS, mapa folium | ✅ |
| **3** | SWAT+ hidrosedimentológico + outputs en DB | ✅ |
| **5** | Modelo A XGBoost: pronóstico 3/7/15 días p10–p90 | ✅ |
| **6** | Modelo B RF: clasificación 4 zonas + catálogo 12 soluciones | ✅ |
| **7** | Fichas de Decisión 3 capas + Escenarios A/B/C/D + RF-22/23 | ✅ |
| **8** | NL Query (§7.4) + Motor de alertas ntfy+email + Horizontes RN-18 | ✅ |
| **9** | KPIs Estratégicos (§9.3) + Calendario ENSO + Grafana + seed-demo | ✅ |

---

## Estructura del repositorio

```
sedalert-ab/
├── CLAUDE.md                      ← Guía para Claude Code
├── docker-compose.yml             ← Orquestación local (10+ servicios)
├── Makefile
├── .env.example
├── infrastructure/
│   ├── traefik/                   ← TLS local con mkcert
│   ├── postgres/init/             ← 06 migraciones SQL (ext → alertas)
│   ├── grafana/                   ← Dashboards provisionados automáticamente
│   │   ├── provisioning/          ← Datasources (PostgreSQL + Prometheus)
│   │   └── dashboards/            ← sedalert_overview.json
│   └── prometheus/                ← prometheus.yml
├── services/
│   ├── ml-engine/                 ← FastAPI v0.8 + Modelo A/B + NL Query
│   ├── recommendation-engine/     ← FastAPI v2.0 + Fichas + Escenarios
│   ├── notifications/             ← Motor alertas ntfy + Mailpit
│   ├── dashboard/                 ← Streamlit 10 pestañas
│   ├── iot-simulator/             ← Telemetría sintética cada 15s
│   └── hydro-modeling/            ← SWAT+ + RUSLE
├── scripts/
│   ├── setup.sh                   ← Bootstrap completo
│   ├── seed-catalog.sh            ← 12 soluciones en catálogo
│   ├── seed-demo.sh               ← Datos realistas para el pitch
│   ├── seed-data.sh
│   ├── backup-postgres.sh
│   └── reset-environment.sh
├── notebooks/                     ← Exploración Jupyter
└── docs/
```

---

## Solución de problemas

**"El certificado no es confiable"**
```bash
mkcert -install
```

**"No resuelve *.sedalert.local"**
```bash
grep sedalert /etc/hosts  # Si no aparece:
echo "127.0.0.1 traefik.sedalert.local dashboard.sedalert.local api.sedalert.local" | sudo tee -a /etc/hosts
```

**"PostgreSQL no arranca"**
```bash
docker compose logs postgres
docker compose down -v && make setup
```

**"Grafana muestra 'No data'"**
```bash
# Verificar credenciales en Settings → Datasources → SedalertDB
# Y que hay datos: ./scripts/seed-demo.sh
```

**"ntfy no llega a la app móvil"**
```bash
# La app ntfy se conecta a https://ntfy.sedalert.local o http://IP_LOCAL:8082
# Suscribirse al topic: sedalert-alerts
```

---

*Stack 100% open-source, self-hosted. Se ejecuta con `docker compose up` en cualquier laptop con Docker.*
*Proyecto desarrollado para la II Aquathón "Juntos por el Agua" 2026, Reto 1.*
