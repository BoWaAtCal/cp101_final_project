"""
main.py: runs entire project in one go.

    python main.py

Steps that download data are skipped when their file is already saved in
data/, so most of the run works offline. The only big things you need first:

  - data/CA_SFBay_slr_final_dist.gpkg  NOAA flood polygons (624 MB, not on GitHub. 
    In submission ZIP, or download it from https://coast.noaa.gov/slrdata/Sea_Level_Rise_Vectors/index.html -> CA -> CA_SFBay_slr_data_dist.zip, then unzip and save as data/CA_SFBay_slr_final_dist.gpkg))
  - internet connection needed, the first time only, for the OpenStreetMap road network and the 2020 census blocks (~150 MB). 
    Both are gitignored because they're too big for GitHub.

Results go to outputs/ (tables, charts, outputs/maps/ for the two web maps).
"""

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def run(script, *args, skip_if_exists=None):
    # Run pipeline script with the same Python as this file.

    # skip_if_exists: a file (or list of files) the step creates. If they're all already there, the step is skipped (used for the download steps).
    if skip_if_exists:
        files = skip_if_exists if isinstance(skip_if_exists, list) else [skip_if_exists]
        if all(f.exists() for f in files):
            print(f"\n--- skip {script} (already have {files[0].name})")
            return

    print(f"\n=== {script} {' '.join(args)}")
    start = time.time()
    # check = True stops the whole run if a script errors
    subprocess.run([sys.executable, script, *args], cwd=ROOT, check=True)
    print(f"    done in {time.time() - start:.0f} s")


def main():
    # Check
    noaa = DATA / "CA_SFBay_slr_final_dist.gpkg"
    if not noaa.exists():
        sys.exit(f"Missing {noaa.relative_to(ROOT)}. Download NOAA file first (see the top of main.py for directions).")

    # Clean the base layers: OLUs, SVI tracts, roads
    run("data_processing.py")

    # People and the four vulnerable groups (ACS 2020-24 block groups)
    run("scripts/fetch_acs_blockgroups.py", skip_if_exists=[
        DATA / "raw/census/acs2024_b01003_bayarea_blockgroups.csv",
        DATA / "raw/census/acs2024_groups_bayarea_blockgroups.csv",
    ])
    run("scripts/prep_block_groups.py")

    # Tides and the flood scenario (King Tide 1.5 ft, + El Nino = 2.5 ft)
    run("scripts/fetch_tide_levels.py", skip_if_exists=DATA / "processed/tide_levels_navd88.csv")
    run("scripts/fetch_2026_27_predictions.py", skip_if_exists=DATA / "processed/tide_predictions_2026_27_navd88.csv")
    run("scripts/calc_scenario_water_level.py")

    # Direct flood exposure by OLU
    run("scripts/exposure_by_olu.py")  # 2.5 ft
    run("scripts/exposure_by_olu.py", "--scenario-ft", "1.5") # 1.5 ft
    run("scripts/make_exposure_map.py")

    # Emergency access
    run("scripts/fetch_facilities.py", "--offline")  # uses the saved HCAI + OSM files in data/raw/facilities/
    run("scripts/fetch_osm_inputs.py", skip_if_exists=DATA / "raw/osm/drive_network.graphml")
    run("scripts/prep_blocks.py")  # downloads the census blocks only if missing
    run("scripts/test_access_routing.py")  # check on fake networks before the real run
    run("scripts/access_routing.py")  # 1.5 ft vs 2.5 ft, 4-minute fire benchmark

    # Charts and the interactive maps
    run("scripts/make_access_charts.py")
    run("scripts/make_flood_explorer.py")
    run("scripts/make_access_map.py")

    # Historical El Nino check (to back up the +1 ft assumption)
    run("scripts/run_historical_analysis.py")
    run("scripts/visualize_historical_analysis.py")

    print("\nSteps completed.-------------")


if __name__ == "__main__":
    main()
