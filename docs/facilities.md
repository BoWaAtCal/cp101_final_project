# Emergency facilities: hospitals and fire stations

Built by `scripts/fetch_facilities.py`. These points are the destinations for
the access analysis: travel time from each block to the nearest hospital
and the nearest fire station, under a normal king tide (NOAA 1.5 ft layer)
and king tide + El Niño (2.5 ft layer).

Outputs (points, EPSG:26910):

- `data/processed/hospitals_bayarea.gpkg`: 71 hospitals with an emergency department
- `data/processed/fire_stations_bayarea.gpkg`: 578 fire stations
- `outputs/facilities_summary.csv`: counts by county and flood flag

## Study area

This is the 9 Bay Area counties plus a **10-mile margin**. Without the
margin, a block near the regional edge (for example south Santa Clara or
east Solano) would look farther from help than it really is, because its
nearest hospital is across the county line. 6 hospitals and 76 fire
stations are in the margin only. They are kept as routing destinations,
and the `in_9_counties` column marks them.

## Hospitals: HCAI Licensed Healthcare Facility Listing

Source: California HCAI, *Licensed Healthcare Facility Listing*, current
release dated 2026-11-05, from data.chhs.ca.gov. It is the state's licensing
record, so it is authoritative for which hospitals are open and which have
a licensed emergency department. It also includes coordinates, so no
geocoding is needed.

| Step | Rows | Why |
|---|---|---|
| All HCAI facilities | 10,860 | |
| General Acute Care Hospital | 459 | Excludes clinics, psychiatric, skilled nursing and others, which don't take emergency patients |
| Status Open | 455 | |
| ER service level Standby, Basic, Comprehensive or Trauma | 332 | No ER service means a patient can't be brought there in an emergency |
| Inside study area | **71** | |

The `ed_routing` column is True for 69 hospitals with a Basic or
Comprehensive ED, which is the default routing set. The other 2 have a
**Standby** ED, defined by HCAI as a physician available "within a
reasonable time" rather than a staffed 24-hour ED. These 2 are Napa County 1
and San Mateo County 1. They are kept but flagged, so routing can include
them as a sensitivity run.

Known gap: HCAI lists **state-licensed** hospitals. Federal facilities,
such as VA medical centers and the David Grant USAF Medical Center at Travis
AFB, are most likely not in the file. Most of them serve restricted
populations (veterans, military), so leaving them out of a general-public
access analysis is defensible, but state it.

## Fire stations: OpenStreetMap

Source: OpenStreetMap `amenity=fire_station` (nodes, ways and relations),
pulled through the Overpass API. The raw response is saved in
`data/raw/facilities/osm_fire_stations.json`. No public statewide
all-agency fire station layer is available. HIFLD Open, the usual source,
has been retired, and CAL FIRE's layer covers wildland facilities only.
OSM is therefore the most complete open option. OSM data © OpenStreetMap
contributors, ODbL.

| Step | Count | Why |
|---|---|---|
| OSM features in the bounding box | 773 | |
| Inside study area | 604 | |
| Dropped as non-responding | 4 | 3 training centres/sites and 1 administration building |
| Duplicates merged | 22 | Points within 75 m of each other |
| **Final** | **578** | |

Decisions:

- **What gets dropped.** A station is dropped only for an OSM lifecycle
  prefix (`disused:`, `abandoned:` and similar) or a name saying training
  centre, museum or administration building. Stations named "Headquarters"
  are kept, because most department headquarters are also staffed stations
  (for example Benicia, Central Marin Station 14 and Livermore-Pleasanton).
  The `historic=*` tag is not used to drop stations, because it marks
  heritage status, not closure. Alameda Fire Station 5, for example, is on
  the National Register.
- **Merging duplicates.** The same station is often mapped twice in OSM: a
  point plus its building outline. Points within 75 m are merged, and the
  one with the most tags is kept. A few merges join two departments that
  share one site, for example CAL FIRE Castle Rock 26 and Tracy 94. For
  nearest-facility routing that makes no difference, since the location is
  the same.
- **Completeness.** OSM is volunteer-mapped. As a spot check, the file has
  45 stations in San Francisco County. That is close to SFFD's roughly 44
  neighborhood stations, but this was checked from memory, so verify it
  before you cite it. 44 stations have no name, though they are still valid
  locations. The file also includes CAL FIRE stations, some of which are
  seasonally staffed.

## Flood flags

Each facility gets four columns: `in_flood_1_5ft` and `in_flood_2_5ft` (the
point is inside NOAA's ocean-connected `_slr_` polygon), and `in_low_1_5ft`
and `in_low_2_5ft` (the point is inside the unconnected low-lying layer).
The flags test only the facility point. A facility whose access road
floods is the routing step's job.

Results:

- **No hospital ED is inside either flood scenario.**
- **5 fire stations** are inside the 2.5 ft polygon. 2 of them are already
  inside the 1.5 ft polygon, so **3 are flooded only because of El Niño**:

| Station | County | 1.5 ft | 2.5 ft |
|---|---|---|---|
| Carneros Vol. Fire Dept Station 10 | Napa | yes | yes |
| SFO Marine Emergency Response Facility | San Mateo | yes | yes |
| San Rafael Fire Station #4 | Marin | | yes |
| Oakland Fire Station No. 22 | Alameda | | yes |
| (unnamed OSM node 1779663042, Belvedere/Tiburon area) | Marin | | yes |

Check the unnamed Marin point on a map before reporting it. Under the
routing rule, a station inside the active flood polygon is removed from
that scenario.

The NOAA SF Bay file doesn't cover the outer coast or Suisun/Carquinez,
so facilities there read False because there is no data, not because they
are known to be dry.

## Rebuild

```bash
python scripts/fetch_facilities.py                 # re-download (HCAI + Overpass)
python scripts/fetch_facilities.py --offline       # rebuild from data/raw/facilities/
python scripts/fetch_facilities.py --slr-gpkg /path/to/CA_SFBay_slr_final_dist.gpkg
```

A re-download returns whatever HCAI and OSM hold that day, so the counts
can change slightly.
