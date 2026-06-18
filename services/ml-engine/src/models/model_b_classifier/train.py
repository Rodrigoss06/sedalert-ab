"""Modelo B · Entrenamiento Random Forest + MLflow (RF-09, sección 7.2).

Uso:
  python -m src.models.model_b_classifier.train [--dry-run]

Arquitectura:
  - RandomForestClassifier (sklearn) con 200 árboles
  - StratifiedKFold(5) para CV balanceado entre clases
  - Métricas: accuracy, macro-F1, per-class recall, confusion matrix
  - Feature importances → causa dominante (explicabilidad)
  - Modelo guardado en /app/models/model_b/ + MLflow
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import pickle
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_validate
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.preprocessing import LabelEncoder

try:
    import mlflow
    import mlflow.sklearn
    _MLFLOW_AVAILABLE = True
except ImportError:
    _MLFLOW_AVAILABLE = False
    mlflow = None  # type: ignore[assignment]

from .dataset import build_classification_dataset
from .features import FEATURE_COLS, ZONE_LABELS, feature_metadata

log = logging.getLogger(__name__)

MODELS_DIR = Path(os.getenv("MODELS_DIR_B", "/app/models/model_b"))

_RF_PARAMS: dict[str, Any] = {
    "n_estimators": 200,
    "max_depth": 12,
    "min_samples_leaf": 5,
    "min_samples_split": 10,
    "max_features": "sqrt",
    "class_weight": "balanced",
    "random_state": 42,
    "n_jobs": -1,
}


def train(
    mlflow_uri: str | None = None,
    dry_run: bool = False,
) -> Path:
    """
    Entrena el Modelo B (Random Forest) y guarda en MODELS_DIR.
    Returns: path al manifest JSON.
    """
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    df = build_classification_dataset(seed=42)
    log.info("Dataset Modelo B: %d muestras, distribución: %s",
             len(df), df["zone_class"].value_counts().to_dict())

    X = df[FEATURE_COLS].values.astype("float32")
    y = df["zone_class"].values.astype(int)

    # MLflow setup
    if _MLFLOW_AVAILABLE and not dry_run:
        tracking_uri = mlflow_uri or os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000")
        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment("sedalert-modelo-b")

    params = {**_RF_PARAMS}
    if dry_run:
        params["n_estimators"] = 10

    run_ctx = (
        mlflow.start_run(run_name="modelo_b_rf") if (_MLFLOW_AVAILABLE and not dry_run) else _NullCtx()
    )

    with run_ctx as run:
        if _MLFLOW_AVAILABLE and not dry_run:
            mlflow.log_params({**params, **feature_metadata()})

        # ── CV estratificado (5-fold) ──────────────────────────────────────
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        cv_results = cross_validate(
            RandomForestClassifier(**params),
            X, y, cv=cv,
            scoring=["accuracy", "f1_macro"],
            return_train_score=False,
        )
        cv_accuracy = float(np.mean(cv_results["test_accuracy"]))
        cv_f1_macro = float(np.mean(cv_results["test_f1_macro"]))
        log.info("CV accuracy=%.3f, f1_macro=%.3f", cv_accuracy, cv_f1_macro)

        # ── Entrenamiento final sobre todo el conjunto ─────────────────────
        model = RandomForestClassifier(**params)
        model.fit(X, y)

        # ── Métricas sobre conjunto completo (pseudo hold-out es CV, esto es    ──
        # ── solo para diagnóstico; no inflamos métricas CV)                     ──
        y_pred = model.predict(X)
        train_accuracy = float(accuracy_score(y, y_pred))
        cr = classification_report(y, y_pred, output_dict=True)

        per_class_recall = {
            f"recall_class_{cls}": float(cr[str(cls)]["recall"])
            for cls in sorted(ZONE_LABELS.keys())
            if str(cls) in cr
        }
        per_class_f1 = {
            f"f1_class_{cls}": float(cr[str(cls)]["f1-score"])
            for cls in sorted(ZONE_LABELS.keys())
            if str(cls) in cr
        }

        cm = confusion_matrix(y, y_pred).tolist()

        all_metrics = {
            "cv_accuracy": round(cv_accuracy, 4),
            "cv_f1_macro": round(cv_f1_macro, 4),
            "train_accuracy_full": round(train_accuracy, 4),
            **{k: round(v, 4) for k, v in per_class_recall.items()},
            **{k: round(v, 4) for k, v in per_class_f1.items()},
        }

        if _MLFLOW_AVAILABLE and not dry_run:
            mlflow.log_metrics(all_metrics)
            mlflow.sklearn.log_model(model, "model_b_rf")

        # ── Feature importances ────────────────────────────────────────────
        importances = {
            feat: round(float(imp), 6)
            for feat, imp in zip(FEATURE_COLS, model.feature_importances_)
        }
        top_features = sorted(importances.items(), key=lambda x: -x[1])[:5]
        log.info("Top features: %s", top_features)

        # ── Guardar modelo localmente ──────────────────────────────────────
        pkl_path = MODELS_DIR / "model_b_rf.pkl"
        with open(pkl_path, "wb") as f:
            pickle.dump(model, f)

        manifest = {
            "model_name": "modelo_b_random_forest",
            "version": "1.0.0",
            "n_classes": 4,
            "zone_labels": ZONE_LABELS,
            "feature_cols": FEATURE_COLS,
            "n_features": len(FEATURE_COLS),
            "feature_importances": importances,
            "confusion_matrix": cm,
            "metrics": all_metrics,
            "models_dir": str(MODELS_DIR),
            "limitations": [
                "Dataset semilla sintético — sin observaciones de campo calibradas",
                "Clases construidas a partir de umbrales RN-08 sobre datos sintéticos",
                "CV accuracy sobre datos sintéticos: no representa performance real",
                "Re-entrenar con datos RUSLE observados y sedimentos SENAMHI para producción",
                "Causa dominante derivada de feature importance global, no local por muestra",
            ],
        }
        if _MLFLOW_AVAILABLE and not dry_run and run:
            manifest["mlflow_run_id"] = run.info.run_id

    manifest_path = MODELS_DIR / "manifest_b.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    log.info("Modelo B entrenado. CV accuracy=%.3f | F1-macro=%.3f", cv_accuracy, cv_f1_macro)
    return manifest_path


class _NullCtx:
    def __enter__(self): return None
    def __exit__(self, *args): pass


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Entrenar Modelo B — SedAlert-AB")
    parser.add_argument(
        "--mlflow-uri",
        default=os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000"),
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    train(mlflow_uri=args.mlflow_uri, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
