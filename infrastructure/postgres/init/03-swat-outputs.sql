-- SedAlert-AB · Sprint 4 · Schema TimescaleDB para outputs SWAT+
-- Almacena resultados de simulaciones hidrosedimentológicas por subcuenca.
-- RF-06: consulta de caudal y sedimento simulado por subcuenca y fecha.
-- RF-07: comparación caudal observado vs. simulado.
-- RN-14: ningún escenario depende de la compuerta de flushing.

-- Tabla de runs (metadatos de cada ejecución de SWAT+)
CREATE TABLE IF NOT EXISTS swat_runs (
    run_id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    run_name        TEXT NOT NULL,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at    TIMESTAMPTZ,
    period_start    DATE NOT NULL,
    period_end      DATE NOT NULL,
    project_path    TEXT,           -- ruta al directorio del proyecto SWAT+
    swat_version    TEXT,           -- ej. "60.5.7"
    scenario        TEXT DEFAULT 'Default',
    is_synthetic    BOOLEAN NOT NULL DEFAULT FALSE,
    notes           TEXT,
    config_json     JSONB           -- parámetros de calibración empleados
);

-- Tabla de subcuencas/reaches del proyecto SWAT+
CREATE TABLE IF NOT EXISTS swat_subbasins (
    subbasin_id     SERIAL PRIMARY KEY,
    gis_id          INTEGER NOT NULL,  -- GIS_ID del archivo SWAT+ (= reach number)
    name            TEXT NOT NULL,
    area_km2        DOUBLE PRECISION,
    lat_centroid    DOUBLE PRECISION,
    lon_centroid    DOUBLE PRECISION,
    project         TEXT NOT NULL DEFAULT 'chili-upper',
    description     TEXT
);

-- Índice único para evitar duplicados al re-importar
CREATE UNIQUE INDEX IF NOT EXISTS idx_swat_subbasins_project_gis
    ON swat_subbasins (project, gis_id);

-- Insertar subcuencas de referencia del proyecto chili-upper (5 subcuencas demo)
-- Estas representan las divisiones de la cuenca alta del Chili / subcuenca Sumbay.
-- En producción, se poblan desde QSWAT+ con los GIS IDs reales.
INSERT INTO swat_subbasins (gis_id, name, area_km2, lat_centroid, lon_centroid, project, description)
VALUES
    (1, 'Sumbay_Alta',       420.5, -15.35, -71.38, 'chili-upper', 'Cabecera norte del Sumbay'),
    (2, 'Sumbay_Media',      380.2, -15.52, -71.45, 'chili-upper', 'Zona intermedia del Sumbay'),
    (3, 'Imata_Oeste',       310.8, -15.68, -71.58, 'chili-upper', 'Tributario occidental'),
    (4, 'Salinas',           290.1, -15.80, -71.35, 'chili-upper', 'Cuenca Salinas (tributario)'),
    (5, 'Bocatoma_Outlet',   148.4, -16.10, -71.55, 'chili-upper', 'Punto de salida – Bocatoma Aguada Blanca')
ON CONFLICT (project, gis_id) DO NOTHING;

-- Tabla principal de outputs diarios SWAT+ (hypertable TimescaleDB)
CREATE TABLE IF NOT EXISTS swat_outputs (
    fecha           DATE            NOT NULL,
    run_id          UUID            NOT NULL REFERENCES swat_runs(run_id) ON DELETE CASCADE,
    subbasin_id     INTEGER         NOT NULL REFERENCES swat_subbasins(subbasin_id) ON DELETE CASCADE,
    -- Hidrología
    precip_mm       DOUBLE PRECISION,   -- precipitación diaria (mm)
    et_mm           DOUBLE PRECISION,   -- evapotranspiración real (mm)
    sw_mm           DOUBLE PRECISION,   -- agua en el suelo (mm)
    surq_mm         DOUBLE PRECISION,   -- escorrentía superficial (mm)
    latq_mm         DOUBLE PRECISION,   -- flujo lateral (mm)
    gwq_mm          DOUBLE PRECISION,   -- flujo base (mm)
    q_simulado      DOUBLE PRECISION,   -- caudal total simulado (m³/s)
    -- Sedimentos (RN-08: umbral 10 t/ha/año ≈ 0.0274 t/ha/día)
    sed_simulado    DOUBLE PRECISION,   -- sedimento yield (t/ha)
    sed_in_t        DOUBLE PRECISION,   -- sedimento entrante al reach (t)
    sed_out_t       DOUBLE PRECISION,   -- sedimento saliente del reach (t)
    sed_conc_mg_l   DOUBLE PRECISION,   -- concentración de sedimentos (mg/L)
    -- Calidad agua
    no3_out         DOUBLE PRECISION,   -- NO3 en salida (kg/ha)
    nh4_out         DOUBLE PRECISION,   -- NH4 en salida (kg/ha)
    PRIMARY KEY (fecha, run_id, subbasin_id)
);

-- Hypertable de TimescaleDB (partición por fecha)
SELECT create_hypertable(
    'swat_outputs', 'fecha',
    chunk_time_interval => INTERVAL '1 year',
    if_not_exists => TRUE
);

-- Índices de consulta frecuente
CREATE INDEX IF NOT EXISTS idx_swat_outputs_run_sub
    ON swat_outputs (run_id, subbasin_id, fecha DESC);

CREATE INDEX IF NOT EXISTS idx_swat_outputs_sub_fecha
    ON swat_outputs (subbasin_id, fecha DESC);

-- Vista conveniente para el dashboard: outputs del run más reciente
CREATE OR REPLACE VIEW swat_latest_run AS
SELECT
    so.*,
    ss.name          AS subbasin_name,
    ss.area_km2,
    ss.lat_centroid,
    ss.lon_centroid,
    sr.run_name,
    sr.is_synthetic,
    sr.period_start,
    sr.period_end
FROM swat_outputs so
JOIN swat_subbasins ss ON ss.subbasin_id = so.subbasin_id
JOIN swat_runs      sr ON sr.run_id = so.run_id
WHERE sr.run_id = (
    SELECT run_id FROM swat_runs
    ORDER BY started_at DESC LIMIT 1
);
