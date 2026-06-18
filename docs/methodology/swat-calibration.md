# SWAT+ · Guía de Configuración y Calibración — Cuenca Alta del Chili

**Proyecto:** chili-upper · Subcuenca Sumbay (~2,450 km²) · UTM Zone 19S (EPSG:32719)  
**Referencia clave:** Daneshvar et al. (2021) — calibración SWAT+ para El Frayle  
**Restricción RN-14:** Ningún escenario SWAT+ puede incluir la compuerta de flushing como condición de operación (inoperativa desde ~1989). Todos los escenarios usan descarga de fondo natural.

---

## Prerequisitos de software

| Software | Versión | Cómo obtener |
|---|---|---|
| QGIS | ≥ 3.28 LTS | qgis.org |
| QSWAT+ plugin | ≥ 2.3 | Desde QGIS Plugin Manager |
| SWAT+ Editor | ≥ 2.3.1 | swatplus.tamu.edu (registro gratuito) |
| SWAT+ binario (Linux) | ≥ 60.5.7 | GitHub: swat-model/swatplus (compilar con gfortran+cmake) |
| GDAL | ≥ 3.6 | Incluido en QGIS |

Para compilar el binario SWAT+ desde fuente:
```bash
git clone https://github.com/swat-model/swatplus.git
cd swatplus && mkdir build && cd build
cmake -DCMAKE_BUILD_TYPE=Release ..
make -j$(nproc)
cp swatplus /usr/local/bin/swatplus
```

---

## Datos de entrada

### DEM
- **Fuente:** ALOS PALSAR 12.5 m (ASF Vertex — registro gratuito)
- **Descarga:** Ver `docs/data/dem-alos-palsar.md`
- **Preprocesamiento:**
  ```bash
  # Reproyectar a UTM 19S y recortar a la cuenca alta del Chili
  gdalwarp -t_srs EPSG:32719 -cutline cuenca_alta_chili.gpkg \
           -crop_to_cutline -tr 12.5 12.5 \
           alos_palsar_raw.tif dem_chili_utm.tif
  ```
- **Subir a MinIO:**
  ```bash
  docker compose run --rm rusle python -m src.cli ls-factor \
    --dem-local /path/to/dem_chili_utm.tif
  ```

### Uso de suelo (landuse)
- **Fuente:** MapBiomas Perú 2023 — Colección 9 (30m)
- **Descarga:** mapbiomas.org.pe → seleccionar cuadrante Arequipa
- **Reclasificación SWAT+:**

  | MapBiomas clase | SWAT+ código | Descripción |
  |---|---|---|
  | Formación herbácea | RNGE | Pajonal/ichu |
  | Bofedal | WETL | Humedal andino |
  | Agricultura | AGRL | Cultivo genérico |
  | Afloramiento rocoso | URLD | Suelo desnudo/roca |
  | Bosque ribereño | FRST | Bosque nativo |

- **Archivo:** `chili-upper/landuse_swat.tif` (mismo CRS y resolución que DEM)

### Suelos (SoilGrids)
- **Fuente:** SoilGrids 2.0 (isric.org) — 250m, interpolado a 12.5m
- **Variables:** sand%, silt%, clay%, OC%, bulk density, por cada horizonte
- **Tabla USERSOIL:** SWAT+ usa formato específico. Exportar desde el K factor pipeline (Sprint 3):
  ```bash
  docker compose run --rm rusle python -m src.cli k-factor --export-usersoil
  ```
- **Archivo:** `chili-upper/soil_properties.tif` + `chili-upper/usersoil.csv`

### Clima (SENAMHI)
- **Estaciones:** Sumbay (154401), Imata (154112), Pillones (154501)
- **Variables:** precipitación diaria, Tmax, Tmin, HR, velocidad del viento
- **Período:** 2015–2023 (mínimo 3 años de warmup + período simulación)
- **Formato SWAT+:** Un archivo `.pcp` por estación, formato:
  ```
  Station Name: Sumbay
  Latitude: -15.44
  Longitude: -71.39
  Elevation: 4315
  Date            Pcp
  20150101         5.2
  20150102         0.0
  ...
  ```
- **Script de conversión:** `scripts/senamhi_to_swat.py` (pendiente Sprint 5)

### ERA5 (alternativa a SENAMHI)
Si no se tienen datos SENAMHI completos, ERA5 provee cobertura completa:
- **Descarga:** Copernicus CDS (cds.climate.copernicus.eu)
- **Resolución:** 0.25° (~28 km), usar hasta 1 dato por estación

---

## Paso 1 — Crear proyecto SWAT+ con QSWAT+

1. Abrir QGIS y cargar el plugin QSWAT+.
2. **New Project** → seleccionar directorio vacío (ej. `/data/swat_project/chili-upper`)
3. En la pestaña **Delineation**:
   - Cargar DEM: `dem_chili_utm.tif`
   - **Burn streams**: activar, cargar red de drenaje (OSM o AUTODEMA shapefiles)
   - **Threshold:** 500 ha (produce ~15–25 subcuencas para ~2,450 km²)
   - Click **Run Watershed Delineation**
   - Revisar subcuencas: verificar que la bocatoma de Aguada Blanca aparezca como outlet
   - Agregar outlet manual en las coordenadas -16.321°S, -71.617°O si es necesario
4. En la pestaña **HRU Creation**:
   - Cargar `landuse_swat.tif`, seleccionar tabla de reclasificación
   - Cargar `soil_properties.tif`, seleccionar tabla USERSOIL
   - **Slope thresholds:** 0–15% / 15–40% / >40% (3 clases para terreno andino)
   - **HRU thresholds:** Landuse 10%, Soil 10%, Slope 20% (simplificación válida)
   - Click **Create HRUs**
   - Resultado esperado: 200–500 HRUs

---

## Paso 2 — Configurar el proyecto en SWAT+ Editor

1. Abrir SWAT+ Editor → Open Project → seleccionar el `.sqlite` generado por QSWAT+
2. **Weather & Climate** → cargar estaciones:
   - `Sumbay.pcp`, `Imata.pcp`, `Pillones.pcp`
   - Seleccionar método de distribución: Thiessen o nearest station
3. **Simulation Period** (time.sim):
   - Start: 2018-01-01 (3 años de warmup con ERA5)
   - End: 2023-12-31
   - Print Daily: checked
4. **Plant Growth (plants.plt):** usar valores por defecto para RNGE y WETL
5. **Hydrology parameters** (hyd.con, soil.sdr):
   - CN2: 65–75 para RNGE (calibrar en Paso 4)
   - ESCO: 0.95 (evapotranspiración del suelo, típico montano)
   - ALPHA_BF: 0.048 (flujo base, Andean catchments)

---

## Paso 3 — Configurar outputs (print.prt)

En SWAT+ Editor → **Print Options** → habilitar:

| Archivo | Temporal | Razón |
|---|---|---|
| `basin_sd_day.txt` | Daily | Sedimento total de la cuenca (RF-06) |
| `channel_sd_day.txt` | Daily | Sedimento por reach/subcuenca |
| `basin_wb_day.txt` | Daily | Balance hídrico (calibración) |
| `basin_sd_aa.txt` | Annual avg | Verificación rápida de calibración |

**No habilitar** outputs de la compuerta de flushing ni `reservoir_sd` si no hay reservorios activos (RN-14).

---

## Paso 4 — Primera corrida y validación básica

```bash
# Ejecutar SWAT+ (dentro del directorio TxtInOut)
cd /data/swat_project/chili-upper/Scenarios/Default/TxtInOut
/usr/local/bin/swatplus
```

o con Docker:
```bash
./projects/chili-upper/run_swat.sh
```

### Criterios de sanidad de la primera corrida

| Variable | Rango esperado | Fuente |
|---|---|---|
| Sedimento salida bocatoma | 1–8 t/ha/año | Daneshvar et al. (2021) |
| Caudal medio anual bocatoma | 3–8 m³/s | AUTODEMA (datos históricos) |
| ET / Precipitación | 0.55–0.75 | Balance hídrico Andino típico |
| Runoff ratio | 0.20–0.35 | Cuencas semi-áridas de altura |

### Problemas comunes

| Síntoma | Causa probable | Solución |
|---|---|---|
| Caudal = 0 siempre | DEM no conectado al outlet | Revisar delineación, agregar outlet manual |
| Sedimento 100x mayor | CN muy alto (suelo desnudo) | Reducir CN2 en hyd.con para subcuencas con cobertura |
| Error "no weather data" | Estaciones fuera del área | Verificar lat/lon en archivos .pcp |
| Crash al inicio | Periodo warmup < 1 año | Agregar al menos 1 año de warmup antes del período de análisis |

---

## Paso 5 — Calibración básica (SWAT+ N2)

Para el MVP, calibración manual de los 3 parámetros más sensibles:

| Parámetro | Efecto | Ajuste | Archivo |
|---|---|---|---|
| `CN2` | Escorrentía superficial | ±10–15% | `hyd.con` o por HRU |
| `USLE_K` | Erodabilidad del suelo | usar SoilGrids | `soil.sdr` |
| `SPCON` | Capacidad de transporte en canal | calibrar vs. aforo | `chl.cha` |

Herramienta recomendada: SWAT-CUP (auto-calibración formal, opcional para el aquathón).

---

## Paso 6 — Importar resultados a la DB

```bash
# Opción A: modo demo (sin proyecto SWAT+ real)
./projects/chili-upper/run_swat.sh --synthetic
./projects/chili-upper/export_to_db.sh --synthetic --run-name "demo_2021_2023"

# Opción B: con outputs SWAT+ reales
./projects/chili-upper/run_swat.sh
./projects/chili-upper/export_to_db.sh --run-name "calibrado_v1"
```

Verificar en DB:
```sql
SELECT subbasin_name, COUNT(*) AS dias,
       ROUND(AVG(q_simulado)::numeric, 3)  AS q_medio_m3s,
       ROUND(SUM(sed_simulado)::numeric, 2) AS sed_anual_tha
FROM swat_latest_run
GROUP BY subbasin_name
ORDER BY subbasin_name;
```

---

## Estructura de archivos del proyecto

```
/data/swat_project/chili-upper/
├── chili-upper.sqlite          ← proyecto QSWAT+ (no editar a mano)
├── Scenarios/
│   └── Default/
│       ├── TxtInOut/           ← inputs SWAT+ (editar aquí para calibrar)
│       │   ├── file.cio        ← archivo maestro
│       │   ├── time.sim        ← período de simulación
│       │   ├── print.prt       ← opciones de output
│       │   ├── hyd.con         ← parámetros hidrológicos por HRU
│       │   ├── soil.sdr        ← parámetros de suelo
│       │   ├── chl.cha         ← parámetros de canales
│       │   ├── weather-sta.cli ← estaciones meteorológicas
│       │   ├── *.pcp           ← datos de precipitación (SENAMHI/ERA5)
│       │   ├── basin_sd_day.txt  ← OUTPUT: sedimento diario cuenca
│       │   ├── channel_sd_day.txt ← OUTPUT: sedimento diario por reach
│       │   └── basin_wb_day.txt   ← OUTPUT: balance hídrico diario
│       └── ...
└── README.md
```

---

## Referencias

- Daneshvar, F. et al. (2021). *Application of SWAT+ hydrological model to simulate
  streamflow under climate change scenarios for the El Frayle reservoir watershed
  (Quilca-Chili basin, Peru)*. MDPI Water. DOI: 10.3390/w13162271
- Arnold, J.G. et al. (2012). *SWAT: Model use, calibration, and validation*.
  Transactions of the ASABE 55(4): 1491–1508.
- Neitsch, S.L. et al. (2011). *Soil and Water Assessment Tool Theoretical Documentation*.
  Texas Water Resources Institute. TR-406.
- SENAMHI (2023). *Datos históricos de precipitación*. senamhi.gob.pe
