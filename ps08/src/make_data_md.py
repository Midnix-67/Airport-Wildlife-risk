"""Generate a machine-readable text profile of the raw FAA export."""

from pathlib import Path
import argparse

import pandas as pd

from check_data import find_raw_export, load_export


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=None)
    args = parser.parse_args()
    path = args.file or find_raw_export()
    df = load_export(path)
    lines = [
        "# Data Context",
        "",
        f"- Source file: `{path.as_posix()}`",
        f"- Rows: {len(df):,}",
        f"- Columns: {df.shape[1]}",
        f"- Exact duplicate rows: {int(df.duplicated().sum())}",
        "",
        "## Columns, types and missingness",
        "",
        "| Column | dtype | Missing % |",
        "|---|---|---:|",
    ]
    missing = df.isna().mean().mul(100)
    for column in df.columns:
        lines.append(f"| `{column}` | `{df.dtypes[column]}` | {missing[column]:.1f}% |")

    output = PROJECT_ROOT / "DATA_CONTEXT.md"
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
