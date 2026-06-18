"""Modelo A · Pipeline de entrenamiento XGBoost + MLflow.

Uso:
  python -m src.models.model_a_forecast.train [--dsn DSN] [--dry-run]

Estructura:
  - 3 horizontes (3, 7, 15 días) × 3 cuantiles (p10, p50, p90) = 9 modelos
  - Validación temporal con TimeSeriesSplit(n_splits=5)
  - Métricas: RMSE_p50, R2_p50, MAE_p50, coverage_p1090 por horizonte
  - Artefactos: modelos guardados en /app/models/ y logueados en MLflow

RN-10: toda predicción lleva banda de incertidumbre.
RN-18: tres horizontes temporales.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import TimeSeriesSplit

try:
    import xgboost as xgb
except ImportError as e:
    raise ImportError("xgboost requerido: uv add xgboost") from e

try:
    import mlflow
    import mlflow.xgboost
    _MLFLOW_AVAILABLE = True
except ImportError:
    _MLFLOW_AVAILABLE = False
    mlflow = None  # type: ignore[assignment]

from .dataset import build_seed_dataset
from .features import FEATURE_COLS, HORIZONS, build_feature_matrix, feature_metadata

log = logging.getLogger(__name__)

# Directorio donde se guardan los modelos para inferencia rápida
MODELS_DIR = Path(os.getenv("MODELS_DIR", "/app/models/model_a"))

_XGB_PARAMS: dict[str, Any] = {
    "n_estimators": 300,
    "max_depth": 4,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.7,
    "min_child_weight": 5,
    "reg_alpha": 0.1,
    "reg_lambda": 1.0,
    "random_state": 42,
    "n_jobs": -1,
    "tree_method": "hist",  # CPU-only, eficiente
}

_QUANTILES = {"p10": 0.10, "p50": 0.50, "p90": 0.90}


def _train_single(X: np.ndarray, y: np.ndarray, alpha: float) -> xgb.XGBRegressor:
    """Entrena un modelo XGBoost de regresión cuantil."""
    params = {**_XGB_PARAMS, "objective": "reg:quantileerror", "quantile_alpha": alpha}
    model = xgb.XGBRegressor(**params)
    model.fit(X, y, verbose=False)
    return model


def _cv_metrics(
    X: np.ndarray,
    y: np.ndarray,
    alpha_p50: float = 0.5,
    n_splits: int = 5,
) -> dict[str, float]:
    """
    TimeSeriesSplit CV sobre el modelo p50.
    Devuelve RMSE, R², MAE (en unidades t/ha/día).
    Documentado honestamente: métricas sobre datos semilla sintéticos.
    """
    tss = TimeSeriesSplit(n_splits=n_splits)
    rmses, r2s, maes = [], [], []

    for train_idx, val_idx in tss.split(X):
        X_tr, X_val = X[train_idx], X[val_idx]
        y_tr, y_val = y[train_idx], y[val_idx]

        if len(X_val) < 5:
            continue

        m = xgb.XGBRegressor(
            **{**_XGB_PARAMS, "objective": "reg:squarederror", "n_estimators": 150}
        )
        m.fit(X_tr, y_tr, verbose=False)
        preds = m.predict(X_val)

        rmse = math.sqrt(float(np.mean((preds - y_val) ** 2)))
        ss_res = float(np.sum((preds - y_val) ** 2))
        ss_tot = float(np.sum((y_val - y_val.mean()) ** 2))
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
        mae = float(np.mean(np.abs(preds - y_val)))

        rmses.append(rmse)
        r2s.append(r2)
        maes.append(mae)

    return {
        "rmse_p50": round(float(np.mean(rmses)), 6),
        "r2_p50": round(float(np.mean(r2s)), 4),
        "mae_p50": round(float(np.mean(maes)), 6),
    }


def _coverage_p1090(
    X: np.ndarray,
    y: np.ndarray,
    model_p10: xgb.XGBRegressor,
    model_p90: xgb.XGBRegressor,
) -> float:
    """Fracción de valores reales dentro de la banda p10–p90 (debe ser ≈ 0.80)."""
    # Usar el 20% final como hold-out
    n = len(y)
    split = int(n * 0.8)
    X_val, y_val = X[split:], y[split:]
    if len(y_val) < 5:
        return float("nan")
    lo = model_p10.predict(X_val)
    hi = model_p90.predict(X_val)
    inside = np.sum((y_val >= lo) & (y_val <= hi))
    return round(float(inside / len(y_val)), 4)


def train(
    dsn: str | None = None,
    mlflow_uri: str | None = None,
    dry_run: bool = False,
) -> Path:
    """
    Entrena los 9 modelos (3 horizontes × 3 cuantiles) y guarda en MODELS_DIR.

    Returns: path al manifest JSON.

    LIMITACIONES DOCUMENTADAS:
      El dataset semilla se construye con datos sintéticos calibrados a la física
      Andina (Daneshvar 2021) pero sin datos observados de campo (SENAMHI, aforos).
      Las métricas CV son indicativas del aprendizaje, no de performance real.
    """
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    df = build_seed_dataset(dsn=dsn)
    log.info("Dataset semilla: %d filas, %d subcuencas", len(df), df["gis_id"].nunique())

    # Configurar MLflow
    if _MLFLOW_AVAILABLE and not dry_run:
        tracking_uri = mlflow_uri or os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000")
        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment("sedalert-modelo-a")
    else:
        log.warning("MLflow no disponible o dry_run=True; solo se guardan archivos locales.")

    all_metrics: dict[str, Any] = {}
    bundle: dict[str, Any] = {}

    run_ctx = (
        mlflow.start_run(run_name="modelo_a_xgb") if (_MLFLOW_AVAILABLE and not dry_run) else _NullCtx()
    )

    with run_ctx as run:
        if _MLFLOW_AVAILABLE and not dry_run:
            mlflow.log_params({
                **_XGB_PARAMS,
                "n_horizons": len(HORIZONS),
                "quantiles": list(_QUANTILES.keys()),
                "n_rows": len(df),
                "n_subbasins": df["gis_id"].nunique(),
                **feature_metadata(),
                "data_source": "synthetic_swat_plus_era5",
                "dataset_limitations": (
                    "Datos sintéticos calibrados a física Andina. "
                    "Sin aforos SENAMHI reales. Métricas son sobre datos semilla."
                ),
            })

        for h in HORIZONS:
            X, y = build_feature_matrix(df, horizon=h)
            X_np = X.values
            y_np = y.values.astype("float32")

            log.info("Horizonte %d días: %d filas útiles", h, len(X_np))

            # CV metrics con modelo p50
            cv = _cv_metrics(X_np, y_np)

            # Entrenar 3 modelos de cuantil sobre TODO el set (sin hold-out, dataset pequeño)
            models_h: dict[str, xgb.XGBRegressor] = {}
            for qname, alpha in _QUANTILES.items():
                log.info("  Entrenando %s (alpha=%.2f) h%d...", qname, alpha, h)
                if dry_run:
                    m = xgb.XGBRegressor(
                        **{**_XGB_PARAMS, "objective": "reg:quantileerror",
                           "quantile_alpha": alpha, "n_estimators": 10}
                    )
                    m.fit(X_np[:100], y_np[:100], verbose=False)
                else:
                    m = _train_single(X_np, y_np, alpha)
                models_h[qname] = m

            # Cobertura de la banda p10-p90
            coverage = _coverage_p1090(X_np, y_np, models_h["p10"], models_h["p90"])

            h_metrics = {
                f"rmse_p50_h{h}": cv["rmse_p50"],
                f"r2_p50_h{h}": cv["r2_p50"],
                f"mae_p50_h{h}": cv["mae_p50"],
                f"coverage_p1090_h{h}": coverage,
            }
            all_metrics.update(h_metrics)
            bundle[f"h{h}"] = models_h

            # Guardar modelos localmente
            for qname, m in models_h.items():
                pkl_path = MODELS_DIR / f"model_a_h{h}_{qname}.pkl"
                with open(pkl_path, "wb") as f:
                    pickle.dump(m, f)

                if _MLFLOW_AVAILABLE and not dry_run:
                    mlflow.xgboost.log_model(m.get_booster(), f"model_a_h{h}_{qname}")

        if _MLFLOW_AVAILABLE and not dry_run:
            mlflow.log_metrics(all_metrics)

        # Manifest JSON con metadata completa
        manifest = {
            "model_name": "modelo_a_xgboost",
            "version": "1.0.0",
            "horizons": list(HORIZONS),
            "quantiles": list(_QUANTILES.keys()),
            "n_features": len(FEATURE_COLS),
            "feature_cols": FEATURE_COLS,
            "metrics": all_metrics,
            "models_dir": str(MODELS_DIR),
            "limitations": [
                "Dataset semilla sintético — sin observaciones SENAMHI reales",
                "NDVI y ENSO sintéticos con ciclos anuales simplificados",
                "Calibrado para rango 1–8 t/ha/año (Daneshvar 2021); fuera de rango puede degradar",
                "Métricas CV sobre datos semilla, no sobre aforos de campo",
                "Para producción: re-entrenar con ≥3 años de datos observados",
            ],
        }
        if _MLFLOW_AVAILABLE and not dry_run:
            manifest["mlflow_run_id"] = run.info.run_id if run else "N/A"

    manifest_path = MODELS_DIR / "manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    log.info("Entrenamiento completado. Manifest: %s", manifest_path)
    log.info("Métricas:")
    for k, v in all_metrics.items():
        log.info("  %s = %.4f", k, v)

    return manifest_path


class _NullCtx:
    """Context manager vacío cuando MLflow no está disponible."""
    def __enter__(self):
        return None
    def __exit__(self, *args):
        pass


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Entrenar Modelo A — SedAlert-AB")
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"), help="PostgreSQL DSN")
    parser.add_argument(
        "--mlflow-uri",
        default=os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000"),
    )
    parser.add_argument("--dry-run", action="store_true", help="Test rápido con 10 árboles")
    args = parser.parse_args()

    train(dsn=args.dsn, mlflow_uri=args.mlflow_uri, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
