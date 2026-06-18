-- SedAlert-AB · Sprint 1 · Schema TimescaleDB para series temporales IoT
-- Se ejecuta automáticamente al inicializar el contenedor.

CREATE TABLE IF NOT EXISTS sensor_readings (
    time        TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    sensor_id   TEXT             NOT NULL,
    sensor_type TEXT             NOT NULL,  -- 'turbidity' | 'water_level' | 'precipitation'
    location    TEXT             NOT NULL,
    value       DOUBLE PRECISION NOT NULL,
    unit        TEXT             NOT NULL,
    is_anomaly  BOOLEAN          NOT NULL DEFAULT FALSE,  -- RN-15
    source      TEXT             NOT NULL DEFAULT 'iot-simulator'
);

-- Hypertable de TimescaleDB: partición automática por tiempo
SELECT create_hypertable('sensor_readings', 'time', if_not_exists => TRUE);

-- Índices para los patrones de consulta principales
CREATE INDEX IF NOT EXISTS idx_readings_sensor_time
    ON sensor_readings (sensor_id, time DESC);

CREATE INDEX IF NOT EXISTS idx_readings_type_time
    ON sensor_readings (sensor_type, time DESC);

CREATE INDEX IF NOT EXISTS idx_readings_location_time
    ON sensor_readings (location, time DESC);

-- Retención automática: 90 días
SELECT add_retention_policy('sensor_readings', INTERVAL '90 days', if_not_exists => TRUE);
