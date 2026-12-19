# Round 1 Data Quality Report

## Sources

- Primary data: FAA National Wildlife Strike Database Excel export.
- Supporting data: OurAirports airport reference file.
- Download/report date: 2026-12-19.
- Airport metadata match rate: 90.6%.

## Cleaning summary

| Cleaning step | Rows before | Rows after | Rows removed | Detail |
|---|---:|---:|---:|---|
| standardise_columns | 32 | 32 | 0 | Converted original column names to snake_case |
| clean_text | 32 | 32 | 0 | Trimmed text and standardized common placeholders |
| fix_types | 32 | 32 | 0 | Parsed incident dates; 0 date values failed or were missing |
| remove_duplicates | 32 | 32 | 0 | Removed 0 exact duplicates; repeated IDs found: 0 |
| handle_missing | 32 | 32 | 0 | Dropped 0 missing-date rows and 0 missing-airport rows; unknown categorical gaps standardized |

## Missing-value strategy

- Missing dates and rows with missing airport identifiers were removed because date and location are essential for this analysis.
- Categorical source values were normalized to `UNKNOWN`; no plausible values were invented.
- Numeric gaps were left as `NaN`, except frequency and derived categorical bands were given `UNKNOWN` where appropriate.
- Columns with more than about 60% missing were ignored in EDA/modelling rather than silently imputed.
- Outcome and post-strike fields were not used as modelling features.

## Categories and severity

Text fields were trimmed, repeated whitespace was collapsed, and placeholders were standardized to `UNKNOWN`.
Damage codes decoded with the export's FAA convention are: `N=None`, `M=Minor`, `M?=Maybe minor`, `S=Substantial`, `D=Destroyed`.
Unrecognized or missing damage values remain unknown. `damaging` is true for M, M?, S and D, false for N, and missing otherwise.

## Final summary

- Clean incident rows: 32
- Clean columns: 122
- Exact duplicate rows removed: 0
- Flagged rows saved for review: 0

## Missing values after cleaning

| Column | Missing share |
|---|---:|
| `eng_3_pos` | 100.0% |
| `eng_4_pos` | 100.0% |
| `cost_other` | 100.0% |
| `cost_repairs_infl_adj` | 100.0% |
| `cost_other_infl_adj` | 100.0% |
| `cost_repairs` | 100.0% |
| `nr_fatalities` | 100.0% |
| `nr_injuries` | 100.0% |
| `bird_band_number` | 100.0% |
| `aos` | 96.9% |
| `speed` | 81.2% |
| `num_seen` | 68.8% |
| `height` | 46.9% |
| `amo` | 37.5% |
| `emo` | 34.4% |
| `damaging` | 31.2% |
| `hour` | 25.0% |
| `eng_2_pos` | 25.0% |
| `distance` | 21.9% |
| `quality_absurd_num_struck` | 15.6% |
| `num_struck` | 15.6% |
| `ema` | 15.6% |
| `eng_1_pos` | 15.6% |
| `ac_mass` | 15.6% |
| `num_engs` | 15.6% |
| `airport_longitude` | 9.4% |
| `airport_latitude` | 9.4% |
| `airport_country` | 9.4% |
| `airport_ourairports_name` | 9.4% |
| `flt` | 0.0% |
| `enroute_state` | 0.0% |
| `opid` | 0.0% |
| `aircraft` | 0.0% |
| `ama` | 0.0% |
| `ac_class` | 0.0% |
| `faaregion` | 0.0% |
| `state` | 0.0% |
| `runway` | 0.0% |
| `time_of_day` | 0.0% |
| `phase_of_flight` | 0.0% |
| `precipitation` | 0.0% |
| `type_eng` | 0.0% |
| `sky` | 0.0% |
| `ingested_other` | 0.0% |
| `indicated_damage` | 0.0% |
| `damage_level` | 0.0% |
| `str_rad` | 0.0% |
| `dam_rad` | 0.0% |
| `operator` | 0.0% |
| `reg` | 0.0% |
| `location` | 0.0% |
| `airport_id` | 0.0% |
| `time` | 0.0% |
| `airport` | 0.0% |
| `incident_date` | 0.0% |
| `indx_nr` | 0.0% |
| `incident_month` | 0.0% |
| `incident_year` | 0.0% |
| `ing_eng2` | 0.0% |
| `dam_eng2` | 0.0% |
| `str_eng2` | 0.0% |
| `ing_eng1` | 0.0% |
| `dam_eng1` | 0.0% |
| `str_eng1` | 0.0% |
| `dam_nose` | 0.0% |
| `str_nose` | 0.0% |
| `dam_windshld` | 0.0% |
| `str_windshld` | 0.0% |
| `str_eng3` | 0.0% |
| `dam_eng3` | 0.0% |
| `dam_eng4` | 0.0% |
| `ing_eng4` | 0.0% |
| `ing_eng3` | 0.0% |
| `str_eng4` | 0.0% |
| `dam_tail` | 0.0% |
| `str_tail` | 0.0% |
| `str_lghts` | 0.0% |
| `dam_lghts` | 0.0% |
| `other_specify` | 0.0% |
| `effect` | 0.0% |
| `str_other` | 0.0% |
| `dam_other` | 0.0% |
| `str_wing_rot` | 0.0% |
| `dam_wing_rot` | 0.0% |
| `str_fuse` | 0.0% |
| `dam_fuse` | 0.0% |
| `str_lg` | 0.0% |
| `dam_lg` | 0.0% |
| `str_prop` | 0.0% |
| `dam_prop` | 0.0% |
| `warned` | 0.0% |
| `remains_sent` | 0.0% |
| `remarks` | 0.0% |
| `remains_collected` | 0.0% |
| `out_of_range_species` | 0.0% |
| `species` | 0.0% |
| `effect_other` | 0.0% |
| `species_id` | 0.0% |
| `person` | 0.0% |
| `lupdate` | 0.0% |
| `image` | 0.0% |
| `size` | 0.0% |
| `comments` | 0.0% |
| `reporter_name` | 0.0% |
| `reporter_title` | 0.0% |
| `source` | 0.0% |
| `day_of_week` | 0.0% |
| `quarter` | 0.0% |
| `month` | 0.0% |
| `year` | 0.0% |
| `transfer` | 0.0% |
| `airport_strike_count` | 0.0% |
| `season` | 0.0% |
| `is_weekend` | 0.0% |
| `height_band` | 0.0% |
| `damage_level_decoded` | 0.0% |
| `species_group` | 0.0% |
| `speed_band` | 0.0% |
| `quality_negative_height` | 0.0% |
| `quality_future_incident_date` | 0.0% |
| `num_struck_band` | 0.0% |
| `quality_negative_speed` | 0.0% |

## Airport and reporting notes

The airport join is context only and was 90.6% successful. Counts are reported incidents, not airport risk rates.
