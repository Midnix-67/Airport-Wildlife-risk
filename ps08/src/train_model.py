"""Train a leakage-free wildlife strike damage-risk model (PS08)."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from prepare_data import species_group

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "clean" / "model_features.csv"
MODELS_DIR = PROJECT_ROOT / "models"

# Pre-strike / at-strike features only — post-strike fields are excluded to prevent leakage.
NUMERIC_FEATURES = ["month", "quarter", "is_weekend"]
CATEGORICAL_FEATURES = [
    "season",
    "day_of_week",
    "time_of_day",
    "state",
    "airport_id",
    "phase_of_flight",
    "sky",
    "precipitation",
    "height_band",
    "speed_band",
    "species_group",
    "num_struck_band",
]


def load_training_data(path: Path) -> tuple[pd.DataFrame, pd.Series, list[str], list[str]]:
    df = pd.read_csv(path)
    # Apply corrected species grouping so existing clean CSVs match prepare_data.py.
    if "species" in df.columns:
        df["species_group"] = df["species"].map(species_group)

    if "damaging" not in df.columns:
        raise ValueError(f"Target column 'damaging' not found in {path}")

    labeled = df[df["damaging"].notna()].copy()
    y = labeled["damaging"].map(
        lambda v: 1 if str(v).strip().lower() in ("true", "1", "yes") else 0
    ).astype(int)

    if "is_weekend" in labeled.columns:
        labeled["is_weekend"] = labeled["is_weekend"].map(
            lambda v: 1.0 if str(v).strip().lower() in ("true", "1", "yes") else 0.0
        )

    num_cols = [c for c in NUMERIC_FEATURES if c in labeled.columns]
    cat_cols = [c for c in CATEGORICAL_FEATURES if c in labeled.columns]
    for col in cat_cols:
        labeled[col] = labeled[col].astype("string").fillna("UNKNOWN").str.strip().str.upper()

    X = labeled[num_cols + cat_cols].copy()
    return X, y, num_cols, cat_cols


def build_preprocessor(num_cols: list[str], cat_cols: list[str], n_rows: int) -> ColumnTransformer:
    min_freq = 2 if n_rows >= 100 else None
    num_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    cat_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore", min_frequency=min_freq, sparse_output=False)),
    ])
    return ColumnTransformer([
        ("num", num_pipe, num_cols),
        ("cat", cat_pipe, cat_cols),
    ])


def extract_feature_importance(pipeline: Pipeline, top_n: int = 12) -> list[dict[str, Any]]:
    pre = pipeline.named_steps["preprocessor"]
    clf = pipeline.named_steps["classifier"]
    names = [n.replace("num__", "").replace("cat__", "") for n in pre.get_feature_names_out()]
    if hasattr(clf, "feature_importances_"):
        scores = clf.feature_importances_
    elif hasattr(clf, "coef_"):
        scores = np.abs(clf.coef_[0])
    else:
        return []
    pairs = sorted(zip(names, scores), key=lambda x: x[1], reverse=True)[:top_n]
    return [{"feature": name, "importance": round(float(score), 4)} for name, score in pairs]


def evaluate_models(
    X: pd.DataFrame,
    y: pd.Series,
    num_cols: list[str],
    cat_cols: list[str],
) -> tuple[str, Pipeline, dict[str, Any]]:
    class_counts = y.value_counts().to_dict()
    minority = min(class_counts.values()) if len(class_counts) == 2 else 0
    if minority < 2:
        raise ValueError(
            f"Need at least 2 samples in each class for cross-validation; got {class_counts}."
        )

    n_splits = min(5, minority)
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)

    candidates = {
        "Logistic Regression": LogisticRegression(class_weight="balanced", max_iter=1000, C=0.5),
        "Random Forest": RandomForestClassifier(
            n_estimators=200,
            max_depth=6,
            class_weight="balanced",
            random_state=42,
        ),
    }

    results: dict[str, dict[str, Any]] = {}
    best_name = ""
    best_score = -1.0
    best_pipeline: Pipeline | None = None

    for name, clf in candidates.items():
        pipe = Pipeline([
            ("preprocessor", build_preprocessor(num_cols, cat_cols, len(y))),
            ("classifier", clf),
        ])
        probs = cross_val_predict(pipe, X, y, cv=cv, method="predict_proba")[:, 1]
        preds = (probs >= 0.5).astype(int)
        auc = float(roc_auc_score(y, probs))
        f1 = float(f1_score(y, preds, zero_division=0))
        metrics = {
            "accuracy": round(float(accuracy_score(y, preds)), 3),
            "precision": round(float(precision_score(y, preds, zero_division=0)), 3),
            "recall": round(float(recall_score(y, preds, zero_division=0)), 3),
            "f1": round(f1, 3),
            "roc_auc": round(auc, 3),
            "confusion_matrix": confusion_matrix(y, preds).tolist(),
        }
        results[name] = metrics
        score = auc if not np.isnan(auc) else f1
        if score > best_score:
            best_score = score
            best_name = name
            best_pipeline = pipe

    assert best_pipeline is not None
    best_pipeline.fit(X, y)

    # Sanity check: predicted probabilities stay in [0, 1] and match input length.
    sample_probs = best_pipeline.predict_proba(X.head(5))[:, 1]
    assert len(sample_probs) == min(5, len(X))
    assert np.all((sample_probs >= 0.0) & (sample_probs <= 1.0))

    metadata = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "selected_model": best_name,
        "cv_folds": n_splits,
        "total_labeled_rows": int(len(y)),
        "class_balance": {"non_damaging": int(class_counts.get(0, 0)), "damaging": int(class_counts.get(1, 0))},
        "numeric_features": num_cols,
        "categorical_features": cat_cols,
        "model_comparison": results,
        "top_features": extract_feature_importance(best_pipeline),
        # Prototype warning shown in the dashboard until more FAA years are supplied.
        "is_prototype": len(y) < 500,
    }
    return best_name, best_pipeline, metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--out-dir", type=Path, default=MODELS_DIR)
    args = parser.parse_args()

    X, y, num_cols, cat_cols = load_training_data(args.input)
    best_name, best_pipeline, metadata = evaluate_models(X, y, num_cols, cat_cols)

    # Store dropdown options observed during training for the Streamlit predictor form.
    options = {col: sorted(X[col].dropna().unique().tolist()) for col in cat_cols}
    bundle = {"pipeline": best_pipeline, "metadata": metadata, "options": options}

    args.out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, args.out_dir / "risk_model.joblib")
    (args.out_dir / "model_metrics.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )

    print(f"Trained on {len(y)} labeled rows ({metadata['class_balance']})")
    print(f"Best model ({metadata['cv_folds']}-fold Stratified CV): {best_name}")
    for name, m in metadata["model_comparison"].items():
        print(f"  - {name}: ROC-AUC={m['roc_auc']}, F1={m['f1']}, Acc={m['accuracy']}")
    if metadata["is_prototype"]:
        print("NOTE: Small dataset (<500 labeled rows). Metrics are prototype-only; add multi-year FAA data.")
    print(f"Saved model and metrics to {args.out_dir}")


if __name__ == "__main__":
    main()
