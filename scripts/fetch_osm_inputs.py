"""
Downloads the drivable road network from OpenStreetMap, with speed limits and
free-flow travel times, for the El Nino flood area plus a 15 km margin so
routes can reach fire stations and hospitals outside the flood.

The public servers are often busy, so the script tries several and switches if
one fails partway. NOTE: full download takes around 30 minutes.
"""

import argparse
import json
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import osmnx as ox
import pandas as pd
import pyogrio
import shapely

from common import find_layer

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
