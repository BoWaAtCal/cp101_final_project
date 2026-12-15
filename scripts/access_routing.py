"""
Emergency access: how much longer is the drive from each block to the nearest
fire station and hospital when the El Nino flood closes roads?

Steps: close flooded roads (bridges stay open), find drive times to the nearest
working facility for the 1.5 ft and 2.5 ft scenarios, label each block by
whether it loses 4-minute fire access, then total people by OLU.
"""

import argparse
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from common import GROUPS, find_layer

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "data"
OUT = REPO_ROOT / "outputs"
PROJ = "EPSG:26910"
BUFFER_M = 804.672  # half a mile
OFF_NETWORK_M = 500  # blocks farther than this from a road node are excluded


# ------------------------------------------------------------------ flood

def load_flood(path, ft, bounds):
    """Ocean-connected flood extent for `ft`, as one valid geometry in EPSG:26910."""
    layers = list(pyogrio.list_layers(path)[:, 0])
    name = find_layer(layers, "slr", ft)
    crs = pyogrio.read_info(path, layer=name)["crs"]
    box = tuple(gpd.GeoSeries([shapely.box(*bounds).buffer(2000)], crs=PROJ).to_crs(crs).total_bounds)
    polygons = gpd.read_file(path, layer=name, bbox=box).to_crs(PROJ)
    geom = shapely.union_all(shapely.make_valid(polygons.geometry.values))
    print(f"  {name}: {len(polygons):,} polygons, {geom.area / 4046.86:,.0f} acres")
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
    # Which road segments the flood closes. rule = touch, midpoint, or half (default: at least half the segment is flooded). Bridges and tunnels never close.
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
    joined = gpd.sjoin(blocks[["geometry"]], olu[["olu_name", "geometry"]], how="left", predicate="within")
    joined = joined[~joined.index.duplicated()]
    name = joined["olu_name"].copy()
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


def summarize(blocks):
    rows = []
    blocks = blocks[~blocks["off_network"]].copy() if "off_network" in blocks.columns else blocks.copy()
    blocks["lose"] = blocks["fire_cat"].isin(["crosses", "no route"])
    for name, group in list(blocks.groupby("olu_name")) + [("ALL STUDY AREA", blocks)]:
        people = group["people"]
        row = {"olu_name": name, "study_people": people.sum(),
               "fire_lose_people": people[group["lose"]].sum(),
               "fire_lose_pct": 100 * people[group["lose"]].sum() / people.sum() if people.sum() else np.nan,
               "fire_crosses": people[group["fire_cat"] == "crosses"].sum(),
               "fire_no_route": people[group["fire_cat"] == "no route"].sum(),
               # directly exposed = the home's own block point is inside the El Nino flood
               # isolated = outside the flood but every road out is closed
               "fire_no_route_inside_flood": people[(group["fire_cat"] == "no route") & group["in_flood_en"]].sum(),
               "fire_no_route_outside_flood": people[(group["fire_cat"] == "no route") & ~group["in_flood_en"]].sum(),
               "fire_already_beyond": people[group["fire_cat"] == "already beyond"].sum(),
               "fire_p90_added_min": weighted_percentile(group["fire_added_min"], people, 0.9),
               "hosp_no_route_people": people[group["hosp_no_route"]].sum(),
               "hosp_p90_added_min": weighted_percentile(group["hosp_added_min"], people, 0.9)}
        for grp in GROUPS:  # groups overlap: do not add these four
            row[f"fire_lose_{grp}"] = group.loc[group["lose"], f"{grp}_people"].sum()
            row[f"study_{grp}"] = group[f"{grp}_people"].sum()
        rows.append(row)
    table = pd.DataFrame(rows)
    allrow = table[table["olu_name"] == "ALL STUDY AREA"]
    table = table[table["olu_name"] != "ALL STUDY AREA"].sort_values("fire_lose_people", ascending=False)
    return pd.concat([table, allrow], ignore_index=True).round(2)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--baseline-ft", type=float, default=1.5)
    parser.add_argument("--elnino-ft", type=float, default=2.5)
    parser.add_argument("--fire-benchmark-min", type=float, default=4.0)
    parser.add_argument("--slr-gpkg", type=Path, default=DATA / "CA_SFBay_slr_final_dist.gpkg")
    parser.add_argument("--closure-rule", choices=["touch", "midpoint", "half"], default="half",
                        help="when a flooded road closes: half = at least half its length is flooded (default), "
                             "midpoint, or touch (any contact; strictest, use as a sensitivity run)")
    parser.add_argument("--include-standby", action="store_true",
                        help="also route to the 2 hospitals with only a Standby ED (sensitivity run)")
    parser.add_argument("--county", nargs="*", help="only blocks in these 3-digit county FIPS (for a quick test)")
    args = parser.parse_args()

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
