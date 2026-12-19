# Data Dictionary

| Name | Meaning | Type | Missing % | Kept or dropped | Leakage risk |
|---|---|---|---:|---|---|
| `index_nr` | unclear | `int64` | 0.0% | kept | N |
| `incident_date` | Incident date | `datetime64[us]` | 0.0% | kept | N |
| `incident_month` | unclear | `int64` | 0.0% | kept | N |
| `incident_year` | unclear | `int64` | 0.0% | kept | N |
| `time` | unclear | `string` | 0.0% | kept | N |
| `time_of_day` | unclear | `string` | 0.0% | kept | N |
| `airport_id` | Airport identifier | `string` | 0.0% | kept | N |
| `airport` | Airport name | `string` | 0.0% | kept | N |
| `latitude` | unclear | `Float64` | 16.2% | kept | N |
| `longitude` | unclear | `Float64` | 16.2% | kept | N |
| `runway` | unclear | `string` | 0.0% | kept | N |
| `state` | US state | `string` | 0.0% | kept | N |
| `faaregion` | unclear | `string` | 0.0% | kept | N |
| `location` | unclear | `string` | 0.0% | kept | N |
| `opid` | unclear | `string` | 0.0% | kept | N |
| `operator` | unclear | `string` | 0.0% | kept | N |
| `reg` | unclear | `string` | 0.0% | kept | N |
| `flt` | unclear | `string` | 0.0% | kept | N |
| `aircraft` | unclear | `string` | 0.0% | kept | N |
| `ama` | unclear | `string` | 0.0% | kept | N |
| `amo` | unclear | `string` | 0.0% | kept | N |
| `ema` | unclear | `float64` | 36.0% | kept | N |
| `emo` | unclear | `float64` | 44.1% | kept | N |
| `ac_class` | unclear | `string` | 0.0% | kept | N |
| `ac_mass` | unclear | `float64` | 31.9% | kept | N |
| `type_eng` | unclear | `string` | 0.0% | kept | N |
| `num_engs` | unclear | `float64` | 32.0% | kept | N |
| `eng_1_pos` | unclear | `float64` | 32.0% | kept | N |
| `eng_2_pos` | unclear | `float64` | 37.3% | kept | N |
| `eng_3_pos` | unclear | `float64` | 98.8% | kept | N |
| `eng_4_pos` | unclear | `float64` | 99.5% | kept | N |
| `phase_of_flight` | unclear | `string` | 0.0% | kept | N |
| `height` | unclear | `float64` | 59.1% | kept | N |
| `speed` | unclear | `float64` | 77.6% | kept | N |
| `distance` | unclear | `float64` | 30.2% | kept | N |
| `sky` | unclear | `string` | 0.0% | kept | N |
| `precipitation` | unclear | `string` | 0.0% | kept | N |
| `aos` | unclear | `float64` | 95.0% | kept | Y |
| `cost_repairs` | unclear | `float64` | 99.3% | kept | Y |
| `cost_other` | unclear | `float64` | 98.6% | kept | Y |
| `cost_repairs_infl_adj` | unclear | `float64` | 99.3% | kept | Y |
| `cost_other_infl_adj` | unclear | `float64` | 98.6% | kept | Y |
| `ingested_other` | unclear | `int64` | 0.0% | kept | Y |
| `indicated_damage` | unclear | `int64` | 0.0% | kept | Y |
| `damage_level` | FAA damage-level code | `string` | 0.0% | kept | Y |
| `str_rad` | unclear | `int64` | 0.0% | kept | Y |
| `dam_rad` | unclear | `int64` | 0.0% | kept | Y |
| `str_windshld` | unclear | `int64` | 0.0% | kept | Y |
| `dam_windshld` | unclear | `int64` | 0.0% | kept | Y |
| `str_nose` | unclear | `int64` | 0.0% | kept | Y |
| `dam_nose` | unclear | `int64` | 0.0% | kept | Y |
| `str_eng1` | unclear | `int64` | 0.0% | kept | Y |
| `dam_eng1` | unclear | `int64` | 0.0% | kept | Y |
| `ing_eng1` | unclear | `int64` | 0.0% | kept | Y |
| `str_eng2` | unclear | `int64` | 0.0% | kept | Y |
| `dam_eng2` | unclear | `int64` | 0.0% | kept | Y |
| `ing_eng2` | unclear | `int64` | 0.0% | kept | Y |
| `str_eng3` | unclear | `int64` | 0.0% | kept | Y |
| `dam_eng3` | unclear | `int64` | 0.0% | kept | Y |
| `ing_eng3` | unclear | `int64` | 0.0% | kept | Y |
| `str_eng4` | unclear | `int64` | 0.0% | kept | Y |
| `dam_eng4` | unclear | `int64` | 0.0% | kept | Y |
| `ing_eng4` | unclear | `int64` | 0.0% | kept | Y |
| `str_prop` | unclear | `int64` | 0.0% | kept | Y |
| `dam_prop` | unclear | `int64` | 0.0% | kept | Y |
| `str_wing_rot` | unclear | `int64` | 0.0% | kept | Y |
| `dam_wing_rot` | unclear | `int64` | 0.0% | kept | Y |
| `str_fuse` | unclear | `int64` | 0.0% | kept | Y |
| `dam_fuse` | unclear | `int64` | 0.0% | kept | Y |
| `str_lg` | unclear | `int64` | 0.0% | kept | Y |
| `dam_lg` | unclear | `int64` | 0.0% | kept | Y |
| `str_tail` | unclear | `int64` | 0.0% | kept | Y |
| `dam_tail` | unclear | `int64` | 0.0% | kept | Y |
| `str_lghts` | unclear | `int64` | 0.0% | kept | Y |
| `dam_lghts` | unclear | `int64` | 0.0% | kept | Y |
| `str_other` | unclear | `int64` | 0.0% | kept | Y |
| `dam_other` | unclear | `int64` | 0.0% | kept | Y |
| `other_specify` | unclear | `string` | 0.0% | kept | N |
| `effect` | unclear | `string` | 0.0% | kept | Y |
| `effect_other` | unclear | `string` | 0.0% | kept | Y |
| `bird_band_number` | unclear | `string` | 0.0% | kept | N |
| `species_id` | unclear | `string` | 0.0% | kept | N |
| `species` | Wildlife species | `string` | 0.0% | kept | N |
| `out_of_range_species` | unclear | `int64` | 0.0% | kept | N |
| `remarks` | unclear | `string` | 0.0% | kept | Y |
| `remains_collected` | unclear | `int64` | 0.0% | kept | Y |
| `remains_sent` | unclear | `int64` | 0.0% | kept | Y |
| `warned` | unclear | `string` | 0.0% | kept | N |
| `num_seen` | unclear | `Int64` | 80.9% | kept | N |
| `num_struck` | unclear | `Int64` | 8.6% | kept | N |
| `size` | unclear | `string` | 0.0% | kept | N |
| `enroute_state` | unclear | `string` | 0.0% | kept | N |
| `nr_injuries` | unclear | `float64` | 100.0% | kept | Y |
| `nr_fatalities` | unclear | `float64` | 100.0% | kept | Y |
| `comments` | unclear | `string` | 0.0% | kept | Y |
| `image` | unclear | `bool` | 0.0% | kept | N |
| `reported_name` | unclear | `string` | 0.0% | kept | N |
| `reported_title` | unclear | `string` | 0.0% | kept | N |
| `source` | unclear | `string` | 0.0% | kept | N |
| `person` | unclear | `string` | 0.0% | kept | N |
| `lupdate` | unclear | `string` | 0.0% | kept | N |
| `transfer` | unclear | `int64` | 0.0% | kept | N |
| `num_struck_raw` | unclear | `string` | 0.0% | kept | N |
| `airport_latitude` | unclear | `Float64` | 16.2% | kept | N |
| `airport_longitude` | unclear | `Float64` | 16.2% | kept | N |
| `year` | Engineered year from incident_date | `int32` | 0.0% | kept | N |
| `month` | Engineered month number | `int32` | 0.0% | kept | N |
| `quarter` | Engineered quarter | `int32` | 0.0% | kept | N |
| `day_of_week` | Engineered weekday | `str` | 0.0% | kept | N |
| `is_weekend` | Engineered weekend flag | `bool` | 0.0% | kept | N |
| `season` | Engineered Northern-Hemisphere season | `str` | 0.0% | kept | N |
| `hour` | unclear | `Int64` | 24.2% | kept | N |
| `airport_strike_count` | Engineered reported-strike frequency for the airport | `int64[pyarrow]` | 0.0% | kept | N |
| `species_group` | Engineered species family: Birds, Mammals, Reptiles, Other or Unknown | `string` | 0.0% | kept | N |
| `damage_level_decoded` | unclear | `str` | 0.0% | kept | Y |
| `damaging` | Engineered target: 0 for N mapped to no damage, 1 for M/M?/S/D, null for unknown | `boolean` | 40.7% | kept | N |
| `height_band` | unclear | `str` | 0.0% | kept | N |
| `speed_band` | unclear | `str` | 0.0% | kept | N |
| `num_struck_band` | unclear | `string` | 0.0% | kept | N |
| `quality_future_incident_date` | unclear | `bool` | 0.0% | kept | N |
| `quality_negative_height` | unclear | `bool` | 0.0% | kept | N |
| `quality_negative_speed` | unclear | `bool` | 0.0% | kept | N |
| `quality_absurd_num_struck` | unclear | `boolean` | 8.6% | kept | N |
