# Leakage Audit (PS08 Task 1)

Every column in `data/clean/model_features.csv` is audited below. Features must be knowable **before or at the time of the strike**.

## Modelling Table Columns (`model_features.csv`)

| Column | Available before/at strike | Kept as feature | Reason |
|---|---|---|---|
| `incident_date` | Yes | No | Used only for chronological train/val/test splitting (not passed directly). |
| `year` | Yes | Yes | Known before flight; captures reporting/trend shift across years. |
| `month` | Yes | Yes | Known before flight; captures monthly wildlife migration cycles. |
| `quarter` | Yes | Yes | Known before flight; seasonal quarter grouping. |
| `day_of_week` | Yes | Yes | Known before flight; captures operational schedule patterns. |
| `is_weekend` | Yes | Yes | Known before flight; weekend vs weekday indicator. |
| `season` | Yes | Yes | Known before flight; Northern-Hemisphere season. |
| `time_of_day` | Yes | Yes | Known before/at flight (DAWN/DAY/DUSK/NIGHT). |
| `state` | Yes | Yes | Known before flight; regional wildlife habitat proxy. |
| `airport_id` | Yes | Yes | Known before flight; high cardinality handled via min_frequency/max_categories. |
| `airport` | Yes | No | Duplicate text label of airport_id. |
| `airport_strike_count` | No (global) | No | Computed over full dataset before splitting -> leakage risk. |
| `phase_of_flight` | Yes | Yes | Flight phase when strike occurs (takeoff/climb/approach/landing/etc.). |
| `sky` | Yes | Yes | Weather/cloud condition at time of flight. |
| `precipitation` | Yes | Yes | Precipitation condition at time of flight. |
| `height` | Yes | No | Raw altitude (~59% missing); replaced by height_band with explicit UNKNOWN. |
| `height_band` | Yes | Yes | Altitude band with explicit UNKNOWN category. |
| `speed` | Yes | No | Raw airspeed (~78% missing); replaced by speed_band with explicit UNKNOWN. |
| `speed_band` | Yes | Yes | Airspeed band with explicit UNKNOWN category. |
| `species` | At strike | No | Very high cardinality; replaced by grouped species_group. |
| `species_group` | At strike | Yes | Coarse wildlife group (Birds/Mammals/Reptiles/Other/Unknown). |
| `num_struck` | At strike | No | Raw numeric; FAA range strings lost — replaced by num_struck_band. |
| `num_struck_band` | At strike | Yes | Wildlife count band ('1', '2-10', '11+', 'Unknown'). |
| `damaging` | No (TARGET) | No | Binary target: 1 for M/M?/S/D, 0 for N, null excluded. |

## Excluded Post-Strike / Leakage Columns from Raw FAA Export (`data_dictionary.md`)

All columns below are flagged as leakage risk (`Y`) and are **not** in `model_features.csv` or model inputs:

`aos`, `cost_repairs`, `cost_other`, `cost_repairs_infl_adj`, `cost_other_infl_adj`, `ingested_other`, `indicated_damage`, `damage_level`, `str_rad`, `dam_rad`, `str_windshld`, `dam_windshld`, `str_nose`, `dam_nose`, `str_eng1`, `dam_eng1`, `ing_eng1`, `str_eng2`, `dam_eng2`, `ing_eng2`, `str_eng3`, `dam_eng3`, `ing_eng3`, `str_eng4`, `dam_eng4`, `ing_eng4`, `str_prop`, `dam_prop`, `str_wing_rot`, `dam_wing_rot`, `str_fuse`, `dam_fuse`, `str_lg`, `dam_lg`, `str_tail`, `dam_tail`, `str_lghts`, `dam_lghts`, `str_other`, `dam_other`, `effect`, `effect_other`, `remarks`, `remains_collected`, `remains_sent`, `nr_injuries`, `nr_fatalities`, `comments`, `damage_level_decoded`
