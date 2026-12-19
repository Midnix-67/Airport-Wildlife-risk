"""PS08 Airport Wildlife Risk — Interactive Streamlit Dashboard & ML Predictor."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import pandas as pd
import plotly.express as px
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from prepare_data import species_group  # noqa: E402

CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
MODELS_DIR = PROJECT_ROOT / "models"


st.set_page_config(
    page_title="Airport Wildlife Risk (PS08)",
    layout="wide",
    initial_sidebar_state="expanded",
)


DASHBOARD_COLS = {
    "incident_date", "year", "month", "quarter", "day_of_week", "is_weekend", "season",
    "time_of_day", "state", "airport_id", "airport", "airport_latitude", "airport_longitude",
    "species_group", "species", "phase_of_flight", "sky", "precipitation",
    "height", "height_band", "speed", "speed_band", "num_struck_band",
    "damage_level_decoded", "damaging",
}


@st.cache_data
def load_csv(path: Path, mtime: float, restrict_cols: bool = False) -> pd.DataFrame:
    """Load CSV keyed by file mtime so dropping in new FAA data refreshes cache."""
    del mtime
    if restrict_cols:
        return pd.read_csv(path, low_memory=False, usecols=lambda c: c in DASHBOARD_COLS)
    return pd.read_csv(path, low_memory=False)


def load_datasets() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    strikes_path = CLEAN_DIR / "strikes_clean.csv"
    features_path = CLEAN_DIR / "model_features.csv"
    flagged_path = CLEAN_DIR / "flagged_rows.csv"

    strikes = load_csv(strikes_path, strikes_path.stat().st_mtime, restrict_cols=True).copy()
    features = load_csv(features_path, features_path.stat().st_mtime).copy()
    flagged = load_csv(flagged_path, flagged_path.stat().st_mtime).copy()

    strikes["incident_date"] = pd.to_datetime(strikes["incident_date"], errors="coerce")
    if "species" in strikes.columns:
        strikes["species_group"] = strikes["species"].map(species_group)
    if "species" in features.columns:
        features["species_group"] = features["species"].map(species_group)

    # Normalize damaging to readable status + numeric 0/1/NaN.
    def parse_damaging(val: object) -> str:
        text = str(val).strip().lower()
        if text in ("true", "1", "yes"):
            return "Damaging"
        if text in ("false", "0", "no"):
            return "Non-damaging"
        return "Unknown"

    if "damaging" in strikes.columns:
        strikes["damage_status"] = strikes["damaging"].map(parse_damaging)
        strikes["damaging_num"] = strikes["damage_status"].map(
            {"Damaging": 1.0, "Non-damaging": 0.0}
        )
    else:
        strikes["damage_status"] = "Unknown"
        strikes["damaging_num"] = float("nan")

    for col in (
        "season",
        "state",
        "airport_id",
        "airport",
        "species_group",
        "species",
        "phase_of_flight",
        "time_of_day",
        "sky",
        "precipitation",
        "damage_level_decoded",
    ):
        if col in strikes.columns:
            strikes[col] = strikes[col].astype("string").fillna("UNKNOWN").str.strip()

    if "airport_id" in strikes.columns and "airport" in strikes.columns:
        strikes["airport_label"] = strikes["airport_id"] + " — " + strikes["airport"]
    return strikes, features, flagged


@st.cache_resource
def load_model_bundle(model_path: Path, mtime: float) -> dict | None:
    del mtime
    if not model_path.exists():
        return None
    return joblib.load(model_path)


def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
    st.sidebar.header("Dashboard Filters")
    valid_dates = df["incident_date"].dropna()
    min_d = valid_dates.min().date() if not valid_dates.empty else None
    max_d = valid_dates.max().date() if not valid_dates.empty else None

    filter_specs = [
        ("season", "Season"),
        ("state", "State"),
        ("airport_label", "Airport"),
        ("species_group", "Species group"),
        ("species", "Species"),
        ("phase_of_flight", "Phase of flight"),
        ("time_of_day", "Time of day"),
        ("sky", "Sky condition"),
        ("precipitation", "Precipitation"),
        ("damage_level_decoded", "Damage level"),
    ]

    def reset_filters() -> None:
        if min_d is not None and max_d is not None:
            st.session_state["flt_date_range"] = (min_d, max_d)
        for col, _ in filter_specs:
            st.session_state[f"flt_{col}"] = []
        st.session_state["flt_damage_status"] = "All"

    st.sidebar.button("Reset Filters", on_click=reset_filters, width="stretch")

    filtered = df.copy()
    if min_d is not None and max_d is not None:
        date_range = st.sidebar.date_input(
            "Date range",
            value=(min_d, max_d),
            min_value=min_d,
            max_value=max_d,
            key="flt_date_range",
        )
        if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
            start_d, end_d = date_range
            filtered = filtered[
                filtered["incident_date"].dt.date.between(start_d, end_d)
            ]

    for col, label in filter_specs:
        if col not in filtered.columns:
            continue
        options = sorted(df[col].dropna().unique().tolist())
        selected = st.sidebar.multiselect(label, options=options, default=[], key=f"flt_{col}")
        if selected:
            filtered = filtered[filtered[col].isin(selected)]

    status_choice = st.sidebar.selectbox(
        "Damage status",
        options=["All", "Damaging", "Non-damaging", "Unknown"],
        index=0,
        key="flt_damage_status",
    )
    if status_choice != "All":
        filtered = filtered[filtered["damage_status"] == status_choice]

    st.sidebar.divider()
    st.sidebar.caption(
        f"Showing **{len(filtered):,}** of **{len(df):,}** reported strikes."
    )
    return filtered


def render_overview_and_map(filtered: pd.DataFrame) -> None:
    labeled = filtered[filtered["damaging_num"].notna()]
    damaging_cnt = int(labeled["damaging_num"].sum()) if not labeled.empty else 0
    labeled_cnt = len(labeled)
    damaging_rate = (damaging_cnt / labeled_cnt * 100) if labeled_cnt else 0.0

    mapped = filtered.dropna(subset=["airport_latitude", "airport_longitude"])
    mapped = mapped[
        mapped["airport_latitude"].between(-90, 90)
        & mapped["airport_longitude"].between(-180, 180)
        & ~((mapped["airport_latitude"] == 0) & (mapped["airport_longitude"] == 0))
    ]
    unmapped_cnt = len(filtered) - len(mapped)
    unique_airports = filtered["airport_id"].nunique() if "airport_id" in filtered else 0
    top_species = (
        filtered["species"].mode().iloc[0]
        if "species" in filtered and not filtered["species"].empty
        else "N/A"
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Reported Strikes", f"{len(filtered):,}")
    k2.metric(
        "Damaging Rate (labeled)",
        f"{damaging_rate:.1f}%",
        f"{damaging_cnt}/{labeled_cnt} labeled",
        delta_color="off",
    )
    k3.metric("Unique Airports", f"{unique_airports:,}")
    k4.metric("Unmapped Rows", f"{unmapped_cnt:,}")
    k5.metric("Top Species", top_species)

    st.subheader("Airport Wildlife Strike Map")
    if mapped.empty:
        st.info("No geolocated strikes match the current filters.")
    else:
        airport_agg = (
            mapped.groupby(
                ["airport_id", "airport", "state", "airport_latitude", "airport_longitude"],
                as_index=False,
            )
            .agg(
                strikes=("incident_date", "count"),
                labeled_strikes=("damaging_num", "count"),
                damaging_strikes=("damaging_num", "sum"),
                top_species=("species", lambda s: s.mode().iloc[0] if not s.empty else "UNKNOWN"),
            )
        )
        airport_agg["damaging_rate_pct"] = (
            (airport_agg["damaging_strikes"] / airport_agg["labeled_strikes"] * 100)
            .where(airport_agg["labeled_strikes"] > 0)
            .round(1)
        )
        fig_map = px.scatter_map(
            airport_agg,
            lat="airport_latitude",
            lon="airport_longitude",
            size="strikes",
            color="damaging_rate_pct",
            color_continuous_scale="YlOrRd",
            range_color=[0, 100],
            size_max=30,
            zoom=2.4,
            hover_name="airport",
            hover_data={
                "airport_id": True,
                "state": True,
                "strikes": True,
                "damaging_strikes": True,
                "labeled_strikes": True,
                "damaging_rate_pct": True,
                "top_species": True,
                "airport_latitude": False,
                "airport_longitude": False,
            },
            labels={"damaging_rate_pct": "Damaging %"},
            map_style="carto-positron",
            height=470,
        )
        fig_map.update_layout(margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig_map, width="stretch")
        if unmapped_cnt:
            st.caption(
                f"{unmapped_cnt} filtered record(s) have no coordinates (e.g., airport ID `ZZZZ`) and are excluded from the map."
            )

    c1, c2 = st.columns(2)
    with c1:
        dated = filtered.dropna(subset=["incident_date"])
        span_days = int((dated["incident_date"].max() - dated["incident_date"].min()).days) if not dated.empty else 0
        freq, bucket_label = ("M", "Month") if span_days > 180 else ("W", "Week")
        st.subheader(f"Strikes Over Time ({bucket_label}ly)")
        grouped_time = (
            dated.assign(period=lambda d: d["incident_date"].dt.to_period(freq).dt.start_time)
            .groupby(["period", "damage_status"], as_index=False)
            .size()
            .rename(columns={"size": "strikes"})
        )
        if not grouped_time.empty:
            fig_time = px.bar(
                grouped_time,
                x="period",
                y="strikes",
                color="damage_status",
                color_discrete_map={
                    "Damaging": "#d62728",
                    "Non-damaging": "#2ca02c",
                    "Unknown": "#7f7f7f",
                },
                labels={"period": bucket_label, "strikes": "Reported strikes", "damage_status": "Status"},
                height=340,
            )
            fig_time.update_layout(margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig_time, width="stretch")

    with c2:
        st.subheader("Top Airports (Reported Strikes)")
        top_airports = (
            filtered.groupby("airport_label", as_index=False)
            .size()
            .rename(columns={"size": "strikes"})
            .sort_values("strikes", ascending=False)
            .head(15)
        )
        fig_air = px.bar(
            top_airports.sort_values("strikes"),
            x="strikes",
            y="airport_label",
            orientation="h",
            labels={"strikes": "Reported strikes", "airport_label": "Airport"},
            height=340,
        )
        fig_air.update_layout(margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_air, width="stretch")

    st.subheader("Airport Risk Summary")
    summary = (
        filtered.groupby(["airport_id", "airport", "state"], as_index=False)
        .agg(
            strikes=("incident_date", "count"),
            labeled=("damaging_num", "count"),
            damaging=("damaging_num", "sum"),
            top_species=("species", lambda s: s.mode().iloc[0] if not s.empty else "UNKNOWN"),
        )
        .sort_values(["strikes", "damaging"], ascending=False)
    )
    summary["damaging_rate_pct"] = (
        (summary["damaging"] / summary["labeled"] * 100)
        .where(summary["labeled"] > 0)
        .round(1)
    )
    summary["damaging"] = summary["damaging"].astype(int)
    st.dataframe(summary, width="stretch", hide_index=True)


def render_rate_chart(df: pd.DataFrame, group_col: str, title: str) -> None:
    agg = (
        df.groupby(group_col, as_index=False)
        .agg(
            strikes=("incident_date", "count"),
            labeled=("damaging_num", "count"),
            damaging=("damaging_num", "sum"),
        )
        .sort_values("strikes", ascending=False)
        .head(15)
    )
    agg["damaging_rate_pct"] = (
        (agg["damaging"] / agg["labeled"] * 100).where(agg["labeled"] > 0).fillna(0.0).round(1)
    )
    agg["label"] = agg.apply(lambda r: f"{r['damaging_rate_pct']:.0f}% (n={int(r['labeled'])})", axis=1)
    fig = px.bar(
        agg,
        x=group_col,
        y="damaging_rate_pct",
        text="label",
        hover_data=["strikes", "labeled", "damaging"],
        labels={group_col: title, "damaging_rate_pct": "Damaging % (labeled rows)"},
        height=340,
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(yaxis_range=[0, 115], margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(fig, width="stretch")


def render_patterns(filtered: pd.DataFrame) -> None:
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Strikes by Species Group")
        sg = (
            filtered.groupby("species_group", as_index=False)
            .size()
            .rename(columns={"size": "strikes"})
            .sort_values("strikes", ascending=False)
        )
        fig_sg = px.bar(sg, x="species_group", y="strikes", height=320)
        fig_sg.update_layout(margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_sg, width="stretch")

    with c2:
        st.subheader("Top 15 Species")
        sp = (
            filtered.groupby("species", as_index=False)
            .size()
            .rename(columns={"size": "strikes"})
            .sort_values("strikes", ascending=False)
            .head(15)
        )
        fig_sp = px.bar(sp.sort_values("strikes"), x="strikes", y="species", orientation="h", height=320)
        fig_sp.update_layout(margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_sp, width="stretch")

    c3, c4 = st.columns(2)
    with c3:
        st.subheader("Damage Level Distribution")
        dmg = (
            filtered.groupby("damage_level_decoded", as_index=False)
            .size()
            .rename(columns={"size": "strikes"})
            .sort_values("strikes", ascending=False)
        )
        fig_dmg = px.bar(dmg, x="damage_level_decoded", y="strikes", height=340)
        fig_dmg.update_layout(margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_dmg, width="stretch")

    with c4:
        st.subheader("Damaging Rate by Phase of Flight")
        render_rate_chart(filtered, "phase_of_flight", "Phase of flight")

    c5, c6 = st.columns(2)
    with c5:
        st.subheader("Damaging Rate by Season")
        render_rate_chart(filtered, "season", "Season")

    with c6:
        st.subheader("Damaging Rate by Sky Condition")
        render_rate_chart(filtered, "sky", "Sky condition")

    c7, c8 = st.columns(2)
    with c7:
        st.subheader("Height Distribution by Damage Status")
        h_df = filtered.dropna(subset=["height"])
        if h_df.empty:
            st.info("No height measurements in filtered rows.")
        else:
            fig_h = px.box(
                h_df,
                x="damage_status",
                y="height",
                points="all" if len(h_df) <= 1500 else "outliers",
                height=320,
            )
            fig_h.update_layout(margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig_h, width="stretch")

    with c8:
        st.subheader("Speed Distribution by Damage Status")
        s_df = filtered.dropna(subset=["speed"])
        if s_df.empty:
            st.info("No speed measurements in filtered rows.")
        else:
            fig_s = px.box(
                s_df,
                x="damage_status",
                y="speed",
                points="all" if len(s_df) <= 1500 else "outliers",
                height=320,
            )
            fig_s.update_layout(margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig_s, width="stretch")

    st.subheader("Species Group × Phase of Flight Heatmap")
    heat = pd.crosstab(filtered["species_group"], filtered["phase_of_flight"])
    fig_heat = px.imshow(
        heat,
        text_auto=True,
        aspect="auto",
        color_continuous_scale="Blues",
        labels=dict(x="Phase of flight", y="Species group", color="Strikes"),
        height=320,
    )
    fig_heat.update_layout(margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig_heat, width="stretch")


def render_predictor() -> None:
    model_path = MODELS_DIR / "risk_model.joblib"
    if not model_path.exists():
        st.warning(
            "No trained model found yet. Run `python src/train_model.py` from `ps08/` to train and save the model."
        )
        return

    bundle = load_model_bundle(model_path, model_path.stat().st_mtime)
    meta = bundle["metadata"]
    pipeline = bundle["pipeline"]
    options = bundle["options"]

    if meta.get("is_prototype", True):
        st.warning(
            f"Prototype model trained on only **{meta['total_labeled_rows']} labeled rows** "
            f"({meta['class_balance']['damaging']} damaging / {meta['class_balance']['non_damaging']} non-damaging). "
            "Add multi-year FAA strike data and re-run `src/prepare_data.py` + `src/train_model.py` for reliable predictions."
        )

    m1, m2, m3, m4, m5 = st.columns(5)
    best = meta["selected_model"]
    bm = meta["model_comparison"][best]
    split_label = meta.get("split_strategy", f"stratified_kfold_{meta.get('cv_folds', 0)}")
    m1.metric("Selected Model", best)
    m2.metric("PR-AUC", f"{bm.get('pr_auc', 0.0):.3f}")
    m3.metric("ROC-AUC", f"{bm['roc_auc']:.3f}")
    m4.metric("Brier Score", f"{bm.get('brier_score', 0.0):.3f}")
    m5.metric("Labeled Rows", f"{meta['total_labeled_rows']:,}")
    lv = meta.get("library_versions", {})
    xgb_note = f" · XGBoost `{lv['xgboost']}` (best iter: `{meta.get('xgb_best_iteration')}`)" if "xgboost" in lv else ""
    st.caption(
        f"Evaluation split: `{split_label}` · Train range: `{meta.get('train_date_range')}` · "
        f"Versions: Python `{lv.get('python', '?')}`, sklearn `{lv.get('scikit_learn', '?')}`{xgb_note}"
    )

    st.subheader("Interactive Damage-Risk Estimator")
    st.caption("Uses pre-strike / at-strike inputs only (no post-strike leakage fields).")

    with st.form("risk_form"):
        c1, c2, c3 = st.columns(3)
        month = c1.selectbox("Month", options=list(range(1, 13)), index=6)
        quarter = (month - 1) // 3 + 1
        season = (
            "WINTER" if month in (12, 1, 2)
            else "SPRING" if month in (3, 4, 5)
            else "SUMMER" if month in (6, 7, 8)
            else "AUTUMN"
        )
        is_weekend = 1.0 if c1.checkbox("Weekend flight?") else 0.0

        def pick(col_widget, key: str, label: str, preferred: str | None = None) -> str:
            opts = options.get(key, ["UNKNOWN"])
            idx = opts.index(preferred) if preferred in opts else 0
            return col_widget.selectbox(label, options=opts, index=idx)

        day_of_week = pick(c1, "day_of_week", "Day of week", "MONDAY")
        state = pick(c1, "state", "State", "CO")
        airport_id = pick(c2, "airport_id", "Airport ID", "KDEN")
        phase = pick(c2, "phase_of_flight", "Phase of flight", "APPROACH")
        time_of_day = pick(c2, "time_of_day", "Time of day", "DAY") if "time_of_day" in meta.get("categorical_features", []) else "UNKNOWN"
        sky = pick(c2, "sky", "Sky condition", "NO CLOUD")
        precip = pick(c2, "precipitation", "Precipitation", "UNKNOWN")
        species_grp = pick(c3, "species_group", "Species group", "BIRDS")
        height_b = pick(c3, "height_band", "Height band", "0-500 FT")
        speed_b = pick(c3, "speed_band", "Speed band", "UNKNOWN")
        struck_b = pick(c3, "num_struck_band", "Number struck band", "1")

        submitted = st.form_submit_button("Predict Damage Risk")

    if submitted:
        row = {
            "year": 2025,
            "month": month,
            "quarter": quarter,
            "is_weekend": is_weekend,
            "season": season,
            "day_of_week": day_of_week,
            "time_of_day": time_of_day,
            "state": state,
            "airport_id": airport_id,
            "phase_of_flight": phase,
            "sky": sky,
            "precipitation": precip,
            "height_band": height_b,
            "speed_band": speed_b,
            "species_group": species_grp,
            "num_struck_band": struck_b,
        }
        input_cols = meta["numeric_features"] + meta["categorical_features"]
        input_df = pd.DataFrame([{k: row.get(k, "UNKNOWN") for k in input_cols}])
        prob = float(pipeline.predict_proba(input_df)[0, 1])
        cuts = meta.get("category_cutoffs", {"high": 0.6, "medium": 0.35})
        band = "High" if prob >= cuts["high"] else ("Medium" if prob >= cuts["medium"] else "Low")
        base_rate = float(meta.get("base_rate", 0.067))
        mult = prob / max(base_rate, 1e-6)
        st.success(
            f"Estimated damaging-strike probability: **{prob * 100:.1f}%** "
            f"(**{mult:.1f}×** average `{base_rate * 100:.1f}%`) — Risk category: **{band}**"
        )
        st.caption(
            f"Cut-offs: Low `< {cuts['medium']*100:.1f}%`, Medium `{cuts['medium']*100:.1f}%–{cuts['high']*100:.1f}%`, "
            f"High `≥ {cuts['high']*100:.1f}%`. Estimated from reported strikes; supports, not replaces, expert judgement."
        )

    st.divider()
    left, right = st.columns(2)
    with left:
        st.subheader("Test-Set Model Comparison")
        comp_rows = [
            {"Model": name, **{k: v for k, v in metrics.items() if k != "confusion_matrix"}}
            for name, metrics in meta["model_comparison"].items()
        ]
        st.dataframe(pd.DataFrame(comp_rows), width="stretch", hide_index=True)

        cm = bm["confusion_matrix"]
        fig_cm = px.imshow(
            cm,
            text_auto=True,
            x=["Pred: No Damage", "Pred: Damaging"],
            y=["Actual: No Damage", "Actual: Damaging"],
            color_continuous_scale="Blues",
            height=260,
        )
        fig_cm.update_layout(margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_cm, width="stretch")

    with right:
        st.subheader("Top Contributing Features")
        fi = pd.DataFrame(meta.get("top_features", []))
        if not fi.empty:
            fig_fi = px.bar(
                fi.sort_values("importance"),
                x="importance",
                y="feature",
                orientation="h",
                height=380,
            )
            fig_fi.update_layout(margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig_fi, width="stretch")


def render_datasets(
    strikes_full: pd.DataFrame,
    filtered: pd.DataFrame,
    features: pd.DataFrame,
    flagged: pd.DataFrame,
) -> None:
    choice = st.radio(
        "Dataset view",
        options=["strikes_clean.csv (filtered)", "model_features.csv (filtered)", "flagged_rows.csv"],
        horizontal=True,
    )
    if choice.startswith("strikes_clean"):
        table = filtered.drop(columns=["airport_label", "damage_status", "damaging_num"], errors="ignore")
    elif choice.startswith("model_features"):
        if len(features) == len(strikes_full):
            table = features.loc[features.index.intersection(filtered.index)]
        else:
            st.caption("Showing full `model_features.csv` because its row count differs from `strikes_clean.csv`.")
            table = features
    else:
        table = flagged

    query = st.text_input("Search rows (case-insensitive)", value="")
    if query.strip() and not table.empty:
        mask = table.astype(str).apply(
            lambda col: col.str.contains(query.strip(), case=False, na=False)
        ).any(axis=1)
        table = table[mask]

    st.caption(f"{len(table):,} rows × {table.shape[1]} columns")
    if len(table) > 5000:
        st.caption("Showing first 5,000 rows for fast rendering; use the download button below for the full filtered table.")
        st.dataframe(table.head(5000), width="stretch", height=420)
    else:
        st.dataframe(table, width="stretch", height=420)
    st.download_button(
        "Download shown table as CSV",
        data=table.to_csv(index=False).encode("utf-8"),
        file_name=choice.split(" ")[0],
        mime="text/csv",
    )

    with st.expander("Data Limitations & Reporting Bias"):
        st.markdown(
            "- **Voluntary reporting:** FAA strike reports undercount real wildlife strikes.\n"
            "- **No traffic denominator:** Counts reflect reported strikes, not flight-normalized risk rates.\n"
            "- **Missing fields & partial years:** Many records lack height, speed, weather, or damage labels.\n"
            "- **Class imbalance:** Damaging strikes are a minority; use PR-AUC, recall, and calibration rather than raw accuracy."
        )


def main() -> None:
    st.title("Airport Wildlife Risk Intelligence (PS08)")
    st.caption(
        "Voluntary FAA wildlife strike reports — counts show reported incidents, not flight-traffic-normalized risk rates."
    )

    if not (CLEAN_DIR / "strikes_clean.csv").exists():
        st.error("Cleaned datasets not found in `ps08/data/clean/`. Run `python src/prepare_data.py` first.")
        return

    strikes, features, flagged = load_datasets()
    filtered = apply_filters(strikes)

    tab_overview, tab_patterns, tab_ml, tab_data = st.tabs(
        ["Overview & Map", "Patterns & Severity", "Risk Predictor (ML)", "Datasets"]
    )

    if filtered.empty:
        with tab_overview:
            st.info("No records match the current filters. Adjust filters in the sidebar.")
        with tab_patterns:
            st.info("No records match the current filters.")
    else:
        with tab_overview:
            render_overview_and_map(filtered)
        with tab_patterns:
            render_patterns(filtered)

    with tab_ml:
        render_predictor()

    with tab_data:
        render_datasets(strikes, filtered, features, flagged)


if __name__ == "__main__":
    main()
