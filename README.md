# When Flooded Roads Become Barriers to Emergency Access

CYPLAN 101 Fall 2026 final project | **Group 15** | **Track B** | Enzo Chen, Matthew Chang, Bo Wang, Serena Xiao

Source code is in `scripts/` (run everything with `python main.py`).

[GitHub Pages website](https://bowaatcal.github.io/cp101_final_project/)

Bay Area flood maps show where water may reach, but not where flooded roads
may cut off emergency access. This project measures both:

> How does a 2.5-foot King Tide and El Niño flood scenario change direct flood
> exposure and road-based access to hospitals and fire stations across the San
> Francisco Bay Area, compared with a 1.5-foot baseline?

Three supporting questions:

1. Who and where is directly affected?
2. How does road flooding change emergency access?
3. Are vulnerable groups affected more than others?

Results are summarized by SFEI's 30 **Operational Landscape Units (OLUs)**,
which divide the Bay shoreline into connected shoreline systems.

## Scenarios

All water levels are in feet above **MHHW** (mean higher high water: the
average height of each day's higher high tide), the unit NOAA's sea level rise
layers are labeled in.

| Level | What it represents | How it was picked |
|---|---|---|
| 0 ft | An ordinary day's high tide | NOAA's lowest layer; shown on the web map for reference |
| **1.5 ft (baseline)** | This winter's highest **King Tide**, without El Niño | Highest predicted high tide for Nov 2026 - Mar 2027 is 1.392 ft at San Francisco (Dec 24, 2026); the nearest NOAA layer is 1.5 ft |
| **2.5 ft (El Niño)** | The same King Tide **+ 1 ft** for El Niño | 1.392 + 1.0 = 2.392 ft; the nearest NOAA layer is 2.5 ft |

**Where the tide predictions come from:** NOAA's official astronomical tide
predictions from CO-OPS (Tides & Currents, https://tidesandcurrents.noaa.gov),
downloaded through its data API by `scripts/fetch_2026_27_predictions.py` for
four stations: San Francisco (9414290), Alameda (9414750), Richmond (9414863)
and Redwood City (9414523). They are high/low tides from the moon and sun's
cycle only, with no weather, storm surge or El Niño, which is why El Niño is
added separately. All four stations peak on Dec 24 (1.33-1.41 ft); San
Francisco is used as the Bay-wide reference.

The 1.5 ft baseline is **not** the normal daily rise of the tide: it is a
King Tide, about 1.4 ft above an ordinary day's high tide. The +1 ft El Niño
increment follows MTC reviewer feedback. Our historical check
(`run_historical_analysis.py`) found past strong El Niño winters raised
winter high water by 0.27-0.69 ft (95th percentile) and up to 1.29 ft at the
single highest hour (1982-83), so 2.5 ft is best read as an upper-end
scenario.

## Key results

**Direct exposure (2.5 ft)** -- `outputs/exposure_by_olu_2_5ft.csv`

- 111,673 acres flooded, **79,344 people** in the flood zone, 321 road miles
  flooded. Exposed people in each vulnerable group (groups overlap, so don't
  add them): 65+ 12,072 | no vehicle 4,211 | below 150% poverty 11,985 |
  limited English 8,747.
- **San Rafael** has the most people exposed: about **13,200**, or 47.4% of
  the OLU's population. Next: Belmont-Redwood 9,633, Napa-Sonoma 8,821,
  Stevens 7,502, Alameda Creek 7,044.
- No hospital emergency department is in either flood zone. 5 fire stations
  are inside the 2.5 ft zone (2 already at 1.5 ft); see `docs/facilities.md`.
  The web map counts 4, because it only counts flooding inside the OLUs.

**Emergency access (1.5 ft → 2.5 ft)** -- `outputs/access_by_olu_1p5_2p5ft_fire4min.csv`

- Study area: 948,733 people living within half a mile of the 2.5 ft flood
  zone.
- **61,154 people lose fire-station access** within the 4-minute benchmark
  (65+ 9,824 | no vehicle 2,809 | below 150% poverty 8,361 | limited
  English 6,453). **49,624** of them are newly left with **no modeled road
  route** at all.
- **28,099** (46%) of the 61,154 live **outside** the mapped flood zone.
- **Santa Clara Valley** is the clearest case of indirect risk: 7,252 people
  lose fire-station access, and 5,709 of them live outside the flood extent.
  San Rafael still has the most people losing access overall (18,747).
- At 2.5 ft, 51,856 people have no route to any fire station, including
  about 2,200 who had none at 1.5 ft either. The 90th-percentile added drive
  to a hospital is under 1 minute (0.74), but 64,098 people have no route to
  a hospital at all.

## Interactive maps

Two standalone HTML maps in `outputs/maps/` (open in a browser; they need an
internet connection for the basemap and Leaflet):

- `flood_explorer.html` (Map 1, `scripts/make_flood_explorer.py`): a slider
  raises the water from base high tide (0 ft) through the King Tide
  (1.5 ft) to King Tide + El Niño (2.5 ft), with residents in the flood zone
  colored by any of the four groups, flooded roads, OLU totals, and flooded
  facilities.
- `access_map.html` (Map 2, `scripts/make_access_map.py`): each home block
  near the flood, colored by drive time to the nearest fire station or
  hospital, switching between 1.5 ft and 2.5 ft.

## Setup

Due to the `fiona` package that's required for geopandas, the Python version
is currently limited to 3.12. If your version is higher, first run
`py install 3.12`.

Then (for Bash),
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

If using PowerShell, use `.venv\Scripts\Activate.ps1` instead of `source`:
```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Data you need before running

Two inputs are too large for GitHub. **In the submission ZIP they're already in place**; if you cloned the repo, get them first:

1. **NOAA sea level rise polygons (624 MB):** https://coast.noaa.gov/slrdata/Sea_Level_Rise_Vectors/index.html -> CA -> CA_SFBay_slr_data_dist.zip -> Unzip and save as `data/CA_SFBay_slr_final_dist.gpkg`.
2. **OpenStreetMap road network:** put our copy at `data/raw/osm/drive_network.graphml` (in the ZIP). Without it, `main.py` re-downloads it (about 30 min), and OSM edits can shift results slightly.

## Running the pipeline

From the repo root with the venv active, run the whole pipeline with one
command:

```bash
python main.py
```

`main.py` runs the steps below in this order and stops at the first error.
Download steps are skipped when their output is already saved in `data/`.
To run a single step by hand, use the same command shown here:

```bash
# 1. Clean the base layers (OLUs, SVI tracts, roads)
python data_processing.py

# 2. Population and the four vulnerable groups (ACS 2020-24)
python scripts/fetch_acs_blockgroups.py              # main.py skips this if saved
python scripts/prep_block_groups.py

# 3. Tides and the flood scenario
python scripts/fetch_tide_levels.py                  # main.py skips this if saved
python scripts/fetch_2026_27_predictions.py          # main.py skips this if saved
python scripts/calc_scenario_water_level.py

# 4. Direct exposure
python scripts/exposure_by_olu.py                    # 2.5 ft (El Niño scenario)
python scripts/exposure_by_olu.py --scenario-ft 1.5  # 1.5 ft (King Tide baseline)
python scripts/make_exposure_map.py

# 5. Emergency access
python scripts/fetch_facilities.py --offline         # uses the saved HCAI + OSM files; drop --offline to re-download
python scripts/fetch_osm_inputs.py                   # OSM drive network, needs internet; main.py skips this if saved
python scripts/prep_blocks.py                        # 2020 blocks as points; downloads them only if missing
python scripts/test_access_routing.py                # routing checks on small fake networks
python scripts/access_routing.py                     # 1.5 vs 2.5 ft; --fire-benchmark-min 8 for the sensitivity run

# 6. Access charts and interactive maps
python scripts/make_access_charts.py
python scripts/make_flood_explorer.py
python scripts/make_access_map.py

# 7. Historical El Niño check
python scripts/run_historical_analysis.py
python scripts/visualize_historical_analysis.py
```

Re-running a tide download by hand (`fetch_tide_levels.py`,
`fetch_2026_27_predictions.py`) overwrites the saved files with whatever the
NOAA APIs return today.

### Building the website

The site is built with MyST from the notebooks in `website/`; `myst.yml` in
the repo root sets the page order. It needs Node.js 22+. From the repo root
(not `website/`):

```bash
npm install -g mystmd   # once
myst build --html       # builds the site into _build/html
myst start              # or: preview it locally in a browser
```

Pushing to `main` builds and deploys the site automatically
(`.github/workflows/deploy.yml`).

## Scripts

**Base layers**

- `data_processing.py` -- all base-layer cleaning in one file: OLU polygons
  from the SFEI Adaptation Atlas `.mpk`, SVI tracts clipped to the 9
  counties, and the 9 county TIGER road files merged. Everything is reprojected to EPSG:26910.
- `fetch_acs_blockgroups.py` -- downloads ACS 2020-24 5-year block-group
  tables: B01003 (population), B01001 (65+), B25044 (no vehicle), C17002
  (below 150% poverty), C16002 (limited-English households). No API key.
- `prep_block_groups.py` -- joins those counts to the 2020 block-group
  shapes and computes each group's share. Writes
  `data/processed/block_groups_bayarea.gpkg`.

**Tides and scenario**

- `fetch_tide_levels.py` -- hourly water levels at 4 NOAA stations (San
  Francisco, Alameda, Richmond, Redwood City) for 4 candidate winters, plus
  the RONI El Niño index, converted to NAVD88 per station.
- `fetch_2026_27_predictions.py` -- predicted high/low tides for Nov 2026 -
  Mar 2027 at the same stations.
- `calc_scenario_water_level.py` -- highest predicted King Tide + 1 ft, and
  the nearest NOAA layer (2.5 ft).

**Direct exposure**

- `exposure_by_olu.py` -- overlays the NOAA ocean-connected flood layer on
  population and roads and totals everything by OLU: acres flooded, people
  exposed, exposed people in each of the four groups, road miles (all and
  primary/secondary). Population is **area-weighted**: each block group's
  people are spread evenly over its area.
- `make_exposure_map.py` -- the exposure map (`outputs/exposure_map_2_5ft.png`)
  and the top-12 OLU bar chart (`outputs/exposure_top_olus_2_5ft.png`).

**Emergency access**

- `fetch_facilities.py` -- hospitals with a licensed emergency department
  (California HCAI listing) and fire stations (OpenStreetMap) for the 9
  counties plus a 10-mile margin, each flagged for whether it is inside the
  1.5 ft / 2.5 ft flood. See `docs/facilities.md`.
- `fetch_osm_inputs.py` -- the OpenStreetMap drivable road network with
  free-flow travel times.
- `prep_blocks.py` -- 2020 census blocks as population points, scaled so
  each block group matches its ACS 2020-24 total and group shares.
- `access_routing.py` -- removes flooded roads (at least half the segment's
  length in the flood; bridges and tunnels kept) and flooded facilities in
  each scenario, then finds the drive time from every block to the nearest
  working fire station and hospital. Fire-station access is judged against
  the 4-minute NFPA 1710 travel benchmark: "losing access" means a block was
  within 4 minutes at 1.5 ft and is beyond it, or has no route, at 2.5 ft.
- `test_access_routing.py` -- diagnostic for the routing step.

**Maps, charts and historical check**

- `make_flood_explorer.py`, `make_access_map.py` -- the two interactive
  maps (assets in `scripts/map_assets/`).
- `make_access_charts.py` -- two static charts of who loses fire-station
  access, built from the access outputs (no GIS re-run).
- `run_historical_analysis.py` -- compares each strong El Niño winter
  (1982-83, 1997-98, 2015-16) with the nearest preceding ENSO-neutral winter
  at the same station. The neutral-winter tide data are saved in
  `data/raw/tide_levels/`, so it runs offline.
- `visualize_historical_analysis.py` -- the El Niño bar chart
  (`el_nino_anomalies.png`).

## Where the data comes from

| File in `data/` | Source | How to get it |
|---|---|---|
| `CA_SFBay_slr_final_dist.gpkg` (gitignored) | NOAA OCM Sea Level Rise inundation vectors, San Francisco Bay | Manual download from https://coast.noaa.gov/slrdata/Sea_Level_Rise_Vectors/index.html -> CA -> CA_SFBay_slr_data_dist.zip, then unzip; metadata in `data/NOAA_OCM_SLR_Data_README.txt` |
| `Adaptation_Atlas_Data_SFEI_v3_2021.mpk` | SFEI Adaptation Atlas (OLUs) | Committed; from http://www.sfei.org/data/adaptation-atlas-data |
| `raw/census/` | TIGER 2022 block groups (2020 boundaries), ACS 2020-24 block-group tables, 2020 census blocks | Block groups downloaded by `prep_block_groups.py`; ACS created by `fetch_acs_blockgroups.py`; blocks downloaded by `prep_blocks.py` |
| `Roads/tl_2025_<county>_roads.zip` | Census TIGER/Line 2025 roads, 9 counties | Committed; from https://www2.census.gov/geo/tiger/TIGER2025/ROADS/ |
| `raw/osm/` (gitignored) | OpenStreetMap drivable road network | In the submission ZIP (the exact network we used); `fetch_osm_inputs.py` re-downloads it |
| `raw/facilities/` | California HCAI Licensed Healthcare Facility Listing; OpenStreetMap fire stations | Downloaded by `fetch_facilities.py` |
| `raw/tide_levels/`, `raw/RONI.ascii.txt` | NOAA CO-OPS Tides & Currents API (observed water levels, 2026–27 tide predictions, station datums), NOAA CPC (RONI) | Downloaded by `fetch_tide_levels.py` (observations, datums, RONI) and `fetch_2026_27_predictions.py` (2026–27 tide predictions) |
| `SVI2022_CALIFORNIA_tract.gdb` | CDC/ATSDR Social Vulnerability Index 2022 | Committed. Only a fallback now (if the block-group file is missing) and the map's county outline; the four groups come from ACS |

All processed layers are in **EPSG:26910** (UTM Zone 10N, meters). Water
levels are compared in MHHW, and converted to **NAVD88** per station where
tide data meet elevation data.

### Large files (not on GitHub)

| File | Size | How you get it |
|---|---|---|
| `data/CA_SFBay_slr_final_dist.gpkg` | 624 MB | In the submission ZIP, or download it (see "Data you need before running") |
| `data/raw/osm/drive_network.graphml` | ~150 MB | In the submission ZIP (the exact network we used); `fetch_osm_inputs.py` re-downloads it, but OSM edits can shift results slightly |
| `data/raw/census/tl_2020_06_tabblock20.zip` | ~100 MB | Downloaded by `prep_blocks.py` |
| `data/raw/census/tl_2022_06_bg.zip` | 53 MB | Downloaded by `prep_block_groups.py` |
| `data/processed/roads_bayarea.gpkg` | 78 MB | Rebuilt by `data_processing.py` from the committed road files |

## Data cleaning

Every step that removes, filters or fixes rows, with the counts from a full
run. The scripts print these counts when they run.

| Step | Script | What was done | Rows before → after | Rows affected |
|---|---|---|---|---|
| OLUs | `data_processing.py` | Kept only the `Primary` component (dropped `Submerged` and `Contributing watershed`) | 89 → 30 | 59 removed |
| SVI tracts | `data_processing.py` | Kept the 9 Bay Area counties (by `STCNTY` FIPS) | 9,109 → 1,765 | 7,344 removed |
| Block groups | `prep_block_groups.py` | Kept the 9 Bay Area counties (by `COUNTYFP`) | 25,607 → 5,187 | 20,420 removed |
| Block-group population | `prep_block_groups.py` | Joined ACS population to block-group shapes | 5,187 | 0 unmatched in either direction |
| Block-group vulnerable groups | `fetch_acs_blockgroups.py`, `prep_block_groups.py` | Each ACS count divided by its table's universe to get a share; Census negative codes = no estimate; shares outside 0-1 stop the script; empty share (universe 0) counted as 0 | 5,187 | 24 block groups with a missing share |
| Roads | `data_processing.py` | Merged 9 county files, reprojected; nothing removed | 151,426 → 151,426 | 0 |
| NOAA flood polygons (2.5 ft) | `exposure_by_olu.py` | Repaired invalid geometries, dropped non-polygon pieces | 1,523 → 1,523 | 0 |
| Hospitals | `fetch_facilities.py` | Open general acute care hospitals with an emergency department, inside the study area | 10,860 → 71 | 69 used for routing (2 standby EDs excluded) |
| Fire stations | `fetch_facilities.py` | OSM points within 75 m merged; inside the study area | see `docs/facilities.md` | 578 kept |
| Tide observations | `fetch_tide_levels.py` | Dropped hours with a blank water level | 48,744 → 48,744 | 0 blank hours |
| Tide observations | `fetch_tide_levels.py` | Station-winters NOAA has no data for | 16 → 14 | 2 missing (Richmond and Redwood City 1982-83) |
| Tide predictions | `fetch_2026_27_predictions.py` | Dropped blank predictions | 2,332 → 2,332 | 0 |
| Neutral-winter tides | `run_historical_analysis.py` | Dropped blank hours; skipped station pairs with no data | Alameda 1996-97: 3,623 → 3,456 | 167 blank hours; 3 station comparisons skipped |
| All layers | all scripts | Reprojected to EPSG:26910; water levels converted MHHW → NAVD88 per station | — | values changed, no rows removed |

Known gap kept as-is: San Francisco 2023-24 has only 1,464 hourly
observations (Nov-Dec 2023), versus about 3,648 for a full winter, because
NOAA has no verified data after Dec 31, 2023.

## Outputs

| File | What it is |
|---|---|
| `outputs/exposure_by_olu_2_5ft.csv` / `.gpkg` | Direct exposure by OLU at 2.5 ft (the `.gpkg` adds OLU polygons) |
| `outputs/exposure_by_olu_1_5ft.csv` / `.gpkg` | Direct exposure by OLU at 1.5 ft (King Tide baseline) |
| `outputs/exposure_map_2_5ft.png` | Map of people exposed by OLU (Suisun and Carquinez hatched: no NOAA SF Bay coverage) |
| `outputs/exposure_top_olus_2_5ft.png` | The 12 OLUs with the most people exposed, with each vulnerable group beside the total, and flooded road miles |
| `outputs/access_by_olu_1p5_2p5ft_fire4min.csv` | Emergency access by OLU, plus an "ALL STUDY AREA" total row |
| `outputs/access_blocks_1p5_2p5ft_fire4min.csv` / `.gpkg` | One row per census block: drive times at 1.5 and 2.5 ft and the access category. Quote OLU totals, not single blocks |
| `outputs/access_loss_by_olu_1p5_2p5ft_fire4min.png` | People losing fire-station access in each OLU, split into no route and living inside the flood zone, no route but living outside it, and still reachable but over 4 minutes |
| `outputs/access_groups_inside_outside_1p5_2p5ft_fire4min.png` | Share of each vulnerable group among people losing access, inside vs. outside the flood zone, against the study-area share (supporting question 3) |
| `outputs/check_isolated_blocks.csv` | The largest blocks with no route, with map links, for spot-checking the routing |
| `outputs/facilities_summary.csv` | Hospitals and fire stations by county and flood flag |
| `outputs/historical_analysis/el_nino_anomalies.png` | High-water increase (95th percentile and maximum) in three past El Niño winters vs. the nearest neutral winter, against the +1 ft assumption |
| `outputs/historical_analysis/*.csv` | The numbers behind that chart, by event and by station, plus the monthly maximum predicted tide for Nov 2026 - Mar 2027 |

## Limitations

- **Population placement.** Exposure spreads each block group's people
  evenly over its area, which overcounts where block groups include marsh or
  industrial land. Access uses census-block points. The two methods count
  "inside the flood zone" differently, so their totals don't match exactly.
  SFEI's building-level dasymetric population was considered but not used.
- **Flood model.** NOAA's layers are a static "bathtub" model: no waves,
  rainfall, creek flooding or levee failure, and no flood depth. NOAA's SF
  Bay file does not cover Suisun and Carquinez, so those OLUs read zero
  because of missing data, not because they are dry.
- **Routing.** Free-flow drive times, with no traffic, dispatch availability
  or real-time road conditions; a flooded road is closed at any depth. The
  4-minute benchmark is a consistent way to flag meaningful change, not a
  prediction of actual response times. Access numbers can shift slightly if
  the OpenStreetMap road network is re-downloaded, because OSM is edited
  continually. The saved results use the network downloaded in 2026, and the
  submission ZIP includes the network used here.
- **El Niño increment.** The +1 ft is above what most past El Niño winters
  measured (see Scenarios), so the 2.5 ft results are an upper-end case.
- **Vulnerable groups** overlap and carry large ACS margins of error at
  block-group level. No vehicle and limited English are household shares
  applied to people, an approximation.

## `docs/`

- `facilities.md` -- how hospitals and fire stations were selected, and
  which are flooded.
- `datum_handling.md` -- how MHHW and NAVD88 water levels are converted per station.
- `scenario_water_level.md` -- how the 1.5 ft and 2.5 ft levels were picked.

The two interactive maps are in `outputs/maps/` (see Interactive maps above).
