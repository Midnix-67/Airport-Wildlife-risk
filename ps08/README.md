# Airport Wildlife Risk (PS08)

Local, end-to-end FAA wildlife strike intelligence system: cleaning pipeline, interactive Streamlit dashboard with airport map & filters, and a leakage-free **XGBoost** damage-risk model trained on 2019–2025 FAA strike records.

## Setup

Run all commands from the `ps08` folder.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Exact run order

```powershell
python src/prepare_data.py --strikes data/raw/strikes.csv --min-year 2019 --max-year 2025
python src/train_model.py
streamlit run app.py
```

## How the local ML pipeline works

- **Primary model (`src/train_model.py`):** **XGBoost (`XGBClassifier`)** with `tree_method="hist"`, `eval_metric="aucpr"`, `scale_pos_weight` for imbalanced damaging strikes (~6.7%), and early stopping on the 80/20 time-based holdout split.
- **Benchmarks compared:** Logistic Regression, Random Forest, and Hist Gradient Boosting.
- **Saved artifacts (`models/`):**
  - `risk_model.joblib` — self-contained sklearn pipeline (preprocessing + XGBoost) loaded by `app.py`
  - `xgb_model.json` — portable native XGBoost booster JSON (e.g. for sharing or Hugging Face Hub upload later)
  - `model_metrics.json` — PR-AUC, ROC-AUC, Brier score, F1, precision, recall, confusion matrix, feature schema, date ranges, `scale_pos_weight`, `xgb_best_iteration`, and library versions
- **Safety:** Excludes all post-strike leakage fields and full-dataset airport counts from ML features, and runs an automatic load + `predict_proba` smoke test after saving.
- **Dashboard sync:** `app.py` reads CSVs and model artifacts keyed by file `mtime`, so re-running `prepare_data.py` + `train_model.py` refreshes the app automatically.

## Key files

- `app.py` — Streamlit dashboard (global sidebar filters + Reset Filters, Plotly airport map, adaptive weekly/monthly trend, Airport Risk Summary table, severity/pattern charts, Risk Predictor tab, searchable dataset explorer + CSV download)
- `src/prepare_data.py` — reproducible cleaning & feature engineering pipeline (`LATITUDE`/`LONGITUDE` support, FAA `TIME_OF_DAY` preservation, `NUM_STRUCK` range parsing, fixed `species_group`, `ing_eng*` leakage flag)
- `src/train_model.py` — local leakage-free XGBoost trainer with benchmark comparisons and contract smoke test
- `data/clean/` — `strikes_clean.csv`, `model_features.csv`, `flagged_rows.csv`
- `models/` — `risk_model.joblib`, `xgb_model.json`, `model_metrics.json`
- `reports/` — data dictionary, data quality report, limitations, cleaning log, column mapping
- `01_eda.ipynb` — Round 1 exploratory data analysis notebook

## Main limitations

- FAA reporting is voluntary and lacks flight-movement denominators; counts reflect reported incidents, not true per-flight strike rates.
- Many records have missing species, height, speed, weather, or damage labels.
- Predictions describe patterns in historical reported data, not guarantees.
