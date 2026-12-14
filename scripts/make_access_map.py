"""
Map 2 (interactive, animated): who loses quick access to a fire station or
hospital when El Nino floods the roads.

Reads the routing results from scripts/access_routing.py (one point per census
block near the flood) and shows them for the two water levels it compares:
the King Tide alone (1.5 ft) and King Tide + El Nino (2.5 ft). A slider with a
play button switches between them; the layout, icons and flood zone match Map 1
(scripts/make_flood_explorer.py).

Usage (from the repo root, venv active):
    python scripts/make_access_map.py
    python scripts/make_access_map.py --access outputs/access_blocks_FAKE.gpkg   # test data

Inputs:
    outputs/access_blocks_1p5_2p5ft_fire4min.gpkg   from scripts/access_routing.py
    data/processed/map_cache/level_1.5.pkl, level_2.5.pkl
                                     flood shapes from Map 1 (built here if missing)
    data/processed/olu_primary.gpkg, hospitals_bayarea.gpkg, fire_stations_bayarea.gpkg

Columns used from the routing file (EPSG:26910 points):
    GEOID20, people, age65_people, noveh_people, pov150_people, limeng_people,
    olu_name, fire_t_base, fire_t_en, hosp_t_base, hosp_t_en, fire_cat, off_network
    Times are drive minutes; empty (NaN) = no route.

Output:
    outputs/maps/access_map.html
"""

import argparse
import json
import sys
from pathlib import Path

import folium
import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_flood_explorer as fe  # noqa: E402  (same flood levels, facilities, helpers)

REPO_ROOT = fe.REPO_ROOT
PROCESSED = fe.PROCESSED
ASSETS = fe.ASSETS
OUT_HTML = REPO_ROOT / "outputs" / "maps" / "access_map.html"
DEFAULT_ACCESS = REPO_ROOT / "outputs" / "access_blocks_1p5_2p5ft_fire4min.gpkg"

NEEDED_COLS = ["GEOID20", "people", "age65_people", "noveh_people", "pov150_people", "limeng_people",
               "olu_name", "fire_t_base", "fire_t_en", "hosp_t_base", "hosp_t_en", "fire_cat"]
GROUPS = {k: v for k, v in fe.GROUP_NAMES.items()}  # people + the 4 groups
HOSP_BINS = [10, 20, 30]  # minutes, for coloring hospital drive times


def parse_args():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--access", type=Path, default=DEFAULT_ACCESS,
                   help="routing output from access_routing.py (default: the 1.5 vs 2.5 ft, 4-min run)")
    p.add_argument("--baseline-ft", type=float, default=1.5)
    p.add_argument("--elnino-ft", type=float, default=2.5)
    p.add_argument("--fire-benchmark-min", type=float, default=4.0)
    p.add_argument("--slr-gpkg", type=Path, default=fe.DATA / "CA_SFBay_slr_final_dist.gpkg")
    p.add_argument("--annotations", type=Path, default=fe.DATA / "map_annotations.csv")
    p.add_argument("--out", type=Path, default=OUT_HTML)
    p.add_argument("--rebuild", action="store_true", help="recompute the cached flood levels")
    return p.parse_args()


def check_inputs(args):
    """Stop right away if something is missing, with a hint on how to make it."""
    problems = []
    for f in [ASSETS / "flood_explorer.css", ASSETS / "access_map.css", ASSETS / "access_map.js",
              PROCESSED / "olu_primary.gpkg"]:
        if not f.exists():
            problems.append(f"missing {f}")
    if not args.access.exists():
        problems.append(f"missing {args.access}\n    (Enzo's routing output. To test without it: "
                        "python scripts/make_fake_access_blocks.py, then add "
                        "--access outputs/access_blocks_FAKE.gpkg)")
    if problems:
        sys.exit("Can't build the access map yet:\n  " + "\n  ".join(problems))


# ---------------------------------------------------------------- data

def load_access(path):
    b = gpd.read_file(path)
    missing = [c for c in NEEDED_COLS if c not in b.columns]
    if missing:
        sys.exit(f"{path.name} is missing columns {missing}. Found: {list(b.columns)}")
    n0 = len(b)
    if "off_network" in b.columns:  # homes too far from any road: times are meaningless
        b = b[~b["off_network"].astype(bool)]
    print(f"  {len(b):,} blocks ({n0 - len(b):,} off-network dropped), {b['people'].sum():,.0f} people")
    return b.to_crs(fe.ex.TARGET_CRS)


def fire_status(t, bench):
    """0 = within the benchmark, 1 = beyond it, 2 = no route."""
    return np.where(t.isna(), 2, np.where(t > bench, 1, 0))


def summarize(b, bench):
    """Numbers for the stats box: per level, and the change between levels."""
    out = {}
    for key, col in (("base", "fire_t_base"), ("en", "fire_t_en")):
        st = fire_status(b[col], bench)
        h = b[col.replace("fire", "hosp")]
        out[key] = {
            "fire": {name: {g: round(float(b.loc[st == code, g].sum())) for g in GROUPS}
                     for code, name in enumerate(["within", "beyond", "no_route"])},
            "hosp_no_route": round(float(b.loc[h.isna(), "people"].sum())),
            "hosp_over_30": round(float(b.loc[h > 30, "people"].sum())),
        }
    lose = b["fire_cat"].isin(["crosses", "no route"])
    added = (b["hosp_t_en"] - b["hosp_t_base"]).dropna()
    w = b.loc[added.index, "people"]
    order = np.argsort(added.to_numpy())
    cw = np.cumsum(w.to_numpy()[order])
    p90 = float(added.to_numpy()[order][np.searchsorted(cw, 0.9 * cw[-1])]) if len(cw) else 0.0
    out["change"] = {
        "study_people": round(float(b["people"].sum())),
        "lose_fire": {g: round(float(b.loc[lose, g].sum())) for g in GROUPS},
        "hosp_p90_added": round(p90, 1),
    }
    return out


def per_olu(b, bench):
    """Per shoreline zone, for the click popups."""
    rows = {}
    for name, g in b.groupby("olu_name"):
        r = {"people": round(float(g["people"].sum()))}
        for key, col in (("base", "fire_t_base"), ("en", "fire_t_en")):
            st = fire_status(g[col], bench)
            r[f"beyond@{key}"] = round(float(g.loc[st == 1, "people"].sum()))
            r[f"noroute@{key}"] = round(float(g.loc[st == 2, "people"].sum()))
        r["lose"] = round(float(g.loc[g["fire_cat"].isin(["crosses", "no route"]), "people"].sum()))
        rows[name] = r
    return rows


def blocks_geojson(b):
    """Small GeoJSON: short property names, rounded numbers, null = no route."""
    pts = b.to_crs("EPSG:4326")
    feats = []
    for r, x, y in zip(pts.itertuples(index=False), pts.geometry.x, pts.geometry.y):
        t = lambda v: None if pd.isna(v) else round(float(v), 1)  # noqa: E731
        feats.append({"type": "Feature",
                      "geometry": {"type": "Point", "coordinates": [round(x, 5), round(y, 5)]},
                      "properties": {"id": r.GEOID20, "z": r.olu_name, "p": round(float(r.people), 1),
                                     "f0": t(r.fire_t_base), "f1": t(r.fire_t_en),
                                     "h0": t(r.hosp_t_base), "h1": t(r.hosp_t_en)}})
    return {"type": "FeatureCollection", "features": feats}


def build_data(args):
    print("Loading routing results")
    b = load_access(args.access)
    bench = args.fire_benchmark_min

    print("Flood zones and facilities (cached from Map 1 when available)")
    olu = gpd.read_file(PROCESSED / "olu_primary.gpkg")[["olu_id", "olu_name", "geometry"]]
    fac = fe.load_facilities(olu)
    src = fe.Sources(olu)
    levels = [args.baseline_ft, args.elnino_ft]
    keys = ["base", "en"]
    flood, flooded = {}, {}
    for key, lv in zip(keys, levels):
        print(f"Water level {lv:g} ft")
        r = fe.compute_level(lv, args, src, fac)
        flood[key] = r["flood"]
        flooded[key] = set(r["flooded_facilities"])

    # facility flags: which of the two scenarios each one is flooded in
    fac["flood_from"] = None
    fac.loc[fac["fac_key"].isin(flooded["en"]), "flood_from"] = 1
    fac.loc[fac["fac_key"].isin(flooded["base"]), "flood_from"] = 0

    oluj = olu.copy()
    stats = per_olu(b, bench)
    for col in ["people", "beyond@base", "noroute@base", "beyond@en", "noroute@en", "lose"]:
        oluj[col] = oluj["olu_name"].map(lambda n: stats.get(n, {}).get(col, 0))

    return {
        "levels": [f"{lv:g}" for lv in levels],
        "keys": keys,
        "labels": {"base": "King Tide", "en": "King Tide + El Niño"},
        "bench": bench,
        "hosp_bins": HOSP_BINS,
        "groups": GROUPS,
        "flood": flood,
        "blocks": blocks_geojson(b),
        "olu": fe.to_geojson(oluj, fe.SIMPLIFY_M["olu"],
                             ["olu_name", "people", "beyond@base", "noroute@base", "beyond@en", "noroute@en", "lose"]),
        "facilities": json.loads(fac.drop(columns=["fac_key", "facility_id"]).to_crs("EPSG:4326")
                                 .to_json(drop_id=True)),
        "totals": summarize(b, bench),
        "annotations": fe.load_annotations(args.annotations),
    }


# ---------------------------------------------------------------- page

def build_map(data, out):
    m = folium.Map(location=[37.75, -122.25], zoom_start=10, tiles=None,
                   zoom_control=False, control_scale=True, prefer_canvas=True)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles &copy; Esri", max_zoom=16).add_to(m)
    m.get_root().title = "Flooded roads: who loses quick access to help"
    # encoding="utf-8" matters on Windows (otherwise characters like "–" get garbled)
    css = "\n".join((ASSETS / f).read_text(encoding="utf-8") for f in ["flood_explorer.css", "access_map.css"])
    js = (ASSETS / "access_map.js").read_text(encoding="utf-8")
    m.get_root().header.add_child(folium.Element(f"<style>{css}</style>"))
    js = js.replace("__MAP__", m.get_name()).replace("__DATA__", json.dumps(data, separators=(",", ":")))
    m.get_root().script.add_child(folium.Element(js))
    out.parent.mkdir(parents=True, exist_ok=True)
    m.save(out)
    print(f"\nWrote {out} ({out.stat().st_size / 1e6:.1f} MB)")


def main():
    args = parse_args()
    check_inputs(args)
    data = build_data(args)
    t = data["totals"]
    print(f"  study area: {t['change']['study_people']:,} people")
    for key, lv in zip(data["keys"], data["levels"]):
        f = t[key]["fire"]
        print(f"  {lv:>4} ft: fire station > {data['bench']:g} min: {f['beyond']['people']:,}, "
              f"no route: {f['no_route']['people']:,}")
    print(f"  lose fire access going {data['levels'][0]} -> {data['levels'][1]} ft: "
          f"{t['change']['lose_fire']['people']:,} people")
    build_map(data, args.out)


if __name__ == "__main__":
    main()
