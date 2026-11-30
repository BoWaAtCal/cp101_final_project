"""
Emergency facilities for the access analysis: hospitals with an emergency
department, and fire stations, for the 9 Bay Area counties plus a 10-mile
margin, each flagged for whether it sits inside the NOAA flood zone.

Usage:
    source .venv/bin/activate
    python scripts/fetch_facilities.py                    # download + build
    python scripts/fetch_facilities.py --offline          # rebuild from data/raw/facilities/
    python scripts/fetch_facilities.py --slr-gpkg PATH    # NOAA file somewhere else

Inputs:
    HCAI "Licensed Healthcare Facility Listing" (current release), CSV from
        data.chhs.ca.gov -> data/raw/facilities/hcai_current_facility_listing.csv
    OpenStreetMap amenity=fire_station via the Overpass API
        -> data/raw/facilities/osm_fire_stations.json
    data/processed/block_groups_bayarea.gpkg   (county outlines for the study area)
    data/CA_SFBay_slr_final_dist.gpkg          NOAA SLR vectors (gitignored)

Outputs (EPSG:26910 points):
    data/processed/hospitals_bayarea.gpkg
    data/processed/fire_stations_bayarea.gpkg
    outputs/facilities_summary.csv             counts by county and flood flag

STUDY AREA
    Union of the 9 counties, buffered 10 miles (16,093 m). The margin keeps
    facilities just across a county line, so blocks near the edge of the
    region aren't treated as farther from help than they are.

HOSPITALS (HCAI)
    Kept: LICENSE_CATEGORY_DESC == "General Acute Care Hospital", status Open,
    and ER_SERVICE_LEVEL_DESC of Basic, Comprehensive or Trauma. That is a
    licensed 24-hour emergency department. "Standby" EDs (physician available
    "within a reasonable time") are kept in the file but flagged
    `ed_routing = False`, so the routing can include or drop them as a
    sensitivity run. Hospitals with no ER service are dropped. HCAI's own
    LATITUDE/LONGITUDE are used; no geocoding.

FIRE STATIONS (OSM)
    amenity=fire_station nodes, ways and relations; ways/relations become
    their center point. Features with an OSM lifecycle prefix (disused:,
    abandoned:, ...) or whose name says training center / museum /
    administration building are dropped; headquarters stations are kept,
    since most are staffed. A station
    mapped twice (a node inside its building outline) is collapsed: points
    within 75 m of each other are merged, keeping the one with the most tags.
    OSM is volunteer-mapped, so completeness is not guaranteed; see
    docs/facilities.md for the spot checks.

FLOOD FLAGS
    in_flood_1_5ft / in_flood_2_5ft: point is inside NOAA's ocean-connected
    ("_slr_") polygon for king tide (1.5 ft) / king tide + El Nino (2.5 ft).
    in_low_*: inside the unconnected low-lying layer ("may flood").
    The NOAA SF Bay file does not cover the outer coast or Suisun/Carquinez,
    so facilities there read False because there is no data, not because
    they are known to be dry.
"""

import argparse
import json
import re
import time
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw" / "facilities"
PROC = DATA / "processed"
OUT = ROOT / "outputs"
TARGET_CRS = "EPSG:26910"
MARGIN_M = 16_093  # 10 miles

HCAI_URL = ("https://data.chhs.ca.gov/dataset/59d9abe7-2664-407a-a5aa-f89a866f3381/"
            "resource/641c5557-7d65-4379-8fea-6b7dedbda40b/download/"
            "current-healthcare-facility-listing20261105.csv")
OVERPASS_URLS = ["https://overpass-api.de/api/interpreter",
                 "https://overpass.kumi.systems/api/interpreter",
                 "https://overpass.private.coffee/api/interpreter"]

COUNTY_NAMES = {"001": "Alameda", "013": "Contra Costa", "041": "Marin", "055": "Napa",
                "075": "San Francisco", "081": "San Mateo", "085": "Santa Clara",
                "095": "Solano", "097": "Sonoma"}
ED_ROUTING_LEVELS = {"Emergency - Basic", "Emergency - Comprehensive", "Emergency - Trauma"}
ED_ANY_LEVELS = ED_ROUTING_LEVELS | {"Emergency - Standby"}


def parse_args():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--offline", action="store_true", help="use files already in data/raw/facilities/")
    p.add_argument("--slr-gpkg", type=Path, default=DATA / "CA_SFBay_slr_final_dist.gpkg")
    return p.parse_args()


# ---------------------------------------------------------------- study area

def study_area():
    bg = gpd.read_file(PROC / "block_groups_bayarea.gpkg", columns=["COUNTYFP"]).to_crs(TARGET_CRS)
    counties = bg.dissolve("COUNTYFP").reset_index()[["COUNTYFP", "geometry"]]
    counties["county"] = counties.COUNTYFP.map(COUNTY_NAMES)
    area = counties.union_all().buffer(MARGIN_M)
    return counties, area


def assign_county(gdf, counties):
    j = gpd.sjoin(gdf, counties[["county", "geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated()]
    gdf["county"] = j["county"].fillna("Outside 9 counties (margin)")
    gdf["in_9_counties"] = j["county"].notna()
    return gdf


# ---------------------------------------------------------------- hospitals

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def download(url, dst):
    """data.chhs.ca.gov 302s to a pre-signed S3 URL written as
    'https://s3.amazonaws.com:443/...'. urllib then sends 'Host: ...:443', which
    doesn't match the signature, and S3 answers 403. Follow the redirect by hand
    and drop the default port."""
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "cp101-final-project/1.0 (academic)"})
    try:
        r = opener.open(req, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308):
            raise
        r = urllib.request.urlopen(e.headers["Location"].replace(":443/", "/", 1), timeout=120)
    with r:
        dst.write_bytes(r.read())


def hospitals(offline, counties, area):
    src = RAW / "hcai_current_facility_listing.csv"
    if not offline:
        RAW.mkdir(parents=True, exist_ok=True)
        download(HCAI_URL, src)
    d = pd.read_csv(src, dtype=str)
    n0 = len(d)
    d = d[d.LICENSE_CATEGORY_DESC == "General Acute Care Hospital"]
    n_gach = len(d)
    d = d[d.FACILITY_STATUS_DESC == "Open"]
    n_open = len(d)
    d = d[d.ER_SERVICE_LEVEL_DESC.isin(ED_ANY_LEVELS)].copy()
    n_ed = len(d)

    g = gpd.GeoDataFrame(
        d, geometry=gpd.points_from_xy(d.LONGITUDE.astype(float), d.LATITUDE.astype(float)),
        crs="EPSG:4326").to_crs(TARGET_CRS)
    g = g[g.within(area)].copy()
    g = assign_county(g, counties)
    g["ed_routing"] = g.ER_SERVICE_LEVEL_DESC.isin(ED_ROUTING_LEVELS)
    g = g.rename(columns={
        "OSHPD_ID": "facility_id", "FACILITY_NAME": "name", "DBA_ADDRESS1": "address",
        "DBA_CITY": "city", "DBA_ZIP_CODE": "zip", "ER_SERVICE_LEVEL_DESC": "er_level",
        "TOTAL_NUMBER_BEDS": "beds", "FACILITY_LEVEL_DESC": "license_level"})
    g["beds"] = pd.to_numeric(g.beds, errors="coerce")
    g["source"] = "HCAI Licensed Healthcare Facility Listing (current, 2026-11-05)"
    cols = ["facility_id", "name", "address", "city", "zip", "county", "in_9_counties",
            "er_level", "ed_routing", "beds", "license_level", "source", "geometry"]
    print(f"hospitals: {n0} HCAI rows -> {n_gach} general acute -> {n_open} open -> "
          f"{n_ed} with an ED -> {len(g)} in study area "
          f"({g.ed_routing.sum()} Basic/Comprehensive, {(~g.ed_routing).sum()} Standby)")
    return g[cols].reset_index(drop=True)


# ---------------------------------------------------------------- fire stations

# OSM lifecycle prefixes (disused:amenity=fire_station etc.) mean "not operating".
# Plain `historic=*` / heritage tags do NOT -- many working stations are listed buildings.
DROP_LIFECYCLE = ("disused", "abandoned", "was", "demolished", "razed", "removed", "construction")
# Tagged fire_station but not a responding company. "Headquarters" is NOT dropped:
# most department HQs are also staffed stations.
DROP_NAME = re.compile(r"training|museum|academy|administration building|maintenance|"
                       r"warehouse|prevention bureau", re.IGNORECASE)


def fetch_overpass(bbox_wgs84, dst):
    w, s, e, n = bbox_wgs84
    q = (f'[out:json][timeout:120];'
         f'nwr["amenity"="fire_station"]({s:.4f},{w:.4f},{n:.4f},{e:.4f});'
         f'out center tags;')
    body = urllib.parse.urlencode({"data": q}).encode()
    last = None
    for attempt in range(3):          # public Overpass servers 429/502/504 under load
        for url in OVERPASS_URLS:
            req = urllib.request.Request(url, data=body,
                                         headers={"User-Agent": "cp101-final-project/1.0 (academic)"})
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    data = r.read()
                json.loads(data)["elements"]  # fail on an HTML error page
                dst.write_bytes(data)
                print(f"  Overpass: {url}")
                return
            except Exception as e:  # noqa: BLE001 -- try the next server
                last = e
                print(f"  Overpass {url} failed ({e}); trying next")
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"all Overpass servers failed: {last}")


def fire_stations(offline, counties, area):
    src = RAW / "osm_fire_stations.json"
    if not offline:
        RAW.mkdir(parents=True, exist_ok=True)
        bbox = gpd.GeoSeries([area], crs=TARGET_CRS).to_crs(4326).total_bounds
        fetch_overpass(bbox, src)
    els = json.loads(src.read_text())["elements"]
    rows = []
    for el in els:
        lat = el.get("lat", el.get("center", {}).get("lat"))
        lon = el.get("lon", el.get("center", {}).get("lon"))
        if lat is None:
            continue
        t = el.get("tags", {})
        rows.append({
            "osm_id": f"{el['type']}/{el['id']}",
            "name": t.get("name", ""),
            "operator": t.get("operator", ""),
            "ref": t.get("ref", t.get("fire_station:code", "")),
            "address": " ".join(x for x in [t.get("addr:housenumber", ""), t.get("addr:street", "")] if x),
            "city": t.get("addr:city", ""),
            "n_tags": len(t),
            "drop_reason": (
                "lifecycle tag" if any(":" in k and k.split(":")[0] in DROP_LIFECYCLE for k in t) else
                "non-station name" if DROP_NAME.search(t.get("name", "")) else ""),
            "lon": lon, "lat": lat})
    d = pd.DataFrame(rows)
    n0 = len(d)
    g = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.lon, d.lat), crs="EPSG:4326").to_crs(TARGET_CRS)
    g = g[g.within(area)].copy()
    n_area = len(g)
    dropped = g[g.drop_reason != ""]
    g = g[g.drop_reason == ""].copy()

    # Collapse duplicates: cluster points within 75 m, keep the most-tagged one.
    g = g.sort_values("n_tags", ascending=False).reset_index(drop=True)
    buf = gpd.GeoDataFrame(geometry=g.buffer(37.5), crs=TARGET_CRS)
    clusters = buf.dissolve().explode(index_parts=False).reset_index(drop=True)
    clusters["cluster"] = clusters.index
    cid = gpd.sjoin(gpd.GeoDataFrame(geometry=g.geometry, crs=TARGET_CRS), clusters,
                    predicate="within")["cluster"]
    g["cluster"] = cid[~cid.index.duplicated()]
    n_before = len(g)
    g = g.drop_duplicates("cluster").copy()

    g = assign_county(g, counties)
    g["facility_id"] = g.osm_id
    g["source"] = "OpenStreetMap amenity=fire_station (Overpass, ODbL)"
    cols = ["facility_id", "name", "operator", "ref", "address", "city", "county",
            "in_9_counties", "source", "geometry"]
    print(f"fire stations: {n0} OSM features -> {n_area} in study area -> "
          f"{len(dropped)} dropped (non-station) -> {n_before - len(g)} duplicates merged -> {len(g)}")
    if len(dropped):
        print("  dropped:", "; ".join(sorted(set(dropped.name.replace("", "(no name)"))))[:600])
    return g[cols].reset_index(drop=True), dropped


# ---------------------------------------------------------------- flood flags

def find_layer(layers, kind, ft):
    tag = f"_{kind}_{str(ft).replace('.', '_')}ft"
    hits = [l for l in layers if l.endswith(tag)]
    if not hits:
        raise ValueError(f"no NOAA layer ending {tag}; layers: {layers}")
    return hits[0]


def flag_flood(gdf, slr_gpkg):
    if not slr_gpkg.exists():
        raise FileNotFoundError(f"{slr_gpkg} not found (gitignored NOAA file); pass --slr-gpkg")
    layers = list(pyogrio.list_layers(slr_gpkg)[:, 0])
    for kind in ("slr", "low"):
        for ft in (1.5, 2.5):
            name = find_layer(layers, kind, ft)
            crs = pyogrio.read_info(slr_gpkg, layer=name)["crs"]
            # read only polygons within 20 m of a facility (buffer in metres, then reproject)
            mask = gpd.GeoSeries([gdf.buffer(20).union_all()], crs=TARGET_CRS).to_crs(crs).iloc[0]
            fl = gpd.read_file(slr_gpkg, layer=name, mask=mask).to_crs(TARGET_CRS)
            col = f"in_{'flood' if kind == 'slr' else 'low'}_{str(ft).replace('.', '_')}ft"
            gdf[col] = gdf.within(fl.union_all()) if len(fl) else False
    return gdf


# ---------------------------------------------------------------- main

def main():
    args = parse_args()
    counties, area = study_area()
    hosp = hospitals(args.offline, counties, area)
    fire, _ = fire_stations(args.offline, counties, area)

    for g in (hosp, fire):
        flag_flood(g, args.slr_gpkg)

    PROC.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    hosp.to_file(PROC / "hospitals_bayarea.gpkg", driver="GPKG")
    fire.to_file(PROC / "fire_stations_bayarea.gpkg", driver="GPKG")

    rows = []
    for kind, g in (("hospital (ED, routing)", hosp[hosp.ed_routing]),
                    ("hospital (ED, standby)", hosp[~hosp.ed_routing]),
                    ("fire station", fire)):
        s = g.groupby("county").agg(
            n=("facility_id", "size"),
            in_flood_1_5ft=("in_flood_1_5ft", "sum"),
            in_flood_2_5ft=("in_flood_2_5ft", "sum"),
            in_low_2_5ft=("in_low_2_5ft", "sum")).reset_index()
        s.insert(0, "facility_type", kind)
        rows.append(s)
    summary = pd.concat(rows, ignore_index=True)
    summary.to_csv(OUT / "facilities_summary.csv", index=False)
    print(summary.to_string(index=False))
    for kind, g in (("hospitals", hosp), ("fire stations", fire)):
        hit = g[g.in_flood_2_5ft | g.in_flood_1_5ft]
        print(f"\n{kind} inside a NOAA flood polygon:")
        print(hit[["name", "city", "county", "in_flood_1_5ft", "in_flood_2_5ft"]].to_string(index=False)
              if len(hit) else "  none")


if __name__ == "__main__":
    main()
