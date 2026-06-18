"""Motor de Recomendación · Algoritmo de scoring y ordenamiento (sección 8.4).

El motor es DETERMINISTA por reglas — no es ML.

Pasos (sección 8.4):
  1. Filtrar por aplicabilidad: zone_class ∈ applicable_zone_classes
                                 dominant_cause ∈ applicable_causes
                                 (o 'cualquier_causa' en applicable_causes)
  2. Calcular score compuesto (RN-11 multi-criterio):
       score = 0.40×effectiveness + 0.35×feasibility + 0.25×(1−costo_norm)
  3. Ordenar: score DESC, en empate costo ASC (RN-12 desempate por costo menor)
  4. Agregar sello RN-19 a cada ítem devuelto

RN-06: sin zone_class válido de Modelo B → no hay recomendaciones.
RN-14: el catálogo tiene CHECK requires_flushing_gate = FALSE, pero
       esta capa también verifica por seguridad.
"""

from __future__ import annotations

from typing import Any

# Pesos del scoring (sección 8.4)
WEIGHTS = {
    "effectiveness": 0.40,
    "feasibility": 0.35,
    "cost": 0.25,
}

# Conversión cost_level → score numérico (0–1, mayor = mejor = más barato)
COST_SCORE: dict[str, float] = {
    "bajo": 1.00,
    "medio": 0.50,
    "alto": 0.00,
}

# Orden de desempate por costo (RN-12): menor costo gana
COST_TIE_ORDER: dict[str, int] = {
    "bajo": 0,
    "medio": 1,
    "alto": 2,
}

# Sello obligatorio RN-19
_RN19_SELLO = "alternativa potencial sujeta a evaluación técnica"

VALID_ZONE_CLASSES = frozenset({1, 2, 3, 4})


def _is_applicable(solution: dict[str, Any], zone_class: int, dominant_cause: str) -> bool:
    """Filtra si una solución es aplicable para la zona y causa dadas."""
    if solution.get("requires_flushing_gate", False):
        return False  # RN-14: nunca recomendar compuerta de flushing
    if not solution.get("is_active", True):
        return False

    zone_classes = solution.get("applicable_zone_classes") or list(range(1, 5))
    if zone_class not in zone_classes:
        return False

    causes = solution.get("applicable_causes") or []
    if causes and "cualquier_causa" not in causes and dominant_cause not in causes:
        return False

    return True


def compute_score(solution: dict[str, Any]) -> float:
    """
    Score compuesto para una solución (sección 8.4, RN-11).
    Retorna valor en [0, 1].
    """
    effectiveness = float(solution.get("effectiveness_score", 0.5))
    feasibility = float(solution.get("feasibility_score", 0.5))
    cost_raw = solution.get("cost_level", "medio")
    cost_sc = COST_SCORE.get(cost_raw, 0.5)

    return (
        WEIGHTS["effectiveness"] * effectiveness
        + WEIGHTS["feasibility"] * feasibility
        + WEIGHTS["cost"] * cost_sc
    )


def rank_and_annotate(
    solutions: list[dict[str, Any]],
    zone_class: int,
    dominant_cause: str,
    top_n: int = 10,
) -> list[dict[str, Any]]:
    """
    Aplica filtrado, scoring y ordenamiento a la lista de soluciones.

    Garantías:
      - Sólo soluciones aplicables al zone_class y dominant_cause (RN-06)
      - Desempate por costo menor (RN-12)
      - Cada ítem lleva validation_sello (RN-19)
      - Ninguna solución con requires_flushing_gate=True (RN-14)

    Returns:
      Lista de soluciones anotadas con composite_score y rank.
    """
    if zone_class not in VALID_ZONE_CLASSES:
        raise ValueError(f"zone_class inválido: {zone_class}. Debe ser 1-4 (Modelo B requerido).")

    applicable = [s for s in solutions if _is_applicable(s, zone_class, dominant_cause)]

    for sol in applicable:
        sol["composite_score"] = round(compute_score(sol), 4)

    ranked = sorted(
        applicable,
        key=lambda s: (
            -s["composite_score"],
            COST_TIE_ORDER.get(s.get("cost_level", "medio"), 1),
        ),
    )

    annotated: list[dict[str, Any]] = []
    for rank, sol in enumerate(ranked[:top_n], start=1):
        item = {
            "rank": rank,
            "solution_id": str(sol.get("solution_id", "")),
            "code": sol.get("code"),
            "name": sol.get("name"),
            "category": sol.get("category"),
            "subcategory": sol.get("subcategory"),
            "description": sol.get("description"),
            "effectiveness_score": sol.get("effectiveness_score"),
            "feasibility_score": sol.get("feasibility_score"),
            "cost_level": sol.get("cost_level"),
            "cost_usd_km2": sol.get("cost_usd_km2"),
            "implementation_months": sol.get("implementation_months"),
            "permanence_years": sol.get("permanence_years"),
            "cobenefits": sol.get("cobenefits") or [],
            "source_ref": sol.get("source_ref"),
            "composite_score": sol["composite_score"],
            # RN-19: sello OBLIGATORIO en cada ítem
            "validation_sello": sol.get("validation_sello") or _RN19_SELLO,
        }
        annotated.append(item)

    return annotated


def explain_top(ranked: list[dict[str, Any]]) -> str:
    """
    Genera texto de justificación para la recomendación top-1 (Capa 3 Ficha de Decisión).
    """
    if not ranked:
        return "No hay alternativas aplicables para la zona y causa dominante indicadas."

    top = ranked[0]
    name = top.get("name", "sin nombre")
    score = top.get("composite_score", 0.0)
    eff = top.get("effectiveness_score", 0.0)
    feas = top.get("feasibility_score", 0.0)
    cost = top.get("cost_level", "—")
    months = top.get("implementation_months", "—")
    yrs = top.get("permanence_years", "—")

    return (
        f'"{name}" es la alternativa mejor posicionada con score={score:.3f} '
        f"(efectividad={eff:.0%}, factibilidad={feas:.0%}, costo={cost}). "
        f"Tiempo de implementación: {months} meses · Permanencia: {yrs} años. "
        f"{_RN19_SELLO}."
    )
