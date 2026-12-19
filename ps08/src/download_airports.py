from pathlib import Path
from urllib.request import urlretrieve


URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
DESTINATION = Path(__file__).resolve().parents[1] / "data" / "raw" / "airports.csv"


def main() -> None:
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = DESTINATION.with_suffix(".csv.download")
    try:
        urlretrieve(URL, temporary_path)
        if temporary_path.stat().st_size == 0:
            raise RuntimeError("The downloaded OurAirports file is empty.")
        temporary_path.replace(DESTINATION)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise
    print(f"Downloaded OurAirports data to {DESTINATION}")


if __name__ == "__main__":
    main()
