"""Stream-profile a raw FAA incident export without loading the full workbook into memory."""

from __future__ import annotations

import argparse
import csv
import hashlib
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Iterator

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


def iter_rows(path: Path) -> tuple[list[str], Iterator[tuple]]:
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        workbook = load_workbook(path, read_only=True, data_only=True)
        sheet_names = [name for name in workbook.sheetnames if name.lower() in ("data", "sheet1")]
        sheet_name = sheet_names[0] if sheet_names else workbook.sheetnames[0]
        sheet = workbook[sheet_name]
        rows = sheet.iter_rows(values_only=True)
        header_row = next(rows)
        header = [str(value).strip() if value is not None else "" for value in header_row]
        return header, rows
    if path.suffix.lower() == ".csv":
        handle = path.open("r", encoding="utf-8-sig", newline="")
        reader = csv.reader(handle)
        header = [str(value).strip() for value in next(reader)]

        def csv_rows() -> Iterator[tuple]:
            for row in reader:
                yield tuple(row)
            handle.close()

        return header, csv_rows()
    raise ValueError("Unsupported raw incident file format")


def is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    return False


def infer_type(value: object) -> str:
    if isinstance(value, (datetime, date)):
        return "datetime"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "numeric"
    if isinstance(value, str):
        return "string"
    return "other"


def clean_category(value: object) -> str:
    if is_missing(value):
        return "UNKNOWN"
    text = str(value).strip().upper()
    if text in ("", "N/A", "NA", "NULL", "NONE", "UNKNOWN", "NOT REPORTED", "UNSPECIFIED"):
        return "UNKNOWN"
    return " ".join(text.split())


def parse_date(value: object) -> pd.Timestamp | None:
    if is_missing(value):
        return None
    try:
        parsed = pd.Timestamp(value)
        if pd.isna(parsed):
            return None
        return parsed
    except (TypeError, ValueError, OverflowError):
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=None)
    args = parser.parse_args()
    path = args.file or find_raw_export()

    header, row_iterator = iter_rows(path)
    missing = [0] * len(header)
    types: list[Counter[str]] = [Counter() for _ in header]
    exact_seen: set[bytes] = set()
    exact_duplicates = 0
    repeated_ids = 0
    seen_ids: set[str] = set()
    row_count = 0
    date_values: list[pd.Timestamp] = []
    category_columns = (
        "AIRPORT_ID", "AIRPORT", "SPECIES", "DAMAGE_LEVEL",
        "PHASE_OF_FLIGHT", "TIME_OF_DAY", "SKY", "PRECIPITATION",
    )
    category_counts = {name: Counter() for name in category_columns if name in header}
    year_counts: Counter[int] = Counter()
    numeric_limits = {name: [None, None, 0] for name in ("HEIGHT", "SPEED", "NUM_STRUCK")}
    future_dates = 0
    negative_height = 0
    negative_speed = 0
    absurd_counts = 0

    date_column = next((name for name in header if name.upper().replace(" ", "_") in ("INCIDENT_DATE", "STRIKE_DATE", "DATE")), None)
    id_column = next((name for name in header if name.upper() in ("INDEX_NR", "INDX_NR", "INCIDENT_ID")), None)
    column_index = {name: index for index, name in enumerate(header)}

    for row in row_iterator:
        row_count += 1
        normalized = tuple(str(value) if value is not None else "" for value in row[:len(header)])
        digest = hashlib.sha1(repr(normalized).encode("utf-8")).digest()
        if digest in exact_seen:
            exact_duplicates += 1
        else:
            exact_seen.add(digest)

        if id_column is not None:
            identifier = str(row[column_index[id_column]]) if not is_missing(row[column_index[id_column]]) else ""
            if identifier:
                if identifier in seen_ids:
                    repeated_ids += 1
                else:
                    seen_ids.add(identifier)

        for index, value in enumerate(row[:len(header)]):
            if is_missing(value):
                missing[index] += 1
            else:
                types[index][infer_type(value)] += 1

            name = header[index]
            if name in category_counts:
                category_counts[name][clean_category(value)] += 1

        if date_column is not None:
            parsed = parse_date(row[column_index[date_column]])
            if parsed is not None:
                date_values.append(parsed)
                if parsed.normalize() > pd.Timestamp.now().normalize():
                    future_dates += 1

        if "INCIDENT_YEAR" in column_index:
            try:
                year = int(float(row[column_index["INCIDENT_YEAR"]]))
                if year:
                    year_counts[year] += 1
            except (TypeError, ValueError, OverflowError):
                pass

        for name in numeric_limits:
            if name not in column_index:
                continue
            value = row[column_index[name]]
            if is_missing(value):
                continue
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            minimum, maximum, count = numeric_limits[name]
            numeric_limits[name] = [
                number if minimum is None else min(minimum, number),
                number if maximum is None else max(maximum, number),
                count + 1,
            ]

        if "HEIGHT" in column_index:
            try:
                if float(row[column_index["HEIGHT"]] or 0) < 0:
                    negative_height += 1
            except (TypeError, ValueError):
                pass
        if "SPEED" in column_index:
            try:
                if float(row[column_index["SPEED"]] or 0) < 0:
                    negative_speed += 1
            except (TypeError, ValueError):
                pass
        if "NUM_STRUCK" in column_index:
            try:
                if float(row[column_index["NUM_STRUCK"]] or 0) > 10000:
                    absurd_counts += 1
            except (TypeError, ValueError):
                pass

    print("FILE:", path)
    print("SHAPE:", (row_count, len(header)))
    print("\nCOLUMNS AND DTYPES:")
    for index, name in enumerate(header):
        dominant = types[index].most_common(1)[0][0] if types[index] else "missing"
        print(f"{name}: {dominant}")
    print("\nMISSING PERCENTAGE (descending):")
    missing_rows = []
    for index, name in enumerate(header):
        percent = 100 * missing[index] / row_count if row_count else 0
        missing_rows.append((name, percent, missing[index]))
    for name, percent, count in sorted(missing_rows, key=lambda item: item[1], reverse=True):
        print(f"{name}: {percent:.1f}% ({count:,})")
    print("\nEXACT DUPLICATES:", exact_duplicates)
    print("REPEATED RECORD IDS:", repeated_ids)

    if date_values:
        print("\nDATE RANGE:", min(date_values), "to", max(date_values))
    print("FUTURE DATES:", future_dates)
    print("NEGATIVE HEIGHT:", negative_height)
    print("NEGATIVE SPEED:", negative_speed)
    print("NUM_STRUCK > 10000:", absurd_counts)

    for name in category_columns:
        if name not in category_counts:
            continue
        print(f"\nTOP {name}:")
        for value, count in category_counts[name].most_common(15):
            print(f"{value}: {count:,}")

    print("\nNUMERIC LIMITS:")
    for name, (minimum, maximum, count) in numeric_limits.items():
        if name in column_index:
            print(f"{name}: count={count:,}, min={minimum}, max={maximum}")

    report_dir = PROJECT_ROOT / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    output_name = path.stem
    missing_output = report_dir / f"{output_name}_missing.csv"
    with missing_output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["column", "missing_count", "missing_percent", "dominant_type"])
        for index, name in enumerate(header):
            percent = 100 * missing[index] / row_count if row_count else 0
            dominant = types[index].most_common(1)[0][0] if types[index] else "missing"
            writer.writerow([name, missing[index], round(percent, 2), dominant])

    lines = [
        f"# Audit: {path.name}",
        "",
        "## Source profile",
        f"- Rows: {row_count:,}",
        f"- Columns: {len(header)}",
        f"- Exact duplicate rows: {exact_duplicates:,}",
        f"- Repeated record IDs: {repeated_ids:,}",
    ]
    if date_values:
        lines.extend([
            f"- Date range: {min(date_values).date()} to {max(date_values).date()}",
            f"- Future-dated records: {future_dates:,}",
        ])
    lines.extend([
        f"- Negative heights: {negative_height:,}",
        f"- Negative speeds: {negative_speed:,}",
        f"- NUM_STRUCK values above 10000: {absurd_counts:,}",
        "",
        "## Top missing fields",
        "",
        "| Column | Missing count | Missing % |",
        "|---|---:|---:|",
    ])
    for name, percent, count in sorted(missing_rows, key=lambda item: item[1], reverse=True)[:30]:
        lines.append(f"| `{name}` | {count:,} | {percent:.1f}% |")

    for name in category_columns:
        if name not in category_counts:
            continue
        lines.extend(["", f"## Top {name.replace('_', ' ').title()} Values", "", "| Value | Count |", "|---|---:|"])
        for value, count in category_counts[name].most_common(15):
            lines.append(f"| {value.replace('|', '/')} | {count:,} |")

    lines.extend([
        "",
        "## Numeric ranges",
        "",
        "| Field | Nonmissing count | Minimum | Maximum |",
        "|---|---:|---:|---:|",
    ])
    for name, (minimum, maximum, count) in numeric_limits.items():
        if name in column_index:
            lines.append(f"| `{name}` | {count:,} | {minimum} | {maximum} |")

    if year_counts:
        lines.extend([
            "",
            "## Incident-year distribution",
            "",
            "| Year | Count |",
            "|---|---:|",
        ])
        for year, count in sorted(year_counts.items()):
            lines.append(f"| {year} | {count:,} |")

    audit_output = report_dir / f"{output_name}_audit.md"
    audit_output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWrote {audit_output}")
    print(f"Wrote {missing_output}")


if __name__ == "__main__":
    main()
