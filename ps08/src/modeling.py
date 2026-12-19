"""Shared preprocessing, feature definitions, and evaluation helpers (PS08)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

# Pre-strike / at-strike features only.
# Excluded from model_features.csv: incident_date (split key), airport (dup of airport_id),
# airport_strike_count (computed across full dataset -> leakage), raw height/speed/num_struck
# (represented cleanly via bands with explicit UNKNOWN), species (high cardinality; grouped), damaging (target).
NUMERIC_FEATURES = ["year", "month", "quarter", "is_weekend"]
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


def prepare_feature_frame(
    df: pd.DataFrame,
    num_cols: list[str],
    cat_cols: list[str],
) -> pd.DataFrame:
    """Standardize numeric/binary and categorical feature dtypes cleanly."""
    X = df.copy()
    if "is_weekend" in X.columns:
        X["is_weekend"] = X["is_weekend"].map(
            lambda v: 1.0 if str(v).strip().lower() in ("true", "1", "yes") else 0.0
        )
    for col in num_cols:
        if col not in X.columns:
            X[col] = np.nan
        else:
            X[col] = pd.to_numeric(X[col], errors="coerce")
    for col in cat_cols:
        if col not in X.columns:
            X[col] = "UNKNOWN"
        else:
            X[col] = (
                X[col]
                .astype("string")
                .fillna("UNKNOWN")
                .str.strip()
                .str.upper()
                .replace({"": "UNKNOWN", "NAN": "UNKNOWN", "NONE": "UNKNOWN"})
            )
    return X[num_cols + cat_cols].copy()


def make_preprocessor(X: pd.DataFrame, scale: bool = False) -> ColumnTransformer:
    """Build shared ColumnTransformer for Task 3 (fit inside Pipeline only)."""
    num_cols = [c for c in NUMERIC_FEATURES if c in X.columns]
    cat_cols = [c for c in CATEGORICAL_FEATURES if c in X.columns]
    n_rows = len(X)

    num_steps: list[tuple[str, Any]] = [("imputer", SimpleImputer(strategy="median"))]
    if scale:
        num_steps.append(("scaler", StandardScaler()))

    min_freq: int | None = 25 if n_rows >= 5000 else (2 if n_rows >= 100 else None)
    max_cats: int | None = 50 if n_rows >= 5000 else None
    handle_unk = "infrequent_if_exist" if (min_freq is not None or max_cats is not None) else "ignore"
    cat_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="constant", fill_value="UNKNOWN")),
        ("encoder", OneHotEncoder(
            handle_unknown=handle_unk,
            min_frequency=min_freq,
            max_categories=max_cats,
            sparse_output=False,
        )),
    ])
    return ColumnTransformer([
        ("num", Pipeline(num_steps), num_cols),
        ("cat", cat_pipe, cat_cols),
    ])


def risk_category(score: float, high_cutoff: float, medium_cutoff: float) -> str:
    """Map numeric risk score to Low / Medium / High using validation-derived cut-offs."""
    if score >= high_cutoff:
        return "High"
    if score >= medium_cutoff:
        return "Medium"
    return "Low"


def bootstrap_ci(
    y_true: np.ndarray,
    probs: np.ndarray,
    threshold: float,
    n_resamples: int = 500,
    seed: int = 42,
) -> dict[str, tuple[float, float]]:
    """Compute 95% bootstrap confidence intervals for PR-AUC and recall on test."""
    rng = np.random.default_rng(seed)
    n = len(y_true)
    pr_aucs: list[float] = []
    recalls: list[float] = []
    for _ in range(n_resamples):
        idx = rng.integers(0, n, size=n)
        yb = y_true[idx]
        if len(np.unique(yb)) < 2:
            continue
        pb = probs[idx]
        pr_aucs.append(float(average_precision_score(yb, pb)))
        recalls.append(float(recall_score(yb, (pb >= threshold).astype(int), zero_division=0)))

    def ci(vals: list[float]) -> tuple[float, float]:
        if not vals:
            return (0.0, 0.0)
        return (round(float(np.percentile(vals, 2.5)), 3), round(float(np.percentile(vals, 97.5)), 3))

    return {"pr_auc_ci95": ci(pr_aucs), "recall_ci95": ci(recalls)}
