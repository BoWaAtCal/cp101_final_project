"""
Download the road network and emergency facilities from OpenStreetMap.

    python scripts/fetch_osm_inputs.py                 # whole study region (slow: 10-40 min)
    python scripts/fetch_osm_inputs.py --county 041    # one county first (Marin), to test

What it downloads, for the region = 2.5 ft ocean-connected flood extent plus a
margin (--margin-km, default 15 km, so routes can reach facilities outside the
flood zone):
    data/raw/osm/drive_network.graphml      drivable roads, with speeds and free-flow travel times
    data/raw/facilities/fire_stations.gpkg  OSM amenity=fire_station (points; areas -> a point)
    data/raw/facilities/hospitals.gpkg      OSM amenity=hospital
    data/raw/facilities/hospitals_review.csv  one row per hospital, for the group to check by hand

Free-flow speeds: osmnx uses the road's maxspeed tag where present, else the
average for its road type. That ignores traffic, signals and emergency-vehicle
speed, so every time here is a free-flow estimate, the same in both scenarios.

HOSPITALS -- READ THIS: OSM's "emergency=yes" tag is incomplete, so this keeps
every amenity=hospital that is not tagged emergency=no and writes the review CSV
(name, ed_tagged, operator, speciality). Before the final run, check the list
against the California HCAI licensed-facility list and delete clinics, psychiatric,
rehab and long-term-care sites that have no emergency department. The routing
script reads the .gpkg, so edit it (or re-save it) after the review.
"""

import argparse
import re
from pathlib import Path

import geopandas as gpd
import osmnx as ox
import pandas as pd
import pyogrio
import shapely

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "data"
PROJ = "EPSG:26910"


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
    args = p.parse_args()

    poly = region_polygon(args)
    ox.settings.use_cache = True
    ox.settings.timeout = 600

    print("Facilities")
    feats = ox.features_from_polygon(poly, tags={"amenity": ["fire_station", "hospital"]})
    feats = feats.reset_index()
    keep = ["element", "id", "amenity", "name", "operator", "emergency", "healthcare:speciality", "geometry"]
    feats = feats[[c for c in keep if c in feats.columns]]
    out = DATA / "raw" / "facilities"
    out.mkdir(parents=True, exist_ok=True)

    fire = pts(feats[feats["amenity"] == "fire_station"].copy())
    fire.to_file(out / "fire_stations.gpkg", driver="GPKG")
    print(f"  {len(fire):,} fire stations")

    hosp = feats[feats["amenity"] == "hospital"].copy()
    em = hosp["emergency"].fillna("") if "emergency" in hosp else pd.Series("", index=hosp.index)
    hosp["ed_tagged"] = em.eq("yes")
    n0 = len(hosp)
    hosp = pts(hosp[em.ne("no")].copy())
    hosp.to_file(out / "hospitals.gpkg", driver="GPKG")
    hosp.drop(columns="geometry").assign(x=hosp.geometry.x.round(0), y=hosp.geometry.y.round(0)) \
        .to_csv(out / "hospitals_review.csv", index=False)
    print(f"  {n0:,} hospitals in OSM -> {len(hosp):,} kept (dropped emergency=no); "
          f"{int(hosp['ed_tagged'].sum())} are tagged emergency=yes. CHECK hospitals_review.csv by hand.")

    print("Road network (this is the slow part)")
    G = ox.graph_from_polygon(poly, network_type="drive", simplify=True)
    G = ox.routing.add_edge_speeds(G)
    G = ox.routing.add_edge_travel_times(G)
    path = DATA / "raw" / "osm" / "drive_network.graphml"
    path.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, path)
    print(f"  {len(G.nodes):,} nodes, {len(G.edges):,} edges -> {path}")


if __name__ == "__main__":
    main()
