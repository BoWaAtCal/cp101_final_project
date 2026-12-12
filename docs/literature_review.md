# When Flooded Roads Become Barriers to Emergency Access

### Introduction, literature review, and map of data and methods

CYPLAN 101 final project · Enzo Chen, Matthew Chang, Bo Wang, Serena Xiao

## Introduction

Flood maps for San Francisco Bay usually answer one question: where will the
water go? They seldom ask what happens to the people who live beside the
water but not under it. When a shoreline road floods, a home that stays dry
can still lose the route its fire engine or ambulance would take. This project
measures both effects for a near-term hazard that the region faces this
winter: the highest astronomical King Tides of 2026–27 arriving during a
strong El Niño.

The timing makes the question practical. NOAA's Climate Prediction Center
issued an El Niño Advisory in 2026, and its 12 November 2026 discussion
expected a strong-to-very strong event through January–March 2027. During
El Niño, sea level along the U.S. West Coast rises for months at a time, so
the season's highest predicted tides start from a higher base. Our tide
predictions put the season's highest King Tide at 1.39 ft above mean higher
high water (MHHW) at San Francisco on 24 December 2026. Adding a 1 ft El Niño
increment gives about 2.4 ft, which we map with NOAA's 2.5 ft inundation
layer. The 1.5 ft layer serves as the King Tide-only baseline.

> **Research question.** How does a 2.5 ft King Tide and El Niño scenario
> change direct flood exposure and road-based access to hospitals and fire
> stations across the San Francisco Bay Area, compared with a 1.5 ft
> baseline?
>
> 1. Which shoreline areas have the greatest direct exposure?
> 2. Which communities lose viable routes to emergency services?
> 3. How many affected residents live outside the mapped flood zone?

Results are reported by SFEI's 30 Operational Landscape Units (OLUs), the
shoreline units that the region's adaptation planning already uses. The
project's main finding is that the access effect reaches well past the
flood line. At 2.5 ft, about 79,300 people live inside the flood zone, but
about 61,200 people lose fire-station access within the 4-minute benchmark,
and about 16,900 of those newly cut off from any road route live outside the
mapped flood extent.

## Literature review

### The hazard: El Niño on top of King Tides

**El Niño raises water levels in San Francisco Bay, but by an amount that
varies widely from one event to the next.** The best-documented case is
1997–98. At San Francisco, the monthly mean water level in February 1998 was
about 1.1 ft above the normal February value, and a record 3.2 ft storm surge
struck on 2 February ([Flick 1998](https://escholarship.org/uc/item/6w2284ns)).
The 1982–83 winter produced the highest total water level of the two, 9.0 ft
above MLLW on 27 January 1983, when a large tide coincided with about 2 ft of
surge (same source). A long-record analysis of Fort Point attributes these
winter anomalies to coastally trapped waves from the equatorial Pacific
together with local wind forcing
([Ryan and Noble 2002](https://doi.org/10.1016/S0079-6611%2802%2900047-2)
(not read in full)), and a West Coast-wide analysis of tide gauges and
satellite altimetry finds the clearest El Niño sea-level signal of any U.S.
coast on the Pacific side
([Hamlington et al. 2015](https://doi.org/10.1002/2014jc010602) (not read in
full)).

The 2015–16 event shows how much the increment can vary. By wave energy and
ocean temperature it ranked among the strongest winters in 145 years, yet the
winter-average water-level anomaly across six West Coast gauges was only
about +11 cm, well below 1997–98, and California anomalies resembled those of
an ordinary winter ([Barnard et al. 2017](https://doi.org/10.1038/ncomms14365)).
Our own comparison of each strong El Niño winter with the nearest neutral
winter at the same Bay gauges reproduces this pattern: the 95th-percentile
increase in winter high water was 0.69 ft in 1982–83, 0.62 ft in 1997–98 and
0.27 ft in 2015–16, and only the single highest hour of 1982–83 (1.29 ft)
exceeded 1 ft. The +1 ft increment that our MTC reviewer recommended is
therefore within the historical range but at its upper end, so the 2.5 ft
scenario is best read as a plausible worst case for this winter, not an
expected one.

NOAA's high tide flooding work explains why the combination matters even when
the increment is modest. El Niño lifts regional sea level and so raises every
spring tide during the cool season, which is when King Tides occur, and
NOAA's 2026–27 Annual High Tide Flooding Outlook predicts record numbers of
flood days nationally with the Pacific coast among the regions most affected
by El Niño. Minor flooding of this kind rarely threatens lives directly, but
it is defined by its disruption of roads, drainage and routine services
([Moftakhari et al. 2018](https://doi.org/10.1029/2018WR022828) (not read in full)), which is
the disruption this project measures.

### Mapping the flood: static layers and their limits

**A static, hydrologically connected "bathtub" layer is the standard
screening tool, and its main weakness is that it leaves out the dynamic
processes that make real flood days worse.** NOAA's Sea Level Rise Viewer
maps each water level as a flat surface over a high-resolution elevation
model, keeps only areas connected to the ocean, and publishes the result in
half-foot steps above MHHW. Its tidal surface is expressed in NAVD88, which is
why the project converts each tide gauge to NAVD88 with that station's own
datum offset (`docs/datum_handling.md`). The USGS Coastal Storm Modeling
System shows what such layers omit: adding storm-driven water levels and
coastal change to static sea-level rise raised California's exposed
population about threefold, and up to sevenfold at small amounts of rise,
with the Bay Area carrying about two-thirds of the state's projected
socioeconomic impact
([Barnard et al. 2019](https://doi.org/10.1038/s41598-019-40742-z)). For a
King Tide with no storm, the static layer is a reasonable first
approximation, but a winter storm during the King Tide window would flood
more than our maps show. In the other direction, the layer does not model
levee failure or flood depth, and it can include low areas that local
drainage or small barriers protect.

### Who is exposed, and how to count them

**Social vulnerability research identifies older adults, households without
a car, people in poverty and people with limited English as the groups least
able to prepare for, evacuate from or recover from a flood.** The
foundational county-level Social Vulnerability Index found that personal
wealth and age were the two largest of eleven factors explaining differences
in vulnerability among U.S. counties
([Cutter et al. 2003](https://doi.org/10.1111/1540-6237.8402002)). The CDC's
tract-level SVI builds directly on that work and includes all four of our
groups: residents aged 65 and over, households with no vehicle, people below
poverty, and people who speak English less than well. Its authors justify
each with Hurricane Katrina: most of the dead were elderly, residents without
cars could not evacuate when no transit was provided, poor households lacked
the savings and insurance to recover, and limited-English residents received
fewer usable warnings
([Flanagan et al. 2011](https://doi.org/10.2202/1547-7355.1792)). BCDC's
Adapting to Rising Tides program uses ACS block-group indicators of this kind
to flag socially vulnerable communities around the Bay, which supports our
choice of block groups and of these four groups over the tract-level SVI
score.

Two measurement problems follow. First, ACS estimates for small areas carry
large margins of error, which are on average about 75% larger at tract level
than the 2000 long form they replaced
([Spielman et al. 2014](https://doi.org/10.1016/j.apgeog.2013.11.002) (not
read in full)); block-group counts of small groups such as no-vehicle
households are less precise still. Second, placing people within a block
group matters. In New York City, plain areal weighting, which spreads people
evenly over each census unit as our exposure step does, counted 37% fewer
people in the flood zone than a dasymetric method built from tax lots, and
undercounted Black residents by 58%
([Maantay and Maroko 2009](https://doi.org/10.1016/j.apgeog.2008.08.002)).
Dasymetric mapping, which moves population onto the land where people
actually live, is the standard remedy
([Mennis 2003](https://doi.org/10.1111/0033-0124.10042) (not read in full)).
Our access step partly addresses this by placing people at census-block
points scaled to ACS totals, but the exposure step still uses areal
weighting, so its OLU totals may be biased in either direction where block
groups mix marsh, industry and housing.

### Indirect exposure: when the road floods first

**A growing body of work shows that flooded roads cut people off from
services earlier and over a wider area than direct inundation suggests.**
For the Bay Area, coupling ART flood maps with a regional traffic model
showed that commute delays spread far inland while impassable trips stayed
near the shoreline, and that Marin had the largest delays and the most
flooded road capacity
([Kasmalkar et al. 2020](https://doi.org/10.1126/sciadv.aba2423)). At the
national scale, counting people whose roads to essential services flood at
MHHW raises the number at risk by roughly 30–90% over inundation alone, and
isolation can arrive decades before homes flood
([Logan et al. 2023](https://doi.org/10.1038/s41558-023-01642-3) (not read
in full)). A companion analysis that defines isolation as a census block
with no dry road route to any fire station or primary school found higher
isolation risk in tracts with older residents and more renters, and noted
disproportionate risk for Black and Hispanic residents in parts of
California ([Best et al. 2023](https://doi.org/10.1038/s41467-023-43835-6)).

Emergency-access studies supply the methods we adapt. In Leicester, removing
roads flooded 25 cm or deeper from the network and routing at speed limits
cut the share of the city within the 8-minute ambulance target from 88.9% to
39.8% in a 1-in-100-year surface-water flood
([Green et al. 2017](https://doi.org/10.5194/nhess-17-1-2017)), and a York
study found care homes and sheltered housing pushed beyond the 8-minute
target ([Coles et al. 2017](https://doi.org/10.1016/j.jhydrol.2016.12.013)
(not read in full)). In Lower Manhattan, closing streets under more than
50 cm of water reduced the area FDNY and NYPD could reach in 8 minutes from
about 99% to about 83% in a present-day 100-year flood, with sea-level rise
shrinking it further ([Yin et al. 2017](https://doi.org/10.1016/j.jhydrol.2017.10.067)).
Later work in Shanghai extended the approach to vulnerable populations and
facilities ([Yin et al. 2020](https://doi.org/10.1177/2399808320971304) (not
read in full)). All of these studies use extreme storm or rainfall floods in a
single city, and all model free-flow or speed-limit travel, which their
authors describe as a best case.

### The gap this project fills

These literatures have not yet been joined for the Bay Area. The Bay studies
of road flooding measure commuter delay rather than emergency response; the
emergency-access studies model rare storm floods in single cities; and the
national isolation studies use long-term sea-level rise with fixed
destinations such as schools. This project applies the emergency-access
method to a hazard that is near, seasonal and forecast: this winter's King
Tides during a strong El Niño. It does so region-wide, separates the El Niño
increment from the King Tide baseline (2.5 ft minus 1.5 ft), and reports who
loses access, inside and outside the flood line, by OLU and by vulnerable
group.

## Assumptions and the evidence behind them

| Assumption | What we did | Evidence | How it could bias results |
|---|---|---|---|
| El Niño adds about 1 ft | 1.392 ft King Tide + 1.0 ft = 2.39 ft → NOAA 2.5 ft layer | MTC reviewer guidance; Flick 1998 (Feb 1998 monthly mean ~1.1 ft above normal); our gauge comparison (0.27–0.69 ft at the 95th percentile); Barnard et al. 2017 (2015–16 only ~11 cm) | Upper-end scenario: overstates a typical El Niño winter |
| King Tide baseline | Highest predicted 2026–27 tide (NOAA CO-OPS, 4 stations) → 1.5 ft layer | NOAA astronomical predictions; all four stations peak 24 Dec 2026 (1.33–1.41 ft) | Rounding up 0.11 ft to the 1.5 ft layer slightly enlarges the baseline |
| Datums | Tide gauges converted MHHW → NAVD88 per station (5.90–7.02 ft offsets) | NOAA OCM metadata (tidal surface in NAVD88); CO-OPS datums API | Station offsets differ by >1 ft, so one Bay-wide offset would have added error |
| Static, ocean-connected flood extent | NOAA OCM SLR polygons, no depth | Standard NOAA viewer method; Barnard et al. 2019 on what static maps omit | Misses storm surge, waves, rain and creek flooding: likely understates a stormy King Tide |
| Population placement | Exposure: area-weighted block groups. Access: 2020 census blocks scaled to ACS | Maantay and Maroko 2009 (areal weighting −37% in NYC); Mennis 2003 | Exposure counts can be off where block groups include marsh or industry |
| Vulnerable groups | 65+, no vehicle, below 150% poverty, limited English (ACS 2020–24 block groups) | Cutter et al. 2003; Flanagan et al. 2011; BCDC ART indicators | Large ACS margins of error (Spielman et al. 2014); household shares applied to people |
| Road closure | Segment closed if ≥ half its length is in the flood, at any depth; bridges and tunnels kept | Green et al. 2017 (25 cm); Yin et al. 2017 (50 cm); Kasmalkar et al. 2020 (3 in, >17% of length, elevated roads corrected) | No depth data, so shallow water closes roads that trucks could cross; sensitivity runs with other length rules gave nearly the same totals |
| Travel time | Free-flow drive times on the OSM network (OSMnx) | Boeing 2017; Green et al. 2017 and Yin et al. 2017 call free-flow a best case | Understates delays: no congestion, detours or dispatch time |
| Fire benchmark | Losing access = within 4 min at 1.5 ft, beyond 4 min or no route at 2.5 ft | NFPA 1710: first engine within 240 s travel time on 90% of incidents | A flag for meaningful change, not a prediction of real response times |
| Facilities | Hospitals with a licensed ED (HCAI); fire stations from OSM | State licensing record; OSM is the most complete open fire-station layer | Federal (VA, military) hospitals absent; OSM may miss or duplicate stations |
| Spatial unit | 30 SFEI Operational Landscape Units | SFEI and SPUR 2019 Shoreline Adaptation Atlas | Suisun and Carquinez read zero because NOAA's SF Bay file does not cover them |

## Map of data and methods

```mermaid
flowchart LR
  subgraph H[Hazard]
    T[NOAA CO-OPS tide predictions\n2026-27, 4 stations] --> S[calc_scenario_water_level\n1.39 ft King Tide + 1 ft]
    O[NOAA CO-OPS observed water levels\n+ NOAA CPC RONI] --> HA[run_historical_analysis\nEl Nino vs neutral winters]
    HA -. checks the +1 ft .-> S
    S --> F[NOAA OCM SLR polygons\n1.5 ft and 2.5 ft]
  end
  subgraph P[People]
    A[ACS 2020-24 block groups\nB01003 B01001 B25044 C17002 C16002] --> BG[prep_block_groups]
    TB[TIGER 2020 block groups] --> BG
    CB[2020 census blocks] --> BP[prep_blocks\npoints scaled to ACS]
    A --> BP
  end
  subgraph N[Network and places]
    OLU[SFEI OLUs] 
    R[TIGER 2025 roads]
    OSM[OSM drive network\nOSMnx] 
    HC[HCAI hospitals with ED]
    FS[OSM fire stations]
  end
  F --> E[exposure_by_olu\narea-weighted overlay]
  BG --> E
  R --> E
  OLU --> E
  F --> AR[access_routing\nremove flooded roads and facilities\nnearest fire station and hospital]
  BP --> AR
  OSM --> AR
  HC --> AR
  FS --> AR
  OLU --> AR
  E --> X[Exposure by OLU\nCSV, GPKG, map]
  AR --> Y[Access by OLU and block\nCSV, GPKG, charts]
  X --> M[Interactive maps\nflood_explorer, access_map]
  Y --> M
```

| Step | Inputs | Script | Output |
|---|---|---|---|
| 1. Base layers | SFEI Adaptation Atlas (.mpk), TIGER 2025 roads, CDC SVI 2022 (outline only) | `data_processing.py` | OLU polygons, merged roads, EPSG:26910 |
| 2. People | ACS 2020–24 tables B01003, B01001, B25044, C17002, C16002; TIGER block groups; 2020 blocks | `fetch_acs_blockgroups.py`, `prep_block_groups.py`, `prep_blocks.py` | Block groups with four group shares; block population points |
| 3. Scenario | NOAA CO-OPS predictions and datums | `fetch_2026_27_predictions.py`, `calc_scenario_water_level.py` | 1.5 ft baseline, 2.5 ft El Niño scenario |
| 4. Historical check | NOAA CO-OPS observations, NOAA CPC RONI | `fetch_tide_levels.py`, `run_historical_analysis.py` | El Niño minus neutral anomalies (1982–83, 1997–98, 2015–16) |
| 5. Direct exposure | NOAA OCM SLR polygons, block groups, roads, OLUs | `exposure_by_olu.py` | Acres, people, groups and road miles flooded per OLU |
| 6. Facilities and network | HCAI facility listing, OSM fire stations, OSM drive network | `fetch_facilities.py`, `fetch_osm_inputs.py` | 69 routable EDs, 578 fire stations, travel-time graph |
| 7. Emergency access | Steps 2, 5 and 6 at 1.5 and 2.5 ft | `access_routing.py` | Drive time per block; people losing 4-min fire access; no-route counts inside and outside the flood |
| 8. Communication | Outputs of 5 and 7 | `make_exposure_map.py`, `make_access_charts.py`, `make_flood_explorer.py`, `make_access_map.py` | Static figures and two interactive maps |

## References

Data and standards cited without a DOI:

- Flick, R. E. 1998. A comparison of California tides, storm surges, and mean sea level during the El Niño winters of 1982–83 and 1997–98. *Shore & Beach* 66(3). https://escholarship.org/uc/item/6w2284ns
- SFEI and SPUR. 2019. *San Francisco Bay Shoreline Adaptation Atlas.* SFEI Publication #915. https://www.sfei.org/projects/OLUs
- BCDC Adapting to Rising Tides. 2020. *Adapting to Rising Tides Bay Area.* and Community Vulnerability data. https://www.bcdc.ca.gov/resources/maps-and-data/community-vulnerability-mapping/
- NOAA Climate Prediction Center. ENSO Diagnostic Discussion, 12 November 2026. https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/ensodisc.shtml
- NOAA CO-OPS. Annual High Tide Flooding Outlook 2026–27. https://tidesandcurrents.noaa.gov/high-tide-flooding/annual-outlook.html
- NOAA Office for Coastal Management. Sea Level Rise Data (inundation vectors, SF Bay). https://coast.noaa.gov/slrdata/
- NFPA 1710, *Standard for the Organization and Deployment of Fire Suppression Operations, Emergency Medical Operations, and Special Operations to the Public by Career Fire Departments.*
- U.S. Census Bureau, ACS 2020–24 5-year estimates and TIGER/Line; California HCAI Licensed Healthcare Facility Listing; OpenStreetMap contributors (ODbL).

Papers (DOI links above): Barnard et al. 2017, 2019; Best et al. 2023; Boeing 2017 ([doi](https://doi.org/10.1016/j.compenvurbsys.2017.05.004)) (not read in full); Coles et al. 2017; Cutter et al. 2003; Flanagan et al. 2011; Green et al. 2017; Hamlington et al. 2015; Kasmalkar et al. 2020; Logan et al. 2023; Maantay and Maroko 2009; Mennis 2003; Moftakhari et al. 2018; Ryan and Noble 2002; Spielman et al. 2014; Yin et al. 2017, 2020.
