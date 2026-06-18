# Guía de usuario — SedAlert-AB

Cómo levantar, explorar y probar el sistema desde cero.

---

## 1. Arranque

```bash
# Levantar todo el stack (~60 segundos la primera vez)
docker compose up -d

# Cargar datos de demostración
./scripts/seed-catalog.sh   # catálogo de 12 soluciones
./scripts/seed-demo.sh      # 6 meses de histórico + alertas + fichas
```

Verificar que los servicios están corriendo:

```bash
docker compose ps
```

Todos deben aparecer como `healthy` o `running`. Si alguno falla, revisar logs:

```bash
docker compose logs -f <nombre-servicio>
```

---

## 2. URLs del sistema

| Qué es | URL | Credenciales |
|--------|-----|--------------|
| **Dashboard principal** | http://localhost:8501 | — |
| **API ML Engine** (docs interactivos) | http://localhost:8000/docs | — |
| **API Recomendaciones** (docs interactivos) | http://localhost:8001/docs | — |
| **Grafana** (observabilidad) | http://localhost:3000 | admin / sedalert2026 |
| **ntfy** (notificaciones push) | http://localhost:8082 | — |
| **Mailpit** (bandeja de email dev) | http://localhost:8025 | — |
| **MLflow** (experimentos ML) | http://localhost:5000 | — |
| **MinIO** (archivos y modelos) | http://localhost:9001 | ver `.env` |
| **Prometheus** (métricas) | http://localhost:9090 | — |

> Si usas los dominios locales (`*.sedalert.local`), reemplaza `localhost` por el subdominio correspondiente. Requiere haber ejecutado `make setup` previamente.

---

## 3. Recorrido por el dashboard

Abrir http://localhost:8501. El dashboard tiene 10 pestañas:

### 📊 Operativo
Lecturas IoT en tiempo real: turbidez (NTU), nivel de agua (m) y precipitación (mm/h). Muestra el estado actual (VERDE / AMARILLO / ROJO) según los umbrales del sistema.

### 🔮 Pronóstico
Seleccionar una subcuenca y horizonte de tiempo (3 / 7 / 15 días). El sistema devuelve una banda de incertidumbre p10–p90 de sedimentación y los KPIs VEAS y T_arr.

### 🗺️ Mapa
Mapa de erosión potencial (RUSLE) con puntos de sensores. Muestra la distribución espacial del riesgo en la cuenca.

### 🧭 Recomendaciones
1. Seleccionar subcuenca y ejecutar la clasificación.
2. El sistema devuelve la clase de zona (Moderada / Severa / Crítica).
3. Generar la Ficha de Decisión → muestra las alternativas priorizadas + sello de validación.
4. Desplazarse hacia abajo para ver **"Horizontes del Plan"**: tres columnas con las acciones ordenadas por urgencia (Inmediato ≤1 mes / Ventana Seca 1–12 meses / Cuenca >12 meses).

### 🔬 Escenario
Simula los 4 escenarios del Documento Técnico: A (Línea Base), B (Cobertura Vegetal), C (Ciclo ENSO), D (Efectividad de Intervención).

### 💬 Consulta
Consulta en lenguaje natural. Ejemplos que funcionan:

- `¿Cuál es el pronóstico de sedimentación para los próximos 7 días en la bocatoma?`
- `Clasifica la subcuenca Sumbay y recomienda intervenciones`
- `¿Cuántas alertas hubo en las últimas 48 horas?`
- `¿Qué intervenciones recomienda el sistema para zona crítica?`

El sistema identifica la intención y combina datos de Modelo A + Motor de Recomendación automáticamente.

### 🔔 Alertas
Historial de alertas con filtros por nivel (ROJO / AMARILLO) y estado (reconocidas / pendientes).

**Probar una alerta en vivo:**
1. Hacer clic en "🧪 Enviar alerta de prueba"
2. El sistema simula 250 NTU → nivel ROJO
3. Llega notificación push a ntfy (http://localhost:8080, topic `sedalert-alerts`)
4. Llega email a Mailpit (http://localhost:8025)
5. La alerta aparece en la tabla con estado "Sin reconocer"
6. Hacer clic en "Reconocer" para marcarla como atendida

### 📈 Estratégico
9 KPIs de Nivel 2 organizados en tres grupos:

| Grupo | KPIs |
|-------|------|
| Financiero | Costo Evitado (USD), Eficiencia del Gasto, SROI proyectado |
| Continuidad | Preservación de Volumen Útil, HPNE, Vida útil extendida |
| Social | IPIS, Población beneficiada, Hectáreas priorizadas |

Pasar el cursor sobre cada KPI para ver su fórmula y fuente. Los KPIs marcados como **MEDIDO** vienen de datos reales en DB; los **PROYECTADO** son calculados a partir de fórmulas del Documento Técnico v4.

### 📅 Calendario ENSO
Timeline interactivo 2015–2030 con:
- Bandas húmeda / seca por año
- Eventos ENSO históricos marcados (El Niño 2015, 2023 / La Niña 2017, 2020)
- Ventana estratégica 2027–2028 (La Niña proyectada = momento óptimo para obras)
- Estado actual del ciclo ENSO y próxima ventana operativa

### 🌍 SWAT+
Resultados de la simulación hidrosedimentológica: carga de sedimentos por HRU, comparación entre subcuencas, variación estacional.

---

## 4. Probar las APIs directamente

### ML Engine — http://localhost:8000/docs

**Pronóstico de sedimentación:**
```bash
curl -X POST http://localhost:8000/forecast/sediment \
  -H "Content-Type: application/json" \
  -d '{"subbasin_id": 5, "horizon_days": 7}'
```

**Consulta en lenguaje natural:**
```bash
curl -X POST http://localhost:8000/nl/query \
  -H "Content-Type: application/json" \
  -d '{"question": "pronóstico 7 días bocatoma", "subbasin_id": 5}'
```

**KPIs Estratégicos:**
```bash
curl http://localhost:8000/kpis/nivel2
```

### Recommendation Engine — http://localhost:8001/docs

**Clasificar zona:**
```bash
curl -X POST http://localhost:8001/classify/zone \
  -H "Content-Type: application/json" \
  -d '{"subbasin_id": 3}'
```

**Generar Ficha de Decisión:**
```bash
curl -X POST http://localhost:8001/decision-sheets \
  -H "Content-Type: application/json" \
  -d '{"subbasin_id": 3, "scenario": "B"}'
```

### Alerta de prueba:
```bash
curl -X POST http://localhost:8002/alerts/test
```

---

## 5. Grafana

1. Ir a http://localhost:3000
2. Usuario: `admin` / Contraseña: `sedalert2026`
3. El dashboard **"SedAlert-AB · Visión General"** se carga automáticamente
4. Muestra: lecturas 24h, alertas ROJO, fichas generadas, time-series de turbidez con los dos picos ROJO del histórico demo, tabla de alertas recientes

Si el dashboard no aparece: ir a **Dashboards → Browse → carpeta SedAlert-AB**.

---

## 6. Reiniciar datos de demo

Si se quiere volver al estado inicial del pitch:

```bash
./scripts/seed-demo.sh --reset
```

Esto borra los datos insertados por el script anterior y vuelve a cargarlos desde cero. El catálogo de soluciones no se toca.

Para un reset total del entorno (borra volúmenes Docker):

```bash
make reset    # ⚠️ irreversible — borra todos los datos
make setup
make up
./scripts/seed-catalog.sh
./scripts/seed-demo.sh
```

---

## 7. Problemas frecuentes

**El dashboard tarda en cargar la primera vez**
Normal. Streamlit y los servicios FastAPI necesitan ~30s para inicializarse. Esperar y recargar.

**Grafana muestra "No data"**
Ejecutar `./scripts/seed-demo.sh` si no se hizo antes. Verificar que el rango de tiempo en Grafana incluye los últimos 6 meses (esquina superior derecha → "Last 6 months").

**ntfy no muestra la notificación**
Abrir http://localhost:8080 en el navegador y suscribirse al topic `sedalert-alerts`. Luego disparar la alerta de prueba desde el dashboard.

**Un servicio aparece como "unhealthy"**
```bash
docker compose restart <servicio>
docker compose logs -f <servicio>
```

**"No module named X" al arrancar un servicio**
El servicio está usando la imagen local sin reconstruir:
```bash
docker compose build <servicio>
docker compose up -d <servicio>
```
