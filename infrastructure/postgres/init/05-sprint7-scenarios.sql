-- SedAlert-AB · Sprint 7 — Escenarios A/B/C/D y columnas de trazabilidad
-- Ajustes al schema de Sprint 6: columnas de escenario, efectividad de campo y
-- corrección de nullable en ise_value (se permite NULL antes de tener Modelo B completo).

-- ─────────────────────────────────────────────────────────────────────────────
-- decision_sheets: columnas de trigger y corrección de nullable
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE decision_sheets
    ALTER COLUMN ise_value DROP NOT NULL;

ALTER TABLE decision_sheets
    ADD COLUMN IF NOT EXISTS trigger_scenario VARCHAR(1)
        CHECK (trigger_scenario IN ('A','B','C','D')),
    ADD COLUMN IF NOT EXISTS trigger_data  JSONB,
    ADD COLUMN IF NOT EXISTS model_a_version TEXT;

COMMENT ON COLUMN decision_sheets.trigger_scenario IS
    'Escenario que originó esta ficha: A=NDVI, B=SWAT, C=ModeloA, D=intervención';
COMMENT ON COLUMN decision_sheets.trigger_data IS
    'Payload del disparador (p.ej. delta NDVI, velocidad SWAT, forecast value)';

CREATE INDEX IF NOT EXISTS idx_sheets_scenario
    ON decision_sheets (trigger_scenario)
    WHERE trigger_scenario IS NOT NULL;

-- ─────────────────────────────────────────────────────────────────────────────
-- executed_interventions: baseline + medición de efectividad (RF-23)
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE executed_interventions
    ADD COLUMN IF NOT EXISTS baseline_sed_tha     NUMERIC(10,4),
    ADD COLUMN IF NOT EXISTS post_sed_tha          NUMERIC(10,4),
    ADD COLUMN IF NOT EXISTS effectiveness_measured_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS model_a_forecast_7d   NUMERIC(10,4),
    ADD COLUMN IF NOT EXISTS sheet_trigger_scenario VARCHAR(1);

COMMENT ON COLUMN executed_interventions.baseline_sed_tha IS
    'Sedimentación media anual (t/ha/año) PRE-intervención — capturada automáticamente (RF-23)';
COMMENT ON COLUMN executed_interventions.post_sed_tha IS
    'Sedimentación media anual (t/ha/año) POST-intervención medida en campo (RF-23)';
COMMENT ON COLUMN executed_interventions.effectiveness_measured_at IS
    'Timestamp de la medición de efectividad en campo (RF-23)';

-- ─────────────────────────────────────────────────────────────────────────────
-- solutions_catalog: trazabilidad de efectividad observada en campo (RF-23/§D)
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE solutions_catalog
    ADD COLUMN IF NOT EXISTS updated_from_field       BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS field_effectiveness_pct  NUMERIC(5,2),
    ADD COLUMN IF NOT EXISTS field_observations       INTEGER NOT NULL DEFAULT 0;

COMMENT ON COLUMN solutions_catalog.updated_from_field IS
    'TRUE cuando effectiveness_score fue actualizado a partir de medición de campo (RF-23/§D)';
COMMENT ON COLUMN solutions_catalog.field_effectiveness_pct IS
    'Media de % reducción de sedimentos observada en campo (RF-23)';
COMMENT ON COLUMN solutions_catalog.field_observations IS
    'Número de intervenciones de campo que contribuyeron al score (denominador del promedio)';

-- ─────────────────────────────────────────────────────────────────────────────
-- Tabla de historial de escenarios disparados (A/B/C/D) — trazabilidad
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS scenario_events (
    event_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario          VARCHAR(1) NOT NULL CHECK (scenario IN ('A','B','C','D')),
    subbasin_id       INTEGER REFERENCES swat_subbasins(subbasin_id) ON DELETE SET NULL,
    triggered_by      TEXT NOT NULL DEFAULT 'manual',   -- 'manual' | 'automatic'
    trigger_data      JSONB,
    sheet_id          UUID REFERENCES decision_sheets(sheet_id) ON DELETE SET NULL,
    intervention_id   UUID REFERENCES executed_interventions(intervention_id) ON DELETE SET NULL,
    alert_level       VARCHAR(10) CHECK (alert_level IN ('VERDE','AMARILLO','ROJO')),
    resolved          BOOLEAN NOT NULL DEFAULT FALSE,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE scenario_events IS
    'Historial de eventos de escenario A/B/C/D disparados (manual o automático).
     Permite auditar el flujo completo: disparador → ficha → intervención.';

CREATE INDEX IF NOT EXISTS idx_events_scenario    ON scenario_events (scenario);
CREATE INDEX IF NOT EXISTS idx_events_subbasin    ON scenario_events (subbasin_id);
CREATE INDEX IF NOT EXISTS idx_events_created     ON scenario_events (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_unresolved
    ON scenario_events (created_at DESC)
    WHERE resolved = FALSE;
