#!/usr/bin/env bash
# SedAlert-AB · Cargar catálogo semilla de soluciones (sección 8.3 Documento Técnico v4)
#
# Categorías: preventiva, retencion, conduccion, operativa, regulatoria
# PROHIBIDO: compuerta de flushing (RN-14) — está excluida por restricción DB
# RF-21: el catálogo vive en la DB, nunca hardcoded en Python
#
# Uso: ./scripts/seed-catalog.sh [--dsn DSN]
# Default DSN: postgresql://sedalert:sedalert@localhost:5432/sedalert_db

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

CONFIG_FILE="${SCRIPT_DIR}/../.env"
if [[ -f "$CONFIG_FILE" ]]; then
    set -a; source "$CONFIG_FILE"; set +a
fi

POSTGRES_USER="${POSTGRES_USER:-sedalert}"
POSTGRES_DB="${POSTGRES_DB:-sedalert_db}"

PSQL_CMD="docker compose -f $PROJECT_DIR/docker-compose.yml exec -T postgres \
  psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1"

echo "====================================================="
echo " SedAlert-AB · Seed catálogo de soluciones (§8.3)"
echo " DB: $POSTGRES_DB (via docker compose exec)"
echo "====================================================="

$PSQL_CMD <<'ENDSQL'

-- Insertar catálogo semilla (ON CONFLICT DO NOTHING → idempotente)
INSERT INTO solutions_catalog (
    code, name, category, subcategory, description,
    applicable_zone_classes, applicable_causes,
    effectiveness_score, feasibility_score,
    cost_level, cost_usd_km2, implementation_months, permanence_years,
    cobenefits, source_ref
) VALUES

-- ══════════════════════════════════════════════════
-- PREVENTIVAS — reducir erosión en origen
-- ══════════════════════════════════════════════════
(
    'PREV-001',
    'Reforestación con especies nativas altoandinas (ichu, queñoa, tola)',
    'preventiva', 'revegetación',
    'Revegetación con gramíneas y arbustos nativos de la puna (Festuca, Poa, Polylepis).
     Aumenta cobertura vegetal, reduce impacto de la gota de lluvia y mejora infiltración.
     Prioritaria en áreas con NDVI < 0.20 (pajonal degradado).',
    '{1,2,3,4}',
    '{"degradacion_cobertura","erosion_laminar","cualquier_causa"}',
    0.80, 0.75, 'bajo', 1200.00, 12, 20,
    '{"biodiversidad","regulacion_hidrica","carbono","MERESE"}',
    'CRHC Quilca-Chili 2021; MINAM Guía de Revegetación Altoandina'
),
(
    'PREV-002',
    'Control de carga ganadera y rotación de pastizales',
    'preventiva', 'manejo_pastoril',
    'Establecimiento de carga animal sostenible (Unidades Animal/ha/año) y cercos
     de exclusión temporal. Permite recuperación del pajonal degradado.
     Complementa PREV-001. Alta aceptación social si se diseña con comunidades.',
    '{1,2,3}',
    '{"degradacion_cobertura","erosion_laminar"}',
    0.65, 0.80, 'bajo', 600.00, 3, 15,
    '{"medios_de_vida","biodiversidad","MERESE"}',
    'SENAMHI-MINAM 2019; FAO Pastizales Altoandinos'
),
(
    'PREV-003',
    'Control de quemas y cortafuegos vegetales',
    'preventiva', 'manejo_fuego',
    'Establecimiento de franjas cortafuego (5-10 m) con especies resistentes y
     supresión de quemas no controladas. Crítico durante temporada seca (mayo-octubre).
     Requiere coordinación con comunidades y autoridades locales.',
    '{1,2,3,4}',
    '{"degradacion_cobertura","erosion_laminar"}',
    0.60, 0.65, 'bajo', 400.00, 2, 5,
    '{"biodiversidad","calidad_aire"}',
    'SERFOR 2020; CRHC Quilca-Chili'
),

-- ══════════════════════════════════════════════════
-- RETENCIÓN — capturar sedimentos en tránsito
-- ══════════════════════════════════════════════════
(
    'RET-001',
    'Check-dams de gavión en quebradas activas',
    'retencion', 'estructura_transversal',
    'Presas transversales de gaviones metálicos rellenos con piedra local.
     Interceptan sedimentos en quebradas de pendiente alta (>15%).
     Efectivas para erosión en cárcavas y remociones en masa.
     Vida útil 10-20 años con mantenimiento. Altura máx. recomendada: 1.5-2.0 m.',
    '{3,4}',
    '{"carcavamiento","remocion_masa","sedimentacion_directa"}',
    0.85, 0.70, 'medio', 8000.00, 6, 15,
    '{"control_avenidas","recarga_acuiferos"}',
    'FAO Manual de Obras de Bioingeniería; AUTODEMA'
),
(
    'RET-002',
    'Zanjas de infiltración en contorno (zanja-bordo)',
    'retencion', 'obra_menor',
    'Zanjas horizontales de 0.3×0.3 m cada 5-15 m de desnivel, excavadas en
     curvas de nivel. Retienen agua y sedimentos, aumentan infiltración y recargan
     la napa freática. Muy efectivas en suelos arenosos/limosos de la puna.',
    '{1,2,3}',
    '{"erosion_laminar","degradacion_cobertura","escorrentia_superficial"}',
    0.70, 0.85, 'bajo', 2500.00, 3, 10,
    '{"recarga_acuiferos","regulacion_hidrica","biodiversidad"}',
    'GIZ-MINAM 2018; Buenas Prácticas de Conservación de Suelos'
),
(
    'RET-003',
    'Trampas de sedimentos en canales de entrada al embalse',
    'retencion', 'estructura_hidraulica',
    'Ampliaciones de sección o basins de decantación aguas arriba de la bocatoma
     de Aguada Blanca. Retienen la carga en suspensión antes de ingresar al embalse.
     Requieren dragado periódico (operativa complementaria OPER-001).',
    '{3,4}',
    '{"sedimentacion_directa","escorrentia_superficial"}',
    0.75, 0.55, 'alto', 25000.00, 18, 25,
    '{"calidad_agua","vida_util_embalse"}',
    'ICOLD 2011; AUTODEMA Plan Operativo 2022'
),

-- ══════════════════════════════════════════════════
-- CONDUCCIÓN — encauzar flujos erosivos
-- ══════════════════════════════════════════════════
(
    'COND-001',
    'Terrazas de formación lenta en laderas cultivadas',
    'conduccion', 'obra_suelo',
    'Construcción progresiva de bancales agrícolas siguiendo curvas de nivel.
     Reduce longitud de pendiente (Factor L de RUSLE), aumenta infiltración.
     Solo aplicable en áreas con actividad agrícola activa. Involucra a agricultores.',
    '{1,2,3}',
    '{"erosion_laminar","escorrentia_superficial"}',
    0.75, 0.60, 'medio', 5000.00, 12, 30,
    '{"seguridad_alimentaria","productividad_agricola","recarga_acuiferos"}',
    'FAO Terraceo; AGRORURAL Perú'
),
(
    'COND-002',
    'Canales de drenaje con disipadores de energía',
    'conduccion', 'drenaje',
    'Red de canales interceptores en cabecera de cárcavas para capturar
     escorrentía concentrada. Incluye disipadores (caídas escalonadas) para
     reducir velocidad y erosión. Complementa RET-001.',
    '{2,3,4}',
    '{"carcavamiento","remocion_masa","escorrentia_superficial"}',
    0.70, 0.65, 'medio', 6000.00, 9, 20,
    '{"control_avenidas","proteccion_infraestructura"}',
    'MINAGRI 2019; Manual de Obras de Drenaje'
),

-- ══════════════════════════════════════════════════
-- OPERATIVAS — manejo del sistema existente
-- ══════════════════════════════════════════════════
(
    'OPER-001',
    'Dragado y extracción mecánica de sedimentos del embalse',
    'operativa', 'mantenimiento_embalse',
    'Extracción mecánica de sedimentos acumulados en el fondo del embalse
     mediante dragas hidráulicas o excavadoras anfibias. Recupera capacidad
     de almacenamiento. Costoso pero necesario a largo plazo.
     NO usa compuerta de flushing (inoperativa desde ~1989, RN-14).',
    '{3,4}',
    '{"sedimentacion_directa","cualquier_causa"}',
    0.90, 0.45, 'alto', 50000.00, 24, 10,
    '{"capacidad_embalse","calidad_agua","energia_hidraulica"}',
    'AUTODEMA; ICOLD Comité Sedimentación; EGASA Plan Operativo'
),
(
    'OPER-002',
    'Ampliación red de monitoreo de turbidez y sedimentos',
    'operativa', 'monitoreo',
    'Instalación de sensores adicionales de turbidez, nivel y caudal en puntos
     críticos aguas arriba de la bocatoma. Complementa el sistema IoT existente
     de SedAlert-AB. Mejora lead time de alertas y calibración de Modelo A.',
    '{1,2,3,4}',
    '{"cualquier_causa"}',
    0.50, 0.90, 'bajo', 1500.00, 3, 7,
    '{"informacion","alerta_temprana","calibracion_modelos"}',
    'SedAlert-AB Sistema IoT; SENAMHI Red Hidrometeorológica'
),

-- ══════════════════════════════════════════════════
-- REGULATORIAS — marcos normativos y mecanismos
-- ══════════════════════════════════════════════════
(
    'REG-001',
    'MERESE — Mecanismo de Retribución por Servicios Ecosistémicos hídricos',
    'regulatoria', 'financiamiento',
    'Implementación de esquemas MERESE (Ley 30215) para financiar conservación
     de bofedales y pajonal en cabecera de cuenca. Los usuarios aguas abajo
     (SEDAPAR, EGASA) retribuyen a comunidades conservadoras.
     Marco: MINAM-ANA, CRHC Quilca-Chili.',
    '{1,2}',
    '{"degradacion_cobertura","cualquier_causa"}',
    0.60, 0.55, 'bajo', 800.00, 18, 20,
    '{"gobernanza","medios_de_vida","biodiversidad","carbono","MERESE"}',
    'Ley N° 30215 MERESE; MINAM 2016; CRHC Quilca-Chili Plan de Gestión'
),
(
    'REG-002',
    'Plan de manejo de cuenca — CRHC Quilca-Chili',
    'regulatoria', 'planificacion',
    'Elaboración o actualización del Plan de Gestión de Recursos Hídricos de
     la cuenca Quilca-Chili con énfasis en sedimentación del embalse Aguada Blanca.
     Vincula a AUTODEMA, SEDAPAR, EGASA, ANA/AAA, INGEMMET y comunidades.
     Genera marco legal para implementar PREV-001 a REG-001.',
    '{1,2,3,4}',
    '{"cualquier_causa"}',
    0.50, 0.50, 'bajo', 300.00, 24, 10,
    '{"gobernanza","planificacion","coordinacion_institucional"}',
    'ANA Política Nacional de RRHH; CRHC Quilca-Chili; DS 001-2010-AG'
)

ON CONFLICT (code) DO NOTHING;

-- Verificar que la compuerta de flushing NO quedó en el catálogo
DO $$
DECLARE flushing_count INT;
BEGIN
    SELECT COUNT(*) INTO flushing_count
    FROM solutions_catalog
    WHERE name ILIKE '%flushing%' OR name ILIKE '%compuerta%' OR requires_flushing_gate = TRUE;

    IF flushing_count > 0 THEN
        RAISE EXCEPTION 'ERROR RN-14: La compuerta de flushing no puede estar en el catálogo';
    END IF;
    RAISE NOTICE 'RN-14 verificado: 0 soluciones con compuerta de flushing en el catálogo';
END;
$$;

SELECT
    category,
    COUNT(*) AS total,
    ROUND(AVG(effectiveness_score)::NUMERIC, 2) AS eff_media,
    ROUND(AVG(feasibility_score)::NUMERIC, 2) AS feas_media
FROM solutions_catalog
WHERE is_active = TRUE
GROUP BY category
ORDER BY category;

ENDSQL

echo ""
echo "✓ Catálogo semilla cargado exitosamente."
echo "  Ver soluciones: SELECT code, name, category FROM solutions_catalog ORDER BY category, code;"
echo "  Dashboard: pestaña Recomendaciones → Catálogo"
