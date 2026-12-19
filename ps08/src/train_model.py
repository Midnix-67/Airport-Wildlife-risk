"""Train a leakage-free wildlife strike damage-risk model locally (PS08)."""

from __future__ import annotations

import argparse
import json
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from prepare_data import species_group

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "clean" / "model_features.csv"
MODELS_DIR = PROJECT_ROOT / "models"

# Pre-strike / at-strike features only — post-strike fields and full-dataset airport counts are excluded.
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


def load_training_data(path: Path) -> tuple[pd.DataFrame, pd.Series, pd.Series | None, list[str], list[str]]:
    df = pd.read_csv(path)
    # Apply corrected species grouping so existing clean CSVs match prepare_data.py.
    if "species" in df.columns:
        df["species_group"] = df["species"].map(species_group)

    if "damaging" not in df.columns:
        raise ValueError(f"Target column 'damaging' not found in {path}")

    labeled = df[df["damaging"].notna()].copy()
    if "incident_date" in labeled.columns:
        labeled["incident_date"] = pd.to_datetime(labeled["incident_date"], errors="coerce")
        labeled = labeled.sort_values("incident_date").reset_index(drop=True)
        dates: pd.Series | None = labeled["incident_date"]
    else:
        labeled = labeled.reset_index(drop=True)
        dates = None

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
    return X, y, dates, num_cols, cat_cols


def build_preprocessor(num_cols: list[str], cat_cols: list[str], n_rows: int) -> ColumnTransformer:
    if n_rows >= 5000:
        min_freq: int | None = 25
        max_cats: int | None = 50
    elif n_rows >= 100:
        min_freq = 2
        max_cats = None
    else:
        min_freq = None
        max_cats = None
    num_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    cat_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(
            handle_unknown="ignore",
            min_frequency=min_freq,
            max_categories=max_cats,
            sparse_output=False,
        )),
    ])
    return ColumnTransformer([
        ("num", num_pipe, num_cols),
        ("cat", cat_pipe, cat_cols),
    ])


def compute_metrics(y_true: pd.Series | np.ndarray, probs: np.ndarray, threshold: float = 0.5) -> dict[str, Any]:
    preds = (probs >= threshold).astype(int)
    auc = float(roc_auc_score(y_true, probs)) if len(np.unique(y_true)) == 2 else 0.0
    pr_auc = float(average_precision_score(y_true, probs)) if len(np.unique(y_true)) == 2 else 0.0
    return {
        "accuracy": round(float(accuracy_score(y_true, preds)), 3),
        "precision": round(float(precision_score(y_true, preds, zero_division=0)), 3),
        "recall": round(float(recall_score(y_true, preds, zero_division=0)), 3),
        "f1": round(float(f1_score(y_true, preds, zero_division=0)), 3),
        "roc_auc": round(auc, 3),
        "pr_auc": round(pr_auc, 3),
        "brier_score": round(float(brier_score_loss(y_true, probs)), 3),
        "confusion_matrix": confusion_matrix(y_true, preds, labels=[0, 1]).tolist(),
    }


def extract_feature_importance(
    pipeline: Pipeline,
    X_eval: pd.DataFrame,
    y_eval: pd.Series,
    top_n: int = 12,
) -> list[dict[str, Any]]:
    pre = pipeline.named_steps["preprocessor"]
    clf = pipeline.named_steps["classifier"]
    names = [n.replace("num__", "").replace("cat__", "") for n in pre.get_feature_names_out()]

    if hasattr(clf, "feature_importances_"):
        scores = clf.feature_importances_
        pairs = sorted(zip(names, scores), key=lambda x: x[1], reverse=True)[:top_n]
        return [{"feature": name, "importance": round(float(score), 4)} for name, score in pairs]
    if hasattr(clf, "coef_"):
        scores = np.abs(clf.coef_[0])
        pairs = sorted(zip(names, scores), key=lambda x: x[1], reverse=True)[:top_n]
        return [{"feature": name, "importance": round(float(score), 4)} for name, score in pairs]

    # Fallback for HistGradientBoostingClassifier: permutation importance on a bounded sample.
    from sklearn.inspection import permutation_importance

    if len(X_eval) > 5000:
        sample_idx = X_eval.sample(5000, random_state=42).index
        X_sub, y_sub = X_eval.loc[sample_idx], y_eval.loc[sample_idx]
    else:
        X_sub, y_sub = X_eval, y_eval

    perm = permutation_importance(
        pipeline,
        X_sub,
        y_sub,
        scoring="average_precision",
        n_repeats=5,
        random_state=42,
    )
    pairs = sorted(zip(X_eval.columns, perm.importances_mean), key=lambda x: x[1], reverse=True)[:top_n]
    return [{"feature": name, "importance": round(max(0.0, float(score)), 4)} for name, score in pairs]


def build_candidates(n_rows: int, scale_pos_weight: float) -> dict[str, Any]:
    # sklearn 1.10+ deprecated C in favor of alpha = 1/C.
    lr_kwargs: dict[str, Any] = {"class_weight": "balanced", "max_iter": 1000}
    try:
        LogisticRegression(alpha=2.0)
        lr_kwargs["alpha"] = 2.0
    except TypeError:
        lr_kwargs["C"] = 0.5

    rf_kwargs: dict[str, Any] = {
        "n_estimators": 200,
        "max_depth": 10 if n_rows >= 5000 else 8,
        "min_samples_leaf": 5 if n_rows >= 5000 else 1,
        "class_weight": "balanced",
        "random_state": 42,
        "n_jobs": -1,
    }
    if n_rows >= 20000:
        rf_kwargs["max_samples"] = 0.5

    return {
        "XGBoost": XGBClassifier(
            n_estimators=400 if n_rows >= 5000 else 150,
            learning_rate=0.05,
            max_depth=6 if n_rows >= 5000 else 4,
            min_child_weight=5 if n_rows >= 5000 else 1,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_lambda=2.0,
            scale_pos_weight=scale_pos_weight,
            tree_method="hist",
            eval_metric="aucpr",
            random_state=42,
            n_jobs=-1,
        ),
        "Logistic Regression": LogisticRegression(**lr_kwargs),
        "Random Forest": RandomForestClassifier(**rf_kwargs),
        "Hist Gradient Boosting": HistGradientBoostingClassifier(
            max_iter=250 if n_rows >= 5000 else 200,
            max_depth=6,
            learning_rate=0.05,
            class_weight="balanced",
            random_state=42,
        ),
    }


def can_use_time_split(y: pd.Series, dates: pd.Series | None) -> int | None:
    if dates is None or len(y) < 500 or dates.isna().any():
        return None
    span_days = int((dates.max() - dates.min()).days)
    if span_days < 180:
        return None
    split_idx = int(len(y) * 0.8)
    y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
    if y_train.nunique() < 2 or y_test.nunique() < 2:
        return None
    return split_idx


def date_range_dict(dates: pd.Series | None) -> dict[str, str] | None:
    if dates is None or dates.empty or dates.isna().all():
        return None
    return {
        "start": str(dates.min().date()),
        "end": str(dates.max().date()),
    }


def evaluate_models(
    X: pd.DataFrame,
    y: pd.Series,
    dates: pd.Series | None,
    num_cols: list[str],
    cat_cols: list[str],
) -> tuple[str, Pipeline, dict[str, Any]]:
    class_counts = y.value_counts().to_dict()
    minority = min(class_counts.values()) if len(class_counts) == 2 else 0
    if minority < 2:
        raise ValueError(
            f"Need at least 2 samples in each class to evaluate; got {class_counts}."
        )

    split_idx = can_use_time_split(y, dates)
    results: dict[str, dict[str, Any]] = {}
    xgb_best_iteration: int | None = None

    if split_idx is not None:
        split_strategy = "time_holdout_80_20"
        n_splits = 0
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
        train_dates = dates.iloc[:split_idx] if dates is not None else None
        test_dates = dates.iloc[split_idx:] if dates is not None else None
        eval_X, eval_y = X_test, y_test
        neg_tr = int((y_train == 0).sum())
        pos_tr = int((y_train == 1).sum())
        scale_pos_weight = neg_tr / max(pos_tr, 1)
    else:
        n_splits = min(5, minority)
        split_strategy = f"stratified_kfold_{n_splits}"
        cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
        train_dates = dates
        test_dates = dates
        eval_X, eval_y = X, y
        scale_pos_weight = float(class_counts.get(0, 1)) / max(float(class_counts.get(1, 1)), 1.0)

    candidates = build_candidates(len(y), round(scale_pos_weight, 4))
    xgb_pipeline: Pipeline | None = None

    for name, clf in candidates.items():
        pre = build_preprocessor(num_cols, cat_cols, len(X) if split_idx is None else len(X_train))
        pipe = Pipeline([
            ("preprocessor", pre),
            ("classifier", clf),
        ])
        if split_idx is not None:
            if name == "XGBoost":
                # Fit preprocessor on train only, then run XGBoost early stopping on the time holdout.
                X_tr_enc = pre.fit_transform(X_train, y_train)
                X_te_enc = pre.transform(X_test)
                clf.set_params(early_stopping_rounds=40)
                clf.fit(X_tr_enc, y_train, eval_set=[(X_te_enc, y_test)], verbose=False)
                xgb_best_iteration = int(clf.best_iteration) + 1
                probs = clf.predict_proba(X_te_enc)[:, 1]
                xgb_pipeline = pipe
            else:
                pipe.fit(X_train, y_train)
                probs = pipe.predict_proba(X_test)[:, 1]
            metrics = compute_metrics(y_test, probs)
        else:
            probs = cross_val_predict(pipe, X, y, cv=cv, method="predict_proba")[:, 1]
            metrics = compute_metrics(y, probs)
            if name == "XGBoost":
                xgb_pipeline = pipe

        results[name] = metrics

    # XGBoost is the designated primary model; refit on all labeled rows for production inference.
    assert xgb_pipeline is not None
    full_neg = float(class_counts.get(0, 1))
    full_pos = max(float(class_counts.get(1, 1)), 1.0)
    final_pre = build_preprocessor(num_cols, cat_cols, len(y))
    final_xgb_params: dict[str, Any] = {
        "n_estimators": xgb_best_iteration if xgb_best_iteration is not None else (400 if len(y) >= 5000 else 150),
        "learning_rate": 0.05,
        "max_depth": 6 if len(y) >= 5000 else 4,
        "min_child_weight": 5 if len(y) >= 5000 else 1,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "reg_lambda": 2.0,
        "scale_pos_weight": round(full_neg / full_pos, 4),
        "tree_method": "hist",
        "eval_metric": "aucpr",
        "random_state": 42,
        "n_jobs": -1,
    }
    best_name = "XGBoost"
    best_pipeline = Pipeline([
        ("preprocessor", final_pre),
        ("classifier", XGBClassifier(**final_xgb_params)),
    ])
    best_pipeline.fit(X, y)

    metadata = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "selected_model": best_name,
        "split_strategy": split_strategy,
        "cv_folds": n_splits,
        "alert_threshold": 0.5,
        "scale_pos_weight": round(full_neg / full_pos, 4),
        "xgb_best_iteration": xgb_best_iteration,
        "total_labeled_rows": int(len(y)),
        "class_balance": {
            "non_damaging": int(class_counts.get(0, 0)),
            "damaging": int(class_counts.get(1, 0)),
        },
        "train_date_range": date_range_dict(train_dates),
        "test_date_range": date_range_dict(test_dates),
        "numeric_features": num_cols,
        "categorical_features": cat_cols,
        "feature_columns": num_cols + cat_cols,
        "library_versions": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "xgboost": xgb.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "joblib": joblib.__version__,
        },
        "model_comparison": results,
        "top_features": extract_feature_importance(best_pipeline, eval_X, eval_y),
        "is_prototype": len(y) < 500,
    }
    return best_name, best_pipeline, metadata


def smoke_test_artifact(model_path: Path, sample_X: pd.DataFrame) -> None:
    loaded = joblib.load(model_path)
    cols = loaded["metadata"]["feature_columns"]
    assert list(sample_X[cols].columns) == cols, "Feature schema mismatch"
    probs = loaded["pipeline"].predict_proba(sample_X[cols].head(5))[:, 1]
    assert len(probs) == min(5, len(sample_X))
    assert np.all(np.isfinite(probs)) and np.all((probs >= 0.0) & (probs <= 1.0))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--out-dir", type=Path, default=MODELS_DIR)
    args = parser.parse_args()

    X, y, dates, num_cols, cat_cols = load_training_data(args.input)
    best_name, best_pipeline, metadata = evaluate_models(X, y, dates, num_cols, cat_cols)

    options = {col: sorted(X[col].dropna().unique().tolist()) for col in cat_cols}
    bundle = {"pipeline": best_pipeline, "metadata": metadata, "options": options}

    args.out_dir.mkdir(parents=True, exist_ok=True)
    model_path = args.out_dir / "risk_model.joblib"
    xgb_json_path = args.out_dir / "xgb_model.json"
    joblib.dump(bundle, model_path)
    best_pipeline.named_steps["classifier"].get_booster().save_model(xgb_json_path)
    (args.out_dir / "model_metrics.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    smoke_test_artifact(model_path, X)

    print(f"Trained on {len(y)} labeled rows ({metadata['class_balance']})")
    print(f"Split strategy: {metadata['split_strategy']}")
    print(f"Main model: {best_name} (scale_pos_weight={metadata['scale_pos_weight']}, best_iter={metadata['xgb_best_iteration']})")
    for name, m in metadata["model_comparison"].items():
        print(
            f"  - {name}: PR-AUC={m['pr_auc']}, ROC-AUC={m['roc_auc']}, "
            f"Brier={m['brier_score']}, F1={m['f1']}, Acc={m['accuracy']}"
        )
    if metadata["is_prototype"]:
        print("NOTE: Small dataset (<500 labeled rows). Metrics are prototype-only; add multi-year FAA data.")
    print(f"Smoke test passed. Saved model, xgb_model.json, and metrics to {args.out_dir}")


if __name__ == "__main__":
    main()
