"""Export compact, aggregated PS08 knowledge JSON for static Vercel hosting.

Contains only aggregated public FAA stats, model metrics, and precomputed
XGBoost airport/month risk estimates — no raw rows, secrets, or PII.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
MODELS_DIR = PROJECT_ROOT / "models"
REPORTS_DIR = PROJECT_ROOT / "reports"
OUT_PATH = PROJECT_ROOT / "chatbot" / "public" / "data" / "ps08_knowledge.json"


def _breakdown(df: pd.DataFrame, col: str, top_n: int = 25) -> list[list[str]]:
    grp = (
        df.groupby(col, as_index=False)
        .agg(strikes=("incident_date", "count"), labeled=("_dmg", "count"), damaging=("_dmg", "sum"))
        .sort_values("strikes", ascending=False)
        .head(top_n)
    )
    return [
        [
            str(r[col]),
            f"{int(r['strikes']):,}",
            f"{int(r['labeled']):,}",
            f"{int(r['damaging']):,}",
            f"{(r['damaging'] / r['labeled'] * 100):.1f}%" if r["labeled"] else "—",
        ]
        for _, r in grp.iterrows()
    ]


def main() -> None:
    meta = json.loads((MODELS_DIR / "model_metrics.json").read_text(encoding="utf-8"))
    bundle = joblib.load(MODELS_DIR / "best_model.joblib")
    df = pd.read_csv(CLEAN_DIR / "model_features.csv", low_memory=False)
    df["_dmg"] = df["damaging"].map(
        lambda v: 1.0 if str(v).strip().lower() in ("true", "1", "yes")
        else (0.0 if str(v).strip().lower() in ("false", "0", "no") else float("nan"))
    )

    results_df = pd.read_csv(REPORTS_DIR / "model_results.csv", encoding="utf-8")
    fi_df = pd.read_csv(REPORTS_DIR / "feature_importance.csv", encoding="utf-8")
    sub_df = pd.read_csv(REPORTS_DIR / "subgroup_performance.csv", encoding="utf-8")
    cat_df = pd.read_csv(REPORTS_DIR / "risk_category_summary.csv", encoding="utf-8")
    am_df = pd.read_csv(REPORTS_DIR / "risk_by_airport_month.csv", encoding="utf-8")
    mp_df = pd.read_csv(REPORTS_DIR / "monitoring_priorities.csv", encoding="utf-8")
    limitations_md = (REPORTS_DIR / "limitations.md").read_text(encoding="utf-8")

    labeled = int(df["_dmg"].notna().sum())
    damaging = int(df["_dmg"].sum())
    xgb = meta["model_comparison"].get("XGBoost", {})

    # Top 40 airports by strike volume for fast static lookups.
    ap_grp = (
        df.groupby(["airport_id", "airport", "state"], as_index=False)
        .agg(strikes=("incident_date", "count"), labeled=("_dmg", "count"), damaging=("_dmg", "sum"))
        .sort_values("strikes", ascending=False)
    )
    top_airports = [
        [
            str(r["airport_id"]),
            str(r["airport"])[:28],
            str(r["state"]),
            f"{int(r['strikes']):,}",
            f"{(r['damaging'] / r['labeled'] * 100):.1f}%" if r["labeled"] else "—",
        ]
        for _, r in ap_grp.head(25).iterrows()
    ]

    # Compact per-airport lookup (top 150 airports + precomputed monthly XGBoost risk).
    am_by_ap: dict[str, list[dict[str, Any]]] = {}
    for _, r in am_df.sort_values(["airport_id", "avg_predicted_risk"], ascending=[True, False]).iterrows():
        key = str(r["airport_id"]).upper()
        bucket = am_by_ap.setdefault(key, [])
        if len(bucket) < 12:
            bucket.append({
                "m": int(r["month"]),
                "n": int(r["record_count"]),
                "p": round(float(r["avg_predicted_risk"]), 4),
                "a": round(float(r["actual_damaging_rate"]), 4),
                "c": str(r["risk_category"]),
            })

    airports_lookup: dict[str, Any] = {}
    for _, r in ap_grp.head(150).iterrows():
        ap = str(r["airport_id"]).upper()
        sub = df[df["airport_id"].astype(str).str.upper() == ap]
        l_n = int(r["labeled"])
        d_n = int(r["damaging"])
        airports_lookup[ap] = {
            "name": str(r["airport"]),
            "state": str(r["state"]),
            "strikes": int(r["strikes"]),
            "labeled": l_n,
            "damaging": d_n,
            "rate_pct": round(d_n / l_n * 100, 1) if l_n else 0.0,
            "top_species": [[str(k), int(v)] for k, v in sub["species"].value_counts().head(3).items()],
            "top_phase": str(sub["phase_of_flight"].mode().iloc[0]) if not sub["phase_of_flight"].empty else "UNKNOWN",
            "months": am_by_ap.get(ap, []),
        }

    # Trim feature_rates to categories with >= 20 rows (keeps JSON tiny & statistically useful).
    raw_rates = bundle.get("feature_rates", {})
    feature_rates = {
        col: {k: v for k, v in tbl.items() if v.get("count", 0) >= 20}
        for col, tbl in raw_rates.items()
        if col != "airport_id"
    }

    payload: dict[str, Any] = {
        "summary": {
            "total_records": int(len(df)),
            "labeled_records": labeled,
            "damaging_records": damaging,
            "base_rate_pct": round(damaging / max(labeled, 1) * 100, 2),
            "unique_airports": int(df["airport_id"].nunique()),
            "date_range": f"{df['incident_date'].min()} to {df['incident_date'].max()}",
            "selected_model": meta["selected_model"],
            "pr_auc": xgb.get("pr_auc"),
            "roc_auc": xgb.get("roc_auc"),
            "brier_score": xgb.get("brier_score"),
            "f1": xgb.get("f1"),
            "cutoffs": meta.get("category_cutoffs", {}),
            "scale_pos_weight": meta.get("scale_pos_weight"),
            "xgb_params": meta.get("xgb_params", {}),
            "xgb_best_iteration": meta.get("xgb_best_iteration"),
            "train_date_range": meta.get("train_date_range", {}),
            "val_date_range": meta.get("val_date_range", {}),
            "test_date_range": meta.get("test_date_range", {}),
            "calibration_note": meta.get("calibration_note", ""),
            "base_rate": meta.get("base_rate", 0.0668),
        },
        "models_table": [
            [
                str(r["model"]),
                f"{r['pr_auc']:.3f}",
                f"{r['roc_auc']:.3f}",
                f"{r['brier_score']:.3f}",
                f"{r['threshold']:.3f}",
                f"{r['precision']:.3f}",
                f"{r['recall']:.3f}",
                f"{r['f1']:.3f}",
            ]
            for _, r in results_df.iterrows()
        ],
        "xgb_ci": (
            [
                round(float(results_df.loc[results_df["model"] == "XGBoost", "pr_auc_ci95_low"].iloc[0]), 3),
                round(float(results_df.loc[results_df["model"] == "XGBoost", "pr_auc_ci95_high"].iloc[0]), 3),
            ]
            if "pr_auc_ci95_low" in results_df.columns
            and pd.notna(results_df.loc[results_df["model"] == "XGBoost", "pr_auc_ci95_low"].iloc[0])
            else None
        ),
        "random_pr_auc": round(float(results_df["random_pr_auc"].iloc[0]), 3),
        "feature_importance": [
            [str(r["feature"]), float(r["importance_mean"]), float(r["importance_std"])]
            for _, r in fi_df.iterrows()
        ],
        "feature_rates": feature_rates,
        "categories": [
            [
                str(r["risk_category"]),
                f"{int(r['records']):,}",
                f"{int(r['damaging']):,}",
                f"{r['avg_pred_risk']*100:.2f}%",
                f"{r['actual_damaging_rate']*100:.2f}%",
            ]
            for _, r in cat_df.iterrows()
        ],
        "priorities": [
            [
                f"{r['airport_id']} (M{int(r['month'])})",
                str(r["phase_of_flight"]),
                str(r["top_species_group"]),
                f"{int(r['record_count'])}",
                f"{r['avg_predicted_risk']*100:.1f}%",
                f"{r['actual_damaging_rate']*100:.1f}%",
                str(r["risk_category"]),
            ]
            for _, r in mp_df.head(25).iterrows()
        ],
        "subgroups": [
            [
                str(r["group_col"]),
                str(r["group_val"]),
                f"{int(r['count']):,}",
                f"{int(r['positives']):,}",
                f"{r['actual_rate']*100:.1f}%",
                f"{r['precision']:.3f}",
                f"{r['recall']:.3f}",
            ]
            for _, r in sub_df.iterrows()
        ],
        "top_airports": top_airports,
        "airports": airports_lookup,
        "breakdowns": {
            "species_group": _breakdown(df, "species_group", 10),
            "phase_of_flight": _breakdown(df, "phase_of_flight", 15),
            "season": _breakdown(df, "season", 6),
            "time_of_day": _breakdown(df, "time_of_day", 8),
            "sky": _breakdown(df, "sky", 8),
            "year": _breakdown(df, "year", 10),
        },
        "limitations": [ln for ln in limitations_md.splitlines() if ln.startswith("- ")],
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
