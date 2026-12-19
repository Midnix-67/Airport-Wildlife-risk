# Model Card — PS08 Airport Wildlife Damage-Risk Model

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
- **Total rows:** `128,276` (`76,023` labeled; `5,079` damaging = `6.68%` positive rate).
- **Note on duplicates:** `4,557` rows share identical values across the 24 projected feature columns (multiple strikes same day/airport/unknowns); raw `strikes_clean.csv` had 0 exact duplicates.
- **Leakage audit:** See `reports/leakage_audit.md`. Zero post-strike fields and zero full-dataset airport counts are used as features.

## 4. Chronological Split Design
| Split | Share | Rows | Date Range | Positives | Positive Rate |
|---|---:|---:|---|---:|---:|
| Train | 64% | 48,654 | 2019-01-01 to 2024-05-01 | 3,570 | 7.34% |
| Validation | 16% | 12,164 | 2024-05-01 to 2025-03-09 | 701 | 5.76% |
| Test (held out) | 20% | 15,205 | 2025-03-09 to 2025-12-31 | 808 | 5.31% |

Threshold and XGBoost hyperparameters were selected on **Validation only**; models were refit on Train+Validation and scored once on Test. Final production XGBoost (`models/best_model.joblib`) was refit on all labeled rows.

## 5. Test-Set Model Comparison
Random-guess PR-AUC baseline (test positive rate): **`0.053`**. Validation PR-AUC winner: **`XGBoost`**.

| Model | PR-AUC | ROC-AUC | Brier | Threshold | Precision | Recall | F1 | PR-AUC 95% CI |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| XGBoost | 0.211 | 0.746 | 0.136 | 0.628 | 0.250 | 0.316 | 0.279 | [0.184, 0.242] |
| Random Forest | 0.185 | 0.738 | 0.179 | 0.555 | 0.220 | 0.339 | 0.267 | — |
| XGBoost (sigmoid-calibrated) | 0.153 | 0.709 | 0.049 | 0.072 | 0.147 | 0.380 | 0.212 | [0.134, 0.175] |
| Logistic Regression | 0.152 | 0.703 | 0.173 | 0.655 | 0.197 | 0.276 | 0.230 | — |
| Baseline (Top phase rule) | 0.062 | 0.527 | 0.069 | 0.500 | 0.169 | 0.075 | 0.104 | — |
| Baseline (Dummy prior) | 0.053 | 0.500 | 0.051 | 0.500 | 0.000 | 0.000 | 0.000 | — |

### XGBoost Validation Tuning Log
| `max_depth` | `learning_rate` | `best_iter` | Val PR-AUC |
|---:|---:|---:|---:|
| 4 | 0.03 | 180 | 0.2054 |
| 4 | 0.05 | 472 | 0.2136 |
| 6 | 0.03 | 323 | 0.2123 |
| 6 | 0.05 | 107 | 0.2130 |

## 6. Calibration
Sigmoid calibration tested (raw Brier=0.136, cal Brier=0.049). Scores are best interpreted as relative risk scores calibrated against reported strikes. See `reports/calibration.png`.

## 7. Top Contributing Factors (Association, Not Causation)
Global permutation importance on the held-out test set (`scoring="average_precision"`, `reports/feature_importance.png`):

- **`phase_of_flight`** (PR-AUC drop `0.0519`): reported damaging rate is highest for `EN ROUTE` (19.7%, n=2,314) vs `TAXI` (1.7%, n=232); overall average is 6.7%.
- **`height_band`** (PR-AUC drop `0.0452`): reported damaging rate is highest for `501-2000 FT` (13.1%, n=8,509) vs `UNKNOWN` (4.8%, n=30,479); overall average is 6.7%.
- **`airport_id`** (PR-AUC drop `0.0434`): reported damaging rate is highest for `KVRB` (30.5%, n=59) vs `KBTV` (0.0%, n=60); overall average is 6.7%.
- **`time_of_day`** (PR-AUC drop `0.0273`): reported damaging rate is highest for `DAWN` (7.4%, n=1,760) vs `UNKNOWN` (5.1%, n=9,594); overall average is 6.7%.
- **`species_group`** (PR-AUC drop `0.0250`): reported damaging rate is highest for `MAMMALS` (9.2%, n=2,526) vs `BIRDS` (6.6%, n=73,474); overall average is 6.7%.

*Important:* Feature importance reflects statistical association in **reported** strikes, not causal proof.

## 8. Risk Categories & Validation Check
Cut-offs derived from validation F1 threshold (`High >= 0.6282`, `Medium >= 0.3141`, `Low < 0.3141`):

| Category | Records | Damaging | Actual Damaging Rate | Avg Predicted Score |
|---|---:|---:|---:|---:|
| Low | 28,354 | 398 | 1.40% | 22.37% |
| Medium | 38,003 | 2,199 | 5.79% | 44.14% |
| High | 9,666 | 2,482 | 25.68% | 74.94% |

Power BI-ready exports: `reports/risk_by_airport_month.csv` (`7,361` rows) and `reports/monitoring_priorities.csv` (`100` rows). Subgroup breakdown saved in `reports/subgroup_performance.csv`.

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
.\venv\Scripts\Activate.ps1
python src/train_model.py
python src/predict_risk.py --airport KDEN --month 9 --phase APPROACH --species-group BIRDS
```
