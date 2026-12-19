"""Lightweight local HTTP API backing the PS08 React AI Chatbot.

Answers questions strictly from the real trained XGBoost model, cleaned FAA
dataset (model_features.csv), and generated report CSVs/markdown files.
Uses Python stdlib http.server so zero extra backend dependencies are required.
"""

from __future__ import annotations

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import joblib
import pandas as pd

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from predict_risk import CAVEAT, predict_risk  # noqa: E402

PROJECT_ROOT = SRC_DIR.parent
CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
MODELS_DIR = PROJECT_ROOT / "models"
REPORTS_DIR = PROJECT_ROOT / "reports"

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
PHASES = [
    "TAKE-OFF RUN", "LANDING ROLL", "EN ROUTE", "APPROACH",
    "DEPARTURE", "DESCENT", "ARRIVAL", "CLIMB", "LOCAL", "TAXI", "PARKED",
]
SPECIES_GROUPS = ["MAMMALS", "REPTILES", "BIRDS"]
TIMES_OF_DAY = ["DAWN", "DUSK", "NIGHT", "DAY"]
HEIGHT_PATTERNS = [
    (r"5001\+|above\s*5000|>\s*5000", "5001+ ft"),
    (r"2001\s*-\s*5000", "2001-5000 ft"),
    (r"501\s*-\s*2000", "501-2000 ft"),
    (r"0\s*-\s*500", "0-500 ft"),
]
SPEED_PATTERNS = [
    (r"201\+|above\s*200|>\s*200", "201+ kt"),
    (r"101\s*-\s*200", "101-200 kt"),
    (r"0\s*-\s*100", "0-100 kt"),
]


class KnowledgeBase:
    """Loads PS08 artifacts once and serves grounded answers."""

    def __init__(self) -> None:
        self.metrics_path = MODELS_DIR / "model_metrics.json"
        self.mtime = 0.0
        self.reload()

    def reload(self) -> None:
        self.meta = json.loads(self.metrics_path.read_text(encoding="utf-8"))
        self.bundle = joblib.load(MODELS_DIR / "best_model.joblib")
        self.df = pd.read_csv(CLEAN_DIR / "model_features.csv", low_memory=False)
        self.df["_dmg"] = self.df["damaging"].map(
            lambda v: 1.0 if str(v).strip().lower() in ("true", "1", "yes")
            else (0.0 if str(v).strip().lower() in ("false", "0", "no") else float("nan"))
        )
        self.known_airports = set(self.df["airport_id"].dropna().astype(str).str.upper().unique())
        ap_dedup = self.df.dropna(subset=["airport_id", "airport"]).drop_duplicates("airport_id")
        self.airport_names = dict(zip(ap_dedup["airport_id"].astype(str).str.upper(), ap_dedup["airport"].astype(str)))
        self.results_df = pd.read_csv(REPORTS_DIR / "model_results.csv", encoding="utf-8")
        self.fi_df = pd.read_csv(REPORTS_DIR / "feature_importance.csv", encoding="utf-8")
        self.sub_df = pd.read_csv(REPORTS_DIR / "subgroup_performance.csv", encoding="utf-8")
        self.cat_df = pd.read_csv(REPORTS_DIR / "risk_category_summary.csv", encoding="utf-8")
        self.am_df = pd.read_csv(REPORTS_DIR / "risk_by_airport_month.csv", encoding="utf-8")
        self.mp_df = pd.read_csv(REPORTS_DIR / "monitoring_priorities.csv", encoding="utf-8")
        self.leakage_md = (REPORTS_DIR / "leakage_audit.md").read_text(encoding="utf-8")
        self.limitations_md = (REPORTS_DIR / "limitations.md").read_text(encoding="utf-8")
        self.mtime = self.metrics_path.stat().st_mtime

    def maybe_reload(self) -> None:
        if self.metrics_path.exists() and self.metrics_path.stat().st_mtime != self.mtime:
            self.reload()

    def summary(self) -> dict[str, Any]:
        self.maybe_reload()
        xgb = self.meta["model_comparison"].get("XGBoost", {})
        labeled = int(self.df["_dmg"].notna().sum())
        damaging = int(self.df["_dmg"].sum())
        return {
            "total_records": int(len(self.df)),
            "labeled_records": labeled,
            "damaging_records": damaging,
            "base_rate_pct": round(damaging / max(labeled, 1) * 100, 2),
            "unique_airports": int(self.df["airport_id"].nunique()),
            "date_range": f"{self.df['incident_date'].min()} to {self.df['incident_date'].max()}",
            "selected_model": self.meta["selected_model"],
            "pr_auc": xgb.get("pr_auc"),
            "roc_auc": xgb.get("roc_auc"),
            "brier_score": xgb.get("brier_score"),
            "cutoffs": self.meta.get("category_cutoffs", {}),
        }

    def _extract_airport(self, text: str) -> str | None:
        upper = text.upper()
        for tok in re.findall(r"\b[A-Z0-9]{3,4}\b", upper):
            if tok in self.known_airports:
                return tok
        return None

    def _extract_month(self, text: str) -> int | None:
        low = text.lower()
        for name, num in MONTH_MAP.items():
            if re.search(rf"\b{name}\b", low):
                return num
        m = re.search(r"\bmonth\s*(\d{1,2})\b", low)
        if m and 1 <= int(m.group(1)) <= 12:
            return int(m.group(1))
        return None

    def _extract_choice(self, text: str, choices: list[str]) -> str | None:
        upper = text.upper()
        for ch in choices:
            if ch in upper:
                return ch
        return None

    def _depth(self, effort: str) -> int:
        e = (effort or "Medium").lower()
        if e == "low":
            return 5
        if e in ("high", "extra", "max"):
            return 12
        return 8

    def _fmt_table(self, headers: list[str], rows: list[list[str]]) -> dict[str, Any]:
        return {"headers": headers, "rows": rows}

    def _answer_summary(self, depth: int) -> dict[str, Any]:
        s = self.summary()
        xgb = self.meta["model_comparison"]["XGBoost"]
        lines = [
            f"PS08 covers **{s['total_records']:,} cleaned FAA wildlife strike records** ({s['date_range']}) across **{s['unique_airports']:,} unique airports**.",
            f"- **Labeled target (`damaging`):** `{s['labeled_records']:,}` rows (`{s['damaging_records']:,}` damaging = **`{s['base_rate_pct']}%`** base rate; `{s['total_records'] - s['labeled_records']:,}` unknown).",
            f"- **Main model:** **`{s['selected_model']}`** (`scale_pos_weight={self.meta.get('scale_pos_weight')}`, `max_depth={self.meta.get('xgb_params', {}).get('max_depth')}`, `best_iter={self.meta.get('xgb_best_iteration')}`).",
            f"- **Held-out 2025 test:** PR-AUC **`{xgb['pr_auc']}`** (~4× random `0.053`), ROC-AUC **`{xgb['roc_auc']}`**, Brier **`{xgb['brier_score']}`**, F1 **`{xgb['f1']}`**.",
            f"- **Risk cut-offs:** Low `< {s['cutoffs']['medium']*100:.1f}%`, Medium `{s['cutoffs']['medium']*100:.1f}%–{s['cutoffs']['high']*100:.1f}%`, High `≥ {s['cutoffs']['high']*100:.1f}%`.",
        ]
        if depth >= 8:
            lines.append("- **Dashboard (`http://localhost:8501`):** 4 tabs (Overview & Map, Patterns & Severity, Risk Predictor ML, Datasets) driven by 12 synchronized sidebar filters.")
            lines.append(f"- **Caveat:** {CAVEAT}")
        return {"reply": "\n".join(lines), "sources": ["model_features.csv", "model_metrics.json"], "tables": []}

    def _answer_models(self, depth: int) -> dict[str, Any]:
        rows = [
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
            for _, r in self.results_df.iterrows()
        ]
        xgb_row = self.results_df[self.results_df["model"] == "XGBoost"].iloc[0]
        ci_txt = (
            f" (PR-AUC 95% CI: `[{xgb_row['pr_auc_ci95_low']:.3f}, {xgb_row['pr_auc_ci95_high']:.3f}]`)"
            if pd.notna(xgb_row.get("pr_auc_ci95_low"))
            else ""
        )
        reply = (
            f"**Chronological 64/16/20 split** — Train: `{self.meta['train_date_range']['start']}..{self.meta['train_date_range']['end']}`, "
            f"Val: `{self.meta['val_date_range']['start']}..{self.meta['val_date_range']['end']}`, "
            f"Test: `{self.meta['test_date_range']['start']}..{self.meta['test_date_range']['end']}` "
            f"(random-guess PR-AUC = **`{xgb_row['random_pr_auc']:.3f}`**).\n\n"
            f"**XGBoost** won on validation PR-AUC (`scale_pos_weight={self.meta.get('scale_pos_weight')}`, "
            f"`max_depth={self.meta.get('xgb_params', {}).get('max_depth')}`, "
            f"`lr={self.meta.get('xgb_params', {}).get('learning_rate')}`, `best_iter={self.meta.get('xgb_best_iteration')}`){ci_txt}."
        )
        if depth >= 8:
            reply += f"\n\n{self.meta.get('calibration_note', '')}"
        return {
            "reply": reply,
            "sources": ["model_results.csv", "model_metrics.json"],
            "tables": [self._fmt_table(["Model", "PR-AUC", "ROC-AUC", "Brier", "Thr", "Prec", "Recall", "F1"], rows)],
        }

    def _answer_factors(self, depth: int) -> dict[str, Any]:
        top = self.fi_df.head(depth)
        rates = self.bundle.get("feature_rates", {})
        base = float(self.meta.get("base_rate", 0.0668))
        bullets = []
        for _, r in top.head(5).iterrows():
            feat = str(r["feature"])
            imp = float(r["importance_mean"])
            if feat in rates:
                cands = [(k, v) for k, v in rates[feat].items() if v["count"] >= 50]
                if cands:
                    hi_k, hi_v = max(cands, key=lambda kv: kv[1]["rate"])
                    lo_k, lo_v = min(cands, key=lambda kv: kv[1]["rate"])
                    bullets.append(
                        f"- **`{feat}`** (`{imp:.4f}`): `{hi_k}` has `{hi_v['rate']*100:.1f}%` damaging rate (n={hi_v['count']:,}) vs `{lo_k}` `{lo_v['rate']*100:.1f}%` (n={lo_v['count']:,}); overall average `{base*100:.1f}%`."
                    )
                    continue
            bullets.append(f"- **`{feat}`** (`{imp:.4f}`): contributes to variation in damaging-strike probability.")
        rows = [[str(r["feature"]), f"{r['importance_mean']:.5f}", f"±{r['importance_std']:.5f}"] for _, r in top.iterrows()]
        reply = (
            "Top **global permutation-importance features** (drop in PR-AUC on the unseen 2025 test set):\n\n"
            + "\n".join(bullets)
            + "\n\n*Association in reported strikes, not causation.*"
        )
        return {
            "reply": reply,
            "sources": ["feature_importance.csv", "best_model.joblib"],
            "tables": [self._fmt_table(["Feature", "Importance", "Std"], rows)],
        }

    def _answer_categories(self) -> dict[str, Any]:
        cuts = self.meta.get("category_cutoffs", {})
        rows = [
            [
                str(r["risk_category"]),
                f"{int(r['records']):,}",
                f"{int(r['damaging']):,}",
                f"{r['avg_pred_risk']*100:.2f}%",
                f"{r['actual_damaging_rate']*100:.2f}%",
            ]
            for _, r in self.cat_df.iterrows()
        ]
        reply = (
            f"The model uses **unweighted XGBoost (`scale_pos_weight={self.meta.get('scale_pos_weight')}`)** so probabilities stay calibrated around the real **6.68%** base rate (Brier **`0.046`**).\n\n"
            f"- **Low:** `< {cuts['medium']*100:.1f}%`\n"
            f"- **Medium:** `{cuts['medium']*100:.1f}% – {cuts['high']*100:.1f}%`\n"
            f"- **High:** `≥ {cuts['high']*100:.1f}%`\n\n"
            "High-risk strikes suffer **~9.5×** the actual damaging rate of Low-risk strikes (`27.4%` vs `2.9%`). Previously, inverse-class weighting (`scale_pos_weight=13.97`) inflated raw scores ~6–7× and pushed too many cases into High."
        )
        return {
            "reply": reply,
            "sources": ["risk_category_summary.csv", "model_metrics.json"],
            "tables": [self._fmt_table(["Category", "Records", "Damaging", "Avg Predicted", "Actual Rate"], rows)],
        }

    def _answer_priorities(self, depth: int) -> dict[str, Any]:
        top = self.mp_df.head(depth)
        rows = [
            [
                f"{r['airport_id']} (M{int(r['month'])})",
                str(r["phase_of_flight"]),
                str(r["top_species_group"]),
                f"{int(r['record_count'])}",
                f"{r['avg_predicted_risk']*100:.1f}%",
                f"{r['actual_damaging_rate']*100:.1f}%",
                str(r["risk_category"]),
            ]
            for _, r in top.iterrows()
        ]
        return {
            "reply": f"Top **{len(top)} monitoring priorities** (airport × month × phase with ≥10 labeled records, ranked by average predicted damaging risk):",
            "sources": ["monitoring_priorities.csv"],
            "tables": [self._fmt_table(["Airport/Mo", "Phase", "Top Group", "n", "Pred Risk", "Actual %", "Category"], rows)],
        }

    def _answer_airport(self, airport: str, depth: int) -> dict[str, Any]:
        sub = self.df[self.df["airport_id"].astype(str).str.upper() == airport]
        if sub.empty:
            return {"reply": f"Airport **`{airport}`** was not found in the 2019–2025 cleaned dataset.", "sources": ["model_features.csv"], "tables": []}
        labeled = int(sub["_dmg"].notna().sum())
        damaging = int(sub["_dmg"].sum())
        rate = (damaging / labeled * 100) if labeled else 0.0
        name = str(self.airport_names.get(airport, "UNKNOWN"))
        top_sp = sub["species"].value_counts().head(3).to_dict()
        sp_str = ", ".join(f"`{k}` ({v:,})" for k, v in top_sp.items())
        am_sub = self.am_df[self.am_df["airport_id"].astype(str).str.upper() == airport].sort_values("avg_predicted_risk", ascending=False).head(depth)
        rows = [
            [f"Month {int(r['month'])}", f"{int(r['record_count'])}", f"{r['avg_predicted_risk']*100:.1f}%", f"{r['actual_damaging_rate']*100:.1f}%", str(r["risk_category"])]
            for _, r in am_sub.iterrows()
        ]
        reply = (
            f"**{airport} — {name}** ({sub['state'].mode().iloc[0] if not sub['state'].empty else 'UNKNOWN'}):\n"
            f"- **Reported strikes (2019–2025):** `{len(sub):,}` (`{labeled:,}` labeled, `{damaging:,}` damaging = **`{rate:.1f}%`**)\n"
            f"- **Top species:** {sp_str}\n"
            f"- **Top flight phase:** `{sub['phase_of_flight'].mode().iloc[0] if not sub['phase_of_flight'].empty else 'UNKNOWN'}`\n"
            f"- *Counts are reported incidents, not flight-normalized rates.*"
        )
        return {
            "reply": reply,
            "sources": ["model_features.csv", "risk_by_airport_month.csv"],
            "tables": [self._fmt_table(["Month", "n", "Pred Risk", "Actual %", "Category"], rows)] if rows else [],
        }

    def _answer_top_airports(self, depth: int) -> dict[str, Any]:
        grp = (
            self.df.groupby(["airport_id", "airport", "state"], as_index=False)
            .agg(strikes=("incident_date", "count"), labeled=("_dmg", "count"), damaging=("_dmg", "sum"))
            .sort_values("strikes", ascending=False)
            .head(depth)
        )
        rows = [
            [
                str(r["airport_id"]),
                str(r["airport"])[:28],
                str(r["state"]),
                f"{int(r['strikes']):,}",
                f"{(r['damaging']/r['labeled']*100):.1f}%" if r["labeled"] else "—",
            ]
            for _, r in grp.iterrows()
        ]
        return {
            "reply": f"Top **{depth} airports by reported strikes** (2019–2025). Note: `ZZZZ` is FAA's official code for unknown/en-route locations (`20,799` rows, unmapped on the dashboard map).",
            "sources": ["model_features.csv"],
            "tables": [self._fmt_table(["ID", "Airport", "State", "Strikes", "Dmg %"], rows)],
        }

    def _answer_breakdown(self, col: str, title: str, depth: int) -> dict[str, Any]:
        grp = (
            self.df.groupby(col, as_index=False)
            .agg(strikes=("incident_date", "count"), labeled=("_dmg", "count"), damaging=("_dmg", "sum"))
            .sort_values("strikes", ascending=False)
            .head(depth)
        )
        rows = [
            [
                str(r[col]),
                f"{int(r['strikes']):,}",
                f"{int(r['labeled']):,}",
                f"{int(r['damaging']):,}",
                f"{(r['damaging']/r['labeled']*100):.1f}%" if r["labeled"] else "—",
            ]
            for _, r in grp.iterrows()
        ]
        return {
            "reply": f"**{title} breakdown** (2019–2025 cleaned dataset, sorted by reported strikes):",
            "sources": ["model_features.csv"],
            "tables": [self._fmt_table([title, "Strikes", "Labeled", "Damaging", "Dmg %"], rows)],
        }

    def _answer_subgroups(self, depth: int) -> dict[str, Any]:
        top = self.sub_df.head(depth)
        rows = [
            [
                str(r["group_col"]),
                str(r["group_val"]),
                f"{int(r['count']):,}",
                f"{int(r['positives']):,}",
                f"{r['actual_rate']*100:.1f}%",
                f"{r['precision']:.3f}",
                f"{r['recall']:.3f}",
            ]
            for _, r in top.iterrows()
        ]
        return {
            "reply": "Held-out 2025 **subgroup performance** for XGBoost (by season, species group, and phase of flight):",
            "sources": ["subgroup_performance.csv"],
            "tables": [self._fmt_table(["Group", "Value", "n", "Pos", "Rate", "Prec", "Recall"], rows)],
        }

    def _answer_predict(self, message: str, airport: str | None) -> dict[str, Any]:
        ap = airport or "KDEN"
        month = self._extract_month(message) or 7
        phase = self._extract_choice(message, PHASES) or "APPROACH"
        sp_grp = self._extract_choice(message, SPECIES_GROUPS) or "BIRDS"
        tod = self._extract_choice(message, TIMES_OF_DAY) or "DAY"
        hb = "0-500 ft"
        for pat, val in HEIGHT_PATTERNS:
            if re.search(pat, message, re.IGNORECASE):
                hb = val
                break
        sb = "UNKNOWN"
        for pat, val in SPEED_PATTERNS:
            if re.search(pat, message, re.IGNORECASE):
                sb = val
                break
        ns = "11+" if re.search(r"11\+|flock|many", message, re.IGNORECASE) else ("2-10" if re.search(r"2\s*-\s*10|multiple|several", message, re.IGNORECASE) else "1")
        state = "UNKNOWN"
        if ap in self.known_airports:
            st_mode = self.df.loc[self.df["airport_id"].astype(str).str.upper() == ap, "state"].mode()
            if not st_mode.empty:
                state = str(st_mode.iloc[0])

        res = predict_risk(
            airport=ap, month=month, state=state, phase_of_flight=phase,
            species_group=sp_grp, time_of_day=tod, height_band=hb,
            speed_band=sb, num_struck_band=ns,
        )
        base = float(self.meta.get("base_rate", 0.0668))
        mult = res["risk_score"] / max(base, 1e-6)
        factors_lines = [
            f"- **`{f['feature']}` = `{f['value']}`**: `{f['category_rate']*100:.1f}%` damaging rate (`{f['delta_vs_avg']*100:+.1f} pp` vs avg, n={f['records']:,})"
            for f in res["top_contributing_factors"]
        ]
        reply = (
            f"### Live XGBoost Prediction: **`{res['risk_category']}`** — **`{res['risk_score']*100:.1f}%`** (`{mult:.1f}×` average `{base*100:.1f}%`)\n"
            f"- **Scenario:** `{ap}` ({state}) · Month `{month}` · `{phase}` · `{tod}` · `{sp_grp}` · height `{hb}` · speed `{sb}` · struck `{ns}`\n"
            f"- **Cut-offs:** Low `< {res['category_cutoffs']['medium']*100:.1f}%`, Medium `{res['category_cutoffs']['medium']*100:.1f}%–{res['category_cutoffs']['high']*100:.1f}%`, High `≥ {res['category_cutoffs']['high']*100:.1f}%`\n"
            f"- **Historical records:** `{res['historical_records_airport']:,}` at `{ap}` (`{res['historical_records_airport_month']:,}` in month `{month}`)\n\n"
            f"**Top contributing factors:**\n" + "\n".join(factors_lines) + f"\n\n*{res['caveat']}*"
        )
        return {"reply": reply, "sources": ["best_model.joblib", "predict_risk.py"], "tables": []}

    def _answer_dashboard(self) -> dict[str, Any]:
        reply = (
            "The **Streamlit Dashboard** (`ps08/app.py`, `http://localhost:8501`) has **4 tabs** driven by **12 synchronized sidebar filters** (plus Reset Filters):\n"
            "- **Overview & Map:** 5 KPI cards, interactive Carto Positron airport map (`107,460` mapped / `20,816` unmapped `ZZZZ`), adaptive weekly/monthly stacked bar chart, Top 15 Airports, and sortable Airport Risk Summary table.\n"
            "- **Patterns & Severity:** Species groups, Top 15 species, Damage level distribution (`No damage`, `Maybe minor`, `Minor`, `Substantial`, `Destroyed`, `Unknown`), damaging % by phase/season/sky, height & speed boxplots, and species-group × phase heatmap.\n"
            "- **Risk Predictor (ML):** Live XGBoost estimator with realistic defaults, relative-risk multiplier, model comparison table, confusion matrix, and feature importance.\n"
            "- **Datasets:** Searchable filtered views of `strikes_clean.csv`, `model_features.csv`, and `flagged_rows.csv` with CSV download."
        )
        return {"reply": reply, "sources": ["app.py", "model_features.csv"], "tables": []}

    def _answer_leakage_or_limits(self, kind: str) -> dict[str, Any]:
        if kind == "leakage":
            return {
                "reply": (
                    "**Leakage Audit Summary (`reports/leakage_audit.md`):**\n"
                    "- **Kept (pre-strike / at-strike only):** `year`, `month`, `quarter`, `day_of_week`, `is_weekend`, `season`, `time_of_day`, `state`, `airport_id`, `phase_of_flight`, `sky`, `precipitation`, `height_band`, `speed_band`, `species_group`, `num_struck_band`.\n"
                    "- **Excluded from ML features:** `incident_date` (split only), `airport` (dup), `airport_strike_count` (global count → leakage), raw `height`/`speed`/`num_struck`/`species`, and **all post-strike columns** (`cost_*`, `damage_*`, `effect*`, `str_*`, `dam_*`, `ing_eng*`, `remarks`, `comments`, `remains_*`, `aos`, injuries/fatalities)."
                ),
                "sources": ["leakage_audit.md"],
                "tables": [],
            }
        return {
            "reply": "**Data Limitations & Bias (`reports/limitations.md`):**\n" + "\n".join(
                ln for ln in self.limitations_md.splitlines() if ln.startswith("- ")
            ),
            "sources": ["limitations.md"],
            "tables": [],
        }

    def answer(self, message: str, model: str = "xgboost", effort: str = "Medium") -> dict[str, Any]:
        self.maybe_reload()
        text = (message or "").strip()
        low = text.lower()
        depth = self._depth(effort)
        airport = self._extract_airport(text)

        if not text:
            return self._answer_summary(depth)

        # Slash commands from PromptBar
        if low.startswith("/help"):
            return {
                "reply": (
                    "Available commands:\n"
                    "- `/summary` — dataset & model snapshot\n"
                    "- `/metrics` or `/compare` — test-set model comparison\n"
                    "- `/factors` — top permutation-importance features\n"
                    "- `/priorities` — top airport/month/phase monitoring targets\n"
                    "- `/airports` — top airports by reported strikes\n"
                    "- `/predict KDEN sep en route mammals` — live XGBoost risk estimate\n"
                    "- `/limits` — reporting limitations & bias\n\n"
                    "Or ask in plain English, e.g. *\"What is the risk at KJFK in October during climb with birds?\"*"
                ),
                "sources": ["PS08 Chat Router"],
                "tables": [],
            }
        if low.startswith("/summary"):
            return self._answer_summary(depth)
        if low.startswith(("/metrics", "/compare")):
            return self._answer_models(depth)
        if low.startswith("/factors"):
            return self._answer_factors(depth)
        if low.startswith("/priorities"):
            return self._answer_priorities(depth)
        if low.startswith("/airports"):
            return self._answer_top_airports(depth)
        if low.startswith("/limits"):
            return self._answer_leakage_or_limits("limits")
        if low.startswith("/predict"):
            return self._answer_predict(text, airport)

        # Natural-language routing
        if any(k in low for k in ("predict", "estimate", "what is the risk", "risk at", "risk for", "chance of damage")):
            return self._answer_predict(text, airport)
        if any(k in low for k in ("leakage", "excluded", "post-strike", "audit")):
            return self._answer_leakage_or_limits("leakage")
        if any(k in low for k in ("limitation", "bias", "voluntary", "caveat", "warning")):
            return self._answer_leakage_or_limits("limits")
        if any(k in low for k in ("why high", "high for everything", "calibrat", "brier", "risk categor", "cut-off", "cutoff", "low / medium", "medium", "scale_pos_weight")):
            return self._answer_categories()
        if any(k in low for k in ("subgroup", "recall by", "precision by")):
            return self._answer_subgroups(depth)
        if any(k in low for k in ("metric", "compare", "accuracy", "roc", "pr-auc", "pr auc", "f1", "random forest", "logistic", "baseline", "tuning", "xgboost")):
            return self._answer_models(depth)
        if any(k in low for k in ("factor", "important", "feature", "driver", "cause", "why do strikes")):
            return self._answer_factors(depth)
        if any(k in low for k in ("priorit", "monitor", "prevent", "patrol", "focus")):
            return self._answer_priorities(depth)
        if airport and any(k in low for k in ("about", "stats", "info", "tell me", "strikes at", "airport", "month")):
            return self._answer_airport(airport, depth)
        if "airport" in low or "where" in low or ("map" in low and "most" in low):
            return self._answer_top_airports(depth)
        if "dashboard" in low or "streamlit" in low or "filter" in low or "tab" in low or "visual" in low:
            return self._answer_dashboard()
        if "species" in low or "bird" in low or "mammal" in low or "reptile" in low:
            return self._answer_breakdown("species_group", "Species Group", depth)
        if "phase" in low or "approach" in low or "landing" in low or "takeoff" in low or "climb" in low:
            return self._answer_breakdown("phase_of_flight", "Phase of Flight", depth)
        if "season" in low or "winter" in low or "summer" in low or "autumn" in low or "spring" in low:
            return self._answer_breakdown("season", "Season", depth)
        if "time of day" in low or "night" in low or "dawn" in low or "dusk" in low:
            return self._answer_breakdown("time_of_day", "Time of Day", depth)
        if "weather" in low or "sky" in low or "cloud" in low or "rain" in low:
            return self._answer_breakdown("sky", "Sky Condition", depth)
        if "year" in low or "trend" in low or "2019" in low or "2025" in low:
            return self._answer_breakdown("year", "Year", 10)
        if airport:
            return self._answer_airport(airport, depth)
        if any(k in low for k in ("dataset", "data", "how many", "summary", "overview", "hello", "hi", "what can you")):
            return self._answer_summary(depth)

        return {
            "reply": (
                "I can answer anything grounded in your **PS08 dashboard, cleaned 2019–2025 FAA data, and trained XGBoost model** — try asking about:\n"
                "- *\"Predict risk at KDEN in September during EN ROUTE with mammals\"*\n"
                "- *\"Compare XGBoost vs the baselines\"*\n"
                "- *\"What are the top contributing factors?\"*\n"
                "- *\"Show the top monitoring priorities\"*\n"
                "- *\"Explain Low / Medium / High risk categories\"*\n"
                "- *\"Tell me about airport KDFW\"* or type `/` for commands and `@` for sources."
            ),
            "sources": ["PS08 Chat Router"],
            "tables": [],
        }


KB = KnowledgeBase()


MAX_BODY_BYTES = 16_384
MAX_MESSAGE_CHARS = 1_000


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/health":
            self._send_json(200, {"status": "ok", "model": KB.meta["selected_model"]})
            return
        if path == "/api/summary":
            self._send_json(200, KB.summary())
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/chat":
            self._send_json(404, {"error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self._send_json(413, {"error": "Request body too large"})
            return
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Invalid JSON"})
            return
        if not isinstance(body, dict):
            self._send_json(400, {"error": "Expected JSON object"})
            return
        message = str(body.get("message", ""))[:MAX_MESSAGE_CHARS]
        result = KB.answer(
            message=message,
            model=str(body.get("model", "xgboost"))[:32],
            effort=str(body.get("effort", "Medium"))[:16],
        )
        self._send_json(200, result)

    def log_message(self, format: str, *args: Any) -> None:
        del format, args


def main() -> None:
    port = 8765
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"PS08 Chat API listening on http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
