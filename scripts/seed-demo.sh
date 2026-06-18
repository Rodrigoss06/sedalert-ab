#!/usr/bin/env bash
# SedAlert-AB · seed-demo.sh
# Precarga datos realistas para el pitch del Aquathón 2026.
#
# Inserta:
#   1. 6 meses de histórico de turbidez, nivel de agua y precipitación
#   2. 3 Fichas de Decisión para zonas Moderada / Severa / Crítica
#   3. 1 intervención ejecutada con medición de efectividad (Escenario D)
#   4. 2 alertas ROJO + 3 AMARILLO para poblar la tabla alerts
#
# Uso:
#   ./scripts/seed-demo.sh
#   ./scripts/seed-demo.sh --reset   # borra datos previos antes de insertar

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

RESET=false
for arg in "$@"; do
  [[ "$arg" == "--reset" ]] && RESET=true
done

# Cargar variables de entorno del proyecto
if [[ -f "$PROJECT_DIR/.env" ]]; then
  # shellcheck disable=SC1091
  set -a; source "$PROJECT_DIR/.env"; set +a
fi

POSTGRES_USER="${POSTGRES_USER:-sedalert}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-sedalert}"
POSTGRES_DB="${POSTGRES_DB:-sedalert_db}"

PSQL_CMD="docker compose -f $PROJECT_DIR/docker-compose.yml exec -T postgres \
  psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1"

log() { echo "[seed-demo] $*"; }

# ─────────────────────────────────────────────────────────────────────────────
# 0. Verificar que PostgreSQL está disponible
# ─────────────────────────────────────────────────────────────────────────────
log "Verificando conexión a PostgreSQL…"
if ! $PSQL_CMD -c "SELECT 1" > /dev/null 2>&1; then
  echo "ERROR: No se puede conectar a PostgreSQL. ¿Está el stack levantado?"
  echo "       Ejecutar: docker compose up -d postgres"
  exit 1
fi
log "PostgreSQL OK"

# ─────────────────────────────────────────────────────────────────────────────
# 1. Opcional: reset de datos de demo (conserva schema y catálogo)
# ─────────────────────────────────────────────────────────────────────────────
if [[ "$RESET" == "true" ]]; then
  log "Reset: borrando datos de demo (sensor_readings, alerts, decision_sheets, executed_interventions, scenario_events)…"
  $PSQL_CMD <<'SQL'
    DELETE FROM sensor_readings WHERE source IN ('seed-demo','iot-simulator-demo');
    DELETE FROM alerts WHERE triggered_by = 'seed-demo';
    DELETE FROM scenario_events WHERE triggered_by = 'seed-demo';
    DELETE FROM executed_interventions WHERE notes ILIKE '%demo%';
    DELETE FROM decision_sheets WHERE trigger_data->>'seed' = 'demo';
SQL
  log "Reset completado."
fi

# ─────────────────────────────────────────────────────────────────────────────
# 2. Histórico 6 meses — turbidez, nivel de agua, precipitación
#    Genera una lectura cada 15 min × 6 meses ≈ 17,280 filas por sensor
#    Con patrón estacional y 2 eventos ROJO simulados
# ─────────────────────────────────────────────────────────────────────────────
log "Insertando histórico de 6 meses de lecturas IoT…"
$PSQL_CMD << 'SQL'
DO $$
DECLARE
  t TIMESTAMPTZ := NOW() - INTERVAL '180 days';
  v_turb NUMERIC;
  v_level NUMERIC;
  v_precip NUMERIC;
  day_of_year INT;
  month_no INT;
  hour_no INT;
  noise NUMERIC;
BEGIN
  WHILE t < NOW() LOOP
    day_of_year := EXTRACT(DOY FROM t)::INT;
    month_no    := EXTRACT(MONTH FROM t)::INT;
    hour_no     := EXTRACT(HOUR FROM t)::INT;
    noise       := (RANDOM() - 0.5) * 20;

    -- Turbidez: base estacional + hora del día + ruido
    -- Época húmeda (Nov-Abr): base 80-120 NTU; seca (May-Oct): base 30-60 NTU
    IF month_no IN (11, 12, 1, 2, 3, 4) THEN
      v_turb := 90 + SIN(day_of_year * 0.05) * 30 + COS(hour_no * 0.26) * 15 + noise;
    ELSE
      v_turb := 40 + SIN(day_of_year * 0.08) * 15 + COS(hour_no * 0.26) * 8 + noise;
    END IF;

    -- Dos eventos ROJO simulados: hace 45 días y hace 15 días (10h cada uno)
    IF t BETWEEN (NOW() - INTERVAL '45 days') AND (NOW() - INTERVAL '44 days 14 hours') THEN
      v_turb := 210 + RANDOM() * 40; -- Evento ROJO 1
    END IF;
    IF t BETWEEN (NOW() - INTERVAL '15 days') AND (NOW() - INTERVAL '14 days 18 hours') THEN
      v_turb := 230 + RANDOM() * 50; -- Evento ROJO 2
    END IF;

    v_turb := GREATEST(5, v_turb);

    -- Nivel de agua (m): correlacionado con turbidez
    v_level := 1.5 + (v_turb / 200) * 3.0 + (RANDOM() - 0.5) * 0.4;
    v_level := LEAST(6.0, GREATEST(0.5, v_level));

    -- Precipitación (mm/h): estacional
    IF month_no IN (1, 2, 3, 12) THEN
      v_precip := GREATEST(0, (RANDOM() - 0.3) * 25 + SIN(hour_no * 0.4) * 5);
    ELSIF month_no IN (11, 4) THEN
      v_precip := GREATEST(0, (RANDOM() - 0.5) * 15);
    ELSE
      v_precip := GREATEST(0, (RANDOM() - 0.8) * 8);
    END IF;

    -- Turbidez bocatoma
    INSERT INTO sensor_readings (time, sensor_id, sensor_type, location, value, unit, is_anomaly, source)
    VALUES (t, 'turb_bocatoma_001', 'turbidity', 'bocatoma_aguada_blanca',
            ROUND(v_turb::NUMERIC, 2), 'NTU', v_turb > 200, 'seed-demo')
    ON CONFLICT DO NOTHING;

    -- Nivel de agua bocatoma
    INSERT INTO sensor_readings (time, sensor_id, sensor_type, location, value, unit, is_anomaly, source)
    VALUES (t, 'level_bocatoma_001', 'water_level', 'bocatoma_aguada_blanca',
            ROUND(v_level::NUMERIC, 3), 'm', v_level > 4.5, 'seed-demo')
    ON CONFLICT DO NOTHING;

    -- Precipitación cuenca alta
    INSERT INTO sensor_readings (time, sensor_id, sensor_type, location, value, unit, is_anomaly, source)
    VALUES (t, 'precip_cuenca_001', 'precipitation', 'cuenca_alta_sumbay',
            ROUND(v_precip::NUMERIC, 2), 'mm/h', v_precip > 30, 'seed-demo')
    ON CONFLICT DO NOTHING;

    t := t + INTERVAL '15 minutes';
  END LOOP;
END $$;
SQL
log "Histórico insertado."

# ─────────────────────────────────────────────────────────────────────────────
# 3. Fichas de Decisión para 3 zonas
# ─────────────────────────────────────────────────────────────────────────────
log "Insertando Fichas de Decisión demo…"
$PSQL_CMD << 'SQL'
INSERT INTO decision_sheets (
  subbasin_id, subbasin_name, zone_class, zone_label,
  dominant_cause, ise_value, model_b_version, catalog_hash,
  recommendations, top_recommendation_code, top_recommendation_rationale,
  validation_sello, trigger_scenario, trigger_data
)
VALUES
  (
    1, 'Sumbay Alta', 2, 'Moderada',
    'degradacion_cobertura', 0.45, 'v1.0-demo', 'demo-hash-001',
    '[{"rank":1,"code":"PREV-001","name":"Revegetación con especies nativas","composite_score":0.793},
      {"rank":2,"code":"PREV-002","name":"Barreras vivas y zanjas de infiltración","composite_score":0.721}]'::jsonb,
    'PREV-001',
    '"Revegetación con especies nativas" es la alternativa mejor posicionada (score=0.793). alternativa potencial sujeta a evaluación técnica.',
    'alternativa potencial sujeta a evaluación técnica',
    'A',
    '{"seed":"demo","ndvi_before":0.42,"ndvi_after":0.21,"delta":0.21}'::jsonb
  ),
  (
    3, 'Imata Oeste', 3, 'Severa',
    'carcavamiento', 0.68, 'v1.0-demo', 'demo-hash-001',
    '[{"rank":1,"code":"RET-001","name":"Check-dams de piedra seca","composite_score":0.810},
      {"rank":2,"code":"RET-002","name":"Gaviones y umbral de retención","composite_score":0.762},
      {"rank":3,"code":"PREV-001","name":"Revegetación con especies nativas","composite_score":0.720}]'::jsonb,
    'RET-001',
    '"Check-dams de piedra seca" es la alternativa mejor posicionada (score=0.810). alternativa potencial sujeta a evaluación técnica.',
    'alternativa potencial sujeta a evaluación técnica',
    'B',
    '{"seed":"demo","channel_velocity_ms":2.1,"threshold":1.5}'::jsonb
  ),
  (
    5, 'Bocatoma / Aguada Blanca', 4, 'Crítica',
    'sedimentacion_directa', 0.87, 'v1.0-demo', 'demo-hash-001',
    '[{"rank":1,"code":"RET-001","name":"Check-dams de piedra seca","composite_score":0.810},
      {"rank":2,"code":"RET-002","name":"Gaviones y umbral de retención","composite_score":0.762},
      {"rank":3,"code":"OPER-001","name":"Monitoreo intensivo y operación adaptativa","composite_score":0.750},
      {"rank":4,"code":"REG-001","name":"Pagos MERESE / esquema de compensación","composite_score":0.720}]'::jsonb,
    'RET-001',
    '"Check-dams de piedra seca" es la alternativa mejor posicionada para zona Crítica (score=0.810). alternativa potencial sujeta a evaluación técnica.',
    'alternativa potencial sujeta a evaluación técnica',
    'C',
    '{"seed":"demo","forecast_7d_tha":0.038,"threshold":0.02740}'::jsonb
  )
ON CONFLICT DO NOTHING;
SQL
log "Fichas de Decisión insertadas."

# ─────────────────────────────────────────────────────────────────────────────
# 4. Intervención ejecutada con medición de efectividad (Escenario D)
# ─────────────────────────────────────────────────────────────────────────────
log "Insertando intervención ejecutada con efectividad medida (Escenario D demo)…"
$PSQL_CMD << 'SQL'
DO $$
DECLARE
  int_id UUID;
  sheet_id_val UUID;
  solution_id_val UUID;
BEGIN
  SELECT sheet_id INTO sheet_id_val
  FROM decision_sheets WHERE subbasin_id = 3 AND zone_class = 3 LIMIT 1;

  SELECT solution_id INTO solution_id_val
  FROM solutions_catalog WHERE code = 'RET-001' LIMIT 1;

  IF solution_id_val IS NULL THEN
    RAISE NOTICE 'RET-001 no está en el catálogo aún, omitiendo seed de intervención.';
    RETURN;
  END IF;

  INSERT INTO executed_interventions (
    subbasin_id, solution_id, sheet_id,
    planned_start, actual_start, status, notes,
    baseline_sed_tha, post_sed_tha, effectiveness_measured_at
  )
  VALUES (
    3, solution_id_val, sheet_id_val,
    (NOW() - INTERVAL '90 days')::DATE,
    (NOW() - INTERVAL '88 days')::DATE,
    'completed',
    'Check-dams de gavión en quebrada principal de Imata Oeste. Demo pitch Aquathón 2026.',
    52.4, 28.7, NOW() - INTERVAL '30 days'
  )
  RETURNING intervention_id INTO int_id;

  RAISE NOTICE 'Intervención insertada: %', int_id;
END $$;
SQL
log "Intervención insertada."

# ─────────────────────────────────────────────────────────────────────────────
# 5. Alertas de demostración (ROJO + AMARILLO)
# ─────────────────────────────────────────────────────────────────────────────
log "Insertando alertas de demostración…"
$PSQL_CMD << 'SQL'
INSERT INTO alerts (
  sensor_id, sensor_type, location, measured_value, unit,
  threshold_value, alert_level, reading_time,
  ntfy_sent, ntfy_sent_at, email_sent, email_sent_at,
  acknowledged, acknowledged_at, acknowledged_by,
  triggered_by
)
VALUES
  -- ROJO hace 45 días (reconocida)
  ('turb_bocatoma_001', 'turbidity', 'bocatoma_aguada_blanca',
   237.5, 'NTU', 200.0, 'ROJO',
   NOW() - INTERVAL '45 days 14 hours',
   TRUE, NOW() - INTERVAL '45 days 14 hours',
   TRUE, NOW() - INTERVAL '45 days 14 hours',
   TRUE, NOW() - INTERVAL '45 days 10 hours', 'Operador AUTODEMA (demo)',
   'seed-demo'),
  -- ROJO hace 15 días (sin reconocer)
  ('turb_bocatoma_001', 'turbidity', 'bocatoma_aguada_blanca',
   251.3, 'NTU', 200.0, 'ROJO',
   NOW() - INTERVAL '15 days 16 hours',
   TRUE, NOW() - INTERVAL '15 days 16 hours',
   TRUE, NOW() - INTERVAL '15 days 16 hours',
   FALSE, NULL, NULL,
   'seed-demo'),
  -- AMARILLO hace 10 días
  ('turb_bocatoma_001', 'turbidity', 'bocatoma_aguada_blanca',
   148.2, 'NTU', 100.0, 'AMARILLO',
   NOW() - INTERVAL '10 days 8 hours',
   TRUE, NOW() - INTERVAL '10 days 8 hours',
   TRUE, NOW() - INTERVAL '10 days 8 hours',
   TRUE, NOW() - INTERVAL '9 days 22 hours', 'Operador AUTODEMA (demo)',
   'seed-demo'),
  -- AMARILLO hace 5 días
  ('turb_sumbay_001', 'turbidity', 'sumbay_upstream',
   121.7, 'NTU', 100.0, 'AMARILLO',
   NOW() - INTERVAL '5 days 3 hours',
   TRUE, NOW() - INTERVAL '5 days 3 hours',
   FALSE, NULL,
   FALSE, NULL, NULL,
   'seed-demo'),
  -- AMARILLO hace 1 día
  ('turb_bocatoma_001', 'turbidity', 'bocatoma_aguada_blanca',
   135.4, 'NTU', 100.0, 'AMARILLO',
   NOW() - INTERVAL '1 day 6 hours',
   TRUE, NOW() - INTERVAL '1 day 6 hours',
   TRUE, NOW() - INTERVAL '1 day 6 hours',
   FALSE, NULL, NULL,
   'seed-demo')
ON CONFLICT DO NOTHING;
SQL
log "Alertas insertadas."

# ─────────────────────────────────────────────────────────────────────────────
# 6. Verificación final
# ─────────────────────────────────────────────────────────────────────────────
log ""
log "=== Resumen de datos cargados ==="
$PSQL_CMD << 'SQL'
SELECT 'sensor_readings' AS tabla, COUNT(*) AS filas FROM sensor_readings
UNION ALL
SELECT 'alerts',          COUNT(*) FROM alerts
UNION ALL
SELECT 'decision_sheets', COUNT(*) FROM decision_sheets
UNION ALL
SELECT 'executed_interventions', COUNT(*) FROM executed_interventions;
SQL

log ""
log "✅ seed-demo.sh completado. El dashboard debería mostrar:"
log "   · Tab Operativo: lecturas en tiempo real (IoT simulator)"
log "   · Tab Alertas: 2 ROJO + 3 AMARILLO en el historial"
log "   · Tab Recomendaciones: 3 zonas con Fichas de Decisión"
log "   · Tab Estratégico: KPIs Nivel 2 calculados"
log "   · Grafana: turbidez time-series con eventos ROJO marcados"
log ""
log "Para el pitch:"
log "   1. Mostrar Tab Estratégico → 9 KPIs con sus fórmulas"
log "   2. Mostrar Tab Calendario ENSO → proyección 2027-28"
log "   3. Mostrar Tab Alertas → alerta ROJO sin reconocer"
log "   4. Mostrar Tab Recomendaciones → Ficha Zona Crítica + Horizontes"
log "   5. Abrir Grafana → turbidez time-series con picos ROJO"
