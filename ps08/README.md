# Airport Wildlife Risk — Round 1

Round 1 cleans reported FAA wildlife strikes, performs exploratory data analysis and creates modelling-ready features. The project does not train a model or build a dashboard.

## Setup

Run all commands from the `ps08` folder.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Exact run order

```powershell
python src/check_data.py
python src/make_data_md.py
python src/prepare_data.py
python src/build_eda_notebook.py
python -m jupyter nbconvert --to notebook --execute 01_eda.ipynb --ExecutePreprocessor.timeout=-1 --inplace
```

The scripts automatically find the FAA Excel export or a `strikes.csv` under `data/raw/`. They do not modify raw data.

## Data sources

- FAA National Wildlife Strike Database export: `data/raw/NWSD_Search_Export_12192026/NWSD_Search_Export_12192026.xlsx`
- OurAirports airport reference: `data/raw/airports.csv`
- Download/report date: 2026-12-19

FAA strike reporting is voluntary. Counts describe reported incidents and should not be interpreted as airport strike rates.

## Outputs

- `data/clean/strikes_clean.csv` — cleaned incident records
- `data/clean/model_features.csv` — modelling table for Round 1 features
- `data/clean/flagged_rows.csv` — impossible-date or numeric values for review
- `reports/cleaning_log.csv` — row counts for every cleaning step
- `reports/column_mapping.csv` — original-to-snake-case column mapping
- `reports/data_dictionary.md` — field meanings, missingness and leakage flags
- `reports/data_quality.md` — issues and fixes
- `reports/limitations.md` — reporting bias and limitations
- `DATA_CONTEXT.md` — raw schema and missingness profile
- `01_eda.ipynb` — complete EDA notebook

## Folder structure

```text
ps08/
├── data/
│   ├── raw/
│   └── clean/
├── src/
│   ├── check_data.py
│   ├── make_data_md.py
│   ├── prepare_data.py
│   └── build_eda_notebook.py
├── reports/
├── 01_eda.ipynb
├── DATA_CONTEXT.md
├── README.md
└── requirements.txt
```

## Main limitations

- The provided FAA extract has 32 records and covers only 2026, so the year is partial.
- Serious damage events are rare and `damaging` has unknown values.
- Missing species, weather and other fields limit comparisons.
- Airport counts are reporting counts, not rates, because aircraft traffic is unavailable.
