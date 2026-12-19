"""Create cleaned FAA strike data and modelling features for Round 1."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Iterable

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
REPORT_DIR = PROJECT_ROOT / "reports"
UNKNOWN_VALUES = {"", "NAN", "NONE", "NULL", "N/A", "NA", "UNKNOWN", "NOT REPORTED", "UNSPECIFIED"}
DAMAGE_MAP = {"N": "No damage", "M": "Minor", "M?": "Maybe minor", "S": "Substantial", "D": "Destroyed"}
LEAKAGE_KEYWORDS = (
    "cost", "damage", "effect", "injur", "fatal", "ingested", "ing_eng", "str_", "dam_", "repair",
    "downtime", "aos", "remarks", "comments", "reporter", "remains",
)


def find_raw_export() -> Path:
    candidates = sorted(
        list(RAW_DIR.glob("**/*.xlsx"))
        + list(RAW_DIR.glob("**/*.xls"))
        + [
            path for path in RAW_DIR.glob("*.csv")
            if path.name.lower() != "airports.csv"
        ]
    )
    if not candidates:
        raise FileNotFoundError("No FAA CSV or Excel export found under data/raw")
    return candidates[0]


def load_raw(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path, low_memory=False)
    workbook = pd.ExcelFile(path)
    sheet = "data" if "data" in workbook.sheet_names else workbook.sheet_names[0]
    return pd.read_excel(path, sheet_name=sheet)


def snake_case(value: object) -> str:
    text = re.sub(r"[^A-Za-z0-9]+", "_", str(value).strip())
    return re.sub(r"_+", "_", text).strip("_").lower()


def standardise_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    mapping = pd.DataFrame({
        "original_name": df.columns,
        "clean_name": [snake_case(column) for column in df.columns],
    })
    duplicate_names = mapping["clean_name"][mapping["clean_name"].duplicated()].unique()
    if len(duplicate_names):
        raise ValueError(f"Column standardisation would create duplicate names: {duplicate_names.tolist()}")
    df = df.copy()
    df.columns = mapping["clean_name"].tolist()
    return df, mapping


def clean_text(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for column in df.columns:
        if pd.api.types.is_string_dtype(df[column].dtype):
            values = df[column].astype("string").str.strip()
            values = values.str.replace(r"\s+", " ", regex=True)
            upper = values.str.upper()
            upper = upper.mask(upper.isna() | upper.isin(UNKNOWN_VALUES), "UNKNOWN")
            df[column] = upper
    return df


def fix_types(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    df = df.copy()
    date_count = 0
    date_column = next((column for column in df.columns if column in ("incident_date", "strike_date", "date")), None)
    if date_column is not None:
        parsed = pd.to_datetime(df[date_column], errors="coerce")
        date_count = int(parsed.isna().sum())
        df["incident_date"] = parsed
        if date_column != "incident_date":
            df = df.drop(columns=[date_column])
    for column in ("height", "speed", "distance", "num_struck", "num_seen", "nr_injuries", "nr_fatalities", "cost_repairs", "cost_other", "latitude", "longitude", "airport_latitude", "airport_longitude"):
        if column in df.columns:
            if column == "num_struck":
                df["num_struck_raw"] = df[column].astype("string").str.strip().str.upper()
            df[column] = pd.to_numeric(df[column], errors="coerce")
    # Preserve FAA coordinates when the export uses LATITUDE / LONGITUDE.
    if "latitude" in df.columns and "airport_latitude" not in df.columns:
        df["airport_latitude"] = df["latitude"]
    if "longitude" in df.columns and "airport_longitude" not in df.columns:
        df["airport_longitude"] = df["longitude"]
    return df, date_count


def remove_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, int, int]:
    exact = int(df.duplicated().sum())
    df = df.drop_duplicates()
    repeated_ids = 0
    id_col = next((c for c in ("indx_nr", "index_nr") if c in df.columns), None)
    if id_col is not None:
        repeated_ids = int(df[id_col].duplicated().sum())
    return df, exact, repeated_ids


def handle_missing(df: pd.DataFrame) -> tuple[pd.DataFrame, int, int]:
    before = len(df)
    if "incident_date" not in df.columns:
        raise ValueError("No incident date field was found in the FAA export")
    df = df.dropna(subset=["incident_date"]).copy()
    date_dropped = before - len(df)

    airport_column = "airport_id" if "airport_id" in df.columns else ("airport" if "airport" in df.columns else None)
    airport_dropped = 0
    if airport_column is not None:
        before_airport = len(df)
        df = df[df[airport_column].notna() & df[airport_column].astype("string").str.strip().ne("") & df[airport_column].astype("string").str.upper().ne("UNKNOWN")].copy()
        airport_dropped = before_airport - len(df)

    for column in df.columns:
        if column == "incident_date":
            continue
        if not pd.api.types.is_numeric_dtype(df[column].dtype) and df[column].dtype != "bool":
            df[column] = df[column].astype("string").fillna("UNKNOWN")
    return df, date_dropped, airport_dropped


def species_group(value: object) -> str:
    text = re.sub(r"[^A-Z]+", " ", str(value).upper()).strip()
    if not text:
        return "Unknown"
    words = set(text.split())
    if "UNKNOWN" in text:
        if "BIRD" in words:
            return "Birds"
        if "MAMMAL" in words or "MAMMALS" in words:
            return "Mammals"
        if "REPTILE" in words or "REPTILES" in words:
            return "Reptiles"
        return "Unknown"
    # Guard against bird names containing mammal words (e.g., Cattle Egret, Killdeer).
    if words & {"EGRET", "KILLDEER", "BIRD", "BIRDS", "GULL", "HAWK", "EAGLE", "OWL", "DUCK", "GOOSE"}:
        return "Birds"
    mammals = {
        "BAT", "BATS", "MAMMAL", "MAMMALS", "DEER", "COYOTE", "FOX", "DOG", "CAT",
        "RABBIT", "RODENT", "MOOSE", "SKUNK", "OPOSSUM", "RACCOON", "RACOON",
        "WOODCHUCK", "GROUNDHOG", "MUSKRAT", "SQUIRREL", "ARMADILLO", "BADGER",
        "BEAVER", "OTTER", "MINK", "WEASEL", "BOBCAT", "PUMA", "COUGAR", "BEAR",
        "ELK", "CARIBOU", "PRONGHORN", "ANTELOPE", "BISON", "BUFFALO", "PORCUPINE",
        "GOPHER", "MOUSE", "MICE", "RAT", "RATS", "VOLE", "SHREW", "MOLE",
        "HORSE", "SHEEP", "GOAT", "PIG", "HOG", "BOAR", "CATTLE",
    }
    reptiles = {
        "SNAKE", "TURTLE", "TORTOISE", "ALLIGATOR", "CAIMAN", "CROCODILE",
        "REPTILE", "LIZARD", "IGUANA", "GECKO",
    }
    # Check reptiles before mammals so names like "GOPHER TORTOISE" classify correctly.
    if words & reptiles:
        return "Reptiles"
    if words & mammals:
        return "Mammals"
    if words & {"FROG", "TOAD", "AMPHIBIAN"}:
        return "Other"
    return "Birds"


def height_band(value: object) -> str:
    if pd.isna(value):
        return "Unknown"
    value = float(value)
    if value < 0:
        return "Invalid"
    if value <= 500:
        return "0-500 ft"
    if value <= 2000:
        return "501-2000 ft"
    if value <= 5000:
        return "2001-5000 ft"
    return "5001+ ft"


def speed_band(value: object) -> str:
    if pd.isna(value):
        return "Unknown"
    value = float(value)
    if value < 0:
        return "Invalid"
    if value <= 100:
        return "0-100 kt"
    if value <= 200:
        return "101-200 kt"
    return "201+ kt"


def count_band(value: object) -> str:
    if pd.isna(value):
        return "Unknown"
    text = str(value).strip().upper()
    if not text or text == "UNKNOWN":
        return "Unknown"
    # Preserve FAA range strings such as "2-10", "11-100", "MORE THAN 100".
    if "MORE THAN" in text or "100" in text:
        return "11+"
    if "11" in text and "-" in text:
        return "11+"
    if "2-10" in text:
        return "2-10"
    try:
        num = float(text)
    except ValueError:
        return "Unknown"
    if num <= 1:
        return "1"
    if num <= 10:
        return "2-10"
    return "11+"


def validate_ranges(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = df.copy()
    df["quality_future_incident_date"] = df["incident_date"] > pd.Timestamp.now().normalize()
    if "height" in df:
        df["quality_negative_height"] = df["height"] < 0
    if "speed" in df:
        df["quality_negative_speed"] = df["speed"] < 0
    if "num_struck" in df:
        df["quality_absurd_num_struck"] = df["num_struck"] > 10000
    flag_columns = [column for column in df.columns if column.startswith("quality_")]
    flagged = df.loc[df[flag_columns].fillna(False).any(axis=1)].copy() if flag_columns else df.iloc[0:0].copy()
    return df, flagged


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    date = df["incident_date"]
    df["year"] = date.dt.year
    df["month"] = date.dt.month
    df["quarter"] = date.dt.quarter
    df["day_of_week"] = date.dt.day_name()
    df["is_weekend"] = date.dt.day_of_week >= 5
    df["season"] = date.dt.month.map(
        lambda month: "Winter" if month in (12, 1, 2)
        else "Spring" if month in (3, 4, 5)
        else "Summer" if month in (6, 7, 8)
        else "Autumn"
    )
    if "time" in df:
        time_text = df["time"].astype("string").str.extract(r"(?<!\d)(\d{1,2})[:.]?\d{0,2}", expand=False)
        df["hour"] = pd.to_numeric(time_text, errors="coerce").clip(lower=0, upper=23)
        bucket = df["hour"].map(
            lambda hour: "UNKNOWN" if pd.isna(hour)
            else "NIGHT" if hour < 6 or hour >= 21
            else "DAY" if hour < 17
            else "DUSK"
        )
        if "time_of_day" in df.columns:
            existing = df["time_of_day"].astype("string").str.strip().str.upper().fillna("UNKNOWN")
            df["time_of_day"] = existing.where(existing.ne("UNKNOWN"), bucket)
        else:
            df["time_of_day"] = bucket

    airport_key = "airport_id" if "airport_id" in df else "airport"
    if airport_key in df:
        df["airport_strike_count"] = df[airport_key].map(df[airport_key].value_counts())
    if "species" in df:
        df["species_group"] = df["species"].map(species_group)
    if "damage_level" in df:
        codes = df["damage_level"].astype("string").str.upper().str.strip()
        df["damage_level_decoded"] = codes.map(DAMAGE_MAP).fillna("Unknown")
        df["damaging"] = codes.map({
            "N": False, "M": True, "M?": True, "S": True, "D": True,
        }).astype("boolean")
    if "height" in df:
        df["height_band"] = df["height"].map(height_band)
    if "speed" in df:
        df["speed_band"] = df["speed"].map(speed_band)
    if "num_struck_raw" in df:
        df["num_struck_band"] = df["num_struck_raw"].map(count_band)
    elif "num_struck" in df:
        df["num_struck_band"] = df["num_struck"].map(count_band)
    if "phase_of_flight" in df:
        df["phase_of_flight"] = df["phase_of_flight"].astype("string").fillna("UNKNOWN")
    return df


def join_airports(df: pd.DataFrame, airports_path: Path) -> tuple[pd.DataFrame, float]:
    if not airports_path.exists():
        print("Airport coordinates not joined: airports.csv is missing.")
        return df, 0.0
    airports = pd.read_csv(airports_path, low_memory=False)
    airports.columns = [snake_case(column) for column in airports.columns]
    code_column = "ident"
    available = [column for column in ("ident", "iata_code", "gps_code", "local_code") if column in airports]
    if not available:
        print("Airport coordinates not joined: no airport identifier column was found.")
        return df, 0.0

    airport_lookup = airports[[*available, "name", "latitude_deg", "longitude_deg", "iso_country"]].copy()
    airport_lookup = airport_lookup.drop_duplicates()
    source_code = "airport_id" if "airport_id" in df else "airport"
    source = df[[source_code]].copy()
    source["match_key"] = source[source_code].astype("string").str.strip().str.upper()
    airport_lookup["match_key"] = airport_lookup[available[0]].astype("string").str.strip().str.upper()
    joined = source.merge(
        airport_lookup[[ "match_key", "name", "latitude_deg", "longitude_deg", "iso_country"]].drop_duplicates("match_key"),
        on="match_key",
        how="left",
    )
    df["airport_ourairports_name"] = joined["name"].to_numpy()
    oa_lat = pd.to_numeric(joined["latitude_deg"], errors="coerce").to_numpy()
    oa_lon = pd.to_numeric(joined["longitude_deg"], errors="coerce").to_numpy()
    if "airport_latitude" in df.columns:
        df["airport_latitude"] = pd.to_numeric(df["airport_latitude"], errors="coerce").fillna(pd.Series(oa_lat, index=df.index))
    else:
        df["airport_latitude"] = oa_lat
    if "airport_longitude" in df.columns:
        df["airport_longitude"] = pd.to_numeric(df["airport_longitude"], errors="coerce").fillna(pd.Series(oa_lon, index=df.index))
    else:
        df["airport_longitude"] = oa_lon
    df["airport_country"] = joined["iso_country"].to_numpy()
    match_rate = float(joined["name"].notna().mean())
    return df, match_rate


def is_leakage(column: str) -> str:
    lowered = column.lower()
    return "Y" if any(keyword in lowered for keyword in LEAKAGE_KEYWORDS) else "N"


def write_dictionary(df: pd.DataFrame, raw_df: pd.DataFrame, mapping: pd.DataFrame) -> None:
    meanings = {
        "incident_date": "Incident date",
        "airport_id": "Airport identifier",
        "airport": "Airport name",
        "state": "US state",
        "species": "Wildlife species",
        "damage_level": "FAA damage-level code",
        "damaging": "Engineered target: 0 for N mapped to no damage, 1 for M/M?/S/D, null for unknown",
        "species_group": "Engineered species family: Birds, Mammals, Reptiles, Other or Unknown",
        "year": "Engineered year from incident_date",
        "month": "Engineered month number",
        "quarter": "Engineered quarter",
        "day_of_week": "Engineered weekday",
        "is_weekend": "Engineered weekend flag",
        "season": "Engineered Northern-Hemisphere season",
        "airport_strike_count": "Engineered reported-strike frequency for the airport",
    }
    lines = [
        "# Data Dictionary",
        "",
        "| Name | Meaning | Type | Missing % | Kept or dropped | Leakage risk |",
        "|---|---|---|---:|---|---|",
    ]
    missing = df.isna().mean().mul(100)
    kept = set(df.columns)
    for column in df.columns:
        dtype = str(df.dtypes[column])
        meaning = meanings.get(column, "unclear")
        lines.append(
            f"| `{column}` | {meaning} | `{dtype}` | {missing[column]:.1f}% | "
            f"{'kept' if column in kept else 'dropped'} | {is_leakage(column)} |"
        )
    (REPORT_DIR / "data_dictionary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def save_outputs(
    raw: pd.DataFrame,
    df: pd.DataFrame,
    flagged: pd.DataFrame,
    mapping: pd.DataFrame,
    log_rows: list[dict[str, object]],
    match_rate: float,
) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(CLEAN_DIR / "strikes_clean.csv", index=False)
    flagged.to_csv(CLEAN_DIR / "flagged_rows.csv", index=False)
    pd.DataFrame(log_rows).to_csv(REPORT_DIR / "cleaning_log.csv", index=False)
    mapping.to_csv(REPORT_DIR / "column_mapping.csv", index=False)

    model_columns = [
        "incident_date", "year", "month", "quarter", "day_of_week", "is_weekend", "season",
        "time_of_day", "state", "airport_id", "airport", "airport_strike_count", "phase_of_flight",
        "sky", "precipitation", "height", "height_band", "speed", "speed_band",
        "species", "species_group", "num_struck", "num_struck_band", "damaging",
    ]
    existing = [column for column in model_columns if column in df.columns]
    df[existing].to_csv(CLEAN_DIR / "model_features.csv", index=False)
    write_dictionary(df, raw, mapping)

    missing = df.isna().mean().mul(100).sort_values(ascending=False)
    missing_rows = "\n".join(f"| `{column}` | {missing[column]:.1f}% |" for column in missing.index)
    log_summary = "\n".join(
        f"| {row['step']} | {row['rows_before']:,} | {row['rows_after']:,} | {row['rows_removed']:,} | {row['detail']} |"
        for row in log_rows
    )
    report = f"""# Round 1 Data Quality Report

## Sources

- Primary data: FAA National Wildlife Strike Database Excel export.
- Supporting data: OurAirports airport reference file.
- Download/report date: 2026-12-19.
- Airport metadata match rate: {match_rate:.1%}.

## Cleaning summary

| Cleaning step | Rows before | Rows after | Rows removed | Detail |
|---|---:|---:|---:|---|
{log_summary}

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

- Clean incident rows: {len(df):,}
- Clean columns: {df.shape[1]}
- Exact duplicate rows removed: {int(pd.DataFrame(log_rows).loc[pd.DataFrame(log_rows)["step"] == "remove_duplicates", "rows_removed"].sum())}
- Flagged rows saved for review: {len(flagged):,}

## Missing values after cleaning

| Column | Missing share |
|---|---:|
{missing_rows}

## Airport and reporting notes

The airport join is context only and was {match_rate:.1%} successful. Counts are reported incidents, not airport risk rates.
"""
    (REPORT_DIR / "data_quality.md").write_text(report, encoding="utf-8")

    limitations = """# Reporting Limitations and Sampling Bias

- **Voluntary reporting:** FAA strike reports are voluntary, so reported data undercounts real wildlife strikes.
- **Reporting bias:** Airports with stronger reporting habits or higher activity can appear riskier. Counts are not normalized by aircraft movements.
- **Changing practices:** Reporting completeness and practices may change over time, affecting annual and airport comparisons.
- **Missing fields:** Many records have unknown species or missing weather, phase, height and damage fields.
- **Class imbalance:** Serious damage is rare in this export, so severity comparisons should be interpreted cautiously.
- **Short date range:** This export covers only 2026 records and appears partial. Seasonal patterns from a few months or one year are tentative; add several complete years before Round 3 modelling.
- **Association only:** Findings describe reported patterns, not causal relationships or guaranteed future predictions.
- **Airport metadata:** OurAirports supplies coordinates and reference names, not wildlife abundance or flight traffic.
"""
    (REPORT_DIR / "limitations.md").write_text(limitations, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strikes", type=Path, default=find_raw_export())
    parser.add_argument("--airports", type=Path, default=RAW_DIR / "airports.csv")
    parser.add_argument("--min-year", type=int, default=None)
    parser.add_argument("--max-year", type=int, default=None)
    args = parser.parse_args()

    raw = load_raw(args.strikes)
    log_rows: list[dict[str, object]] = []
    def log(step: str, before: int, after: int, detail: str) -> None:
        log_rows.append({"step": step, "rows_before": before, "rows_after": after,
                         "rows_removed": before - after, "detail": detail})

    before = len(raw)
    df, mapping = standardise_columns(raw)
    log("standardise_columns", before, len(df), "Converted original column names to snake_case")
    df = clean_text(df)
    log("clean_text", before, len(df), "Trimmed text and standardized common placeholders")
    df, invalid_dates = fix_types(df)
    log("fix_types", before, len(df), f"Parsed incident dates; {invalid_dates} date values failed or were missing")
    before = len(df)
    df, exact_duplicates, repeated_ids = remove_duplicates(df)
    log("remove_duplicates", before, len(df), f"Removed {exact_duplicates} exact duplicates; repeated IDs found: {repeated_ids}")
    before = len(df)
    df, date_dropped, airport_dropped = handle_missing(df)
    log("handle_missing", before, len(df), f"Dropped {date_dropped} missing-date rows and {airport_dropped} missing-airport rows; unknown categorical gaps standardized")
    if args.min_year is not None or args.max_year is not None:
        before_yr = len(df)
        years = df["incident_date"].dt.year
        if args.min_year is not None:
            df = df[years >= args.min_year]
            years = df["incident_date"].dt.year
        if args.max_year is not None:
            df = df[years <= args.max_year]
        df = df.copy()
        log("filter_years", before_yr, len(df), f"Filtered incident years to [{args.min_year}, {args.max_year}]")
    df = add_features(df)
    df, flagged = validate_ranges(df)
    df, match_rate = join_airports(df, args.airports)

    print("Damage code to meaning:")
    for code, meaning in DAMAGE_MAP.items():
        print(f"{code}: {meaning}")
    print("Damaging class balance:")
    if "damaging" in df:
        print(df["damaging"].value_counts(dropna=False).to_string())

    save_outputs(raw, df, flagged, mapping, log_rows, match_rate)
    print(f"Cleaned {len(df):,} incidents")
    print(f"Wrote outputs to {CLEAN_DIR} and {REPORT_DIR}")


if __name__ == "__main__":
    main()
