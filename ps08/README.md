# Airport Wildlife Risk (PS08)

Interactive Streamlit dashboard, airport strike map, and leakage-free damage-risk ML model built on top of the Round 1 FAA wildlife strike cleaning and EDA pipeline.

## Setup

Run all commands from the `ps08` folder.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Exact run order

When you add new FAA strike data (`*.xlsx` or `strikes.csv`) under `data/raw/` (plus `airports.csv` via `python src/download_airports.py` if needed):

```powershell
python src/check_data.py
python src/make_data_md.py
python src/prepare_data.py
python src/train_model.py
streamlit run app.py
```

If you are using the already-cleaned CSVs in `data/clean/`:

```powershell
python src/train_model.py
streamlit run app.py
```

## Data sources

- FAA National Wildlife Strike Database export (place under `data/raw/`)
- OurAirports airport reference: `data/raw/airports.csv` (`src/download_airports.py`)

FAA strike reporting is voluntary. Counts describe reported incidents and should not be interpreted as flight-traffic-normalized airport strike rates.

## Key files

- `app.py` — Streamlit dashboard (global filters, interactive Plotly airport map, severity/pattern charts, ML risk predictor, dataset explorer)
- `src/prepare_data.py` — reproducible cleaning & feature engineering pipeline (fixed `species_group` word-boundary classification and `ing_eng*` leakage flagging)
- `src/train_model.py` — leakage-free damage-risk model trainer (Logistic Regression vs Random Forest, Stratified K-Fold CV)
- `data/clean/strikes_clean.csv` — cleaned incident records
- `data/clean/model_features.csv` — modelling feature table
- `data/clean/flagged_rows.csv` — flagged impossible values for review
- `models/risk_model.joblib` & `models/model_metrics.json` — saved ML pipeline and evaluation metrics
- `reports/` — data dictionary, data quality report, limitations, cleaning log, and column mapping
- `01_eda.ipynb` — Round 1 exploratory data analysis notebook

## Main limitations

- The bundled extract has only 32 records (22 with known `damaging` labels) covering late 2026. The initial model is explicitly marked as a **prototype** until multi-year FAA strike data is added and `prepare_data.py` + `train_model.py` are re-run.
- Reporting is voluntary and lacks flight-movement denominators, so counts reflect reporting patterns rather than true strike rates.
- Predictions use pre-strike / at-strike features only and represent historical patterns, not guarantees.
