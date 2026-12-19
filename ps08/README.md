# Airport Wildlife Risk (PS08)

End-to-end FAA wildlife strike intelligence system following [PS08_Model.md](../PS08_Model.md): cleaning pipeline, leakage audit, chronological train/val/test evaluation, **XGBoost** damage-risk model, explainability, Power BI-ready priority exports, CLI predictor, model card, and interactive Streamlit dashboard.

## Setup

Run all commands from the `ps08` folder.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Deploy the dashboard

Deploy the Streamlit dashboard separately from the chatbot using the same GitHub repository:

1. In Streamlit Community Cloud, create an app from this repository and the `main` branch.
2. Set the main file path to `ps08/app.py`. The dashboard dependencies are in `ps08/requirements.txt`.
3. In the Vercel chatbot project, set its root directory to `ps08/chatbot` and set `VITE_DASHBOARD_URL` to the public Streamlit app URL.

## Exact run order

```powershell
python src/prepare_data.py --strikes data/raw/strikes.csv --min-year 2019 --max-year 2025
python src/train_model.py
python src/predict_risk.py --airport KDEN --month 9 --phase "EN ROUTE" --species-group MAMMALS --height-band "501-2000 ft" --num-struck-band "2-10"
streamlit run app.py
```

## Key files & outputs

- `src/prepare_data.py` — Round 1 cleaning & feature engineering (`data/clean/strikes_clean.csv`, `data/clean/model_features.csv`)
- `src/modeling.py` — shared `make_preprocessor(X, scale)`, feature allowlist, risk-category helper, bootstrap CI
- `src/train_model.py` — full PS08_Model pipeline (chronological 64/16/20 split, validation tuning, baselines + LR + RF + XGBoost, calibration check, permutation importance, plots, Power BI CSVs, model card)
- `src/predict_risk.py` — CLI and Python `predict_risk(...)` function returning category, score, top contributing factors, historical record counts, and caveat
- `app.py` — interactive Streamlit dashboard (global filters, map, severity/pattern charts, Risk Predictor tab, dataset explorer)
- `models/` — `best_model.joblib`, `risk_model.joblib`, `xgb_model.json`, `model_metrics.json`
- `reports/` — `leakage_audit.md`, `model_results.csv`, `model_card.md`, `feature_importance.csv`/`.png`, `confusion_matrix.png`, `pr_curve.png`, `calibration.png`, `subgroup_performance.csv`, `risk_category_summary.csv`, `risk_by_airport_month.csv` (Power BI), `monitoring_priorities.csv` (Power BI)

## Main limitations

- FAA reporting is voluntary and lacks flight-movement denominators; counts reflect reported incidents, not true per-flight strike rates.
- High missingness in speed, height, weather, and damage level reduces precision.
- Annual reported damaging rate declined from 7.7% (2019) to 5.6% (2025), showing temporal drift.
- Decision-support tool only — estimates from reported strikes support, not replace, expert judgement.
