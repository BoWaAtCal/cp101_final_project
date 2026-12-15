"""
Scenario water level.

Takes the highest predicted King Tide this winter (2026-27) at the
reference station, adds the 1 ft El Nino bump (per Mei's MTC feedback),
and expresses the result as height above MHHW -- the units NOAA's sea
level rise layers are labeled in -- so it can be used to pick which NOAA
flood layer to use.

Does NOT read the NOAA flood file itself (data/CA_SFBay_slr_final_dist.gpkg,
gitignored; see the README). This only computes which scenario layer
(e.g. "2.5 ft") the later steps use.

Usage:
    source .venv/bin/activate
    python scripts/calc_scenario_water_level.py
"""

import csv
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PREDICTIONS_PATH = REPO_ROOT / "data" / "processed" / "tide_predictions_2026_27_navd88.csv"

REFERENCE_STATION = "san_francisco"  # Bay-wide reference; all four stations peak on the same day
EL_NINO_BUMP_FT = 1.0

# NOAA sea level rise layers in this range: whole feet, plus
# half-foot increments if the scenario lands near one.
AVAILABLE_SCENARIOS_FT = [1, 1.5, 2, 2.5, 3]


def main():
    if not PREDICTIONS_PATH.exists():
        raise FileNotFoundError(
            f"Expected {PREDICTIONS_PATH} -- run scripts/fetch_2026_27_predictions.py first."
        )

    rows = list(csv.DictReader(open(PREDICTIONS_PATH)))

    print("Highest predicted King Tide this winter, by station (ft above that station's own MHHW):")
    station_peaks = {}
    for station in sorted(set(r["station_name"] for r in rows)):
        highs = [r for r in rows if r["station_name"] == station and r["hilo_type"].startswith("H")]
        peak = max(highs, key=lambda r: float(r["prediction_ft_mhhw"]))
        station_peaks[station] = (float(peak["prediction_ft_mhhw"]), peak["datetime_gmt"])
        print(f"  {station:<15} {float(peak['prediction_ft_mhhw']):.3f} ft  ({peak['datetime_gmt']})")

    king_tide_ft, king_tide_dt = station_peaks[REFERENCE_STATION]
    scenario_ft = king_tide_ft + EL_NINO_BUMP_FT

    print(f"\nReference station: {REFERENCE_STATION}")
    print(f"Highest predicted King Tide: {king_tide_ft:.3f} ft above MHHW ({king_tide_dt})")
    print(f"+ El Nino bump: {EL_NINO_BUMP_FT:.1f} ft")
    print(f"= Scenario water level: {scenario_ft:.3f} ft above MHHW")

    nearest = min(AVAILABLE_SCENARIOS_FT, key=lambda x: abs(x - scenario_ft))
    print(f"\nNearest available NOAA sea level rise layer: {nearest} ft")
    print("(The NOAA flood file itself is not on GitHub: copy it from the submission "
          "ZIP or download it; see the README.)")


if __name__ == "__main__":
    main()
