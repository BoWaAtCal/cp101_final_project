"""
Downloads hourly water levels for 4 Bay Area tide stations over 4 past winters,
plus the El Nino index (RONI), for the historical comparison.

Each station's levels are converted from MHHW to NAVD88 using that station's
own offset, since the offsets differ by about a foot across the Bay
(see docs/datum_handling.md).
"""

import csv
import io
import time
from pathlib import Path

from common import fetch, get_mhhw_navd88_offset

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw" / "tide_levels"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
RONI_PATH = REPO_ROOT / "data" / "raw" / "RONI.ascii.txt"

STATIONS = {
    "9414290": "san_francisco",
    "9414750": "alameda",
    "9414863": "richmond",
    "9414523": "redwood_city",
}

# Nov 1 to Mar 31 of each El Nino winter
WINTERS = {
    "1982-83": ("19821101", "19830331"),
    "1997-98": ("19971101", "19980331"),
    "2015-16": ("20151101", "20160331"),
    "2023-24": ("20231101", "20240331"),
}

DATAGETTER_URL = (
    "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
    "?product=hourly_height&station={station}&begin_date={begin}&end_date={end}"
    "&datum=MHHW&units=english&time_zone=gmt&format=csv&application=bay_flood_hotspots"
)
RONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt"


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    RONI_PATH.parent.mkdir(parents=True, exist_ok=True)

    print("Fetching RONI (ENSO index)...")
    RONI_PATH.write_text(fetch(RONI_URL))
    print(f"  wrote {RONI_PATH}")

    print("\nFetching station MHHW<->NAVD88 offsets...")
    offsets = {}
    for station, name in STATIONS.items():
        offsets[station] = get_mhhw_navd88_offset(station)
        print(f"  {name:<15} {station}  MHHW - NAVD88 = {offsets[station]:+.2f} ft")
        time.sleep(0.3)

    combined_rows = []
    print("\nFetching hourly water levels (MHHW) and converting to NAVD88...")
    for station, name in STATIONS.items():
        for winter, (begin, end) in WINTERS.items():
            url = DATAGETTER_URL.format(station=station, begin=begin, end=end)
            raw_csv = fetch(url)
            raw_path = RAW_DIR / f"{name}_{winter}_mhhw.csv"
            raw_path.write_text(raw_csv)

            if "Error" in raw_csv[:200]:
                print(f"  {name:<15} {winter}  ERROR: {raw_csv.strip()[:150]}")
                continue

            reader = csv.DictReader(io.StringIO(raw_csv))
            n = skipped = 0
            for row in reader:
                # CO-OPS hourly_height CSV columns: "Date Time", " Water Level", ...
                ts_key = "Date Time" if "Date Time" in row else list(row.keys())[0]
                wl_key = next((k for k in row if "Water Level" in k), None)
                if wl_key is None or not row[wl_key].strip():
                    skipped += 1
                    continue
                mhhw_val = float(row[wl_key])
                combined_rows.append(
                    {
                        "station_id": station,
                        "station_name": name,
                        "winter": winter,
                        "datetime_gmt": row[ts_key],
                        "water_level_ft_mhhw": mhhw_val,
                        "mhhw_minus_navd88_ft": offsets[station],
                        "water_level_ft_navd88": mhhw_val + offsets[station],
                    }
                )
                n += 1
            print(f"  {name:<15} {winter}  {n} hourly obs ({skipped} blank readings dropped)")
            time.sleep(0.3)

    out_path = PROCESSED_DIR / "tide_levels_navd88.csv"
    if combined_rows:
        with open(out_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=combined_rows[0].keys())
            writer.writeheader()
            writer.writerows(combined_rows)
        print(f"\nWrote {out_path} ({len(combined_rows)} rows)")
    else:
        print("\nNo rows fetched -- nothing written.")


if __name__ == "__main__":
    main()
