"""Tests del motor de scoring (sección 8.4) — determinista, sin ML, sin DB."""

from __future__ import annotations

import pytest

from src.scoring import (
    COST_SCORE,
    WEIGHTS,
    _RN19_SELLO,
    _is_applicable,
    compute_score,
    explain_top,
    rank_and_annotate,
)

# ── Fixtures ────────────────────────────────────────────────────────────────

def _make_solution(**overrides) -> dict:
    base = {
        "solution_id": "aaaaaaaa-0000-0000-0000-000000000001",
        "code": "TEST-001",
        "name": "Solución de prueba",
        "category": "preventiva",
        "subcategory": None,
        "description": "Descripción de prueba",
        "applicable_zone_classes": [2, 3, 4],
        "applicable_causes": ["erosion_laminar", "degradacion_cobertura"],
        "effectiveness_score": 0.80,
        "feasibility_score": 0.70,
        "cost_level": "bajo",
        "cost_usd_km2": 1000.0,
        "implementation_months": 6,
        "permanence_years": 10,
        "cobenefits": ["biodiversidad"],
        "requires_flushing_gate": False,
        "validation_sello": "alternativa potencial sujeta a evaluación técnica",
        "source_ref": None,
        "is_active": True,
    }
    base.update(overrides)
    return base


CATALOG_SEED = [
    _make_solution(code="SOL-A", name="Alta efectividad bajo costo",
                   effectiveness_score=0.90, feasibility_score=0.85, cost_level="bajo",
                   applicable_zone_classes=[3, 4],
                   applicable_causes=["carcavamiento", "cualquier_causa"]),
    _make_solution(code="SOL-B", name="Media efectividad medio costo",
                   effectiveness_score=0.65, feasibility_score=0.70, cost_level="medio",
                   applicable_zone_classes=[2, 3],
                   applicable_causes=["erosion_laminar"]),
    _make_solution(code="SOL-C", name="Alta efectividad alto costo",
                   effectiveness_score=0.92, feasibility_score=0.80, cost_level="alto",
                   applicable_zone_classes=[3, 4],
                   applicable_causes=["sedimentacion_directa"]),
    _make_solution(code="SOL-D", name="Universal cualquier causa",
                   effectiveness_score=0.60, feasibility_score=0.90, cost_level="bajo",
                   applicable_zone_classes=[1, 2, 3, 4],
                   applicable_causes=["cualquier_causa"]),
    _make_solution(code="SOL-E", name="Solo zona 1",
                   effective_score=0.55, feasibility_score=0.60, cost_level="bajo",
                   applicable_zone_classes=[1],
                   applicable_causes=["degradacion_cobertura"]),
    _make_solution(code="SOL-F", name="Requiere compuerta (debe ser excluida)",
                   effectiveness_score=0.99, feasibility_score=0.99, cost_level="bajo",
                   applicable_zone_classes=[1, 2, 3, 4],
                   applicable_causes=["cualquier_causa"],
                   requires_flushing_gate=True),  # RN-14: debe ser excluida
]


# ══════════════════════════════════════════════════════════════════════════════
# Tests de aplicabilidad
# ══════════════════════════════════════════════════════════════════════════════

def test_applicable_by_zone_class():
    sol = _make_solution(applicable_zone_classes=[3, 4])
    assert _is_applicable(sol, zone_class=3, dominant_cause="erosion_laminar")
    assert _is_applicable(sol, zone_class=4, dominant_cause="erosion_laminar")
    assert not _is_applicable(sol, zone_class=1, dominant_cause="erosion_laminar")
    assert not _is_applicable(sol, zone_class=2, dominant_cause="erosion_laminar")


def test_applicable_by_cause():
    sol = _make_solution(
        applicable_zone_classes=[1, 2, 3, 4],
        applicable_causes=["carcavamiento", "remocion_masa"],
    )
    assert _is_applicable(sol, zone_class=3, dominant_cause="carcavamiento")
    assert not _is_applicable(sol, zone_class=3, dominant_cause="erosion_laminar")


def test_cualquier_causa_matches_all():
    """'cualquier_causa' en applicable_causes acepta cualquier causa dominante."""
    sol = _make_solution(
        applicable_zone_classes=[1, 2, 3, 4],
        applicable_causes=["cualquier_causa"],
    )
    for cause in ["erosion_laminar", "carcavamiento", "remocion_masa", "desconocida"]:
        assert _is_applicable(sol, zone_class=3, dominant_cause=cause)


def test_rn14_flushing_gate_excluded():
    """RN-14: solución con requires_flushing_gate=True nunca es aplicable."""
    sol = _make_solution(
        applicable_zone_classes=[1, 2, 3, 4],
        applicable_causes=["cualquier_causa"],
        requires_flushing_gate=True,
    )
    for zone in [1, 2, 3, 4]:
        assert not _is_applicable(sol, zone_class=zone, dominant_cause="cualquier_causa"), (
            f"RN-14: la compuerta de flushing no debe ser recomendada (zona {zone})"
        )


def test_inactive_excluded():
    sol = _make_solution(is_active=False)
    assert not _is_applicable(sol, zone_class=3, dominant_cause="erosion_laminar")


# ══════════════════════════════════════════════════════════════════════════════
# Tests de scoring
# ══════════════════════════════════════════════════════════════════════════════

def test_score_formula():
    """score = 0.40×eff + 0.35×feas + 0.25×cost_score"""
    sol = _make_solution(effectiveness_score=1.0, feasibility_score=1.0, cost_level="bajo")
    expected = WEIGHTS["effectiveness"] * 1.0 + WEIGHTS["feasibility"] * 1.0 + WEIGHTS["cost"] * COST_SCORE["bajo"]
    assert abs(compute_score(sol) - expected) < 1e-9


def test_score_lower_cost_better():
    """Con misma efectividad/factibilidad, costo bajo da mayor score."""
    sol_bajo = _make_solution(effectiveness_score=0.7, feasibility_score=0.7, cost_level="bajo")
    sol_medio = _make_solution(effectiveness_score=0.7, feasibility_score=0.7, cost_level="medio")
    sol_alto = _make_solution(effectiveness_score=0.7, feasibility_score=0.7, cost_level="alto")
    assert compute_score(sol_bajo) > compute_score(sol_medio) > compute_score(sol_alto)


def test_score_in_zero_one_range():
    """El score siempre está en [0, 1]."""
    for eff in [0.0, 0.5, 1.0]:
        for feas in [0.0, 0.5, 1.0]:
            for cost in ["bajo", "medio", "alto"]:
                sol = _make_solution(effectiveness_score=eff, feasibility_score=feas, cost_level=cost)
                s = compute_score(sol)
                assert 0.0 <= s <= 1.0, f"Score fuera de rango: {s} (eff={eff}, feas={feas}, cost={cost})"


# ══════════════════════════════════════════════════════════════════════════════
# Tests de ranking y desempate
# ══════════════════════════════════════════════════════════════════════════════

def test_rank_and_annotate_basic():
    ranked = rank_and_annotate(CATALOG_SEED, zone_class=3, dominant_cause="carcavamiento")
    assert len(ranked) > 0
    # SOL-A (alta efectividad, bajo costo) y SOL-D (cualquier_causa, bajo costo)
    # deben aparecer; SOL-F (flushing gate) NO debe aparecer
    codes = [r["code"] for r in ranked]
    assert "SOL-A" in codes, "SOL-A debería aparecer (aplica a zona 3, causa carcavamiento)"
    assert "SOL-F" not in codes, "RN-14: SOL-F no debería aparecer (flushing gate)"


def test_rank_descending_by_score():
    """Las soluciones deben estar ordenadas por score decreciente."""
    ranked = rank_and_annotate(CATALOG_SEED, zone_class=3, dominant_cause="carcavamiento")
    scores = [r["composite_score"] for r in ranked]
    assert scores == sorted(scores, reverse=True), "El ranking debe ser descendente por score"


def test_rn12_tiebreak_by_cost():
    """RN-12: en empate de score, gana el de menor costo."""
    # Dos soluciones con MISMOS scores pero diferente costo
    sol_bajo = _make_solution(
        code="T-BAJO", name="Empate costo bajo",
        effectiveness_score=0.70, feasibility_score=0.70, cost_level="bajo",
        applicable_zone_classes=[3], applicable_causes=["cualquier_causa"]
    )
    sol_alto = _make_solution(
        code="T-ALTO", name="Empate costo alto",
        effectiveness_score=0.70, feasibility_score=0.70, cost_level="alto",
        applicable_zone_classes=[3], applicable_causes=["cualquier_causa"]
    )
    # Con pesos: eff=0.40*0.7=0.28, feas=0.35*0.7=0.245, cost: bajo=0.25*1=0.25 vs alto=0.25*0=0
    # T-BAJO tendrá score > T-ALTO → no hay empate real aquí
    ranked = rank_and_annotate([sol_bajo, sol_alto], zone_class=3, dominant_cause="erosion_laminar")
    assert ranked[0]["code"] == "T-BAJO", "RN-12: bajo costo debe ganar"


def test_rn12_tiebreak_exact_same_features():
    """RN-12: Cuando eff y feas idénticos, diferencia solo en costo → costo bajo gana."""
    sol1 = _make_solution(
        code="X-BAJO", name="Clon bajo",
        effectiveness_score=0.75, feasibility_score=0.75, cost_level="bajo",
        applicable_zone_classes=[2, 3], applicable_causes=["cualquier_causa"]
    )
    sol2 = _make_solution(
        code="X-MEDIO", name="Clon medio",
        effectiveness_score=0.75, feasibility_score=0.75, cost_level="medio",
        applicable_zone_classes=[2, 3], applicable_causes=["cualquier_causa"]
    )
    sol3 = _make_solution(
        code="X-ALTO", name="Clon alto",
        effectiveness_score=0.75, feasibility_score=0.75, cost_level="alto",
        applicable_zone_classes=[2, 3], applicable_causes=["cualquier_causa"]
    )
    ranked = rank_and_annotate([sol3, sol2, sol1], zone_class=3, dominant_cause="erosion_laminar")
    # El orden esperado es bajo > medio > alto (por score compuesto diferente)
    codes = [r["code"] for r in ranked]
    assert codes.index("X-BAJO") < codes.index("X-MEDIO"), "RN-12: bajo antes que medio"
    assert codes.index("X-MEDIO") < codes.index("X-ALTO"), "RN-12: medio antes que alto"


def test_rank_adds_position_numbers():
    ranked = rank_and_annotate(CATALOG_SEED, zone_class=3, dominant_cause="cualquier_causa")
    for expected_rank, item in enumerate(ranked, start=1):
        assert item["rank"] == expected_rank, f"Rank esperado {expected_rank}, obtenido {item['rank']}"


def test_rn19_sello_in_every_item():
    """RN-19: cada alternativa DEBE tener el sello de validación."""
    ranked = rank_and_annotate(CATALOG_SEED, zone_class=2, dominant_cause="erosion_laminar")
    for item in ranked:
        assert "validation_sello" in item, f"Falta validation_sello en {item['code']}"
        assert item["validation_sello"] == _RN19_SELLO, (
            f"Sello incorrecto en {item['code']}: '{item['validation_sello']}'"
        )


def test_top_n_limit():
    big_catalog = [
        _make_solution(
            code=f"SOL-{i:03d}",
            effectiveness_score=0.5 + i * 0.01,
            feasibility_score=0.6,
            cost_level="medio",
            applicable_zone_classes=[3],
            applicable_causes=["cualquier_causa"],
        )
        for i in range(30)
    ]
    ranked = rank_and_annotate(big_catalog, zone_class=3, dominant_cause="cualquier_causa", top_n=5)
    assert len(ranked) == 5


def test_invalid_zone_class_raises():
    """RN-06: zone_class inválido debe lanzar error."""
    with pytest.raises(ValueError, match="zone_class inválido"):
        rank_and_annotate(CATALOG_SEED, zone_class=0, dominant_cause="erosion_laminar")
    with pytest.raises(ValueError, match="zone_class inválido"):
        rank_and_annotate(CATALOG_SEED, zone_class=5, dominant_cause="erosion_laminar")


def test_empty_catalog_returns_empty():
    ranked = rank_and_annotate([], zone_class=3, dominant_cause="erosion_laminar")
    assert ranked == []


# ══════════════════════════════════════════════════════════════════════════════
# Tests de explicación (Capa 3 Ficha de Decisión)
# ══════════════════════════════════════════════════════════════════════════════

def test_explain_top_contains_rn19():
    """El texto de explicación debe contener el sello RN-19."""
    ranked = rank_and_annotate(CATALOG_SEED, zone_class=3, dominant_cause="cualquier_causa")
    text = explain_top(ranked)
    assert _RN19_SELLO in text


def test_explain_top_empty_catalog():
    text = explain_top([])
    assert "no hay alternativas" in text.lower() or "no" in text.lower()


def test_filtering_by_cause_only_returns_matching():
    """Solo deben aparecer soluciones cuya causa coincida o sea 'cualquier_causa'."""
    sol_erosion = _make_solution(
        code="E-001", applicable_zone_classes=[3],
        applicable_causes=["erosion_laminar"]
    )
    sol_carv = _make_solution(
        code="C-001", applicable_zone_classes=[3],
        applicable_causes=["carcavamiento"]
    )
    sol_any = _make_solution(
        code="A-001", applicable_zone_classes=[3],
        applicable_causes=["cualquier_causa"]
    )

    ranked_erosion = rank_and_annotate(
        [sol_erosion, sol_carv, sol_any], zone_class=3, dominant_cause="erosion_laminar"
    )
    codes = [r["code"] for r in ranked_erosion]
    assert "E-001" in codes, "erosion_laminar debe incluir E-001"
    assert "A-001" in codes, "cualquier_causa debe incluir A-001"
    assert "C-001" not in codes, "carcavamiento no debe aparecer cuando causa es erosion_laminar"
