"""Print a plain-text profile of the raw FAA incident export."""

from pathlib import Path
import argparse
import glob

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def find_raw_export() -> Path:
    candidates = sorted(
        list((PROJECT_ROOT / "data" / "raw").glob("**/*.xlsx"))
        + list((PROJECT_ROOT / "data" / "raw").glob("**/*.xls"))
        + [
            path for path in (PROJECT_ROOT / "data" / "raw").glob("*.csv")
            if path.name.lower() != "airports.csv"
        ]
    )
    if not candidates:
        raise FileNotFoundError("No CSV or Excel export found under data/raw")
    return candidates[0]


def load_export(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path, low_memory=False)
    workbook = pd.ExcelFile(path)
    if "data" in workbook.sheet_names:
        return pd.read_excel(path, sheet_name="data")
    return pd.read_excel(path, sheet_name=workbook.sheet_names[0])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=None)
    args = parser.parse_args()
    path = args.file or find_raw_export()
    df = load_export(path)

    print("FILE:", path)
    print("SHAPE:", df.shape)
    print("\nCOLUMNS AND DTYPES:")
    for column in df.columns:
        print(f"{column}: {df.dtypes[column]}")
    print("\nMISSING PERCENTAGE (descending):")
    missing = df.isna().mean().mul(100).sort_values(ascending=False)
    for column, percent in missing.items():
        print(f"{column}: {percent:.1f}%")
    print("\nEXACT DUPLICATES:", int(df.duplicated().sum()))
    print("\nHEAD:")
    print(df.head().to_string())


if __name__ == "__main__":
    main()
