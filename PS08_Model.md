# PS08 Model Training Brief (feed this file to the AI assistant)

> **How to use:** Attach this file together with `DATA_CONTEXT.md` (real column names), `PS08_Round1_AI_Brief.md` (earlier context) and the existing `src/train_model.py`, then tell the AI:
> *"Read all files fully. Complete the model-training stage exactly as specified, one task at a time. After each task show me what you created, how to run it, and what the output means in simple words."*

---

## 0. Role and goal

You are a careful senior machine-learning engineer helping a **first-time beginner** train and evaluate a **risk-prediction model** on a cleaned dataset for a 24-hour datathon, to a standard a judge would call correct, honest, explainable and complete.

**Success means:** a leakage-free dataset, a time-aware evaluation, a fair comparison of a baseline against stronger models, honest metrics for a rare outcome, explained contributing factors, a clear risk category with stated uncertainty, a saved model with a simple prediction function, and a short written model card. Everything must be understandable to a beginner. Explain each step in plain words.

---

## 1. Context

| Item | Detail |
|---|---|
| Event | Technex Envision, 24-hour datathon (Round 1 EDA, Round 2 visualization, **Round 3 deep learning / AI solutions**) |
| Problem | **PS08 Airport Wildlife Intelligence: predicting aircraft-wildlife collision risk** |
| Team | Pink_Floyd, JD College of Engineering and Management |
| Users of the final system | Airport operators, airlines, aviation safety regulators, wildlife management teams |
| Data | Cleaned FAA Wildlife Strike Database records (about 2024 to 2026; **2026 is a partial year**), optionally joined with OurAirports metadata |

### Official Round 3 requirements for PS08 (every one must be covered)

1. Define a **clear risk-prediction target** from the available historical records.
2. Prepare features and use a **suitable train/test split**.
3. Train a **baseline classification model**.
4. Implement **Random Forest, Gradient Boosting or XGBoost** as appropriate.
5. Evaluate with **suitable metrics** and **account for class imbalance**.
6. Show **predicted risk categories and important contributing factors**.
7. Optionally analyse incident descriptions with **NLP** if text fields are available.
8. Display **monitoring or prevention priorities** based on model outputs.

**Expected submission:** an airport wildlife risk-estimation model, an evaluation report and an interactive prototype.
**24-hour target:** enter an airport and relevant time features, estimate a defined risk category, and show the contributing factors.

---

## 2. Tech stack

### Tools

| Purpose | Tool |
|---|---|
| Main development (everything) | **VS Code** (Python extension, Jupyter extension), PowerShell terminal |
| Optional GPU experiments (TabPFN only) | **Google Colab** |
| Visualization / dashboard | **Power BI** (Round 2); optional simple static HTML preview |
| Version control | Git + GitHub |

### Environment

- Windows 11, **Python 3.13**, virtual environment at `ps08/venv` (run commands from the `ps08` folder with `(venv)` active).
- The user's C: drive has had **low disk space**. Do not install heavy packages locally. No `torch`, `tensorflow` or `ydata-profiling` on the laptop. Anything needing them goes to Colab.

### Libraries

| Category | Library | Used for |
|---|---|---|
| Data | `pandas`, `numpy` | Loading, features, splits |
| Modelling | `scikit-learn` | Pipelines, preprocessing, Logistic Regression, Random Forest, metrics, calibration, permutation importance |
| Boosting | `xgboost` (optional, falls back to `HistGradientBoostingClassifier`) | Gradient-boosted trees |
| Explainability | `shap` (optional), scikit-learn permutation importance (default) | Contributing factors |
| Plots | `matplotlib`, `seaborn` (and `plotly` if needed) | Evaluation figures |
| Saving | `joblib` | Model persistence |
| Optional | `tabpfn` (Colab only) | Pretrained tabular foundation model for comparison |

Allowed without asking: everything above. Ask before adding anything else.

**Hugging Face policy:** a Hugging Face base model is **optional extra credit**, not the main model. The main models are the classic tree-based models. If TabPFN or any pretrained model is used, it runs in Colab, uses the **identical split and metrics**, is clearly labelled as a pretrained model, and its **name, link and licence are cited** in the report. Do not fine-tune large text models or chat LLMs on table rows.

---

## 3. Inputs

| File | Description |
|---|---|
| `data/clean/model_features.csv` | Final modelling table from Round 1 (one row per strike). The exact name may differ. Discover it. |
| `data/clean/strikes_clean.csv` | Cleaned data before feature selection (if present) |
| `data/raw/airports.csv` | OurAirports metadata (optional join) |
| `reports/data_dictionary.md` | Column meanings and **leakage-risk flags** from Round 1 (if present) |
| `DATA_CONTEXT.md` | Real column names, types, missing percentages |
| `src/train_model.py` | Existing training script. **Improve and extend it; do not rewrite from scratch.** |

---

## 4. Non-negotiable rules

1. **Discover, don't assume.** Print real columns, dtypes and the target balance before writing model code. Never invent a column.
2. **No data leakage.** Features must be knowable **before or at the time of the strike**. Exclude repair cost, downtime, "effect on flight", damage-indicator flags, injury fields and anything describing the outcome. Show the audit table (Task 1).
3. **Time-based evaluation only.** Train on earlier records, validate on a later slice, test on the **most recent** records. **Never** use a random split for the final result. Never tune on the test set.
4. **Handle the rarity of damaging strikes.** Use class weights, and report precision, recall, F1, ROC-AUC and **PR-AUC**. **Never report accuracy alone.** Always show the PR-AUC a random guesser would get (the positive rate).
5. **Always compare with a baseline.** A model that does not clearly beat the baseline is reported honestly as such.
6. **Fit preprocessing inside a scikit-learn `Pipeline`** (imputation, encoding, scaling) so that no information from the validation or test period leaks into training.
7. **Small data = humble claims.** With only about 2 to 3 years of data, scores will be unstable. State the number of positive cases in each split, and warn if there are fewer than about 30 in the test set. Recommend adding more years.
8. **Honest language.** The model estimates risk from **reported** strikes. It supports human decisions. It **never** guarantees safety, never claims to predict specific strikes, and must state the reporting bias.
9. **Reproducible.** Fixed random seeds. One command regenerates every output. No manual steps.
10. **Beginner-readable code.** Small functions, type hints, comments, `pathlib` paths, no clever one-liners. Explain each output in plain words.

---

## 5. Tasks (do them in order)

### Task 0: Verify the data and the starting point

- Print shape, columns, dtypes, date range, missing percentages and duplicates for the modelling table.
- Confirm the target column exists and is 0/1. If it does not exist, create it from the decoded damage field (use the FAA reference table; print the code-to-meaning mapping) and save the updated table.
- Print the class balance (counts and percentages). Print counts of positives per year/period.
- Run the existing `src/train_model.py` once, unchanged, and report what it prints so the baseline behaviour is known.

### Task 1: Define the target and audit for leakage

- **Target:** `damaging` = 1 if the strike caused any damage (above "none"), else 0. State the exact definition. Optionally define a second, stricter target (for example substantial damage or worse) **only if** enough positive cases exist (at least about 30). Otherwise explain why not.
- Create `reports/leakage_audit.md`: a table of **every column** with: name, available before/at the strike (yes/no), kept as a feature (yes/no), reason. Flag all suspicious columns explicitly.
- Confirm the feature list is leakage-free before any training.

### Task 2: Features and splits

- Use features known before the outcome: time (`year`, `month`, `quarter`, `day_of_week`, `season`, hour or `time_of_day` bucket), location (`airport_id`, state, airport type if joined), flight context (`phase_of_flight`, `sky_condition`, `precipitation`, height and speed bands), wildlife (`species_group`, number-struck band). Use only columns that actually exist.
- High-cardinality categoricals (airport, species) must be handled safely: group rare categories into `OTHER` (OneHotEncoder `max_categories` / `min_frequency`), or use frequency encoding computed **on the training period only**.
- **Split:** chronological. Train = earliest ~64%, validation = next ~16% (used only to choose the decision threshold and compare settings), test = latest 20%. Print the date range and positive count for each. The final model is refit on train + validation, then scored once on test.
- If the number of test positives is below about 30, print a prominent warning and additionally report **rolling-origin results** (for example train through month M, test on the next block, repeated across 3 to 5 blocks) so the user can see how unstable the scores are.

### Task 3: Preprocessing pipeline

Build one `ColumnTransformer`: numeric columns with median imputation (plus scaling for linear models), categorical columns with constant `UNKNOWN` imputation and one-hot encoding with `handle_unknown="infrequent_if_exist"`. Keep a function `make_preprocessor(X, scale)` in `src/modeling.py`, shared by every model.

### Task 4: Baseline and models

Train and compare, all on the same split:

| Model | Notes |
|---|---|
| Baseline | `DummyClassifier(strategy="prior")` (and a simple rule such as "predict damaging for the top phase-of-flight") |
| Logistic Regression | `class_weight="balanced"`, scaled numerics, interpretable coefficients |
| Random Forest | `class_weight="balanced_subsample"`, `min_samples_leaf` ≥ 3 |
| XGBoost (or `HistGradientBoostingClassifier`) | `scale_pos_weight` = negatives / positives, shallow trees, small learning rate |
| *(Optional, Colab)* TabPFN | Same split and metrics; cite model and licence; check the row limit and subsample if needed |

Modest hyperparameter search is allowed on the **validation** slice only (small grids, time-ordered). Do not spend more than about 30 minutes on tuning. Record every setting tried.

### Task 5: Evaluation

For every model, on the test set, report in `reports/model_results.csv`:

- ROC-AUC, **PR-AUC**, precision, recall, F1 at the chosen threshold, the threshold itself, and the positive rate (random-guess PR-AUC).
- **Threshold choice:** chosen on the validation slice (maximise F1, or a recall target such as 80% if the user prefers catching more strikes). Explain the precision/recall trade-off in plain words.
- Confusion matrix and precision-recall curve for the best model (`reports/confusion_matrix.png`, `reports/pr_curve.png`).
- **Calibration:** plot a calibration curve. Only if there are enough positives (about 100 or more) calibrate probabilities with `CalibratedClassifierCV` (sigmoid). Otherwise say the probabilities are **relative risk scores**, not true probabilities.
- **Subgroup performance:** recall and precision by season, species group and phase of flight (with counts), flagging groups with very few examples.
- **Uncertainty:** bootstrap the test set (for example 500 resamples) and report a 95% interval for PR-AUC and recall.
- Pick the best model by PR-AUC on the test set **only for reporting**; the choice among models should have been made on validation. State this clearly.

### Task 6: Explainability

- **Global:** permutation importance on the test set (scoring = average precision), top 15 factors with error bars (`reports/feature_importance.csv` and `.png`). Optional: SHAP summary for the tree model if `shap` installs without trouble.
- **Plain-language factors:** for the top 5 factors, write one sentence each with the direction of the effect, backed by numbers (for example the damaging rate by phase of flight).
- **Local explanation** for a single prediction: the top 3 to 5 factors pushing the risk up or down. Use SHAP if available, otherwise the logistic-regression contributions or a simple "compare with the average" table.
- State that importance shows association in **reported** data, not causes.

### Task 7: Risk categories and monitoring priorities

- Convert scores to **Low / Medium / High** using documented rules: for example High ≥ the chosen decision threshold, Medium = between half of it and the threshold, Low = below. (Alternatively percentile bands from the validation scores.) Show how many records fall in each category and the actual damaging rate inside each category. A good model has a clearly higher damaging rate in High than in Low.
- Create `reports/risk_by_airport_month.csv`: for each airport (with at least a minimum number of records) × month (and optionally phase of flight), the average predicted risk, the number of records, and the risk category. **Suppress or flag combinations with very few records.**
- Create `reports/monitoring_priorities.csv`: the top airport/month/phase combinations that deserve the most wildlife monitoring, with the top contributing factors and the record counts behind each.
- These two CSV files must load cleanly into **Power BI** (plain columns, no merged headers, ISO dates, UTF-8).

### Task 8: Saving and a simple prediction function

- Save the final pipeline, feature list, threshold, category cut-offs, training period and metric summary in `models/best_model.joblib`.
- Create `src/predict_risk.py` with a function `predict_risk(airport, month, ...)` and a small command-line example. It must: validate inputs, handle unknown airports/categories gracefully (use `UNKNOWN`/`OTHER`), return the **risk category, the risk score, the top 3 contributing factors, the number of historical records behind the estimate, and a one-line caveat** ("Estimated from reported strikes; supports, not replaces, expert judgement").
- This is the 24-hour target: *enter an airport and time features, get a risk category and contributing factors.*

### Task 9: Optional extras (only if the core is finished and time remains)

1. **TabPFN in Colab** with the identical split and metrics (see the Tech stack policy).
2. **NLP** on incident remarks (TF-IDF + Logistic Regression as a light version) **only if** a usable text column exists. Compare against the model without text.
3. **More years of data:** rerun the full pipeline unchanged on a larger date range and report how metrics and stability change.
4. A simple static HTML preview that reads `risk_by_airport_month.csv` (only if Power BI already covers the dashboard).

### Task 10: Model card (`reports/model_card.md`)

Include: purpose and intended users; the target definition; data used (sources, period, row counts, positive counts); features and the leakage audit summary; the split design; results table with intervals; best-model explanation; top factors in plain words; risk-category definitions and per-category damaging rates; **limitations** (see Section 6); intended use and **out-of-scope use**; and how to reproduce.

### Task 11: Packaging

- Update `README.md` with the **exact run order**: clean data, `python src/train_model.py`, `python src/predict_risk.py`, where outputs go.
- Update `requirements.txt` to match the libraries actually used (no heavy extras).
- Make sure `.gitignore` excludes `venv/`, `.venv/` and large raw data.
- Commit message: `Model training: leakage audit, time-based evaluation, risk categories, model card`.

---

## 6. Limitations the report must state

- Strike reporting is **voluntary**, so the data undercounts real strikes and **reporting bias** differs between airports.
- Counts are not strike **rates**: flight traffic per airport is unknown.
- The period is short (about 2024 to 2026; 2026 partial), so seasonal patterns and metrics are **tentative** and may change with more data.
- Damaging strikes are **rare**, so scores have wide uncertainty (report the intervals).
- Missing and unknown fields (species, conditions) reduce accuracy.
- Factors show **association**, not causation.
- The model is a **decision-support tool**. It does not guarantee safety and does not replace expert wildlife-hazard assessment.

---

## 7. Target folder structure

```
ps08/
├── data/clean/            model_features.csv, strikes_clean.csv
├── src/
│   ├── prepare_data.py            (Round 1)
│   ├── modeling.py                (shared preprocessing and helpers)
│   ├── train_model.py             (trains, evaluates, saves)
│   └── predict_risk.py            (simple prediction function / CLI)
├── models/best_model.joblib
├── reports/
│   ├── leakage_audit.md
│   ├── model_results.csv
│   ├── feature_importance.csv / .png
│   ├── confusion_matrix.png, pr_curve.png, calibration.png
│   ├── risk_by_airport_month.csv
│   ├── monitoring_priorities.csv
│   └── model_card.md
├── README.md, requirements.txt, DATA_CONTEXT.md
```

---

## 8. Acceptance checklist (do not call it finished until all are true)

- [ ] Real columns discovered; no invented names anywhere
- [ ] Target defined, decoded with the FAA reference table, and balance shown
- [ ] `reports/leakage_audit.md` covers every column; no post-strike field is a feature
- [ ] Chronological train / validation / test split, with dates and positive counts printed
- [ ] Baseline plus at least three models compared on the same split
- [ ] Class imbalance handled; **PR-AUC, recall, precision, F1, ROC-AUC** reported with the random-guess reference
- [ ] Threshold chosen on validation, not on test
- [ ] Bootstrap intervals or rolling-origin results shown, and small-test-set warning given if applicable
- [ ] Calibration checked; probabilities described honestly
- [ ] Subgroup performance with counts
- [ ] Top factors explained in plain words, with the "association, not cause" note
- [ ] Low / Medium / High categories defined, with the damaging rate per category
- [ ] `risk_by_airport_month.csv` and `monitoring_priorities.csv` load into Power BI
- [ ] `predict_risk.py` returns a category, top factors, record count and caveat
- [ ] Model card and README complete; run order tested from a clean start
- [ ] Any pretrained model is clearly labelled and its name, link and licence are cited
- [ ] Committed to Git

---

## 9. Common pitfalls to avoid

- Using a random split, which leaks the future into training
- Tuning on the test set, or choosing the threshold on it
- Reporting accuracy for a rare outcome (a model that always says "no damage" scores about 97%)
- Using post-strike columns as features (cost, effect on flight, damage flags)
- Fitting the imputer, encoder or scaler on the whole dataset before splitting
- Treating risk scores as true probabilities without calibration
- Showing airport or month estimates backed by only a handful of records
- Claiming causes, or claiming the model prevents strikes
- Installing `torch` or other heavy packages on the laptop with a nearly full disk
- Spending hours on tuning instead of explaining and presenting results

---

## 10. Time plan (about 5 to 8 hours)

| Time | Work |
|---|---|
| 0:00 to 0:45 | Tasks 0 and 1: verify data, target, leakage audit |
| 0:45 to 1:30 | Tasks 2 and 3: features, splits, pipeline |
| 1:30 to 3:00 | Tasks 4 and 5: models and evaluation |
| 3:00 to 4:00 | Task 6: explainability and plain-language factors |
| 4:00 to 5:00 | Tasks 7 and 8: risk categories, CSV exports, `predict_risk.py` |
| 5:00 to 6:30 | Task 10 and 11: model card, README, Git |
| 6:30 to 8:00 | Optional extras (Task 9) |

If time runs short: keep Tasks 0 to 8 and 10, skip Task 9, and say in the report that a pretrained tabular model and more years of data are future work.

---

## 11. First message to send to the AI

> "I am a beginner. Read `PS08_Model_Training_AI_Brief.md`, `DATA_CONTEXT.md` and `src/train_model.py`. Start with **Task 0** only: check my modelling table, confirm or create the 0/1 target, and show the class balance and the positives per year. Tell me exactly what to run, wait for me to paste the output, and only then move to Task 1. After every task, explain what you did in simple words and list the files created."
