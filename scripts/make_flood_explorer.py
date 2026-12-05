"""
Map 1 (interactive, animated): who ends up in the water as the Bay rises.

Builds one standalone HTML map. A slider at the bottom (with a play button)
raises the water from today's high tide to the El Nino scenario; a menu at the
top left turns layers on and off; a box at the top right shows Bay-wide totals
for the current water level.

Usage (from the repo root, venv active):
    python scripts/make_flood_explorer.py
    python scripts/make_flood_explorer.py --levels 1.5 2.5      # fewer levels, smaller file

Inputs:
    data/CA_SFBay_slr_final_dist.gpkg          NOAA flood outlines (gitignored, download it)
    data/processed/olu_primary.gpkg            30 shoreline zones (OLUs)
    data/processed/block_groups_bayarea.gpkg   population + 4 vulnerable-group shares
    data/processed/roads_bayarea.gpkg          TIGER roads
    data/processed/bay_trail.gpkg              Bay Trail
    data/processed/hospitals_bayarea.gpkg      hospitals with an ER
    data/processed/fire_stations_bayarea.gpkg  fire stations
    data/map_annotations.csv                   optional explanatory labels (see below)

Output:
    docs/maps/flood_explorer.html
    data/processed/map_cache/level_<ft>.pkl   per-level results, so changing only the
                                              map's look re-runs in seconds (--rebuild
                                              after the input data changes)

Runtime: the GIS work takes a few minutes per water level the first time.

METHOD
    Same as scripts/exposure_by_olu.py (its functions are reused): the NOAA
    ocean-connected layer for each water level, clipped to the OLUs; people are
    area-weighted from block groups; the four groups overlap, so they are shown
    one at a time and never added together.

LABELS
    data/map_annotations.csv has columns lon, lat, min_ft, title, text. Each row
    becomes a label on the map that appears once the water reaches min_ft.
    Leave the file empty (header only) until examples are picked.
"""

import argparse
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import folium
import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exposure_by_olu as ex  # noqa: E402  (reuse the flood + overlay code)

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "data"
PROCESSED = DATA / "processed"
ASSETS = Path(__file__).resolve().parent / "map_assets"
OUT_HTML = REPO_ROOT / "docs" / "maps" / "flood_explorer.html"
CACHE_DIR = PROCESSED / "map_cache"  # per-level results, so re-runs are quick

DEFAULT_LEVELS = [0, 0.5, 1.0, 1.5, 2.0, 2.5]
LEVEL_LABELS = {0: "Today's high tide", 1.5: "King Tide", 2.5: "King Tide + El Niño"}
GROUP_NAMES = {
    "people": "All residents",
    "age65_people": "Age 65+",
    "noveh_people": "No vehicle (households)",
    "pov150_people": "Below 150% of poverty",
    "limeng_people": "Limited English (households)",
}
# How much to simplify shapes before writing them (meters). Bigger = smaller file.
SIMPLIFY_M = {"flood": 15, "block_groups": 20, "lines": 10, "olu": 30}


def parse_args():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--levels", type=float, nargs="+", default=DEFAULT_LEVELS,
                   help="water levels in ft above MHHW (default: 0 to 2.5 in half feet)")
    p.add_argument("--slr-gpkg", type=Path, default=DATA / "CA_SFBay_slr_final_dist.gpkg")
    p.add_argument("--annotations", type=Path, default=DATA / "map_annotations.csv")
    p.add_argument("--out", type=Path, default=OUT_HTML)
    p.add_argument("--rebuild", action="store_true",
                   help="ignore data/processed/map_cache/ and redo the GIS work")
    return p.parse_args()


# ---------------------------------------------------------------- helpers

def to_geojson(gdf, simplify_m, keep_cols):
    """Simplify in meters, convert to lat/lon, round coordinates, return a GeoJSON dict."""
    gdf = gdf[keep_cols + ["geometry"]].copy()
    gdf["geometry"] = gdf.geometry.simplify(simplify_m, preserve_topology=True)
    gdf = gdf[~gdf.geometry.is_empty].to_crs("EPSG:4326")
    # Round coordinates to 5 decimals (~1 m) to shrink the file. shapely.transform just
    # rounds numbers; set_precision would also re-check topology and can crash on
    # detailed NOAA shapes. Leaflet draws slightly imperfect shapes fine.
    gdf["geometry"] = shapely.transform(gdf.geometry.values, lambda xy: np.round(xy, 5))
    gdf = gdf[~gdf.geometry.is_empty]
    for c in keep_cols:  # numpy types are not JSON serializable
        if pd.api.types.is_float_dtype(gdf[c]):
            gdf[c] = gdf[c].round(1)
    return json.loads(gdf.to_json(drop_id=True))


def available_levels(slr_gpkg, wanted):
    """Keep only the requested levels that the NOAA file actually has."""
    layers = list(pyogrio.list_layers(slr_gpkg)[:, 0])
    have = [lv for lv in wanted if ex.find_layer(layers, "slr", lv)]
    missing = sorted(set(wanted) - set(have))
    if missing:
        print(f"  NOTE: NOAA file has no layer for {missing} ft -- skipped")
    if not have:
        raise ValueError(f"None of {wanted} ft found. Layers: {layers}")
    return sorted(have)


def level_key(lv):
    return f"{lv:g}"


def color_breaks(values):
    """Five color classes from the nonzero values (rounded so the legend reads well)."""
    v = np.asarray([x for x in values if x > 0.5])
    if len(v) == 0:
        return [1, 2, 3, 4]
    qs = np.quantile(v, [0.5, 0.75, 0.9, 0.97])
    nice = []
    for q in qs:
        mag = 10 ** max(0, int(np.floor(np.log10(max(q, 1)))))
        nice.append(float(max(1, round(q / mag) * mag)))
    return sorted(set(nice))


# ---------------------------------------------------------------- per-level data

def flood_parts(flood):
    """Split each OLU's flood multipolygon into its separate pieces.

    Overlays are much faster against many small pieces than against 30 giant
    multipolygons (each block group or road only meets the pieces near it).
    The pieces don't overlap, so totals are unchanged.
    """
    return flood.explode(index_parts=False).reset_index(drop=True)[["olu_id", "geometry"]]


def exposed_people(pop, parts):
    """Area-weighted exposed people (+ the 4 groups), one row per block group x OLU piece."""
    pieces = gpd.overlay(pop, parts, how="intersection", keep_geom_type=True)
    pieces["people"] = pieces["pop"] * pieces.area / pieces["unit_area"]
    for g in ex.GROUPS:
        pieces[f"{g}_people"] = pieces["people"] * pieces[f"share_{g}"].fillna(0.0)
    return pieces[["GEOID", "olu_id", *GROUP_NAMES]]


def clip_lines_fast(lines, parts):
    """Pieces of `lines` inside the flood, tagged with olu_id, with their length in miles."""
    hits = gpd.sjoin(lines[["geometry"]], parts, predicate="intersects", how="inner")
    geom = shapely.intersection(hits.geometry.values, parts.geometry.values[hits["index_right"].values])
    out = gpd.GeoDataFrame({"olu_id": hits["olu_id"].values}, geometry=geom, crs=lines.crs)
    out = out[~out.geometry.is_empty].copy()
    out["clip_mi"] = out.length / ex.M_PER_MILE
    return out


CACHE_VERSION = 2


class Sources:
    """The big input layers, read from disk only if some level actually needs them."""

    def __init__(self, olu):
        self.olu = olu
        self._pop = self._roads = self._trail = None

    @property
    def pop(self):
        if self._pop is None:
            print("  reading block groups...")
            svi = gpd.read_file(PROCESSED / "svi_bayarea_tracts.gpkg")
            self._pop, self.unit = ex.load_population(
                SimpleNamespace(block_groups=PROCESSED / "block_groups_bayarea.gpkg", pop_col="pop"), svi)
        return self._pop

    @property
    def roads(self):
        if self._roads is None:
            print("  reading roads (151k segments)...")
            self._roads = gpd.read_file(PROCESSED / "roads_bayarea.gpkg", columns=["MTFCC"])
        return self._roads

    @property
    def trail(self):
        if self._trail is None:
            self._trail = gpd.read_file(PROCESSED / "bay_trail.gpkg", columns=["segment_nu"])
        return self._trail


def web_ready(k, flood, people, road_pieces, trail_pieces, src, fac):
    """Turn one level's GIS results into small, map-ready pieces (this is what gets cached)."""
    bg = people.groupby("GEOID")[list(GROUP_NAMES)].sum()
    bg = bg[bg["people"] >= 0.5]
    bg_shapes = src.pop.set_index("GEOID").loc[bg.index, ["pop", "geometry"]].join(bg)
    bg_shapes = gpd.GeoDataFrame(bg_shapes.reset_index(), crs=ex.TARGET_CRS)
    bg_shapes["pct_flooded_people"] = 100 * bg_shapes["people"] / bg_shapes["pop"].replace(0, np.nan)

    per_olu = people.groupby("olu_id")[list(GROUP_NAMES)].sum()
    per_olu["road_mi"] = road_pieces.groupby("olu_id")["clip_mi"].sum()
    per_olu["trail_mi"] = trail_pieces.groupby("olu_id")["clip_mi"].sum()
    per_olu["acres"] = flood.set_index("olu_id").area / ex.M2_PER_ACRE

    # which facilities sit in this level's flood (point-in-polygon against the small pieces)
    hits = gpd.sjoin(fac[["fac_key", "geometry"]], flood_parts(flood), predicate="within", how="inner")

    return {
        "version": CACHE_VERSION,
        "flood": to_geojson(flood, SIMPLIFY_M["flood"], []),
        "block_groups": to_geojson(bg_shapes, SIMPLIFY_M["block_groups"],
                                   ["GEOID", "pop", "pct_flooded_people", *GROUP_NAMES]),
        "roads": to_geojson(road_pieces, SIMPLIFY_M["lines"], []),
        "trail": to_geojson(trail_pieces, SIMPLIFY_M["lines"], []),
        "totals": {
            **{g: round(float(bg[g].sum())) for g in GROUP_NAMES},
            "acres": round(float(per_olu["acres"].sum())),
            "road_mi": round(float(road_pieces["clip_mi"].sum()), 1),
            "trail_mi": round(float(trail_pieces["clip_mi"].sum()), 1),
        },
        "per_olu": per_olu,
        "flooded_facilities": sorted(set(hits["fac_key"])),
        "pop_unit": src.unit,
    }


def compute_level(lv, args, src, fac):
    """All the work for one water level. Cached to data/processed/map_cache/ (see --rebuild)."""
    k = level_key(lv)
    cache = CACHE_DIR / f"level_{k}.pkl"
    if cache.exists() and not args.rebuild:
        r = pd.read_pickle(cache)
        if r.get("version") == CACHE_VERSION:
            print("  cached")
            return r
        # older cache format (raw GIS results): convert it once instead of redoing the overlays
        print("  converting older cache file (one time)...")
        r = web_ready(k, r["flood"], r["people"], r["roads"], r["trail"], src, fac)
        pd.to_pickle(r, cache)
        return r
    t0 = time.time()
    flood = ex.load_flood(SimpleNamespace(slr_gpkg=args.slr_gpkg, scenario_ft=lv,
                                          include_low=False), src.olu)
    parts = flood_parts(flood)
    print(f"  flood clipped to OLUs: {len(parts):,} pieces  [{time.time() - t0:.0f}s]")
    people = exposed_people(src.pop, parts)
    print(f"  people overlay done  [{time.time() - t0:.0f}s]")
    road_pieces = clip_lines_fast(src.roads, parts)
    trail_pieces = clip_lines_fast(src.trail, parts)
    print(f"  roads + trail clipped  [{time.time() - t0:.0f}s]")
    r = web_ready(k, flood, people, road_pieces, trail_pieces, src, fac)
    print(f"  simplified for the web  [{time.time() - t0:.0f}s]")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(r, cache)
    return r


def load_facilities(olu):
    """Hospitals with a routing ER + fire stations within 5 km of the shoreline zones."""
    hosp = gpd.read_file(PROCESSED / "hospitals_bayarea.gpkg").to_crs(ex.TARGET_CRS)
    fire = gpd.read_file(PROCESSED / "fire_stations_bayarea.gpkg").to_crs(ex.TARGET_CRS)
    hosp = hosp[hosp["ed_routing"].astype(bool)].assign(kind="Hospital (ER)")
    fire = fire.assign(kind="Fire station")
    cols = ["facility_id", "name", "kind", "city", "geometry"]
    fac = gpd.GeoDataFrame(pd.concat([hosp[cols], fire[cols]], ignore_index=True), crs=ex.TARGET_CRS)
    fac = fac[fac.within(olu.union_all().buffer(5000))].copy()
    fac["name"] = fac["name"].fillna("(unnamed)")
    fac["fac_key"] = fac["kind"] + "|" + fac["facility_id"].astype(str)
    return fac


def build_data(args):
    print("Loading shoreline zones and facilities")
    olu = gpd.read_file(PROCESSED / "olu_primary.gpkg")[["olu_id", "olu_name", "geometry"]]
    fac = load_facilities(olu)
    src = Sources(olu)

    levels = available_levels(args.slr_gpkg, args.levels)
    data = {"levels": levels, "labels": {level_key(k): v for k, v in LEVEL_LABELS.items()},
            "groups": GROUP_NAMES, "flood": {}, "block_groups": {}, "roads": {}, "trail": {},
            "totals": {}}
    olu_stats = []
    fac["flood_from"] = None
    for n, lv in enumerate(sorted(levels, reverse=True), 1):  # high to low: lowest level wins
        k = level_key(lv)
        print(f"Water level {k} ft  ({n} of {len(levels)})")
        r = compute_level(lv, args, src, fac)
        for layer in ["flood", "block_groups", "roads", "trail", "totals"]:
            data[layer][k] = r[layer]
        olu_stats.append(r["per_olu"].add_suffix(f"@{k}"))
        fac.loc[fac["fac_key"].isin(r["flooded_facilities"]), "flood_from"] = lv
        data["pop_unit"] = r["pop_unit"]

    # Color classes: fixed across levels so colors mean the same thing as the water rises.
    top = data["block_groups"][level_key(max(levels))]["features"]
    data["breaks"] = {g: color_breaks([f["properties"][g] for f in top]) for g in GROUP_NAMES}

    olu = olu.set_index("olu_id").join(pd.concat(olu_stats, axis=1)).fillna(0.0).reset_index()
    data["olu"] = to_geojson(olu, SIMPLIFY_M["olu"], [c for c in olu.columns if c != "geometry"])

    # Facilities: one layer, each point knows the lowest level that floods it.
    data["facilities"] = json.loads(
        fac.drop(columns=["fac_key", "facility_id"]).to_crs("EPSG:4326").to_json(drop_id=True))
    first_ft = pd.to_numeric(fac["flood_from"])  # NaN = never floods
    is_fire = fac["kind"] == "Fire station"
    for k in data["totals"]:
        hit = first_ft <= float(k)
        data["totals"][k]["fire_flooded"] = int((hit & is_fire).sum())
        data["totals"][k]["hosp_flooded"] = int((hit & ~is_fire).sum())

    data["annotations"] = load_annotations(args.annotations)
    return data


def load_annotations(path):
    if not path.exists():
        return []
    a = pd.read_csv(path, encoding="utf-8")
    if a.empty:
        return []
    a["min_ft"] = a["min_ft"].fillna(0)
    print(f"  {len(a)} map labels from {path.name}")
    return a[["lon", "lat", "min_ft", "title", "text"]].to_dict("records")


# ---------------------------------------------------------------- page

def build_map(data, out):
    m = folium.Map(location=[37.75, -122.25], zoom_start=10, tiles=None,
                   zoom_control=False, control_scale=True, prefer_canvas=True)
    folium.TileLayer(  # light gray basemap, no API key needed
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles &copy; Esri", max_zoom=16).add_to(m)
    m.get_root().title = "Rising water: who ends up in the Bay"
    # encoding="utf-8" matters on Windows, which otherwise reads files as cp1252
    # and turns characters like "–" and "ñ" into garbage.
    css = (ASSETS / "flood_explorer.css").read_text(encoding="utf-8")
    js = (ASSETS / "flood_explorer.js").read_text(encoding="utf-8")
    m.get_root().header.add_child(folium.Element(f"<style>{css}</style>"))
    js = js.replace("__MAP__", m.get_name()).replace("__DATA__", json.dumps(data, separators=(",", ":")))
    m.get_root().script.add_child(folium.Element(js))
    out.parent.mkdir(parents=True, exist_ok=True)
    m.save(out)
    print(f"\nWrote {out} ({out.stat().st_size / 1e6:.1f} MB)")


def check_inputs(args):
    """Stop right away (not after the slow part) if a needed file is missing."""
    need = [ASSETS / "flood_explorer.css", ASSETS / "flood_explorer.js", args.slr_gpkg,
            PROCESSED / "olu_primary.gpkg", PROCESSED / "block_groups_bayarea.gpkg"]
    missing = [str(p) for p in need if not p.exists()]
    if missing:
        sys.exit("Missing files -- add these first:\n  " + "\n  ".join(missing))


def main():
    args = parse_args()
    check_inputs(args)
    data = build_data(args)
    for k, t in sorted(data["totals"].items(), key=lambda kv: float(kv[0])):
        print(f"  {k:>4} ft: {t['people']:>8,} people, {t['road_mi']:>7,.1f} road mi, "
              f"{t['fire_flooded']} fire stations / {t['hosp_flooded']} hospitals flooded")
    build_map(data, args.out)


if __name__ == "__main__":
    main()
