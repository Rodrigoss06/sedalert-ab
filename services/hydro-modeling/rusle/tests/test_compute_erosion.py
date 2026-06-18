"""Tests de integración: RUSLE completo A = R×K×LS×C×P y clasificación RN-08."""

import numpy as np
import pytest

from src.compute_erosion import (
    CLASS_LABELS,
    CLASS_HEX,
    ErosionClass,
    THRESHOLDS,
    assert_same_shape,
    classify_erosion,
    compute_rusle,
    erosion_class_to_png,
    erosion_stats,
)


# ── Utilidades ────────────────────────────────────────────────────────────────

def _uniform(value, shape=(5, 5)):
    return np.full(shape, value, dtype=np.float32)


# ── compute_rusle ─────────────────────────────────────────────────────────────

def test_rusle_known_value():
    """
    Caso verificable manualmente:
      R=600, K=0.03, LS=5.0, C=0.3, P=1.0 → A = 27 t/ha/año (Moderada).
    """
    A = compute_rusle(
        r  = _uniform(600.0),
        k  = _uniform(0.03),
        ls = _uniform(5.0),
        c  = _uniform(0.3),
        p  = _uniform(1.0),
    )
    assert A.shape == (5, 5)
    assert float(A[2, 2]) == pytest.approx(27.0, rel=0.01)


def test_rusle_leve_scenario():
    """Pendiente suave + cobertura densa → erosión Leve."""
    A = compute_rusle(
        r  = _uniform(400.0),
        k  = _uniform(0.015),
        ls = _uniform(2.0),
        c  = _uniform(0.08),
        p  = _uniform(1.0),
    )
    assert float(A.mean()) < 10.0, "Escenario Leve: A debería ser < 10 t/ha/año"


def test_rusle_critica_scenario():
    """Pendiente fuerte + suelo desnudo → erosión Crítica."""
    A = compute_rusle(
        r  = _uniform(900.0),
        k  = _uniform(0.045),
        ls = _uniform(18.0),
        c  = _uniform(0.95),
        p  = _uniform(1.0),
    )
    assert float(A.mean()) > 200.0, "Escenario Crítico: A debería ser > 200 t/ha/año"


def test_rusle_nan_propagation():
    """NaN en cualquier factor se propaga al resultado."""
    r  = _uniform(600.0)
    k  = _uniform(0.03)
    ls = _uniform(5.0)
    c  = _uniform(0.3)
    p  = _uniform(1.0)
    ls[2, 2] = np.nan
    A = compute_rusle(r, k, ls, c, p)
    assert np.isnan(A[2, 2])
    assert not np.isnan(A[0, 0])


def test_rusle_negative_clipped_to_nan():
    """Valores negativos (artefactos numéricos) → NaN."""
    A = compute_rusle(
        r  = _uniform(-1.0),
        k  = _uniform(0.03),
        ls = _uniform(5.0),
        c  = _uniform(0.3),
        p  = _uniform(1.0),
    )
    assert np.all(np.isnan(A))


def test_rusle_shape_mismatch():
    """Factores con formas distintas → ValueError."""
    with pytest.raises(ValueError, match="misma forma"):
        compute_rusle(
            r  = np.ones((5, 5)),
            k  = np.ones((5, 5)),
            ls = np.ones((6, 5)),   # ← forma distinta
            c  = np.ones((5, 5)),
            p  = np.ones((5, 5)),
        )


def test_rusle_output_float32():
    """Output es float32."""
    A = compute_rusle(*[_uniform(1.0)] * 5)
    assert A.dtype == np.float32


# ── classify_erosion (RN-08) ──────────────────────────────────────────────────

def test_classify_boundaries():
    """Valores exactamente en los umbrales RN-08 → clase correcta."""
    A = np.array([[0.0, 9.99, 10.0, 49.99, 50.0, 199.99, 200.0, 500.0]])
    cls = classify_erosion(A)
    expected = [1, 1, 2, 2, 3, 3, 4, 4]
    assert list(cls[0]) == expected, f"Clases: {list(cls[0])}"


def test_classify_leve():
    """A < 10 → Leve (clase 1)."""
    assert classify_erosion(np.array([[5.0]]))[0, 0] == ErosionClass.LEVE


def test_classify_moderada():
    """10 ≤ A < 50 → Moderada (clase 2)."""
    for v in [10.0, 25.0, 49.9]:
        assert classify_erosion(np.array([[v]]))[0, 0] == ErosionClass.MODERADA


def test_classify_severa():
    """50 ≤ A < 200 → Severa (clase 3)."""
    for v in [50.0, 100.0, 199.9]:
        assert classify_erosion(np.array([[v]]))[0, 0] == ErosionClass.SEVERA


def test_classify_critica():
    """A ≥ 200 → Crítica (clase 4)."""
    for v in [200.0, 500.0, 1000.0]:
        assert classify_erosion(np.array([[v]]))[0, 0] == ErosionClass.CRITICA


def test_classify_nodata_zero():
    """NaN en A → clase 0 (nodata)."""
    A = np.array([[np.nan, 15.0]])
    cls = classify_erosion(A)
    assert cls[0, 0] == 0
    assert cls[0, 1] == ErosionClass.MODERADA


def test_classify_shape():
    """Output tiene la misma forma que input."""
    A = np.random.uniform(0, 300, (15, 20))
    cls = classify_erosion(A)
    assert cls.shape == (15, 20)
    assert cls.dtype == np.int8


# ── erosion_stats ─────────────────────────────────────────────────────────────

def test_stats_keys():
    """Stats incluye campos requeridos para metadata.json."""
    A   = np.random.uniform(0, 300, (20, 20))
    cls = classify_erosion(A)
    stats = erosion_stats(A, cls)

    required = ["mean_t_ha_yr", "p90_t_ha_yr", "max_t_ha_yr", "classes",
                "threshold_sustainable_t_ha_yr", "rn08_ref"]
    for key in required:
        assert key in stats, f"Falta clave: {key}"


def test_stats_class_pct_sum_100():
    """La suma de pct_area de todas las clases = 100 % (aprox)."""
    A   = np.random.uniform(0, 300, (20, 20))
    cls = classify_erosion(A)
    stats = erosion_stats(A, cls)
    total_pct = sum(v["pct_area"] for v in stats["classes"].values())
    assert total_pct == pytest.approx(100.0, abs=1.0)


def test_stats_threshold_value():
    """Umbral sostenible = 10 t/ha/año (RN-08)."""
    A = np.ones((5, 5)) * 5.0
    stats = erosion_stats(A, classify_erosion(A))
    assert stats["threshold_sustainable_t_ha_yr"] == 10.0


# ── erosion_class_to_png ──────────────────────────────────────────────────────

def test_png_generated(tmp_path):
    """PNG se genera correctamente para un raster pequeño."""
    from PIL import Image
    cls = classify_erosion(np.random.uniform(0, 300, (20, 20)))
    out = tmp_path / "erosion.png"
    erosion_class_to_png(cls, out)
    assert out.exists()
    img = Image.open(out)
    assert img.mode == "RGBA"
    assert img.size == (20, 20)


def test_png_nodata_transparent(tmp_path):
    """Celdas nodata (clase 0) → píxeles completamente transparentes."""
    from PIL import Image
    import numpy as np

    cls = np.zeros((5, 5), dtype=np.int8)  # todo nodata
    out = tmp_path / "nodata.png"
    erosion_class_to_png(cls, out)
    arr = np.array(Image.open(out))
    assert np.all(arr[:, :, 3] == 0), "Nodata debe ser transparente (alpha=0)"


# ── Integración completa ──────────────────────────────────────────────────────

def test_full_pipeline_synthetic():
    """Pipeline completo con factores sintéticos: sin errores, rango válido."""
    from src.factors.r_factor  import make_synthetic_r
    from src.factors.k_factor  import make_synthetic_k
    from src.factors.ls_factor import calculate_ls_factor, make_synthetic_dem
    from src.factors.c_factor  import make_synthetic_c
    from src.factors.p_factor  import make_synthetic_p

    rows, cols, cell = 30, 30, 12.5

    dem, _, _ = make_synthetic_dem(rows, cols, cell_size=cell)
    ls  = calculate_ls_factor(dem.astype(float), cell_size=cell)
    # Reemplazar NaN por 0 para el test de integración
    ls  = np.where(np.isnan(ls), 0.0, ls)

    R = make_synthetic_r(rows, cols)
    K = make_synthetic_k(rows, cols)
    C = make_synthetic_c(rows, cols)
    P = make_synthetic_p(rows, cols)

    A   = compute_rusle(R, K, ls.astype(np.float32), C, P)
    cls = classify_erosion(A)

    valid_A = A[~np.isnan(A)]
    assert valid_A.size > 0, "No hay celdas válidas"
    assert valid_A.min() >= 0.0
    assert valid_A.max() < 100_000  # límite de sanidad

    # Todos los valores de clase son 0–4
    assert np.all((cls >= 0) & (cls <= 4))
