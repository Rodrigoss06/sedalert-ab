CLAUDE.md · SedAlert-AB

Guía de trabajo con Claude Code para el proyecto SedAlert-AB.

v2 · referencias actualizadas al Documento Técnico v4. Nuevas reglas (RN-18, RN-19), nuevos requisitos (RF-20 a RF-23), nuevo servicio (recommendation-engine), nuevas tablas (solutions_catalog, executed_interventions, decision_sheets).


Identidad del proyecto

Nombre: SedAlert-AB — Sistema Inteligente de Alerta Temprana para la Sedimentación del Embalse Aguada Blanca

Contexto: Proyecto presentado a la II Aquathón "Juntos por el Agua" 2026, Reto 1 (Cuenca Alta). Cuenca Quilca-Chili, Arequipa, Perú.

Fuente de verdad: La especificación técnica completa vive en Notion:


Hub: 🌊 SedAlert-AB · Hub del Proyecto
Documento Técnico v4: 📑 Documento Técnico de Desarrollo v4
CLAUDE.md (mirror): 🤖 CLAUDE.md v2 · Guía para Claude Code
Prompts por sprint: 💬 Prompts de Desarrollo


Antes de implementar cualquier cosa nueva, consultar el Documento Técnico v4. Si algo no está ahí, preguntar antes de inventar.


Reglas de oro para Claude Code


Lee Notion antes de codear. Toda decisión de arquitectura, esquema de datos, umbral de alerta, lógica de negocio o KPI debe consultarse primero en el Documento Técnico v4. Si algo no está ahí, preguntar al usuario antes de inventar.
Respeta las reglas de negocio (RN-01 a RN-19). Están en la sección 3 del Documento Técnico. Son invariantes del dominio. Especial atención a las nuevas: RN-18 (tres horizontes temporales) y RN-19 (sello de validación obligatorio).
Respeta los requisitos no funcionales (RNF). Especialmente: 100% open-source, self-hosted, todo en Docker Compose, ejecutable en máquina local con docker compose up.
No predefinas intervenciones físicas (RN-06). El sistema modela y prioriza con datos. Las decisiones de intervención (gaviones, check-dams, etc.) son outputs del motor de recomendación (sección 8 del Documento Técnico v4), no inputs hardcoded. Toda recomendación lleva sello visible "alternativa potencial sujeta a evaluación técnica" (RN-19).
No depender de la compuerta de flushing (RN-14). Está inoperativa desde ~1989; todo el sistema debe ofrecer alternativas que no la requieran. La compuerta NO aparece en el catálogo de soluciones.
Cifras solo desde la sección 0 del Documento Técnico. Si necesitas un número, búscalo ahí. No inventes; no uses el viejo USD 140M del Documento Maestro v2 — usar "más de USD 200 millones" o el rango USD 200–300M.
El catálogo de soluciones es administrable, no hardcoded (RF-21). Las soluciones viven en la tabla solutions_catalog en PostgreSQL. Nunca embebas la lista en código Python; siempre consulta la DB.



Stack tecnológico

Lenguajes y runtimes


Python 3.12 (servicios principales)
R + SWATplusR (calibración SWAT)
TypeScript (si se requiere frontend complejo más adelante; el MVP usa Streamlit)
Gestor de dependencias Python: uv (no pip, no poetry, no conda)


Infraestructura


Docker Compose como orquestador local
Traefik como reverse proxy (dominios *.sedalert.local)
PostgreSQL 16 + PostGIS + TimescaleDB (imagen timescale/timescaledb-ha:pg16)
MinIO (S3-compatible) para rasters y modelos
Redis para cache y colas
Keycloak para auth (opcional en MVP)


Datos y modelamiento


QGIS, SAGA GIS, GRASS GIS (procesamiento espacial)
SWAT+ con QSWAT+ (modelo hidrosedimentológico)
Sentinel-2 (Copernicus) para NDVI/landuse
ALOS PALSAR 12.5m para DEM
SoilGrids, SENAMHI, ERA5 para features ML


Machine Learning + Recomendación


scikit-learn + XGBoost (Modelos A y B)
MLflow self-hosted para tracking
FastAPI para servir modelos (ml-engine)
FastAPI para motor de recomendación (recommendation-engine)
JupyterLab para experimentación


Interfaz


Streamlit (dashboard MVP) con vistas "Operativo" y "Estratégico" (KPIs Nivel 1 y 2)
GeoServer (capas WMS/WFS)
ntfy (notificaciones push self-hosted)
Mailpit (captura de email en dev)


Observabilidad


Grafana + Prometheus + Loki
Uptime Kuma



Estructura del repositorio

sedalert-ab/
├── README.md
├── CLAUDE.md                  ← este archivo
├── .env.example
├── docker-compose.yml
├── Makefile
├── infrastructure/            ← configs de traefik, postgres, minio, etc.
├── services/                  ← un subdir por servicio
│   ├── iot-simulator/
│   ├── chirpstack/
│   ├── data-ingestion/
│   ├── hydro-modeling/
│   │   ├── rusle/
│   │   ├── swat-plus/
│   │   └── swat-calibration/
│   ├── ml-engine/
│   ├── recommendation-engine/  ← nuevo en v4
│   ├── geoserver/
│   ├── dashboard/
│   └── notifications/
├── data/                      ← volumes locales (gitignored)
├── notebooks/                 ← exploración Jupyter
├── docs/
│   ├── prompts.md
│   └── ...
└── scripts/                   ← setup.sh, seed, backups, seed-catalog.sh


Esquemas de DB clave (nuevos en v4)

Estos esquemas se materializan en migraciones SQL en infrastructure/postgres/init/:


solutions_catalog — Catálogo administrable de soluciones (sección 8.2 del Documento Técnico v4).
executed_interventions — Registro de intervenciones ejecutadas en campo (RF-22, RF-23, Escenario D).
decision_sheets — Fichas de Decisión generadas por el motor de recomendación (RF-20).


Antes de modificar cualquiera de estos esquemas, consultar la sección 8 del Documento Técnico v4 en Notion.


Convenciones de código

Python


Formateo: Ruff (configurado en pyproject.toml de cada servicio).
Tipado: type hints en toda función pública; mypy en CI.
Estructura por servicio: src/, tests/, pyproject.toml, Dockerfile.
Tests con pytest; cobertura objetivo 70%+ en lógica de negocio (modelos, reglas de alerta, motor de recomendación).


Docker


Cada servicio con su Dockerfile.
Imagen base mínima viable (slim cuando sea posible; python:3.12 cuando se requiera GDAL/PROJ).
Multi-stage builds para reducir tamaño de imagen.


Git


Commits convencionales: feat:, fix:, chore:, docs:, refactor:, test:.
Branches: main siempre desplegable; trabajo en feat/sprint-N-nombre.
PRs pequeños y enfocados; nada de PRs gigantes.


Datos y modelos


Todo modelo entrenado se registra en MLflow con: algoritmo, hiperparámetros, métricas, dataset version.
Toda capa raster en MinIO con metadatos (fuente, fecha, sistema de referencia).
Todo dato oficial (SENAMHI, AUTODEMA) se almacena con su URL/source de origen.
Toda Ficha de Decisión generada lleva timestamp y versiones de Modelo A, Modelo B y catálogo usadas.



Flujo de trabajo esperado de Claude Code

Para cada tarea de desarrollo:


Leer el prompt que se le entregue. Los prompts están en la página "💬 Prompts de Desarrollo" en Notion (también en docs/prompts.md local).
Consultar Notion las secciones específicas que mencione el prompt («ver sección 8.4 del Documento Técnico v4», etc.).
Plantear plan corto antes de codear (qué archivos crear/modificar, qué dependencias instalar, cómo testear).
Implementar respetando las convenciones y RN/RF/RNF.
Probar localmente con docker compose up.
Documentar brevemente qué se hizo en el README del servicio si es relevante.
Reportar al usuario qué cambió, qué falta, qué decisiones tomó y por qué.



Qué NO hacer


No uses servicios cloud de pago en el MVP (ni AWS, ni GCP, ni Auth0, ni Mapbox).
No agregues telemetría externa que mande datos a terceros.
No instales ArcGIS u otras herramientas SIG propietarias.
No predefines la subcuenca más allá del área de estudio acordada (cuenca alta del Chili). Las prioridades dentro de esa área las define el modelo.
No uses ninguna cifra que no esté en la tabla 0 del Documento Técnico.
No incluyas el USD 140M; usar siempre "más de USD 200 millones" o el rango USD 200–300M.
No mantengas dependencia de la compuerta de flushing en ningún flujo crítico.
No hardcodees el catálogo de soluciones (RF-21). Siempre desde solutions_catalog en DB.
No omitas el sello de validación en outputs del motor de recomendación (RN-19).
No mezcles KPIs de Nivel 1 (operativo) y Nivel 2 (estratégico) en la misma pestaña del dashboard. Sección 9 del Documento Técnico v4 es explícita.



Comandos rápidos

bash# Levantar todo el stack
make up

# Levantar solo una capa
docker compose up -d postgres minio traefik

# Ver logs de un servicio
docker compose logs -f ml-engine

# Bootstrap inicial (crea DBs, buckets, certificados)
./scripts/setup.sh

# Cargar datos de prueba + catálogo semilla de soluciones
./scripts/seed-data.sh
./scripts/seed-catalog.sh

# Backup de PostgreSQL
./scripts/backup-postgres.sh

# Reset completo del entorno (borra volumes)
./scripts/reset-environment.sh


Glosario rápido


AUTODEMA / PEIMS: operador del Sistema Chili Regulado.
ANA / AAA Caplina-Ocoña: autoridad regulatoria del agua.
SENAMHI: servicio meteorológico nacional (datos climáticos).
INGEMMET: servicio geológico (autores del Boletín H-15 de la cuenca).
SEDAPAR: operadora de agua potable de Arequipa.
EGASA: generadora eléctrica (Charcani V, 135 MW).
CRHC Quilca-Chili: Consejo de Recursos Hídricos de la Cuenca.
RUSLE: Revised Universal Soil Loss Equation.
SWAT: Soil and Water Assessment Tool.
HRU: Hydrological Response Unit (subdivisión de SWAT).
NDVI: Normalized Difference Vegetation Index (cobertura vegetal).
ENSO: El Niño–Southern Oscillation.
ONI: Oceanic Niño Index (NOAA).
MERESE: Mecanismo de Retribución por Servicios Ecosistémicos (marco normativo peruano).
SVI: Social Value International (estándar metodológico para SROI).
Ficha de Decisión: documento generado por el motor de recomendación con 3 capas (diagnóstico, alternativas, recomendación contextual).
ISE / VEAS / T_arr / IRH / HPNE / IPIS: KPIs definidos en sección 9 del Documento Técnico v4.
