"""Simple risk-estimation function and CLI for PS08 (Task 8)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from modeling import prepare_feature_frame, risk_category

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = PROJECT_ROOT / "models" / "best_model.joblib"
CAVEAT = "Estimated from reported strikes; supports, not replaces, expert judgement."


def _month_to_season(month: int) -> str:
    if month in (12, 1, 2):
        return "WINTER"
    if month in (3, 4, 5):
        return "SPRING"
    if month in (6, 7, 8):
        return "SUMMER"
    return "AUTUMN"


def _top_local_factors(
    row: dict[str, Any],
    feature_rates: dict[str, dict[str, dict[str, float]]],
    base_rate: float,
    top_n: int = 3,
) -> list[dict[str, Any]]:
    """Compare selected category damaging rates against overall baseline rate."""
    factors: list[dict[str, Any]] = []
    for col, table in feature_rates.items():
        val = str(row.get(col, "UNKNOWN")).strip().upper()
        stats = table.get(val)
        if not stats or stats["count"] < 20:
            continue
        delta = stats["rate"] - base_rate
        direction = "higher risk" if delta >= 0 else "lower risk"
        factors.append({
            "feature": col,
            "value": val,
            "category_rate": stats["rate"],
            "delta_vs_avg": round(delta, 4),
            "direction": direction,
            "records": stats["count"],
        })
    factors.sort(key=lambda item: abs(item["delta_vs_avg"]), reverse=True)
    return factors[:top_n]


def predict_risk(
    airport: str,
    month: int,
    *,
    year: int = 2025,
    day_of_week: str = "MONDAY",
    is_weekend: bool = False,
    time_of_day: str = "UNKNOWN",
    state: str = "UNKNOWN",
    phase_of_flight: str = "UNKNOWN",
    sky: str = "UNKNOWN",
    precipitation: str = "UNKNOWN",
    height_band: str = "UNKNOWN",
    speed_band: str = "UNKNOWN",
    species_group: str = "BIRDS",
    num_struck_band: str = "1",
    model_path: Path = DEFAULT_MODEL,
) -> dict[str, Any]:
    """Return risk category, risk score, top factors, historical count, and caveat."""
    if not 1 <= int(month) <= 12:
        raise ValueError(f"month must be between 1 and 12; got {month}")

    bundle = joblib.load(model_path)
    meta = bundle["metadata"]
    pipe = bundle["pipeline"]
    feature_rates = bundle.get("feature_rates", {})
    airport_counts = bundle.get("airport_counts", {})
    airport_month_counts = bundle.get("airport_month_counts", {})

    airport_clean = str(airport).strip().upper() or "UNKNOWN"
    raw_row: dict[str, Any] = {
        "year": int(year),
        "month": int(month),
        "quarter": (int(month) - 1) // 3 + 1,
        "is_weekend": bool(is_weekend),
        "season": _month_to_season(int(month)),
        "day_of_week": str(day_of_week).strip().upper() or "UNKNOWN",
        "time_of_day": str(time_of_day).strip().upper() or "UNKNOWN",
        "state": str(state).strip().upper() or "UNKNOWN",
        "airport_id": airport_clean,
        "phase_of_flight": str(phase_of_flight).strip().upper() or "UNKNOWN",
        "sky": str(sky).strip().upper() or "UNKNOWN",
        "precipitation": str(precipitation).strip().upper() or "UNKNOWN",
        "height_band": str(height_band).strip().upper() or "UNKNOWN",
        "speed_band": str(speed_band).strip().upper() or "UNKNOWN",
        "species_group": str(species_group).strip().upper() or "UNKNOWN",
        "num_struck_band": str(num_struck_band).strip().upper() or "UNKNOWN",
    }

    X_one = prepare_feature_frame(
        pd.DataFrame([raw_row]),
        meta["numeric_features"],
        meta["categorical_features"],
    )
    score = float(pipe.predict_proba(X_one)[0, 1])
    cuts = meta.get("category_cutoffs", {"high": 0.5, "medium": 0.25})
    category = risk_category(score, float(cuts["high"]), float(cuts["medium"]))
    base_rate = float(meta.get("base_rate", 0.067))

    return {
        "airport": airport_clean,
        "month": int(month),
        "risk_category": category,
        "risk_score": round(score, 4),
        "category_cutoffs": cuts,
        "top_contributing_factors": _top_local_factors(raw_row, feature_rates, base_rate, top_n=3),
        "historical_records_airport": int(airport_counts.get(airport_clean, 0)),
        "historical_records_airport_month": int(airport_month_counts.get(f"{airport_clean}|{int(month)}", 0)),
        "caveat": CAVEAT,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--airport", required=True, help="Airport ICAO/ID code, e.g. KDEN")
    parser.add_argument("--month", type=int, required=True, help="Month (1-12)")
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--state", default="UNKNOWN")
    parser.add_argument("--phase", default="APPROACH")
    parser.add_argument("--time-of-day", default="UNKNOWN")
    parser.add_argument("--sky", default="UNKNOWN")
    parser.add_argument("--precipitation", default="UNKNOWN")
    parser.add_argument("--height-band", default="UNKNOWN")
    parser.add_argument("--speed-band", default="UNKNOWN")
    parser.add_argument("--species-group", default="BIRDS")
    parser.add_argument("--num-struck-band", default="1")
    parser.add_argument("--weekend", action="store_true")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    args = parser.parse_args()

    result = predict_risk(
        airport=args.airport,
        month=args.month,
        year=args.year,
        is_weekend=args.weekend,
        time_of_day=args.time_of_day,
        state=args.state,
        phase_of_flight=args.phase,
        sky=args.sky,
        precipitation=args.precipitation,
        height_band=args.height_band,
        speed_band=args.speed_band,
        species_group=args.species_group,
        num_struck_band=args.num_struck_band,
        model_path=args.model,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
