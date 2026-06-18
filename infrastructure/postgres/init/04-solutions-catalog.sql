-- SedAlert-AB · Sprint 6 — Tablas del Motor de Recomendación (sección 8 Documento Técnico v4)
-- Incluye: solutions_catalog, decision_sheets, executed_interventions
-- IMPORTANTE: El catálogo vive en la DB, nunca en código (RF-21)
-- IMPORTANTE: La compuerta de flushing NO aparece en esta tabla (RN-14)

-- ─────────────────────────────────────────────────────────────────────────────
-- CATÁLOGO DE SOLUCIONES (sección 8.2)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS solutions_catalog (
    solution_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code            VARCHAR(20)  UNIQUE NOT NULL,
    name            TEXT         NOT NULL,
    category        VARCHAR(50)  NOT NULL
        CHECK (category IN ('preventiva', 'retencion', 'conduccion', 'operativa', 'regulatoria')),
    subcategory     VARCHAR(100),
    description     TEXT,

    -- Filtros de aplicabilidad (cruzados con output de Modelo B)
    applicable_zone_classes  INTEGER[]  NOT NULL DEFAULT '{1,2,3,4}',
    applicable_causes        TEXT[]     NOT NULL DEFAULT '{}',

    -- Dimensiones de scoring (RN-11: multi-criterio)
    effectiveness_score  NUMERIC(3,2) NOT NULL CHECK (effectiveness_score BETWEEN 0 AND 1),
    feasibility_score    NUMERIC(3,2) NOT NULL CHECK (feasibility_score  BETWEEN 0 AND 1),
    cost_level           VARCHAR(10)  NOT NULL CHECK (cost_level IN ('bajo', 'medio', 'alto')),
    cost_usd_km2         NUMERIC(12,2),
    implementation_months INTEGER NOT NULL DEFAULT 6,
    permanence_years      INTEGER NOT NULL DEFAULT 5,

    -- Co-beneficios (biodiversidad, agua, socio-económico)
    cobenefits       TEXT[] DEFAULT '{}',

    -- RN-14: la compuerta de flushing no puede aparecer
    requires_flushing_gate BOOLEAN NOT NULL DEFAULT FALSE
        CHECK (requires_flushing_gate = FALSE),   -- siempre FALSE · invariante física

    -- RN-19: sello obligatorio en toda alternativa del motor
    validation_sello TEXT NOT NULL
        DEFAULT 'alternativa potencial sujeta a evaluación técnica',

    -- Metadatos
    source_ref  TEXT,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE solutions_catalog IS
    'Catálogo administrable de soluciones hidrosedimentológicas (RF-21, sección 8.2).
     Las soluciones viven aquí, nunca en código Python. La compuerta de flushing
     está excluida por restricción CHECK (RN-14).';

COMMENT ON COLUMN solutions_catalog.applicable_zone_classes IS
    'Clases de zona de riesgo donde aplica: 1=Leve, 2=Moderada, 3=Severa, 4=Crítica (RN-08)';
COMMENT ON COLUMN solutions_catalog.applicable_causes IS
    'Causas dominantes de erosión donde aplica: erosion_laminar, carcavamiento,
     remocion_masa, degradacion_cobertura, sedimentacion_directa, cualquier_causa';

CREATE INDEX IF NOT EXISTS idx_catalog_category   ON solutions_catalog (category);
CREATE INDEX IF NOT EXISTS idx_catalog_active      ON solutions_catalog (is_active);
CREATE INDEX IF NOT EXISTS idx_catalog_zone_classes
    ON solutions_catalog USING gin (applicable_zone_classes);
CREATE INDEX IF NOT EXISTS idx_catalog_causes
    ON solutions_catalog USING gin (applicable_causes);

-- Trigger para updated_at
CREATE OR REPLACE FUNCTION catalog_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
CREATE TRIGGER trg_catalog_updated_at
    BEFORE UPDATE ON solutions_catalog
    FOR EACH ROW EXECUTE FUNCTION catalog_updated_at();

-- ─────────────────────────────────────────────────────────────────────────────
-- FICHAS DE DECISIÓN (RF-20, sección 8)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS decision_sheets (
    sheet_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subbasin_id      INTEGER REFERENCES swat_subbasins(subbasin_id) ON DELETE SET NULL,
    subbasin_name    TEXT,

    -- Capa 1: Diagnóstico (Modelo B)
    zone_class       INTEGER NOT NULL CHECK (zone_class BETWEEN 1 AND 4),
    zone_label       TEXT    NOT NULL,  -- 'Leve','Moderada','Severa','Crítica'
    dominant_cause   TEXT    NOT NULL,
    ise_value        NUMERIC(5,4) NOT NULL CHECK (ise_value BETWEEN 0 AND 1),

    -- Versiones de modelos y catálogo usados (trazabilidad)
    model_b_version  TEXT,
    catalog_hash     TEXT,

    -- Capa 2: Alternativas (JSON array con scores)
    recommendations  JSONB   NOT NULL DEFAULT '[]',

    -- Capa 3: Recomendación contextual (top-1 con justificación)
    top_recommendation_code TEXT,
    top_recommendation_rationale TEXT,

    -- RN-19
    validation_sello TEXT NOT NULL
        DEFAULT 'alternativa potencial sujeta a evaluación técnica',

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE decision_sheets IS
    'Fichas de Decisión generadas por el motor de recomendación (RF-20).
     Contienen 3 capas: diagnóstico, alternativas y recomendación contextual.
     Cada ficha lleva timestamp y versiones de modelos usados.';

CREATE INDEX IF NOT EXISTS idx_sheets_subbasin  ON decision_sheets (subbasin_id);
CREATE INDEX IF NOT EXISTS idx_sheets_zone      ON decision_sheets (zone_class);
CREATE INDEX IF NOT EXISTS idx_sheets_created   ON decision_sheets (created_at DESC);

-- ─────────────────────────────────────────────────────────────────────────────
-- INTERVENCIONES EJECUTADAS (RF-22, RF-23, Escenario D)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS executed_interventions (
    intervention_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    solution_id       UUID REFERENCES solutions_catalog(solution_id) ON DELETE RESTRICT,
    subbasin_id       INTEGER REFERENCES swat_subbasins(subbasin_id) ON DELETE SET NULL,
    sheet_id          UUID REFERENCES decision_sheets(sheet_id)      ON DELETE SET NULL,

    -- Temporal
    planned_start  DATE NOT NULL,
    planned_end    DATE,
    actual_start   DATE,
    actual_end     DATE,

    -- Estado
    status VARCHAR(20) NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned', 'in_progress', 'completed', 'cancelled')),

    -- Métricas de campo (RF-23)
    area_ha             NUMERIC(10,2),
    cost_actual_usd     NUMERIC(12,2),
    sed_reduction_pct   NUMERIC(5,2),  -- % reducción observada post-intervención
    notes               TEXT,
    responsible_entity  TEXT,          -- AUTODEMA, ANA, CRHC, etc.

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE executed_interventions IS
    'Registro de intervenciones ejecutadas en campo (RF-22, RF-23).
     Permite comparar proyección del modelo con reducción real observada.';

CREATE INDEX IF NOT EXISTS idx_interventions_solution ON executed_interventions (solution_id);
CREATE INDEX IF NOT EXISTS idx_interventions_subbasin ON executed_interventions (subbasin_id);
CREATE INDEX IF NOT EXISTS idx_interventions_status   ON executed_interventions (status);

CREATE OR REPLACE FUNCTION interventions_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
CREATE TRIGGER trg_interventions_updated_at
    BEFORE UPDATE ON executed_interventions
    FOR EACH ROW EXECUTE FUNCTION interventions_updated_at();
