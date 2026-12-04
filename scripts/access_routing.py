"""
Emergency-service access: how much longer is the drive from each home block to
the nearest fire station and hospital when El Nino floods the roads?

    python scripts/access_routing.py                       # baseline 1.5 ft vs El Nino 2.5 ft
    python scripts/access_routing.py --baseline-ft 1.5 --elnino-ft 2.5 --fire-benchmark-min 4

Inputs (road network: fetch_osm_inputs.py; blocks: prep_blocks.py; facilities: fetch_facilities.py, see docs/facilities.md):
    data/raw/osm/drive_network.graphml          OSM drive network with free-flow travel_time (s)
    data/processed/fire_stations_bayarea.gpkg   578 fire stations (OSM, deduplicated) -- scripts/fetch_facilities.py
    data/processed/hospitals_bayarea.gpkg       hospitals with a licensed emergency department
                                                (HCAI listing); the 69 with ed_routing=True are used
                                                (--include-standby adds the 2 standby EDs)
    data/processed/blocks_bayarea.gpkg          populated blocks (points) with people + 4 group counts
    data/processed/olu_primary.gpkg             the 30 OLUs
    data/CA_SFBay_slr_final_dist.gpkg           NOAA layers (ocean-connected "_slr_" layers)

METHOD
  Study area  = El Nino flood extent (ocean-connected NOAA layer) + 0.5 mile (805 m).
                Homes = blocks whose point lies in the study area. Each block is
                labeled with its OLU (inside it, else nearest OLU within 0.5 mi,
                else "outside OLUs").
  Roads       = full drive network. In each scenario every road segment with at
                least half its length inside the flood extent is removed (rule
                "half"; --closure-rule touch/midpoint are sensitivity runs; in the
                Marin test all three gave results within about 10% of each other), EXCEPT bridges and tunnels
                (kept: the flood layer is a bathtub model that does not know they
                span the water). A fire station or hospital that lies inside the
                flood extent is out of service in that scenario.
  Times       = free-flow drive minutes to the nearest working facility of each
                kind (multi-source Dijkstra), same snap node for a block in both
                scenarios. t_base for the baseline layer, t_en for El Nino.
  Fire stations (benchmark B, default 4 min; run again with 8):
        stays within    t_en <= B
        crosses         t_base <= B < t_en   (was inside the benchmark, now outside)
        already beyond  t_base > B           (outside before the flood too)
        no route        no road path to any working station in El Nino
      "People losing access" = crosses + no route.
  Hospitals   = minutes added (t_en - t_base); no threshold; "no route" counted.
  Summary     = people-weighted 90th percentile of minutes added per OLU; OLUs
                ranked by number of people losing fire-station access, with the
                percent of the OLU's study-area people and the P90 beside it.
                No composite score. The four vulnerable groups are summed
                separately (they overlap).

LIMITS (say these in the report): free-flow speeds, no traffic or emergency
vehicle speeds, no depth-dependent passability (a flooded road is closed at any
depth), NFPA 1710's 4-min benchmark is voluntary and is travel time only.

Outputs:
    outputs/access_blocks_<base>_<en>.csv / .gpkg    one row per block
    outputs/access_by_olu_<base>_<en>.csv            the ranking table
"""

import argparse
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "data"
OUT = REPO_ROOT / "outputs"
PROJ = "EPSG:26910"
BUFFER_M = 804.672  # half a mile
OFF_NETWORK_M = 500  # blocks farther than this from a road node are excluded
GROUPS = ["age65", "noveh", "pov150", "limeng"]


# ------------------------------------------------------------------ flood

def find_layer(layers, kind, ft):
    for name in layers:
        m = re.search(rf"_{kind}_(\d+)(?:[_.](\d+))?ft", name, re.IGNORECASE)
        if m and float(f"{m.group(1)}.{m.group(2) or 0}") == ft:
            return name
    raise ValueError(f"No {kind} {ft} ft layer found in {layers}")


def load_flood(path, ft, bounds):
    """Ocean-connected flood extent for `ft`, as one valid geometry in EPSG:26910."""
    layers = list(pyogrio.list_layers(path)[:, 0])
    name = find_layer(layers, "slr", ft)
    crs = pyogrio.read_info(path, layer=name)["crs"]
    box = tuple(gpd.GeoSeries([shapely.box(*bounds).buffer(2000)], crs=PROJ).to_crs(crs).total_bounds)
    g = gpd.read_file(path, layer=name, bbox=box).to_crs(PROJ)
    geom = shapely.union_all(shapely.make_valid(g.geometry.values))
    print(f"  {name}: {len(g):,} polygons, {geom.area / 4046.86:,.0f} acres")
    return geom


# ------------------------------------------------------------------ network

def is_span(series):
    """True where an OSM bridge/tunnel tag says the road spans something.

    Missing tags must count as NOT a span. (With pandas 3 string dtype a missing
    value stays missing through astype(str), so fill it first.) 'building_passage'
    is a road through a building, not a structure that stays open over water."""
    s = series.fillna("").astype(str).str.lower()
    plain = s.isin(["", "nan", "none", "no", "false", "0", "building_passage"])
    return ~plain


def prepare_network(edges, nodes):
    """edges: GeoDataFrame with u, v, travel_time (s), geometry, optional bridge/tunnel (EPSG:26910).
    nodes: GeoDataFrame indexed by node id. Returns arrays used by the routing."""
    idx = pd.Index(nodes.index)
    u = idx.get_indexer(edges["u"])
    v = idx.get_indexer(edges["v"])
    keep = (u >= 0) & (v >= 0)
    span = np.zeros(len(edges), bool)
    for col in ("bridge", "tunnel"):
        if col in edges.columns:
            span |= is_span(edges[col]).to_numpy()
    w = np.maximum(edges["travel_time"].to_numpy(float), 0.1)
    xy = np.column_stack([nodes.geometry.x.to_numpy(), nodes.geometry.y.to_numpy()])
    return dict(u=u[keep], v=v[keep], w=w[keep], span=span[keep], geom=edges.geometry.iloc[np.flatnonzero(keep)],
                n=len(nodes), xy=xy, tree=cKDTree(xy))


def closed_edges(net, flood, rule="touch"):
    """Boolean mask: edges closed by the flood (bridges/tunnels never close).

    rule "touch"    closes any edge that touches the flood extent (the strictest rule)
         "midpoint" closes an edge only if its midpoint is inside the flood
         "half"     closes an edge only if at least half its length is inside the flood
    """
    mask = np.zeros(len(net["u"]), bool)
    if flood is not None and not flood.is_empty:
        idx = net["geom"].sindex.query(flood, predicate="intersects")
        if rule == "touch" or len(idx) == 0:
            mask[idx] = True
        else:
            shapely.prepare(flood)
            sub = net["geom"].iloc[idx]
            if rule == "midpoint":
                mid = sub.interpolate(0.5, normalized=True)
                ok = shapely.contains_xy(flood, mid.x.to_numpy(), mid.y.to_numpy())
            elif rule == "half":
                inter = shapely.length(shapely.intersection(sub.values, flood))
                ok = inter >= 0.5 * sub.length.to_numpy()
            else:
                raise ValueError(f"unknown closure rule {rule!r}")
            mask[idx[ok]] = True
    return mask & ~net["span"]


def minutes_to_nearest(net, closed, source_nodes):
    """Drive minutes from every node to the nearest source node, using only open edges.
    inf where no path exists (or there are no sources)."""
    if len(source_nodes) == 0:
        return np.full(net["n"], np.inf)
    ok = ~closed
    df = pd.DataFrame({"a": net["v"][ok], "b": net["u"][ok], "w": net["w"][ok]})  # reversed edges
    df = df.groupby(["a", "b"], as_index=False)["w"].min()  # csr would otherwise SUM parallel edges
    A = csr_matrix((df["w"], (df["a"], df["b"])), shape=(net["n"], net["n"]))
    d = dijkstra(A, directed=True, indices=np.unique(source_nodes), min_only=True)
    return d / 60.0


def snap(net, pts):
    d, i = net["tree"].query(np.column_stack([pts.geometry.x, pts.geometry.y]))
    return i, d


# ------------------------------------------------------------------ classification

def classify_fire(t_base, t_en, bench):
    cat = np.full(len(t_en), "stays within", dtype=object)
    cat[t_en > bench] = "crosses"
    cat[~np.isfinite(t_en)] = "no route"
    cat[(t_base > bench) & np.isfinite(t_en)] = "already beyond"
    # t_base is inf and t_en is inf too -> was unreachable before the flood as well
    cat[~np.isfinite(t_base) & ~np.isfinite(t_en)] = "already beyond"
    return cat


def weighted_percentile(values, weights, q):
    v = np.asarray(values, float)
    w = np.asarray(weights, float)
    ok = np.isfinite(v) & (w > 0)
    if not ok.any():
        return np.nan
    v, w = v[ok], w[ok]
    o = np.argsort(v)
    cw = np.cumsum(w[o])
    return float(v[o][np.searchsorted(cw, q * cw[-1])])


def label_olu(blocks, olu):
    j = gpd.sjoin(blocks[["geometry"]], olu[["olu_name", "geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated()]
    name = j["olu_name"].copy()
    miss = name.isna()
    if miss.any():
        near = gpd.sjoin_nearest(blocks.loc[miss, ["geometry"]], olu[["olu_name", "geometry"]],
                                 how="left", max_distance=BUFFER_M)
        near = near[~near.index.duplicated()]
        name.loc[miss] = near["olu_name"]
    return name.fillna("outside OLUs")


# ------------------------------------------------------------------ analysis

def analyze(edges, nodes, blocks, fire, hosp, flood_base, flood_en, olu, bench, snap_max_m=300, closure_rule="half"):
    net = prepare_network(edges, nodes)
    study = shapely.simplify(flood_en, 5).buffer(BUFFER_M)
    blocks = blocks.iloc[blocks.sindex.query(study, predicate="intersects")].copy()
    blocks["olu_name"] = label_olu(blocks, olu)
    print(f"  study area: {len(blocks):,} blocks, {blocks['people'].sum():,.0f} people")

    node_of, d = snap(net, blocks)
    blocks["snap_m"] = d
    node_of = np.asarray(node_of)

    closed = {"base": closed_edges(net, flood_base, closure_rule), "en": closed_edges(net, flood_en, closure_rule)}
    print(f"  closure rule '{closure_rule}': closed road segments: baseline {closed['base'].sum():,}, El Nino {closed['en'].sum():,} "
          f"of {len(net['u']):,} (bridges/tunnels kept)")

    def facility_nodes(fac, flood):
        if len(fac) == 0:
            return np.array([], int)
        i, dist = snap(net, fac)
        near = dist <= snap_max_m  # drop facilities far from any road in the network
        inside = fac.geometry.intersects(flood).to_numpy() if flood is not None else np.zeros(len(fac), bool)
        return i[near & ~inside]

    res = {}
    for kind, fac in (("fire", fire), ("hosp", hosp)):
        for s, fl in (("base", flood_base), ("en", flood_en)):
            src = facility_nodes(fac, fl)
            print(f"  {kind}/{s}: {len(src):,} of {len(fac):,} facilities working and on the network")
            res[(kind, s)] = minutes_to_nearest(net, closed[s], src)[node_of]

    out = blocks.copy()
    out["fire_t_base"], out["fire_t_en"] = res[("fire", "base")], res[("fire", "en")]
    out["hosp_t_base"], out["hosp_t_en"] = res[("hosp", "base")], res[("hosp", "en")]
    out["fire_cat"] = classify_fire(out["fire_t_base"].to_numpy(), out["fire_t_en"].to_numpy(), bench)
    out["fire_added_min"] = out["fire_t_en"] - out["fire_t_base"]
    out["hosp_added_min"] = out["hosp_t_en"] - out["hosp_t_base"]
    out["hosp_no_route"] = ~np.isfinite(out["hosp_t_en"]) & np.isfinite(out["hosp_t_base"])
    # A block whose nearest road node is far away is not really on the network we
    # downloaded (edge of the region, marsh, island): its time would be meaningless.
    shapely.prepare(flood_en)
    out["in_flood_en"] = shapely.contains_xy(flood_en, out.geometry.x.to_numpy(), out.geometry.y.to_numpy())
    out["off_network"] = out["snap_m"] > OFF_NETWORK_M
    if out["off_network"].any():
        print(f"  WARNING: {int(out['off_network'].sum())} blocks ({out.loc[out['off_network'], 'people'].sum():,.0f} people) "
              f"are more than {OFF_NETWORK_M:g} m from a road node; they are left out of the summary (off_network=True)")
    return out


def summarize(b):
    rows = []
    b = b[~b["off_network"]].copy() if "off_network" in b.columns else b.copy()
    b["lose"] = b["fire_cat"].isin(["crosses", "no route"])
    for name, g in list(b.groupby("olu_name")) + [("ALL STUDY AREA", b)]:
        p = g["people"]
        r = {"olu_name": name, "study_people": p.sum(),
             "fire_lose_people": p[g["lose"]].sum(),
             "fire_lose_pct": 100 * p[g["lose"]].sum() / p.sum() if p.sum() else np.nan,
             "fire_crosses": p[g["fire_cat"] == "crosses"].sum(),
             "fire_no_route": p[g["fire_cat"] == "no route"].sum(),
             # directly exposed = the home's own block point is inside the El Nino flood;
             # isolated = outside the flood but every road out is closed
             "fire_no_route_inside_flood": p[(g["fire_cat"] == "no route") & g["in_flood_en"]].sum(),
             "fire_no_route_outside_flood": p[(g["fire_cat"] == "no route") & ~g["in_flood_en"]].sum(),
             "fire_already_beyond": p[g["fire_cat"] == "already beyond"].sum(),
             "fire_p90_added_min": weighted_percentile(g["fire_added_min"], p, 0.9),
             "hosp_no_route_people": p[g["hosp_no_route"]].sum(),
             "hosp_p90_added_min": weighted_percentile(g["hosp_added_min"], p, 0.9)}
        for grp in GROUPS:  # groups overlap: do not add these four
            r[f"fire_lose_{grp}"] = g.loc[g["lose"], f"{grp}_people"].sum()
            r[f"study_{grp}"] = g[f"{grp}_people"].sum()
        rows.append(r)
    t = pd.DataFrame(rows)
    allrow = t[t["olu_name"] == "ALL STUDY AREA"]
    t = t[t["olu_name"] != "ALL STUDY AREA"].sort_values("fire_lose_people", ascending=False)
    return pd.concat([t, allrow], ignore_index=True).round(2)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--baseline-ft", type=float, default=1.5)
    p.add_argument("--elnino-ft", type=float, default=2.5)
    p.add_argument("--fire-benchmark-min", type=float, default=4.0)
    p.add_argument("--slr-gpkg", type=Path, default=DATA / "CA_SFBay_slr_final_dist.gpkg")
    p.add_argument("--closure-rule", choices=["touch", "midpoint", "half"], default="half",
                   help="when a flooded road closes: half = at least half its length is flooded (default), "
                        "midpoint, or touch (any contact; strictest, use as a sensitivity run)")
    p.add_argument("--include-standby", action="store_true",
                   help="also route to the 2 hospitals with only a Standby ED (sensitivity run)")
    p.add_argument("--county", nargs="*", help="only blocks in these 3-digit county FIPS (for a quick test)")
    args = p.parse_args()

    import osmnx as ox
    print("Loading")
    G = ox.load_graphml(DATA / "raw" / "osm" / "drive_network.graphml")
    nodes, edges = ox.graph_to_gdfs(G)
    nodes, edges = nodes.to_crs(PROJ), edges.reset_index().to_crs(PROJ)
    fire = gpd.read_file(DATA / "processed" / "fire_stations_bayarea.gpkg").to_crs(PROJ)
    hosp = gpd.read_file(DATA / "processed" / "hospitals_bayarea.gpkg").to_crs(PROJ)
    if not args.include_standby:
        hosp = hosp[hosp["ed_routing"].astype(bool)]
    blocks = gpd.read_file(DATA / "processed" / "blocks_bayarea.gpkg").to_crs(PROJ)
    if args.county:
        blocks = blocks[blocks["bg"].str[2:5].isin(args.county)]
    olu = gpd.read_file(DATA / "processed" / "olu_primary.gpkg")[["olu_name", "geometry"]].to_crs(PROJ)
    print(f"  {len(nodes):,} nodes, {len(edges):,} edges, {len(fire)} fire stations, {len(hosp)} hospitals, "
          f"{len(blocks):,} blocks")

    print("Flood extents")
    bounds = tuple(nodes.total_bounds)
    flood_base = load_flood(args.slr_gpkg, args.baseline_ft, bounds)
    flood_en = load_flood(args.slr_gpkg, args.elnino_ft, bounds)

    print("Routing")
    res = analyze(edges, nodes, blocks, fire, hosp, flood_base, flood_en, olu, args.fire_benchmark_min,
                  closure_rule=args.closure_rule)
    table = summarize(res)

    tag = f"{args.baseline_ft:g}_{args.elnino_ft:g}ft_fire{args.fire_benchmark_min:g}min".replace(".", "p")
    if args.closure_rule != "half":
        tag += f"_{args.closure_rule}"
    if args.include_standby:
        tag += "_standby"
    OUT.mkdir(exist_ok=True)
    flat = res.copy()
    for c in ("fire_t_base", "fire_t_en", "hosp_t_base", "hosp_t_en", "fire_added_min", "hosp_added_min"):
        flat[c] = flat[c].replace([np.inf, -np.inf], np.nan).round(2)
    flat.drop(columns="geometry").to_csv(OUT / f"access_blocks_{tag}.csv", index=False)
    flat.to_file(OUT / f"access_blocks_{tag}.gpkg", driver="GPKG")
    table.to_csv(OUT / f"access_by_olu_{tag}.csv", index=False)
    print(f"\nWrote outputs/access_blocks_{tag}.csv/.gpkg and access_by_olu_{tag}.csv")
    print(table.head(10)[["olu_name", "study_people", "fire_lose_people", "fire_lose_pct", "fire_no_route",
                          "fire_no_route_inside_flood", "fire_p90_added_min", "hosp_p90_added_min"]].to_string(index=False))


if __name__ == "__main__":
    main()
