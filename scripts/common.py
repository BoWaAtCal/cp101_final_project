"""
Shared helpers used by more than one pipeline script.

Scripts in scripts/ import this module directly (``from common import ...``);
running ``python scripts/<name>.py`` puts scripts/ on the import path.

Constants:
    BAY_AREA_COUNTIES         the 9 counties: 3-digit FIPS code -> name
    BAY_AREA_COUNTY_FIPS      the 9 county FIPS codes, in order
    TIDE_STATIONS             the 4 NOAA tide stations: station ID -> short name
    GROUPS                    the 4 vulnerable groups' short names
    GROUP_LABELS              short name -> label for charts

Functions:
    find_layer()              pick a NOAA sea level rise layer by kind and height
    fetch()                   download a URL as text
    fetch_hourly_water_levels()  NOAA hourly water levels (ft above MHHW) as CSV text
    get_mhhw_navd88_offset()  MHHW minus NAVD88 at a NOAA tide station, in feet
"""

import json
import re
import urllib.request

# The 9 Bay Area counties (California FIPS 06 + these 3-digit county codes)
BAY_AREA_COUNTIES = {
    "001": "Alameda",
    "013": "Contra Costa",
    "041": "Marin",
    "055": "Napa",
    "075": "San Francisco",
    "081": "San Mateo",
    "085": "Santa Clara",
    "095": "Solano",
    "097": "Sonoma",
}
BAY_AREA_COUNTY_FIPS = list(BAY_AREA_COUNTIES)

# NOAA CO-OPS tide stations: station ID -> short name used in file names
TIDE_STATIONS = {
    "9414290": "san_francisco",
    "9414750": "alameda",
    "9414863": "richmond",
    "9414523": "redwood_city",
}

# The four vulnerable groups (they overlap, so never add them together)
GROUPS = ["age65", "noveh", "pov150", "limeng"]
GROUP_LABELS = {
    "age65": "Age 65+",
    "noveh": "No vehicle",
    "pov150": "Below 150% poverty",
    "limeng": "Limited English",
}

# NOAA CO-OPS metadata API: a station's tidal datums, in feet
DATUMS_URL = "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations/{station}/datums.json?units=english"

# NOAA CO-OPS data API: verified hourly water levels, in feet above MHHW, as CSV
HOURLY_WATER_LEVEL_URL = (
    "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
    "?product=hourly_height&station={station}&begin_date={begin}&end_date={end}"
    "&datum=MHHW&units=english&time_zone=gmt&format=csv&application=bay_flood_hotspots"
)


def find_layer(layers, kind, ft, required=True):
    """Name of the NOAA layer of this kind and height, e.g. kind='slr', ft=2.5.

    NOAA names layers like 'CA_SFBay_slr_2_5ft' (ocean-connected flooding,
    kind 'slr') or 'CA_SFBay_low_2_5ft' (unconnected low-lying areas, kind
    'low'); whole feet may appear as '_2ft'. Returns None if no layer matches
    and required is False; raises ValueError if required is True.
    """
    for name in layers:
        m = re.search(rf"_{kind}_(\d+)(?:[_.](\d+))?ft", name, re.IGNORECASE)
        if m and float(f"{m.group(1)}.{m.group(2) or 0}") == float(ft):
            return name
    if required:
        raise ValueError(f"No NOAA {kind} {ft} ft layer found in {layers}")
    return None


def fetch(url: str, timeout: int = 30) -> str:
    """Download a URL and return its body as UTF-8 text."""
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8")


def fetch_hourly_water_levels(station: str, begin: str, end: str) -> str:
    """Hourly water levels at a NOAA station from `begin` to `end` (YYYYMMDD),
    in feet above MHHW, as CSV text. NOAA returns an error message as text
    (not an HTTP error) when it has no data, so callers check for "Error"."""
    return fetch(HOURLY_WATER_LEVEL_URL.format(station=station, begin=begin, end=end))


def get_mhhw_navd88_offset(station: str) -> float:
    """MHHW minus NAVD88, in feet, at this station's own datum. Positive
    means MHHW sits above NAVD88 (true for all four Bay stations used here)."""
    data = json.loads(fetch(DATUMS_URL.format(station=station)))
    vals = {d["name"]: d["value"] for d in data["datums"]}
    return vals["MHHW"] - vals["NAVD88"]
