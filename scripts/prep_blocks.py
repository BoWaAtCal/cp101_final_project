"""
Turns 2020 census blocks into population points, so drive times in
access_routing.py start where people actually live. Run prep_block_groups.py first.

Each block's 2020 count is scaled so the blocks in a block group add up to that
block group's newer ACS total, then the block group's vulnerable-group shares
are applied. Single blocks are noisy (the 2020 census adds privacy noise),
so only report totals by OLU, not individual blocks.
"""

import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW = REPO_ROOT / "data" / "raw" / "census"
URL = "https://www2.census.gov/geo/tiger/TIGER2020/TABBLOCK20/tl_2020_06_tabblock20.zip"
ZIP = RAW / "tl_2020_06_tabblock20.zip"
BAY = ["001", "013", "041", "055", "075", "081", "085", "095", "097"]
GROUPS = ["age65", "noveh", "pov150", "limeng"]


def main():
    if not ZIP.exists():
        print(f"Downloading {URL}")
        req = urllib.request.Request(URL, headers={"User-Agent": "cp101-final-project"})
        with urllib.request.urlopen(req, timeout=900) as r, open(ZIP, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
    blocks = gpd.read_file(f"zip://{ZIP}", where="COUNTYFP20 IN ('" + "','".join(BAY) + "')")
    need = ["GEOID20", "POP20"]
    if any(c not in blocks.columns for c in need):
        raise SystemExit(f"Expected {need} in the TIGER block file; found {list(blocks.columns)}")
    blocks = blocks[["GEOID20", "POP20", "geometry"]].copy()
    blocks["bg"] = blocks["GEOID20"].str[:12]
    print(f"{len(blocks):,} Bay Area blocks, {blocks['POP20'].sum():,} people (2020 census)")

    bg = gpd.read_file(REPO_ROOT / "data" / "processed" / "block_groups_bayarea.gpkg", ignore_geometry=True)
    keep = ["GEOID", "pop"] + [f"share_{g}" for g in GROUPS]
    bg = bg[keep].rename(columns={"GEOID": "bg", "pop": "acs_pop"})
    blocks = blocks.merge(bg, on="bg", how="left")
    if blocks["acs_pop"].isna().any():
        print(f"  WARNING: {blocks['acs_pop'].isna().sum():,} blocks have no matching block group")

    census_total = blocks.groupby("bg")["POP20"].transform("sum")
    blocks["people"] = np.where(census_total > 0, blocks["POP20"] * blocks["acs_pop"] / census_total.where(census_total > 0), 0.0)
    lost = blocks.loc[census_total == 0].drop_duplicates("bg")["acs_pop"].fillna(0).sum()
    print(f"  scaled to ACS: {blocks['people'].sum():,.0f} people; {lost:,.0f} ACS people sit in block groups with "
          f"no 2020 block population and are dropped")
    for g in GROUPS:
        blocks[f"{g}_people"] = blocks["people"] * blocks[f"share_{g}"].fillna(0.0)

    pts = blocks.to_crs("EPSG:26910")
    pts["geometry"] = pts.geometry.representative_point()
    pts = pts[pts["people"] > 0][["GEOID20", "bg", "people", *[f"{g}_people" for g in GROUPS], "geometry"]]
    out = REPO_ROOT / "data" / "processed" / "blocks_bayarea.gpkg"
    pts.to_file(out, driver="GPKG")
    print(f"Wrote {out} ({len(pts):,} populated blocks)")


if __name__ == "__main__":
    main()
