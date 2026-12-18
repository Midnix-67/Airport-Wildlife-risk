# PS08 | Airport Wildlife Intelligence: Round 1 Requirements

**Event:** Envision 2k26, 24-hour datathon
**Round 1:** Data Scraping & EDA
**Problem:** Predicting aircraft-wildlife collision risk

---

## 1. What Round 1 Asks For

| # | Task (from the problem statement) | Output |
|---|---|---|
| 1 | Inspect incident records and understand the airport, date, species and incident fields | Data dictionary |
| 2 | Check missing values, duplicates, inconsistent categories and data types | Data-quality report |
| 3 | Analyse incident frequency by airport, season and species | EDA charts and tables |
| 4 | Explore available incident severity fields and their distribution | Severity analysis |
| 5 | Create time-based and categorical features suitable for modelling | Feature-engineered dataset |
| 6 | Document reporting limitations and potential sampling bias | Limitations section |

**Expected submission:** cleaned incident data, an EDA notebook and a summary of important patterns.

---

## 2. Tech Stack

### Core software

| Purpose | Tool | Notes |
|---|---|---|
| Language | Python 3.10+ | python.org |
| Notebook environment | VS Code + Jupyter extension, or Google Colab | Colab needs only a browser |
| Version control | Git + GitHub | Commit after each stage |
| Package manager | pip (use a virtual environment) | `python -m venv venv` |

### Python libraries

| Category | Library | Used for |
|---|---|---|
| Data handling | `pandas`, `numpy` | Load, clean, group and feature-engineer |
| Visualization | `matplotlib`, `seaborn` | Static EDA plots |
| Interactive plots | `plotly` | Explorable charts (reusable in Round 2) |
| Missing-data check | `missingno` | Visual map of missing values |
| Text cleaning | `rapidfuzz` | Merge near-duplicate category spellings |
| Geo (optional) | `folium` | Airport map preview |
| Excel / Access files | `openpyxl`, `pyodbc` or `mdbtools` | Needed if data arrives as `.xlsx` or `.accdb` |
| Profiling (optional) | `ydata-profiling` | Quick automatic EDA report |
| Scraping (only if needed) | `requests`, `beautifulsoup4` | For web-sourced supporting data |

### Install

```bash
python -m venv venv
# Windows: venv\Scripts\activate    |    Mac/Linux: source venv/bin/activate

pip install pandas numpy matplotlib seaborn plotly missingno rapidfuzz \
            folium openpyxl jupyter ydata-profiling requests beautifulsoup4
```

### `requirements.txt`

```
pandas
numpy
matplotlib
seaborn
plotly
missingno
rapidfuzz
folium
openpyxl
jupyter
ydata-profiling
requests
beautifulsoup4
```

---

## 3. Datasets

> **First rule:** use the dataset the organizers provide. The sources below are for context, supporting data and backup. Check each source's terms before using it.

### Primary incident data

| Dataset | What it contains | Where to find it |
|---|---|---|
| **FAA Wildlife Strike Database** | Reported wildlife strikes in the US: date, airport, species, damage level, phase of flight, sky and weather conditions, and more | wildlife.faa.gov (public download section) |
| **FAA Wildlife Strikes on Kaggle** | A ready-to-load CSV copy of FAA strike records | Search Kaggle for "FAA wildlife strikes" |

### Supporting data (optional, adds depth)

| Dataset | Use | Where to find it |
|---|---|---|
| **OurAirports** | Airport latitude, longitude, type and country. Lets you map airport-level patterns | ourairports.com/data |
| **FAA / airport codes list** | Standardize airport IDs and names | wildlife.faa.gov and ourairports.com |
| **Historical weather (Open-Meteo)** | Add temperature and precipitation per date and location | open-meteo.com (free, no API key needed) |

### Typical fields to look for

| Field (name varies) | Meaning | Type |
|---|---|---|
| `INCIDENT_DATE` | Date of strike | datetime |
| `AIRPORT_ID` / `AIRPORT` | Airport code and name | categorical |
| `SPECIES` / `SPECIES_ID` | Animal involved | categorical |
| `DAMAGE_LEVEL` / `INDICATED_DAMAGE` | Severity of damage | categorical / boolean |
| `PHASE_OF_FLIGHT` | Takeoff, climb, approach, landing, etc. | categorical |
| `TIME_OF_DAY` | Dawn, day, dusk, night | categorical |
| `SKY`, `PRECIPITATION` | Weather conditions | categorical |
| `HEIGHT`, `SPEED` | Altitude and speed at the time of strike | numeric |
| `NUM_STRUCK` | Number of animals struck | numeric |
| Incident remarks (text) | Free-text description | text |

If your file uses different column names, map them to the list above and keep a note in the notebook.

---

## 4. Data-Quality Checklist

- [ ] Row and column counts recorded
- [ ] Data types checked (dates parsed, numbers numeric)
- [ ] Missing values counted per column (`df.isna().mean()`)
- [ ] Missing-value strategy documented (drop, fill with "UNKNOWN", or impute)
- [ ] Exact duplicates found and removed (`df.duplicated().sum()`)
- [ ] Inconsistent categories standardized (case, spaces, spellings, e.g. "GULL" vs "Gulls")
- [ ] Unrealistic values flagged (negative height or speed, future dates)
- [ ] Rare categories grouped where sensible (e.g. species into Birds / Mammals / Other)
- [ ] Before and after cleaning counts saved in a short summary

---

## 5. EDA Questions to Answer

1. Which airports report the most strikes?
2. Which months and seasons have the most strikes?
3. Which species are involved most often?
4. Which phase of flight has the most strikes?
5. What share of strikes cause damage (class imbalance)?
6. Does severity vary by species group, season or phase of flight?
7. How have strike counts changed by year (and is that real or a reporting change)?
8. Which feature pairs look related (correlation or crosstab)?

---

## 6. Feature Engineering (for later modelling)

| Feature | How |
|---|---|
| `year`, `month`, `day_of_week` | From the incident date |
| `season` | Map month to Winter / Spring / Summer / Autumn |
| `is_weekend` | From the day of week |
| `time_of_day` | Use the existing field, or bucket the hour |
| `species_group` | Group species into Birds / Mammals / Reptiles / Other |
| `damaging` (target candidate) | 1 if damage level is above "none", else 0 |
| `airport_strike_count` | Frequency encoding per airport |

Avoid fields that are only known after the strike (such as repair cost). They would leak the answer in Round 3.

---

## 7. Reporting Limitations to Document

Write these in a clear "Limitations" section, as the problem statement requires:

- Strike reporting is voluntary, so the data undercounts strikes.
- Airports with stronger reporting habits look riskier than they may be.
- Reporting practices may have changed over time, which affects the trend.
- Many records have unknown species or missing fields.
- Serious strikes are rare, so the dataset is imbalanced.
- Counts show where strikes were reported, not necessarily where they occur most often.

---

## 8. Suggested Project Structure

```
ps08/
├── data/
│   ├── raw/                 original files (never edited)
│   └── clean/clean.csv      cleaned output
├── 01_eda.ipynb             Round 1 notebook
├── reports/
│   └── data_quality.md      summary of issues and fixes
├── requirements.txt
└── README.md
```

---

## 9. Starter Code

```python
import pandas as pd, numpy as np
import matplotlib.pyplot as plt, seaborn as sns

df = pd.read_csv("data/raw/strikes.csv", low_memory=False)

# 1. Inspect
df.info()
print(df.shape)
print(df.isna().mean().sort_values(ascending=False).head(20))
print("Duplicates:", df.duplicated().sum())

# 2. Clean
df = df.drop_duplicates()
df["INCIDENT_DATE"] = pd.to_datetime(df["INCIDENT_DATE"], errors="coerce")
df = df.dropna(subset=["INCIDENT_DATE"])

for c in ["SPECIES", "AIRPORT", "SKY", "PHASE_OF_FLIGHT"]:
    df[c] = df[c].astype(str).str.strip().str.upper().replace({"NAN": "UNKNOWN"})

# 3. Features
df["year"] = df["INCIDENT_DATE"].dt.year
df["month"] = df["INCIDENT_DATE"].dt.month
df["season"] = df["month"].map(
    lambda m: "Winter" if m in (12, 1, 2)
    else "Spring" if m in (3, 4, 5)
    else "Summer" if m in (6, 7, 8) else "Autumn")

# 4. EDA examples
df["AIRPORT"].value_counts().head(15).plot(kind="barh", title="Top airports")
plt.show()
sns.countplot(data=df, x="season", order=["Winter", "Spring", "Summer", "Autumn"])
plt.show()

# 5. Save
df.to_csv("data/clean/clean.csv", index=False)
```

Adjust the column names to match your dataset.

---

## 10. Submission Checklist

- [ ] Cleaned dataset (`clean.csv`)
- [ ] EDA notebook with charts and short written findings
- [ ] Data-quality summary (issues found and fixes applied)
- [ ] Summary of 5 to 8 important patterns
- [ ] Limitations and sampling-bias section
- [ ] Code pushed to GitHub with a README

---

## 11. Time Plan for Round 1 (about 4 to 5 hours)

| Time | Work |
|---|---|
| 0:00–0:30 | Environment setup, load and inspect data |
| 0:30–1:30 | Cleaning: missing values, duplicates, categories |
| 1:30–3:30 | EDA by airport, season, species and severity |
| 3:30–4:15 | Feature engineering |
| 4:15–5:00 | Write the data-quality summary and limitations, push to GitHub |
