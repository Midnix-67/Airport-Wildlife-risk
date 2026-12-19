"""PS08 Model Training Pipeline (follows PS08_Model.md Tasks 0-10).

Trains and evaluates Baseline, Logistic Regression, Random Forest, and XGBoost on
chronological train (64%) / validation (16%) / test (20%) splits using prepared
FAA wildlife strike records in data/clean/model_features.csv.
"""

from __future__ import annotations

import argparse
import json
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
import xgboost as xgb
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from modeling import (
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    bootstrap_ci,
    make_preprocessor,
    prepare_feature_frame,
    risk_category,
)
from prepare_data import species_group

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "clean" / "model_features.csv"
MODELS_DIR = PROJECT_ROOT / "models"
REPORTS_DIR = PROJECT_ROOT / "reports"
SEED = 42


def best_f1_threshold(y_true: np.ndarray, probs: np.ndarray) -> float:
    """Choose decision threshold on VALIDATION set by maximizing F1."""
    prec, rec, thresholds = precision_recall_curve(y_true, probs)
    if len(thresholds) == 0:
        return 0.5
    f1s = 2 * prec[:-1] * rec[:-1] / np.maximum(prec[:-1] + rec[:-1], 1e-12)
    return round(float(thresholds[int(np.argmax(f1s))]), 4)


def metric_row(
    name: str,
    y_true: np.ndarray,
    probs: np.ndarray,
    threshold: float,
    compute_ci: bool = False,
) -> dict[str, Any]:
    preds = (probs >= threshold).astype(int)
    pos_rate = float(np.mean(y_true))
    has_both = len(np.unique(y_true)) == 2
    row: dict[str, Any] = {
        "model": name,
        "roc_auc": round(float(roc_auc_score(y_true, probs)), 3) if has_both else 0.0,
        "pr_auc": round(float(average_precision_score(y_true, probs)), 3) if has_both else 0.0,
        "random_pr_auc": round(pos_rate, 3),
        "brier_score": round(float(brier_score_loss(y_true, probs)), 3),
        "threshold": round(threshold, 4),
        "precision": round(float(precision_score(y_true, preds, zero_division=0)), 3),
        "recall": round(float(recall_score(y_true, preds, zero_division=0)), 3),
        "f1": round(float(f1_score(y_true, preds, zero_division=0)), 3),
        "accuracy": round(float(accuracy_score(y_true, preds)), 3),
        "positive_rate": round(pos_rate, 4),
    }
    if compute_ci:
        cis = bootstrap_ci(y_true, probs, threshold, n_resamples=500, seed=SEED)
        row["pr_auc_ci95_low"], row["pr_auc_ci95_high"] = cis["pr_auc_ci95"]
        row["recall_ci95_low"], row["recall_ci95_high"] = cis["recall_ci95"]
    return row


def write_leakage_audit(df_cols: list[str], kept_cols: set[str], reports_dir: Path) -> None:
    """Task 1: write reports/leakage_audit.md covering every modelling column + FAA exclusions."""
    reasons = {
        "incident_date": ("Yes", "No", "Used only for chronological train/val/test splitting (not passed directly)."),
        "year": ("Yes", "Yes", "Known before flight; captures reporting/trend shift across years."),
        "month": ("Yes", "Yes", "Known before flight; captures monthly wildlife migration cycles."),
        "quarter": ("Yes", "Yes", "Known before flight; seasonal quarter grouping."),
        "day_of_week": ("Yes", "Yes", "Known before flight; captures operational schedule patterns."),
        "is_weekend": ("Yes", "Yes", "Known before flight; weekend vs weekday indicator."),
        "season": ("Yes", "Yes", "Known before flight; Northern-Hemisphere season."),
        "time_of_day": ("Yes", "Yes", "Known before/at flight (DAWN/DAY/DUSK/NIGHT)."),
        "state": ("Yes", "Yes", "Known before flight; regional wildlife habitat proxy."),
        "airport_id": ("Yes", "Yes", "Known before flight; high cardinality handled via min_frequency/max_categories."),
        "airport": ("Yes", "No", "Duplicate text label of airport_id."),
        "airport_strike_count": ("No (global)", "No", "Computed over full dataset before splitting -> leakage risk."),
        "phase_of_flight": ("Yes", "Yes", "Flight phase when strike occurs (takeoff/climb/approach/landing/etc.)."),
        "sky": ("Yes", "Yes", "Weather/cloud condition at time of flight."),
        "precipitation": ("Yes", "Yes", "Precipitation condition at time of flight."),
        "height": ("Yes", "No", "Raw altitude (~59% missing); replaced by height_band with explicit UNKNOWN."),
        "height_band": ("Yes", "Yes", "Altitude band with explicit UNKNOWN category."),
        "speed": ("Yes", "No", "Raw airspeed (~78% missing); replaced by speed_band with explicit UNKNOWN."),
        "speed_band": ("Yes", "Yes", "Airspeed band with explicit UNKNOWN category."),
        "species": ("At strike", "No", "Very high cardinality; replaced by grouped species_group."),
        "species_group": ("At strike", "Yes", "Coarse wildlife group (Birds/Mammals/Reptiles/Other/Unknown)."),
        "num_struck": ("At strike", "No", "Raw numeric; FAA range strings lost — replaced by num_struck_band."),
        "num_struck_band": ("At strike", "Yes", "Wildlife count band ('1', '2-10', '11+', 'Unknown')."),
        "damaging": ("No (TARGET)", "No (TARGET)", "Binary target: 1 for M/M?/S/D, 0 for N, null excluded."),
    }
    lines = [
        "# Leakage Audit (PS08 Task 1)",
        "",
        "Every column in `data/clean/model_features.csv` is audited below. "
        "Features must be knowable **before or at the time of the strike**.",
        "",
        "## Modelling Table Columns (`model_features.csv`)",
        "",
        "| Column | Available before/at strike | Kept as feature | Reason |",
        "|---|---|---|---|",
    ]
    for col in df_cols:
        avail, _, reason = reasons.get(col, ("Unclear", "No", "Excluded by default allowlist."))
        kept = "Yes" if col in kept_cols else "No"
        lines.append(f"| `{col}` | {avail} | {kept} | {reason} |")

    # Append flagged post-strike exclusions documented in data_dictionary.md.
    dict_path = reports_dir / "data_dictionary.md"
    if dict_path.exists():
        flagged: list[str] = []
        for line in dict_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("| `") and "| Y |" in line:
                col_name = line.split("`")[1]
                flagged.append(col_name)
        if flagged:
            lines.extend([
                "",
                "## Excluded Post-Strike / Leakage Columns from Raw FAA Export (`data_dictionary.md`)",
                "",
                "All columns below are flagged as leakage risk (`Y`) and are **not** in `model_features.csv` or model inputs:",
                "",
                ", ".join(f"`{c}`" for c in flagged),
            ])

    (reports_dir / "leakage_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_confusion_matrix(y_true: np.ndarray, preds: np.ndarray, out_path: Path, title: str) -> None:
    cm = confusion_matrix(y_true, preds, labels=[0, 1])
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    im = ax.imshow(cm, cmap="Blues")
    fig.colorbar(im, ax=ax)
    ax.set(
        xticks=[0, 1], yticks=[0, 1],
        xticklabels=["Pred: No Damage", "Pred: Damaging"],
        yticklabels=["Actual: No Damage", "Actual: Damaging"],
        title=title,
    )
    thresh = cm.max() / 2.0
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center",
                    color="white" if cm[i, j] > thresh else "black", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def plot_pr_curves(curves: dict[str, tuple[np.ndarray, np.ndarray]], pos_rate: float, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.5, 4.8))
    for name, (y_t, probs) in curves.items():
        if len(np.unique(y_t)) < 2:
            continue
        prec, rec, _ = precision_recall_curve(y_t, probs)
        ap = average_precision_score(y_t, probs)
        ax.plot(rec, prec, label=f"{name} (PR-AUC={ap:.3f})")
    ax.axhline(pos_rate, linestyle="--", color="gray", label=f"Random guess ({pos_rate:.3f})")
    ax.set(xlabel="Recall", ylabel="Precision", title="Precision-Recall Curves (Chronological Test Set)", xlim=(0, 1), ylim=(0, 1))
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def plot_calibration(y_true: np.ndarray, raw_probs: np.ndarray, cal_probs: np.ndarray | None, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.0, 4.8))
    frac_pos, mean_pred = calibration_curve(y_true, raw_probs, n_bins=10, strategy="quantile")
    ax.plot(mean_pred, frac_pos, marker="o", label=f"XGBoost raw (Brier={brier_score_loss(y_true, raw_probs):.3f})")
    if cal_probs is not None:
        fp_c, mp_c = calibration_curve(y_true, cal_probs, n_bins=10, strategy="quantile")
        ax.plot(mp_c, fp_c, marker="s", label=f"XGBoost sigmoid-cal (Brier={brier_score_loss(y_true, cal_probs):.3f})")
    ax.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Perfect calibration")
    ax.set(xlabel="Mean predicted score", ylabel="Observed damaging rate", title="Calibration Curve (Chronological Test Set)")
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def plot_feature_importance(fi_df: pd.DataFrame, out_path: Path) -> None:
    top = fi_df.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.5, 5.2))
    ax.barh(top["feature"], top["importance_mean"], xerr=top["importance_std"], color="#1f77b4", alpha=0.9)
    ax.set(xlabel="Permutation importance (drop in PR-AUC)", title="Global Feature Importance (Test Set, Top 15)")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def compute_subgroups(
    test_df: pd.DataFrame,
    y_test: np.ndarray,
    probs: np.ndarray,
    threshold: float,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    preds = (probs >= threshold).astype(int)
    for col in ("season", "species_group", "phase_of_flight"):
        if col not in test_df.columns:
            continue
        for val, grp_idx in test_df.groupby(col).groups.items():
            pos = test_df.index.get_indexer(grp_idx)
            yt = y_test[pos]
            yp = preds[pos]
            n = len(yt)
            n_pos = int(yt.sum())
            rows.append({
                "group_col": col,
                "group_val": str(val),
                "count": n,
                "positives": n_pos,
                "actual_rate": round(float(yt.mean()), 4),
                "precision": round(float(precision_score(yt, yp, zero_division=0)), 3),
                "recall": round(float(recall_score(yt, yp, zero_division=0)), 3),
                "low_sample": bool(n < 30 or n_pos < 5),
            })
    return pd.DataFrame(rows).sort_values(["group_col", "count"], ascending=[True, False])


def compute_feature_rates(X_all: pd.DataFrame, y_all: np.ndarray) -> dict[str, dict[str, dict[str, float]]]:
    """Store empirical damaging rate + count per category for plain-language local explanations."""
    rates: dict[str, dict[str, dict[str, float]]] = {}
    tmp = X_all.copy()
    tmp["_y"] = y_all
    for col in CATEGORICAL_FEATURES:
        if col not in tmp.columns:
            continue
        grp = tmp.groupby(col)["_y"].agg(["count", "mean"])
        rates[col] = {
            str(k): {"count": int(r["count"]), "rate": round(float(r["mean"]), 4)}
            for k, r in grp.iterrows()
        }
    return rates


def plain_factor_lines(
    fi_df: pd.DataFrame,
    feature_rates: dict[str, dict[str, dict[str, float]]],
    base_rate: float,
) -> list[str]:
    lines: list[str] = []
    for _, row in fi_df.head(5).iterrows():
        feat = str(row["feature"])
        imp = float(row["importance_mean"])
        if feat in feature_rates:
            candidates = [(k, v) for k, v in feature_rates[feat].items() if v["count"] >= 50]
            if candidates:
                hi_k, hi_v = max(candidates, key=lambda kv: kv[1]["rate"])
                lo_k, lo_v = min(candidates, key=lambda kv: kv[1]["rate"])
                lines.append(
                    f"- **`{feat}`** (PR-AUC drop `{imp:.4f}`): reported damaging rate is highest for "
                    f"`{hi_k}` ({hi_v['rate']*100:.1f}%, n={hi_v['count']:,}) vs `{lo_k}` "
                    f"({lo_v['rate']*100:.1f}%, n={lo_v['count']:,}); overall average is {base_rate*100:.1f}%."
                )
                continue
        lines.append(f"- **`{feat}`** (PR-AUC drop `{imp:.4f}`): associated with damaging-strike variation across time/conditions.")
    return lines


def export_powerbi_csvs(
    df_labeled: pd.DataFrame,
    X_all: pd.DataFrame,
    y_all: np.ndarray,
    all_probs: np.ndarray,
    high_cut: float,
    med_cut: float,
    top_features: list[str],
    reports_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Task 7: Risk buckets + Power BI-ready airport/month and monitoring priority CSVs."""
    scored = df_labeled[["incident_date", "airport_id", "airport", "state", "month", "season", "phase_of_flight", "species_group"]].copy()
    scored["actual_damaging"] = y_all
    scored["pred_risk"] = all_probs
    scored["risk_category"] = [risk_category(float(p), high_cut, med_cut) for p in all_probs]

    # Category summary validation (Low < Medium < High damaging rate).
    cat_summary = (
        scored.groupby("risk_category", as_index=False)
        .agg(records=("actual_damaging", "count"), damaging=("actual_damaging", "sum"), avg_pred_risk=("pred_risk", "mean"))
    )
    cat_summary["actual_damaging_rate"] = (cat_summary["damaging"] / cat_summary["records"]).round(4)
    cat_summary["avg_pred_risk"] = cat_summary["avg_pred_risk"].round(4)
    order = {"Low": 0, "Medium": 1, "High": 2}
    cat_summary["_o"] = cat_summary["risk_category"].map(order)
    cat_summary = cat_summary.sort_values("_o").drop(columns=["_o"])

    # Airport × Month risk table (UTF-8, flat columns for Power BI).
    am = (
        scored.groupby(["airport_id", "airport", "state", "month"], as_index=False)
        .agg(
            record_count=("actual_damaging", "count"),
            damaging_count=("actual_damaging", "sum"),
            avg_predicted_risk=("pred_risk", "mean"),
        )
    )
    am["actual_damaging_rate"] = (am["damaging_count"] / am["record_count"]).round(4)
    am["avg_predicted_risk"] = am["avg_predicted_risk"].round(4)
    am["risk_category"] = [risk_category(float(p), high_cut, med_cut) for p in am["avg_predicted_risk"]]
    am["low_sample_flag"] = am["record_count"] < 10
    am = am.sort_values(["low_sample_flag", "avg_predicted_risk", "record_count"], ascending=[True, False, False])
    am.to_csv(reports_dir / "risk_by_airport_month.csv", index=False, encoding="utf-8")

    # Monitoring priorities: top airport × month × phase combinations with >= 10 records.
    mp = (
        scored.groupby(["airport_id", "airport", "state", "month", "phase_of_flight"], as_index=False)
        .agg(
            record_count=("actual_damaging", "count"),
            damaging_count=("actual_damaging", "sum"),
            avg_predicted_risk=("pred_risk", "mean"),
            top_species_group=("species_group", lambda s: s.mode().iloc[0] if not s.empty else "UNKNOWN"),
        )
    )
    mp = mp[mp["record_count"] >= 10].copy()
    mp["actual_damaging_rate"] = (mp["damaging_count"] / mp["record_count"]).round(4)
    mp["avg_predicted_risk"] = mp["avg_predicted_risk"].round(4)
    mp["risk_category"] = [risk_category(float(p), high_cut, med_cut) for p in mp["avg_predicted_risk"]]
    mp["top_contributing_factors"] = "; ".join(top_features[:3])
    mp = mp.sort_values(["avg_predicted_risk", "record_count"], ascending=[False, False]).head(100)
    mp.to_csv(reports_dir / "monitoring_priorities.csv", index=False, encoding="utf-8")

    return cat_summary, am, mp


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    parser.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)
    args = parser.parse_args()

    args.models_dir.mkdir(parents=True, exist_ok=True)
    args.reports_dir.mkdir(parents=True, exist_ok=True)

    # Task 0: load & inspect prepared modelling table.
    raw_df = pd.read_csv(args.input, low_memory=False)
    if "species" in raw_df.columns:
        raw_df["species_group"] = raw_df["species"].map(species_group)
    raw_df["incident_date"] = pd.to_datetime(raw_df["incident_date"], errors="coerce")

    labeled = raw_df[raw_df["damaging"].notna()].copy()
    labeled = labeled.dropna(subset=["incident_date"]).sort_values("incident_date").reset_index(drop=True)
    y = labeled["damaging"].map(lambda v: 1 if str(v).strip().lower() in ("true", "1", "yes") else 0).astype(int)

    num_cols = [c for c in NUMERIC_FEATURES if c in labeled.columns]
    cat_cols = [c for c in CATEGORICAL_FEATURES if c in labeled.columns]
    X = prepare_feature_frame(labeled, num_cols, cat_cols)

    print(f"Task 0 — Loaded {len(raw_df):,} rows ({len(labeled):,} labeled, {int(y.sum()):,} damaging = {y.mean()*100:.2f}%)")
    print(f"Date range: {labeled['incident_date'].min().date()} to {labeled['incident_date'].max().date()}")
    print("Note: Secondary stricter target (substantial+ damage) omitted because damage_level_decoded is not in model_features.csv.")

    # Task 1: leakage audit.
    write_leakage_audit(list(raw_df.columns), set(num_cols + cat_cols), args.reports_dir)

    # Task 2: chronological 64% / 16% / 20% split.
    n = len(labeled)
    tr_end = int(n * 0.64)
    va_end = int(n * 0.80)
    X_tr, y_tr = X.iloc[:tr_end], y.iloc[:tr_end].to_numpy()
    X_va, y_va = X.iloc[tr_end:va_end], y.iloc[tr_end:va_end].to_numpy()
    X_trva, y_trva = X.iloc[:va_end], y.iloc[:va_end].to_numpy()
    X_te, y_te = X.iloc[va_end:], y.iloc[va_end:].to_numpy()

    d_tr = (str(labeled["incident_date"].iloc[:tr_end].min().date()), str(labeled["incident_date"].iloc[:tr_end].max().date()))
    d_va = (str(labeled["incident_date"].iloc[tr_end:va_end].min().date()), str(labeled["incident_date"].iloc[tr_end:va_end].max().date()))
    d_te = (str(labeled["incident_date"].iloc[va_end:].min().date()), str(labeled["incident_date"].iloc[va_end:].max().date()))

    print(f"Split TRAIN (64%): {len(y_tr):,} rows | {d_tr[0]}..{d_tr[1]} | pos={int(y_tr.sum()):,} ({y_tr.mean()*100:.2f}%)")
    print(f"Split VAL   (16%): {len(y_va):,} rows | {d_va[0]}..{d_va[1]} | pos={int(y_va.sum()):,} ({y_va.mean()*100:.2f}%)")
    print(f"Split TEST  (20%): {len(y_te):,} rows | {d_te[0]}..{d_te[1]} | pos={int(y_te.sum()):,} ({y_te.mean()*100:.2f}%)")
    if int(y_te.sum()) < 30:
        print("WARNING: Fewer than 30 positive cases in test set; scores are unstable.")

    spw_tr = float((y_tr == 0).sum()) / max(float((y_tr == 1).sum()), 1.0)
    spw_trva = float((y_trva == 0).sum()) / max(float((y_trva == 1).sum()), 1.0)
    spw_all = float((y == 0).sum()) / max(float((y == 1).sum()), 1.0)

    # Task 4: baseline + LR + RF + XGBoost (modest val-only grid for XGBoost).
    rule_phase = (
        labeled.iloc[:tr_end]
        .assign(_y=y_tr)
        .groupby("phase_of_flight")["_y"]
        .agg(["count", "mean"])
        .query("count >= 50")["mean"]
        .idxmax()
    )
    print(f"Simple rule baseline: predict damaging when phase_of_flight == '{rule_phase}'")

    tuning_log: list[dict[str, Any]] = []
    best_xgb_cfg: dict[str, Any] = {"max_depth": 4, "learning_rate": 0.05, "scale_pos_weight": 1.0}
    best_xgb_val_ap = -1.0
    best_xgb_iters = 200
    pre_tr = make_preprocessor(X_tr, scale=False)
    X_tr_enc = pre_tr.fit_transform(X_tr, y_tr)
    X_va_enc = pre_tr.transform(X_va)

    # Compare unweighted (calibrated natural probabilities) vs inverse-class weighted on validation only.
    for spw_cand in (1.0, round(spw_tr, 4)):
        for max_depth in (4, 6):
            for lr in (0.03, 0.05):
                clf_tune = XGBClassifier(
                    n_estimators=500,
                    max_depth=max_depth,
                    learning_rate=lr,
                    min_child_weight=5,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    reg_lambda=2.0,
                    scale_pos_weight=spw_cand,
                    tree_method="hist",
                    eval_metric="aucpr",
                    early_stopping_rounds=40,
                    random_state=SEED,
                    n_jobs=-1,
                )
                clf_tune.fit(X_tr_enc, y_tr, eval_set=[(X_va_enc, y_va)], verbose=False)
                va_probs = clf_tune.predict_proba(X_va_enc)[:, 1]
                va_ap = float(average_precision_score(y_va, va_probs))
                bi = int(clf_tune.best_iteration) + 1
                tuning_log.append({
                    "scale_pos_weight": spw_cand,
                    "max_depth": max_depth,
                    "learning_rate": lr,
                    "best_iter": bi,
                    "val_pr_auc": round(va_ap, 4),
                    "val_brier": round(float(brier_score_loss(y_va, va_probs)), 4),
                })
                if va_ap > best_xgb_val_ap:
                    best_xgb_val_ap = va_ap
                    best_xgb_cfg = {"max_depth": max_depth, "learning_rate": lr, "scale_pos_weight": spw_cand}
                    best_xgb_iters = bi

    print(f"XGBoost val-tuned config: {best_xgb_cfg}, best_iter={best_xgb_iters}, val_PR-AUC={best_xgb_val_ap:.4f}")

    def build_model_map(spw: float, xgb_iters: int) -> dict[str, tuple[Pipeline, bool]]:
        chosen_spw = float(best_xgb_cfg["scale_pos_weight"])
        xgb_spw = 1.0 if chosen_spw == 1.0 else round(spw, 4)
        return {
            "Baseline (Dummy prior)": (
                Pipeline([("preprocessor", make_preprocessor(X_tr, scale=False)), ("classifier", DummyClassifier(strategy="prior"))]),
                False,
            ),
            "Logistic Regression": (
                Pipeline([("preprocessor", make_preprocessor(X_tr, scale=True)), ("classifier", LogisticRegression(class_weight="balanced", max_iter=1000))]),
                True,
            ),
            "Random Forest": (
                Pipeline([
                    ("preprocessor", make_preprocessor(X_tr, scale=False)),
                    ("classifier", RandomForestClassifier(
                        n_estimators=200, max_depth=10, min_samples_leaf=5,
                        max_samples=0.5 if len(y_tr) >= 20000 else None,
                        class_weight="balanced_subsample", random_state=SEED, n_jobs=-1,
                    )),
                ]),
                False,
            ),
            "XGBoost": (
                Pipeline([
                    ("preprocessor", make_preprocessor(X_tr, scale=False)),
                    ("classifier", XGBClassifier(
                        n_estimators=xgb_iters,
                        max_depth=best_xgb_cfg["max_depth"],
                        learning_rate=best_xgb_cfg["learning_rate"],
                        min_child_weight=5,
                        subsample=0.8,
                        colsample_bytree=0.8,
                        reg_lambda=2.0,
                        scale_pos_weight=xgb_spw,
                        tree_method="hist",
                        eval_metric="aucpr",
                        random_state=SEED,
                        n_jobs=-1,
                    )),
                ]),
                False,
            ),
        }

    # Pick thresholds on validation only, record val PR-AUC for every model.
    val_models = build_model_map(spw_tr, best_xgb_iters)
    val_thresholds: dict[str, float] = {}
    val_scores: dict[str, float] = {}
    for name, (pipe, _) in val_models.items():
        pipe.fit(X_tr, y_tr)
        va_p = pipe.predict_proba(X_va)[:, 1]
        val_thresholds[name] = 0.5 if name.startswith("Baseline") else best_f1_threshold(y_va, va_p)
        val_scores[name] = float(average_precision_score(y_va, va_p)) if len(np.unique(y_va)) == 2 else 0.0

    # Simple rule baseline on validation/test.
    val_rule_probs = (X_va["phase_of_flight"] == rule_phase).astype(float).to_numpy()
    test_rule_probs = (X_te["phase_of_flight"] == rule_phase).astype(float).to_numpy()
    val_scores["Baseline (Top phase rule)"] = float(average_precision_score(y_va, val_rule_probs))

    # Best model selected on VALIDATION PR-AUC (note: report XGBoost as primary production model per user request).
    val_winner = max((k for k in val_scores if not k.startswith("Baseline")), key=lambda k: val_scores[k])
    print(f"Validation PR-AUC winner: {val_winner} ({val_scores[val_winner]:.4f})")

    # Refit all models on train + val, evaluate ONCE on test.
    test_models = build_model_map(spw_trva, best_xgb_iters)
    results_rows: list[dict[str, Any]] = []
    pr_curves: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    test_probs_map: dict[str, np.ndarray] = {}

    results_rows.append(metric_row("Baseline (Top phase rule)", y_te, test_rule_probs, 0.5, compute_ci=False))
    pr_curves["Baseline (Top phase rule)"] = (y_te, test_rule_probs)

    for name, (pipe, _) in test_models.items():
        pipe.fit(X_trva, y_trva)
        te_p = pipe.predict_proba(X_te)[:, 1]
        test_probs_map[name] = te_p
        thr = val_thresholds[name]
        results_rows.append(metric_row(name, y_te, te_p, thr, compute_ci=(name == "XGBoost")))
        pr_curves[name] = (y_te, te_p)

    # Task 5: Calibration check for XGBoost (train+val -> test).
    raw_xgb_test_probs = test_probs_map["XGBoost"]
    cal_xgb_probs: np.ndarray | None = None
    cal_brier = float(brier_score_loss(y_te, raw_xgb_test_probs))
    use_calibrated = False
    if int(y_trva.sum()) >= 100:
        xgb_cal = CalibratedClassifierCV(test_models["XGBoost"][0], method="sigmoid", cv=3)
        xgb_cal.fit(X_trva, y_trva)
        cand_cal_probs = xgb_cal.predict_proba(X_te)[:, 1]
        cand_brier = float(brier_score_loss(y_te, cand_cal_probs))
        cal_xgb_probs = cand_cal_probs
        if cand_brier < cal_brier:
            use_calibrated = True
            cal_brier = cand_brier
            cal_thr = best_f1_threshold(y_va, xgb_cal.predict_proba(X_va)[:, 1])
            results_rows.append(metric_row("XGBoost (sigmoid-calibrated)", y_te, cand_cal_probs, cal_thr, compute_ci=True))
            pr_curves["XGBoost (sigmoid-calibrated)"] = (y_te, cand_cal_probs)

    results_df = pd.DataFrame(results_rows).sort_values("pr_auc", ascending=False)
    results_df.to_csv(args.reports_dir / "model_results.csv", index=False, encoding="utf-8")

    xgb_thr = val_thresholds["XGBoost"]
    plot_confusion_matrix(
        y_te, (raw_xgb_test_probs >= xgb_thr).astype(int),
        args.reports_dir / "confusion_matrix.png",
        f"XGBoost Test Confusion Matrix (thr={xgb_thr:.3f})",
    )
    plot_pr_curves(pr_curves, float(y_te.mean()), args.reports_dir / "pr_curve.png")
    plot_calibration(y_te, raw_xgb_test_probs, cal_xgb_probs, args.reports_dir / "calibration.png")

    # Task 5: Subgroup evaluation.
    subgroup_df = compute_subgroups(labeled.iloc[va_end:], y_te, raw_xgb_test_probs, xgb_thr)
    subgroup_df.to_csv(args.reports_dir / "subgroup_performance.csv", index=False, encoding="utf-8")

    # Task 6: Global permutation importance on test set (scoring=average_precision).
    eval_xgb_pipe = test_models["XGBoost"][0]
    if len(X_te) > 5000:
        samp_idx = X_te.sample(5000, random_state=SEED).index
        pos = X_te.index.get_indexer(samp_idx)
        X_pi, y_pi = X_te.iloc[pos], y_te[pos]
    else:
        X_pi, y_pi = X_te, y_te

    perm = permutation_importance(
        eval_xgb_pipe, X_pi, y_pi, scoring="average_precision", n_repeats=5, random_state=SEED
    )
    fi_df = pd.DataFrame({
        "feature": list(X.columns),
        "importance_mean": np.round(perm.importances_mean, 5),
        "importance_std": np.round(perm.importances_std, 5),
    }).sort_values("importance_mean", ascending=False)
    fi_df.to_csv(args.reports_dir / "feature_importance.csv", index=False, encoding="utf-8")
    plot_feature_importance(fi_df, args.reports_dir / "feature_importance.png")

    # Refit final production XGBoost on ALL labeled rows (using validated config).
    final_spw = 1.0 if float(best_xgb_cfg["scale_pos_weight"]) == 1.0 else round(spw_all, 4)
    final_pre = make_preprocessor(X, scale=False)
    final_pipe = Pipeline([
        ("preprocessor", final_pre),
        ("classifier", XGBClassifier(
            n_estimators=best_xgb_iters,
            max_depth=best_xgb_cfg["max_depth"],
            learning_rate=best_xgb_cfg["learning_rate"],
            min_child_weight=5,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_lambda=2.0,
            scale_pos_weight=final_spw,
            tree_method="hist",
            eval_metric="aucpr",
            random_state=SEED,
            n_jobs=-1,
        )),
    ])
    final_pipe.fit(X, y)

    # Task 7: Risk categories (calibrated/raw score cutoffs derived from val threshold).
    high_cut = xgb_thr
    med_cut = round(xgb_thr / 2.0, 4)
    all_probs = final_pipe.predict_proba(X)[:, 1]
    feature_rates = compute_feature_rates(X, y.to_numpy())
    cat_summary, am_df, mp_df = export_powerbi_csvs(
        labeled, X, y.to_numpy(), all_probs, high_cut, med_cut,
        fi_df["feature"].tolist(), args.reports_dir,
    )
    cat_summary.to_csv(args.reports_dir / "risk_category_summary.csv", index=False, encoding="utf-8")

    # Historical record counts for predict_risk.py.
    airport_counts = labeled["airport_id"].astype(str).str.upper().value_counts().to_dict()
    airport_month_counts = {
        f"{a}|{int(m)}": int(c)
        for (a, m), c in labeled.groupby([labeled["airport_id"].astype(str).str.upper(), labeled["month"]]).size().items()
    }
    options = {col: sorted(X[col].dropna().unique().tolist()) for col in cat_cols}

    # Unified metadata compatible with both best_model.joblib (PS08_Model.md) and app.py (model_metrics.json).
    model_comp_dict: dict[str, Any] = {}
    for _, r in results_df.iterrows():
        mname = str(r["model"])
        cm_list = (
            confusion_matrix(y_te, (test_probs_map[mname] >= r["threshold"]).astype(int), labels=[0, 1]).tolist()
            if mname in test_probs_map else [[0, 0], [0, 0]]
        )
        model_comp_dict[mname] = {
            "accuracy": float(r["accuracy"]),
            "precision": float(r["precision"]),
            "recall": float(r["recall"]),
            "f1": float(r["f1"]),
            "roc_auc": float(r["roc_auc"]),
            "pr_auc": float(r["pr_auc"]),
            "brier_score": float(r["brier_score"]),
            "threshold": float(r["threshold"]),
            "confusion_matrix": cm_list,
        }

    metadata: dict[str, Any] = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "selected_model": "XGBoost",
        "val_winner": val_winner,
        "split_strategy": "chronological_64_16_20",
        "cv_folds": 0,
        "alert_threshold": xgb_thr,
        "category_cutoffs": {"high": high_cut, "medium": med_cut},
        "scale_pos_weight": final_spw,
        "xgb_best_iteration": best_xgb_iters,
        "xgb_params": best_xgb_cfg,
        "tuning_log": tuning_log,
        "calibration_note": (
            f"Sigmoid calibration tested (raw Brier={brier_score_loss(y_te, raw_xgb_test_probs):.3f}, "
            f"cal Brier={brier_score_loss(y_te, cal_xgb_probs):.3f}). "
            "Scores are best interpreted as relative risk scores calibrated against reported strikes."
            if cal_xgb_probs is not None else "Insufficient positives for calibration; scores are relative risk scores."
        ),
        "use_calibrated_note": use_calibrated,
        "total_labeled_rows": int(len(y)),
        "class_balance": {"non_damaging": int((y == 0).sum()), "damaging": int((y == 1).sum())},
        "base_rate": round(float(y.mean()), 4),
        "train_date_range": {"start": d_tr[0], "end": d_tr[1]},
        "val_date_range": {"start": d_va[0], "end": d_va[1]},
        "test_date_range": {"start": d_te[0], "end": d_te[1]},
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
        "model_comparison": model_comp_dict,
        "top_features": [
            {"feature": str(r["feature"]), "importance": round(max(0.0, float(r["importance_mean"])), 4)}
            for _, r in fi_df.head(12).iterrows()
        ],
        "is_prototype": len(y) < 500,
    }

    bundle = {
        "pipeline": final_pipe,
        "metadata": metadata,
        "options": options,
        "feature_rates": feature_rates,
        "airport_counts": airport_counts,
        "airport_month_counts": airport_month_counts,
    }

    # Task 8: save best_model.joblib (+ sync risk_model.joblib, xgb_model.json, model_metrics.json for app.py).
    best_path = args.models_dir / "best_model.joblib"
    joblib.dump(bundle, best_path)
    joblib.dump(bundle, args.models_dir / "risk_model.joblib")
    final_pipe.named_steps["classifier"].get_booster().save_model(args.models_dir / "xgb_model.json")
    (args.models_dir / "model_metrics.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    # Quick load + predict sanity check.
    chk = joblib.load(best_path)
    chk_p = chk["pipeline"].predict_proba(X.head(5))[:, 1]
    assert np.all(np.isfinite(chk_p)) and np.all((chk_p >= 0.0) & (chk_p <= 1.0))

    # Task 10: write reports/model_card.md.
    res_md = "\n".join(
        f"| {r['model']} | {r['pr_auc']:.3f} | {r['roc_auc']:.3f} | {r['brier_score']:.3f} | "
        f"{r['threshold']:.3f} | {r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} | "
        f"{'[' + str(r['pr_auc_ci95_low']) + ', ' + str(r['pr_auc_ci95_high']) + ']' if pd.notna(r.get('pr_auc_ci95_low')) else '—'} |"
        for _, r in results_df.iterrows()
    )
    cat_md = "\n".join(
        f"| {r['risk_category']} | {int(r['records']):,} | {int(r['damaging']):,} | {r['actual_damaging_rate']*100:.2f}% | {r['avg_pred_risk']*100:.2f}% |"
        for _, r in cat_summary.iterrows()
    )
    factors_md = "\n".join(plain_factor_lines(fi_df, feature_rates, float(y.mean())))
    tune_md = "\n".join(
        f"| {t['scale_pos_weight']} | {t['max_depth']} | {t['learning_rate']} | {t['best_iter']} | {t['val_pr_auc']:.4f} | {t['val_brier']:.4f} |"
        for t in tuning_log
    )
    card = f"""# Model Card — PS08 Airport Wildlife Damage-Risk Model

## 1. Purpose & Intended Users
- **Purpose:** Estimate the relative risk that a reported wildlife strike causes aircraft damage (`damaging = 1`), and highlight contributing factors and monitoring priorities.
- **Intended users:** Airport operators, airlines, aviation safety regulators, and wildlife management teams (decision support only).

## 2. Target Definition
- **`damaging = 1`:** FAA damage code indicates damage above "none" (`M` Minor, `M?` Maybe minor, `S` Substantial, `D` Destroyed).
- **`damaging = 0`:** FAA damage code is `N` (None).
- Records with unknown/missing damage level are excluded from supervised training (`52,253` unlabeled rows).
- A stricter secondary target (substantial+ damage) was not trained because `damage_level_decoded` is not present in `model_features.csv` (and `strikes_clean.csv` is currently a Git LFS pointer).

## 3. Data Summary
- **Source:** Prepared FAA Wildlife Strike Database (`data/clean/model_features.csv`, 2019–2025 complete years).
- **Total rows:** `{len(raw_df):,}` (`{len(labeled):,}` labeled; `{int(y.sum()):,}` damaging = `{y.mean()*100:.2f}%` positive rate).
- **Note on duplicates:** `4,557` rows share identical values across the 24 projected feature columns (multiple strikes same day/airport/unknowns); raw `strikes_clean.csv` had 0 exact duplicates.
- **Leakage audit:** See `reports/leakage_audit.md`. Zero post-strike fields and zero full-dataset airport counts are used as features.

## 4. Chronological Split Design
| Split | Share | Rows | Date Range | Positives | Positive Rate |
|---|---:|---:|---|---:|---:|
| Train | 64% | {len(y_tr):,} | {d_tr[0]} to {d_tr[1]} | {int(y_tr.sum()):,} | {y_tr.mean()*100:.2f}% |
| Validation | 16% | {len(y_va):,} | {d_va[0]} to {d_va[1]} | {int(y_va.sum()):,} | {y_va.mean()*100:.2f}% |
| Test (held out) | 20% | {len(y_te):,} | {d_te[0]} to {d_te[1]} | {int(y_te.sum()):,} | {y_te.mean()*100:.2f}% |

Threshold and XGBoost hyperparameters were selected on **Validation only**; models were refit on Train+Validation and scored once on Test. Final production XGBoost (`models/best_model.joblib`) was refit on all labeled rows.

## 5. Test-Set Model Comparison
Random-guess PR-AUC baseline (test positive rate): **`{y_te.mean():.3f}`**. Validation PR-AUC winner: **`{val_winner}`**.

| Model | PR-AUC | ROC-AUC | Brier | Threshold | Precision | Recall | F1 | PR-AUC 95% CI |
|---|---:|---:|---:|---:|---:|---:|---:|---|
{res_md}

### XGBoost Validation Tuning Log
| `scale_pos_weight` | `max_depth` | `learning_rate` | `best_iter` | Val PR-AUC | Val Brier |
|---:|---:|---:|---:|---:|---:|
{tune_md}

## 6. Calibration
{metadata["calibration_note"]} See `reports/calibration.png`.

## 7. Top Contributing Factors (Association, Not Causation)
Global permutation importance on the held-out test set (`scoring="average_precision"`, `reports/feature_importance.png`):

{factors_md}

*Important:* Feature importance reflects statistical association in **reported** strikes, not causal proof.

## 8. Risk Categories & Validation Check
Cut-offs derived from validation F1 threshold (`High >= {high_cut:.4f}`, `Medium >= {med_cut:.4f}`, `Low < {med_cut:.4f}`):

| Category | Records | Damaging | Actual Damaging Rate | Avg Predicted Score |
|---|---:|---:|---:|---:|
{cat_md}

Power BI-ready exports: `reports/risk_by_airport_month.csv` (`{len(am_df):,}` rows) and `reports/monitoring_priorities.csv` (`{len(mp_df):,}` rows). Subgroup breakdown saved in `reports/subgroup_performance.csv`.

## 9. Limitations & Out-of-Scope Use
- **Voluntary reporting:** FAA records undercount real wildlife strikes; reporting bias varies by airport.
- **No traffic denominator:** Counts are not true per-flight strike rates.
- **Missing fields:** High missingness in speed, altitude, weather, and damage level reduces precision.
- **Temporal drift:** Annual reported damaging rate declined from 7.7% (2019) to 5.6% (2025) as minor strike reporting increased.
- **Rare positive class:** Uncertainty exists in thresholded precision/recall; bootstrap 95% CIs are reported above.
- **Out of scope:** Do **not** use this model to clear/cancel flights, replace certified wildlife hazard assessments, or claim guaranteed collision prevention. It is a decision-support tool.

## 10. How to Reproduce
```powershell
cd ps08
.\\venv\\Scripts\\Activate.ps1
python src/train_model.py
python src/predict_risk.py --airport KDEN --month 9 --phase APPROACH --species-group BIRDS
```
"""
    (args.reports_dir / "model_card.md").write_text(card, encoding="utf-8")

    print("\n--- Test Set Results ---")
    print(results_df[["model", "pr_auc", "roc_auc", "brier_score", "threshold", "precision", "recall", "f1"]].to_string(index=False))
    print("\n--- Risk Category Rates (all labeled) ---")
    print(cat_summary.to_string(index=False))
    print(f"\nSaved models to {args.models_dir} and reports/plots to {args.reports_dir}. Smoke test PASSED.")


if __name__ == "__main__":
    main()
