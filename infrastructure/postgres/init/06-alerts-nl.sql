-- SedAlert-AB · Sprint 8 — Tabla de alertas (RN-05) + consultas NL
-- RN-05: toda alerta AMARILLO/ROJO queda registrada con: timestamp, sensor,
--        valor medido, umbral superado, canal de notificación y estado.

-- ─────────────────────────────────────────────────────────────────────────────
-- TABLA ALERTS (RN-05)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS alerts (
    alert_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Origen (RN-05: sensor + valor + umbral)
    sensor_id        TEXT        NOT NULL,
    sensor_type      TEXT        NOT NULL,
    location         TEXT        NOT NULL,
    measured_value   NUMERIC(12,4) NOT NULL,
    unit             TEXT        NOT NULL,
    threshold_value  NUMERIC(12,4) NOT NULL,
    alert_level      VARCHAR(10) NOT NULL CHECK (alert_level IN ('AMARILLO','ROJO')),

    -- Origen de la lectura que la disparó
    reading_time     TIMESTAMPTZ NOT NULL,

    -- Notificaciones enviadas (RN-05)
    ntfy_sent        BOOLEAN     NOT NULL DEFAULT FALSE,
    ntfy_sent_at     TIMESTAMPTZ,
    email_sent       BOOLEAN     NOT NULL DEFAULT FALSE,
    email_sent_at    TIMESTAMPTZ,
    notification_error TEXT,

    -- Reconocimiento (RN-05: queda abierta hasta que AUTODEMA la atiende)
    acknowledged     BOOLEAN     NOT NULL DEFAULT FALSE,
    acknowledged_at  TIMESTAMPTZ,
    acknowledged_by  TEXT,
    resolution_notes TEXT,

    -- Metadatos del motor que generó la alerta
    triggered_by     TEXT        NOT NULL DEFAULT 'alert-engine',
    extra_data       JSONB,

    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE alerts IS
    'Registro de alertas AMARILLO/ROJO (RN-05). Cada alerta incluye sensor,
     valor medido, umbral superado, canales notificados y estado de reconocimiento.
     Las alertas ROJO requieren notificación a AUTODEMA y ANA (RN-02/RN-03).';

CREATE INDEX IF NOT EXISTS idx_alerts_level      ON alerts (alert_level);
CREATE INDEX IF NOT EXISTS idx_alerts_sensor     ON alerts (sensor_id, reading_time DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_created    ON alerts (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_unacked
    ON alerts (created_at DESC)
    WHERE acknowledged = FALSE;

-- ─────────────────────────────────────────────────────────────────────────────
-- TABLA NL_QUERIES — historial de consultas en lenguaje natural (§7.4, RF-15)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS nl_queries (
    query_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question      TEXT        NOT NULL,
    intent        TEXT        NOT NULL,  -- forecast/classify/recommend/status/history
    entities      JSONB,                 -- subcuenca, horizonte, sensor, etc.
    answer        TEXT        NOT NULL,
    data_snapshot JSONB,                 -- datos crudos usados para responder
    confidence    NUMERIC(4,3),          -- confianza del parser de intención
    response_ms   INTEGER,               -- tiempo de respuesta en ms
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE nl_queries IS
    'Historial de consultas en lenguaje natural (RF-15, §7.4). Permite auditar
     qué preguntas se hacen y qué respuestas genera el sistema.';

CREATE INDEX IF NOT EXISTS idx_nl_created  ON nl_queries (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_nl_intent   ON nl_queries (intent);
