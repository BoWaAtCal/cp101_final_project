"""
Joins ACS population and vulnerable-group shares to the census block-group
boundaries for the 9 Bay Area counties. Run fetch_acs_blockgroups.py first.
Boundaries: TIGER/Line 2022 block groups for California (tl_2022_06_bg.zip),
https://www2.census.gov/geo/tiger/TIGER2022/BG/tl_2022_06_bg.zip
"""

from pathlib import Path
import urllib.request

import geopandas as gpd
import pandas as pd

from common import BAY_AREA_COUNTY_FIPS

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW = REPO_ROOT / "data" / "raw" / "census"
OUT_PATH = REPO_ROOT / "data" / "processed" / "block_groups_bayarea.gpkg"
TARGET_CRS = "EPSG:26910"


def main():
    zip_path = RAW / "tl_2022_06_bg.zip"
    if not zip_path.exists():
        RAW.mkdir(parents=True, exist_ok=True)
        print("Downloading TIGER 2022 block groups (~53 MB)")
        urllib.request.urlretrieve("https://www2.census.gov/geo/tiger/TIGER2022/BG/tl_2022_06_bg.zip", zip_path)
    bg = gpd.read_file(f"zip://{zip_path}")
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
