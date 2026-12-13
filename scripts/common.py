"""
Shared helpers used by more than one pipeline script.

Scripts in scripts/ import this module directly (``from common import ...``);
running ``python scripts/<name>.py`` puts scripts/ on the import path.

    find_layer()              pick a NOAA sea level rise layer by kind and height
    fetch()                   download a URL as text
    get_mhhw_navd88_offset()  MHHW minus NAVD88 at a NOAA tide station, in feet
"""

import json
import re
import urllib.request

# NOAA CO-OPS metadata API: a station's tidal datums, in feet
DATUMS_URL = "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations/{station}/datums.json?units=english"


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


def get_mhhw_navd88_offset(station: str) -> float:
    """MHHW minus NAVD88, in feet, at this station's own datum. Positive
    means MHHW sits above NAVD88 (true for all four Bay stations used here)."""
    data = json.loads(fetch(DATUMS_URL.format(station=station)))
    vals = {d["name"]: d["value"] for d in data["datums"]}
    return vals["MHHW"] - vals["NAVD88"]
