"""
Block groups + ACS population, for scripts/exposure_by_olu.py.

Inputs (in data/raw/census/):
    tl_2022_06_bg.zip
        TIGER/Line 2022 block-group boundaries, all of California. These are
        the 2020-census block groups, the same boundaries the ACS 2020-2024
        estimates use, so they join one-to-one on the 12-digit GEOID.
        https://www2.census.gov/geo/tiger/TIGER2022/BG/tl_2022_06_bg.zip
    acs2024_b01003_bayarea_blockgroups.csv
        ACS 2020-2024 5-year table B01003 (total population) for block
        groups in the 9 Bay Area counties. Create it with
        scripts/fetch_acs_blockgroups.py (no API key needed).
        Columns: GEO_ID (e.g. 1500000US060014001001), B01003_E001
        (estimate), B01003_M001 (margin of error).

    acs2024_groups_bayarea_blockgroups.csv
        Block-group shares for the four vulnerable groups (65+, no vehicle,
        below 150% poverty, limited English), also from fetch_acs_blockgroups.py.

Vintages: population and group shares are both ACS 2020-2024, at block-group
level (the finest level the ACS publishes). The CDC SVI tract file is no
longer used for the group shares.

Usage:
    python scripts/prep_block_groups.py

Output:
    data/processed/block_groups_bayarea.gpkg
        Bay Area block groups, EPSG:26910, with GEOID (12 digits), pop
        (ACS estimate), pop_moe (margin of error).
"""

from pathlib import Path

import geopandas as gpd
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW = REPO_ROOT / "data" / "raw" / "census"
OUT_PATH = REPO_ROOT / "data" / "processed" / "block_groups_bayarea.gpkg"
TARGET_CRS = "EPSG:26910"

BAY_AREA_COUNTY_FIPS = ["001", "013", "041", "055", "075", "081", "085", "095", "097"]


def main():
    bg = gpd.read_file(f"zip://{RAW / 'tl_2022_06_bg.zip'}")
    n_ca = len(bg)
    bg = bg[bg["COUNTYFP"].isin(BAY_AREA_COUNTY_FIPS)][["GEOID", "COUNTYFP", "ALAND", "AWATER", "geometry"]]
    print(f"{n_ca:,} California block groups in TIGER -> {len(bg):,} Bay Area block groups")

    acs = pd.read_csv(RAW / "acs2024_b01003_bayarea_blockgroups.csv", dtype={"GEO_ID": str})
    acs["GEOID"] = acs["GEO_ID"].str.split("US").str[1]
    acs = acs.rename(columns={"B01003_E001": "pop", "B01003_M001": "pop_moe"})[["GEOID", "pop", "pop_moe"]]
    print(f"{len(acs):,} block groups in ACS, {acs['pop'].sum():,} people")
    groups = pd.read_csv(RAW / "acs2024_groups_bayarea_blockgroups.csv", dtype={"GEOID": str})
    share_cols = [c for c in groups.columns if c.startswith("share_")]
    acs = acs.merge(groups[["GEOID", *share_cols]], on="GEOID", how="left", validate="one_to_one")

    out = bg.merge(acs, on="GEOID", how="left", validate="one_to_one")
    missing = out["pop"].isna().sum()
    if missing:
        print(f"WARNING: {missing} block groups have no ACS population")
    unmatched = len(set(acs["GEOID"]) - set(bg["GEOID"]))
    if unmatched:
        print(f"WARNING: {unmatched} ACS block groups have no TIGER shape")

    out = out.to_crs(TARGET_CRS)
    out.to_file(OUT_PATH, driver="GPKG")
    print(f"Wrote {OUT_PATH} ({len(out):,} block groups, {out['pop'].sum():,.0f} people)")


if __name__ == "__main__":
    main()
