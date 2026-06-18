"""Tests del Modelo B — dataset sintético, features, RF, ISE."""

from __future__ import annotations

import pickle
import tempfile
from pathlib import Path

import numpy as np
import pytest

from src.models.model_b_classifier.dataset import build_classification_dataset
from src.models.model_b_classifier.features import (
    FEATURE_COLS,
    ZONE_LABELS,
    dominant_cause_from_importances,
    sed_to_zone_class,
)
from src.models.model_b_classifier.predict import ModelBClassifier, compute_ise


# ── Dataset ──────────────────────────────────────────────────────────────────

def test_dataset_shape():
    df = build_classification_dataset(seed=0, samples_per_class=50)
    assert len(df) == 200  # 4 clases × 50
    assert "zone_class" in df.columns
    assert set(df["zone_class"].unique()).issubset({1, 2, 3, 4})


def test_dataset_balanced():
    """Cada clase debe tener aproximadamente el mismo número de muestras."""
    df = build_classification_dataset(seed=0, samples_per_class=100)
    counts = df["zone_class"].value_counts()
    # Clases con sed en zona correcta pueden tener distrib. no perfecta por reclasificación
    for cls in [1, 2, 3, 4]:
        assert counts.get(cls, 0) >= 20, f"Clase {cls} tiene muy pocas muestras"


def test_dataset_no_nan():
    df = build_classification_dataset(seed=42, samples_per_class=50)
    for col in FEATURE_COLS:
        assert df[col].notna().all(), f"NaN en feature {col}"


def test_dataset_physical_ranges():
    df = build_classification_dataset(seed=42, samples_per_class=100)
    assert (df["ndvi_mean"] >= 0).all() and (df["ndvi_mean"] <= 1).all()
    assert (df["runoff_ratio"] >= 0).all() and (df["runoff_ratio"] <= 1).all()
    assert (df["k_factor_mean"] >= 0).all()
    assert (df["slope_mean_pct"] >= 0).all()


# ── Clasificación de zonas (RN-08) ───────────────────────────────────────────

def test_sed_to_zone_class_thresholds():
    assert sed_to_zone_class(0.0) == 1   # Leve
    assert sed_to_zone_class(9.9) == 1   # Leve
    assert sed_to_zone_class(10.0) == 2  # Moderada
    assert sed_to_zone_class(49.9) == 2  # Moderada
    assert sed_to_zone_class(50.0) == 3  # Severa
    assert sed_to_zone_class(199.9) == 3 # Severa
    assert sed_to_zone_class(200.0) == 4 # Crítica
    assert sed_to_zone_class(500.0) == 4 # Crítica


def test_zone_labels_complete():
    assert set(ZONE_LABELS.keys()) == {1, 2, 3, 4}


# ── Causa dominante ───────────────────────────────────────────────────────────

def test_dominant_cause_from_importances():
    # Si el primer feature (slope) es el más importante → carcavamiento
    importances = np.zeros(len(FEATURE_COLS))
    importances[0] = 1.0  # slope_mean_pct → carcavamiento
    cause = dominant_cause_from_importances(importances)
    assert cause == "carcavamiento"


def test_dominant_cause_ndvi():
    importances = np.zeros(len(FEATURE_COLS))
    ndvi_idx = FEATURE_COLS.index("ndvi_mean")
    importances[ndvi_idx] = 1.0
    cause = dominant_cause_from_importances(importances)
    assert cause == "degradacion_cobertura"


def test_dominant_cause_precip():
    importances = np.zeros(len(FEATURE_COLS))
    pi_idx = FEATURE_COLS.index("precip_intensity_max")
    importances[pi_idx] = 1.0
    cause = dominant_cause_from_importances(importances)
    assert cause == "erosion_laminar"


# ── ISE ───────────────────────────────────────────────────────────────────────

def test_ise_range():
    """ISE siempre en [0, 1]."""
    for slope in [0, 30, 60, 90]:
        for precip in [0, 25, 60]:
            for ndvi in [0.0, 0.3, 1.0]:
                ise = compute_ise(
                    slope_mean_pct=slope,
                    precip_intensity_max=precip,
                    ndvi_mean=ndvi,
                    k_factor_mean=0.025,
                    prob_severe_critical=0.5,
                )
                assert 0.0 <= ise <= 1.0, f"ISE={ise} fuera de rango (slope={slope})"


def test_ise_increases_with_severity():
    """Mayor pendiente y menor NDVI → mayor ISE."""
    ise_low = compute_ise(slope_mean_pct=5, precip_intensity_max=10,
                          ndvi_mean=0.40, k_factor_mean=0.018, prob_severe_critical=0.1)
    ise_high = compute_ise(slope_mean_pct=50, precip_intensity_max=55,
                           ndvi_mean=0.05, k_factor_mean=0.040, prob_severe_critical=0.9)
    assert ise_high > ise_low, f"ISE alto ({ise_high}) debería ser mayor que ISE bajo ({ise_low})"


def test_ise_bare_soil_high():
    """Suelo desnudo (NDVI=0) debe generar ISE alto."""
    ise = compute_ise(slope_mean_pct=30, precip_intensity_max=30,
                      ndvi_mean=0.0, k_factor_mean=0.03, prob_severe_critical=0.7)
    assert ise > 0.5, f"ISE para suelo desnudo debería ser > 0.5, obtenido {ise}"


# ── Entrenamiento dry_run ─────────────────────────────────────────────────────

def test_model_b_train_dry_run():
    """El entrenamiento dry_run crea archivos de modelo."""
    import os
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["MODELS_DIR_B"] = tmpdir
        import importlib
        import src.models.model_b_classifier.train as train_mod
        importlib.reload(train_mod)

        manifest_path = train_mod.train(dry_run=True)
        assert manifest_path.exists()

        import json
        with open(manifest_path) as f:
            manifest = json.load(f)

        assert manifest["n_classes"] == 4
        assert "cv_accuracy" in manifest["metrics"]
        assert len(manifest["limitations"]) > 0

        pkl = Path(tmpdir) / "model_b_rf.pkl"
        assert pkl.exists()
        del os.environ["MODELS_DIR_B"]


def test_model_b_predict_valid_class():
    """La predicción devuelve clase válida y causa conocida."""
    import os
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["MODELS_DIR_B"] = tmpdir
        import importlib
        import src.models.model_b_classifier.train as train_mod
        import src.models.model_b_classifier.predict as pred_mod
        importlib.reload(train_mod)
        importlib.reload(pred_mod)

        train_mod.train(dry_run=True)

        clf = pred_mod.ModelBClassifier()
        clf.load(Path(tmpdir))
        assert clf.is_ready

        # Zona Severa esperada
        features = {
            "slope_mean_pct": 35.0,
            "ls_factor_mean": 9.5,
            "k_factor_mean": 0.031,
            "ndvi_mean": 0.14,
            "ndvi_p10": 0.05,
            "precip_intensity_max": 40.0,
            "precip_annual_mm": 800.0,
            "r_factor_annual": 4000.0,
            "runoff_ratio": 0.40,
            "q_mean_m3s": 8.0,
            "sed_annual_tha": 120.0,  # Severa (50-200)
            "area_km2": 500.0,
            "enso_oni": 0.5,
            "season_wet": 1.0,
        }
        result = clf.predict(features)

        assert result.zone_class in {1, 2, 3, 4}
        assert result.zone_label in {"Leve", "Moderada", "Severa", "Crítica"}
        assert result.dominant_cause in {
            "carcavamiento", "degradacion_cobertura", "erosion_laminar",
            "erodabilidad_suelo", "escorrentia_superficial", "sedimentacion_directa",
        }
        assert 0.0 <= result.confidence <= 1.0
        assert 0.0 <= result.ise_value <= 1.0
        assert result.classified_by_model_b is True
        del os.environ["MODELS_DIR_B"]
