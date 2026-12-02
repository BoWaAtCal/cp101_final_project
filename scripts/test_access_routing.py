"""Synthetic checks for access_routing.py (no data needed): python scripts/test_access_routing.py"""
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
from shapely.geometry import LineString, Point, box

sys.path.insert(0, str(Path(__file__).resolve().parent))
import access_routing as ar  # noqa: E402

N, S = 21, 400.0
nid = lambda i, j: i * N + j
nodes = gpd.GeoDataFrame({"osmid": [nid(i, j) for i in range(N) for j in range(N)]},
                         geometry=[Point(1000 + j * S, 1000 + i * S) for i in range(N) for j in range(N)],
                         crs=ar.PROJ).set_index("osmid")


def grid(bridge_row=10):
    rows = []
    for i in range(N):
        for j in range(N):
            for di, dj in ((0, 1), (1, 0)):
                a, b = i + di, j + dj
                if a < N and b < N:
                    g = LineString([nodes.geometry[nid(i, j)], nodes.geometry[nid(a, b)]])
                    br = "yes" if (bridge_row is not None and i == bridge_row and di == 0 and j in (9, 10)) else None
                    for u, v in ((nid(i, j), nid(a, b)), (nid(a, b), nid(i, j))):
                        rows.append(dict(u=u, v=v, travel_time=48.0, geometry=g, bridge=br))
    return gpd.GeoDataFrame(rows, crs=ar.PROJ)


flood = box(4700, 0, 4900, 20000)  # a band that cuts the grid between columns 9 and 10
none = box(-5, -5, -4, -4)
olu = gpd.GeoDataFrame({"olu_name": ["West", "East"]}, geometry=[box(0, 0, 4800, 20000), box(4800, 0, 20000, 20000)], crs=ar.PROJ)
blk = gpd.GeoDataFrame({"GEOID20": list("abcd"), "people": [100.0] * 4, **{f"{g}_people": [10.0] * 4 for g in ar.GROUPS}},
                       geometry=[Point(5400, 2200), Point(5400, 5000), Point(5400, 7000), Point(4300, 5000)], crs=ar.PROJ)
hosp = gpd.GeoDataFrame(geometry=[Point(1800, 5000)], crs=ar.PROJ)


def run(edges, fire, bench=4.0, rule="touch"):
    return ar.analyze(edges, nodes, blk, fire, hosp, none, flood, olu, bench, closure_rule=rule).set_index("GEOID20")


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        check.failed = True


check.failed = False
f_row10 = gpd.GeoDataFrame(geometry=[Point(1800, 5000)], crs=ar.PROJ)
f_row3 = gpd.GeoDataFrame(geometry=[Point(1800, 2200)], crs=ar.PROJ)

r = run(grid(), f_row10)
check("bridge keeps the crossing open (east homes reachable)", np.isfinite(r.loc["b", "fire_t_en"]))
r = run(grid(None), f_row10)
check("no bridge: east homes have no route", (r.loc[["a", "b", "c"], "fire_cat"] == "no route").all())
check("west home unaffected", r.loc["d", "fire_t_en"] == r.loc["d", "fire_t_base"])
r = run(grid(), gpd.GeoDataFrame(geometry=[Point(4800, 5000)], crs=ar.PROJ))
check("a station inside the flood is out of service", (r["fire_cat"] == "no route").all())
r = run(grid(), f_row3, bench=8.0)
check("detour pushes block a across the 8-min benchmark", r.loc["a", "fire_cat"] == "crosses"
      and abs(r.loc["a", "fire_t_base"] - 7.2) < 0.05 and abs(r.loc["a", "fire_t_en"] - 18.4) < 0.05)
check("in_flood_en is False for homes outside the band", not r["in_flood_en"].any())
s = ar.summarize(r)
check("summary adds up (people losing = crosses + no route)",
      abs(s.iloc[-1]["fire_lose_people"] - s.iloc[-1]["fire_crosses"] - s.iloc[-1]["fire_no_route"]) < 1e-6)
# closure rules: a thin band at x 4590..4620. The vertical roads on column 9 (x=4600) are
# fully inside it and close under every rule; the horizontal roads only have an end in it.
graze = box(4590, 0, 4620, 20000)
net = ar.prepare_network(grid(None), nodes)
c_touch = ar.closed_edges(net, graze, "touch").sum()
c_mid = ar.closed_edges(net, graze, "midpoint").sum()
c_half = ar.closed_edges(net, graze, "half").sum()
check(f"touch also closes roads that only graze the flood; midpoint/half do not ({c_touch} vs {c_mid}/{c_half})",
      c_touch > c_mid and c_mid == c_half == 40)
check("weighted percentile", ar.weighted_percentile([1, 2, 3, 4], [1, 1, 1, 1], 0.9) == 4)
print("ALL PASSED" if not check.failed else "SOME FAILED")
sys.exit(1 if check.failed else 0)
