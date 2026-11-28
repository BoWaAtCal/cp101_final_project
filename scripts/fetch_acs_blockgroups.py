"""
Download ACS 2020-2024 5-year block-group data for the 9 Bay Area counties:
total population plus the four vulnerable groups, all at block-group level.

Why block groups: the Census Bureau publishes no ACS data for blocks, so a
block group is the finest level that has poverty, vehicle, age and language
counts. Release: 2020-2024 ACS 5-year, 2026-01-29 (the newest available).
The Census API now needs a key; the table-based summary file does not.

    python scripts/fetch_acs_blockgroups.py      # needs internet, a few minutes

Tables (summary-file URL pattern:
https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-<table>.dat)
    B01003  total population                      -> pop
    B01001  sex by age                            -> age65   (people 65+;  universe = all people)
                                                     E020-E025 male, E044-E049 female
    B25044  tenure by vehicles available          -> noveh   (households with no vehicle;
                                                     E003 owner + E010 renter; universe = households)
    C17002  ratio of income to poverty level      -> pov150  (people below 150% of poverty;
                                                     E002-E005; universe = people with poverty status)
    C16002  household language by limited-English -> limeng  (limited-English-speaking households;
                                                     E004+E007+E010+E013; universe = households)

Outputs:
    data/raw/census/acs2024_b01003_bayarea_blockgroups.csv   (population, as before)
    data/raw/census/acs2024_groups_bayarea_blockgroups.csv
        GEOID, <g>_count, <g>_universe, share_<g> for each group <g>
        (share = count / universe; empty when the universe is 0)

Notes for the methods: age65 and pov150 count people, noveh and limeng count
households (a household share is applied to people, an approximation). ACS
block-group estimates have large margins of error. The script checks that the
columns exist and that shares fall in 0-1, and stops with a message if not.
"""

import tempfile
import urllib.request
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "data" / "raw" / "census"
BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-{}.dat"
BAY_AREA_COUNTY_FIPS = ["001", "013", "041", "055", "075", "081", "085", "095", "097"]
PREFIXES = tuple(f"1500000US06{c}" for c in BAY_AREA_COUNTY_FIPS)

# group -> (table, [count columns], universe column)
GROUPS = {
    "age65": ("b01001", [f"B01001_E{i:03d}" for i in (*range(20, 26), *range(44, 50))], "B01001_E001"),
    "noveh": ("b25044", ["B25044_E003", "B25044_E010"], "B25044_E001"),
    "pov150": ("c17002", [f"C17002_E{i:03d}" for i in range(2, 6)], "C17002_E001"),
    "limeng": ("c16002", ["C16002_E004", "C16002_E007", "C16002_E010", "C16002_E013"], "C16002_E001"),
}


def read_bay_area(table, columns):
    """Stream one table's file to disk, keep only Bay Area block-group rows."""
    url = BASE.format(table)
    print(f"Downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "cp101-final-project"})
    with tempfile.NamedTemporaryFile(suffix=".dat") as tmp:
        with urllib.request.urlopen(req, timeout=600) as r:
            while chunk := r.read(1 << 20):
                tmp.write(chunk)
        tmp.flush()
        print(f"  {Path(tmp.name).stat().st_size / 1e6:.0f} MB")
        with open(tmp.name, encoding="utf-8", errors="replace") as f:
            sep = "|" if "|" in f.readline() else ","
        keep, parts = ["GEO_ID", *columns], []
        for chunk in pd.read_csv(tmp.name, sep=sep, dtype=str, chunksize=200_000):
            missing = [c for c in keep if c not in chunk.columns]
            if missing:
                raise SystemExit(f"{table}: expected columns {missing} not in file ({list(chunk.columns)[:10]}...)")
            parts.append(chunk.loc[chunk["GEO_ID"].str.startswith(PREFIXES), keep])
    df = pd.concat(parts, ignore_index=True)
    for c in columns:
        # Census annotation codes (e.g. -666666666 = no estimate) are negative
        df[c] = pd.to_numeric(df[c], errors="coerce").where(lambda s: s >= 0)
    print(f"  {len(df):,} Bay Area block groups")
    return df


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # population (unchanged output file)
    pop = read_bay_area("b01003", ["B01003_E001", "B01003_M001"])
    pop.to_csv(OUT_DIR / "acs2024_b01003_bayarea_blockgroups.csv", index=False)
    print(f"  {pop['B01003_E001'].sum():,.0f} people")
    if not 4800 <= len(pop) <= 5600:
        print("  WARNING: expected roughly 5,200 Bay Area block groups; check the file.")

    out = pd.DataFrame({"GEOID": pop["GEO_ID"].str.split("US").str[1]})
    for g, (table, count_cols, universe_col) in GROUPS.items():
        df = read_bay_area(table, [*count_cols, universe_col] if universe_col not in count_cols else count_cols)
        df["GEOID"] = df["GEO_ID"].str.split("US").str[1]
        df[f"{g}_count"] = df[count_cols].sum(axis=1, min_count=len(count_cols))
        df[f"{g}_universe"] = df[universe_col]
        df[f"share_{g}"] = df[f"{g}_count"] / df[f"{g}_universe"].where(df[f"{g}_universe"] > 0)
        s = df[f"share_{g}"].dropna()
        if s.min() < 0 or s.max() > 1.0001:
            raise SystemExit(f"{g}: shares outside 0-1 ({s.min():.3f} to {s.max():.3f}); the column mapping is wrong.")
        w = df[f"{g}_universe"].fillna(0)
        print(f"  {g}: {df[f'{g}_count'].sum():,.0f} of {w.sum():,.0f} "
              f"({df[f'{g}_count'].sum() / w.sum():.1%} Bay-wide), {df[f'share_{g}'].isna().sum()} block groups with no share")
        out = out.merge(df[["GEOID", f"{g}_count", f"{g}_universe", f"share_{g}"]], on="GEOID", how="left")

    out.to_csv(OUT_DIR / "acs2024_groups_bayarea_blockgroups.csv", index=False)
    print(f"Wrote {OUT_DIR / 'acs2024_groups_bayarea_blockgroups.csv'} ({len(out):,} rows)")


if __name__ == "__main__":
    main()
