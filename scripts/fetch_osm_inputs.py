"""
Download the drivable road network from OpenStreetMap.

    python scripts/fetch_osm_inputs.py                 # whole study region (slow: 10-40 min)
    python scripts/fetch_osm_inputs.py --county 041    # one county first (Marin), to test
    python scripts/fetch_osm_inputs.py --overpass-url https://overpass.kumi.systems/api   # force one server

The public Overpass servers are often busy (502 / timeouts). The script tries
each server in OVERPASS_SERVERS with a tiny test query, uses the first that
answers, and moves on to the next one if the big download fails partway.

What it downloads, for the region = 2.5 ft ocean-connected flood extent plus a
margin (--margin-km, default 15 km, so routes can reach facilities outside the
flood zone):
    data/raw/osm/drive_network.graphml      drivable roads, with speeds and free-flow travel times

Free-flow speeds: osmnx uses the road's maxspeed tag where present, else the
average for its road type. That ignores traffic, signals and emergency-vehicle
speed, so every time here is a free-flow estimate, the same in both scenarios.

Facilities are NOT downloaded here: hospitals (HCAI licensed EDs) and fire
stations come from scripts/fetch_facilities.py (docs/facilities.md).
"""

import argparse
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import osmnx as ox
import pandas as pd
import pyogrio
import shapely

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "data"
PROJ = "EPSG:26910"

# public Overpass API servers, tried in this order (all serve the same OSM data)
OVERPASS_SERVERS = [
    "https://overpass-api.de/api",
    "https://overpass.private.coffee/api",
    "https://overpass.kumi.systems/api",
    "https://maps.mail.ru/osm/tools/overpass/api",
]


def server_answers(url, timeout=45):
    """Send a tiny query; True if the server gives back real data."""
    q = urllib.parse.urlencode({"data": "[out:json][timeout:25];node(1);out;"}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/interpreter", data=q,
                                 headers={"User-Agent": "cp101-final-project"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return "elements" in json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"  {url}: no ({type(e).__name__}: {e})")
        return False


def find_layer(layers, kind, ft):
    for name in layers:
        m = re.search(rf"_{kind}_(\d+)(?:[_.](\d+))?ft", name, re.IGNORECASE)
        if m and float(f"{m.group(1)}.{m.group(2) or 0}") == ft:
            return name
    raise ValueError(f"No {kind} {ft} ft layer in {layers}")


def region_polygon(args):
    bgs = gpd.read_file(DATA / "processed" / "block_groups_bayarea.gpkg")
    if args.county:
        bgs = bgs[bgs["COUNTYFP"].isin(args.county)]
        if bgs.empty:
            raise SystemExit(f"No block groups for county code(s) {args.county}")
    area = bgs.geometry.union_all().buffer(args.margin_km * 1000 if args.county else 0)
    layers = list(pyogrio.list_layers(args.slr_gpkg)[:, 0])
    name = find_layer(layers, "slr", args.scenario_ft)
    crs = pyogrio.read_info(args.slr_gpkg, layer=name)["crs"]
    box = tuple(gpd.GeoSeries([area.buffer(1)], crs=PROJ).to_crs(crs).total_bounds)
    flood = gpd.read_file(args.slr_gpkg, layer=name, bbox=box).to_crs(PROJ)
    flood = flood[flood.intersects(area)]
    poly = shapely.make_valid(flood.geometry.union_all()).buffer(args.margin_km * 1000)
    poly = poly.intersection(area.buffer(args.margin_km * 1000))
    poly = poly.simplify(300)
    print(f"Region: {poly.area / 1e6:,.0f} km2 ({len(flood):,} flood polygons + {args.margin_km:g} km margin)")
    return gpd.GeoSeries([poly], crs=PROJ).to_crs("EPSG:4326").iloc[0]


def pts(gdf):
    gdf = gdf.to_crs(PROJ)
    gdf["geometry"] = gdf.geometry.representative_point()
    return gdf


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--county", nargs="*", help="3-digit county FIPS to restrict to, e.g. 041 (Marin)")
    p.add_argument("--margin-km", type=float, default=15)
    p.add_argument("--scenario-ft", type=float, default=2.5)
    p.add_argument("--slr-gpkg", type=Path, default=DATA / "CA_SFBay_slr_final_dist.gpkg")
    p.add_argument("--overpass-url", nargs="+", default=OVERPASS_SERVERS,
                   help="Overpass API server(s) to try, in order (default: 4 public servers)")
    args = p.parse_args()

    poly = region_polygon(args)
    ox.settings.use_cache = True        # finished pieces are saved in ./cache, so a re-run resumes
    ox.settings.requests_timeout = 600  # seconds per request (osmnx's default 180 is too short here)

    print("Road network (this is the slow part)")
    G, tried = None, []
    for url in args.overpass_url:
        print(f"Trying Overpass server {url}")
        if not server_answers(url):
            tried.append(url)
            continue
        ox.settings.overpass_url = url
        # only the main server has the /status page osmnx uses to pace requests
        ox.settings.overpass_rate_limit = "overpass-api.de" in url
        try:
            G = ox.graph_from_polygon(poly, network_type="drive", simplify=True)
            print(f"  downloaded from {url}")
            break
        except Exception as e:  # noqa: BLE001  (timeouts, 5xx, empty answers)
            print(f"  {url} failed partway: {type(e).__name__}: {e}\n  trying the next server")
            tried.append(url)
    if G is None:
        raise SystemExit("No Overpass server worked: " + ", ".join(tried) + "\n"
                         "They are public and sometimes all busy. Wait 15-30 minutes and run again, "
                         "or check that your network/VPN isn't blocking them.")
    G = ox.routing.add_edge_speeds(G)
    G = ox.routing.add_edge_travel_times(G)
    path = DATA / "raw" / "osm" / "drive_network.graphml"
    path.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, path)
    print(f"  {len(G.nodes):,} nodes, {len(G.edges):,} edges -> {path}")


if __name__ == "__main__":
    main()
