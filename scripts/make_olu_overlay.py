"""
Methods figure: how the layers combine into one OLU's exposure numbers.

Six panels for a single OLU (default San Rafael, olu_id 3):
    1. NOAA flood zone (already wet at 0 ft vs newly flooded at the scenario)
    2. Census block groups + ACS 2020-24 population
    3. Overlap: exposed residents per block group (area-weighted)
    4. Exposed residents in the four vulnerable groups (groups overlap)
    5. TIGER roads in the flood zone
    6. All together

Uses the same functions as exposure_by_olu.py, so the totals in the title
match outputs/exposure_by_olu_<scenario>.csv. The script checks this and
stops if they differ.

Usage:
    python scripts/make_olu_overlay.py                  # San Rafael, 2.5 ft
    python scripts/make_olu_overlay.py --olu-id 22      # Santa Clara Valley
    python scripts/make_olu_overlay.py --slr-gpkg data/san_rafael_flood_clip.gpkg

--slr-gpkg can point at a smaller file that holds only the two NOAA "_slr_"
layers needed (0 ft and the scenario) clipped around the OLU.

Output:
    outputs/overlay_<olu name>_<scenario>.png
"""

import argparse
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyogrio
import shapely
from matplotlib.colors import BoundaryNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exposure_by_olu as ex  # noqa: E402

GROUP_LABELS = {"age65": "Age 65+", "noveh": "No vehicle", "pov150": "Below 150% poverty",
                "limeng": "Limited English"}
GROUP_COLORS = {"age65": "#6A51A3", "noveh": "#2171B5", "pov150": "#CB181D", "limeng": "#238B45"}
WET_COLOR, FLOOD_COLOR, OLU_EDGE, ROAD_FLOOD = "#BCCAD6", "#4F8FC4", "#222222", "#C0392B"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--olu-id", type=int, default=3)
    p.add_argument("--scenario-ft", type=float, default=2.5)
    p.add_argument("--slr-gpkg", type=Path, default=ex.DATA / "CA_SFBay_slr_final_dist.gpkg")
    p.add_argument("--block-groups", type=Path, default=ex.PROCESSED / "block_groups_bayarea.gpkg")
    p.add_argument("--pop-col", default="pop")
    p.add_argument("--include-low", action="store_true")
    return p.parse_args()


def read_wet_today(path, olu):
    """NOAA 0 ft layer (already wet at today's high tide), for context only."""
    layers = list(pyogrio.list_layers(path)[:, 0])
    name = ex.find_layer(layers, "slr", 0.0)
    if name is None:
        return None
    crs = pyogrio.read_info(path, layer=name)["crs"]
    g = gpd.read_file(path, layer=name, bbox=tuple(olu.to_crs(crs).total_bounds)).to_crs(ex.TARGET_CRS)
    g["geometry"] = shapely.make_valid(g.geometry.values)
    return gpd.clip(g[g.geom_type.isin(["Polygon", "MultiPolygon", "GeometryCollection"])], olu)


def frame(ax, olu, pad=600):
    x0, y0, x1, y1 = olu.total_bounds
    ax.set_xlim(x0 - pad, x1 + pad)
    ax.set_ylim(y0 - pad, y1 + pad)
    ax.set_axis_off()
    ax.set_facecolor("#F2F1ED")
    olu.boundary.plot(ax=ax, color=OLU_EDGE, linewidth=1.4, zorder=6)


def main():
    args = parse_args()
    tag = f"{args.scenario_ft:g}ft".replace(".", "_")

    olu_all = gpd.read_file(ex.PROCESSED / "olu_primary.gpkg")[["olu_id", "olu_name", "geometry"]]
    olu = olu_all[olu_all.olu_id == args.olu_id].reset_index(drop=True)
    name = olu.olu_name.iloc[0]
    print(f"{name} (olu_id {args.olu_id}), {args.scenario_ft:g} ft")

    svi = gpd.read_file(ex.PROCESSED / "svi_bayarea_tracts.gpkg")
    roads = gpd.read_file(ex.PROCESSED / "roads_bayarea.gpkg")
    pop, _ = ex.load_population(args, svi)
    flood = ex.load_flood(args, olu)
    wet = read_wet_today(args.slr_gpkg, olu)

    # Same calculations as exposure_by_olu.py
    people = ex.area_weighted_people(pop, flood, "").iloc[0]
    road_mi = ex.road_miles(roads, flood, "").iloc[0]["road_mi"]
    flood_acres = flood.area.sum() / ex.M2_PER_ACRE

    csv = ex.OUT_DIR / f"exposure_by_olu_{tag}.csv"
    if csv.exists():
        ref = pd.read_csv(csv).set_index("olu_id").loc[args.olu_id]
        for label, mine, theirs in [("people", people["people"], ref["people"]),
                                    ("road_mi", road_mi, ref["road_mi"])]:
            if abs(mine - theirs) > 0.5:
                sys.exit(f"{label} {mine:,.2f} does not match {csv.name} ({theirs:,.2f}); re-run exposure_by_olu.py")
        print(f"  matches {csv.name}: {people['people']:,.0f} people, {road_mi:.1f} road mi")

    # Per-block-group pieces for the maps
    bg = gpd.clip(pop, olu.buffer(1500))
    pieces = gpd.overlay(pop, flood, how="intersection", keep_geom_type=True)
    pieces["exposed"] = pieces["pop"] * pieces.area / pieces["unit_area"]
    bg = bg.merge(pieces.groupby("GEOID")["exposed"].sum(), on="GEOID", how="left").fillna({"exposed": 0})
    road_hits = ex.clip_lines(roads, flood)
    roads_near = gpd.clip(roads, olu.buffer(1500))

    fig, axes = plt.subplots(2, 3, figsize=(19, 13))
    fig.patch.set_facecolor("white")
    fig.suptitle(f"{name} OLU at {args.scenario_ft:g} ft above MHHW: how the layers combine  ·  "
                 f"{people['people']:,.0f} residents exposed (area-weighted)  ·  "
                 f"{flood_acres:,.0f} acres flooded  ·  {road_mi:.1f} road mi",
                 fontsize=15, x=0.01, ha="left")

    # 1. Flood zone
    ax = axes[0, 0]
    frame(ax, olu)
    flood.plot(ax=ax, color=FLOOD_COLOR, zorder=2)
    if wet is not None and len(wet):
        wet.plot(ax=ax, color=WET_COLOR, zorder=3)
    ax.set_title(f"1. NOAA flood zone at {args.scenario_ft:g} ft (+ SFEI OLU outline)", loc="left")
    ax.legend(handles=[Patch(color=WET_COLOR, label="Already wet at today's high tide (0 ft)"),
                       Patch(color=FLOOD_COLOR, label=f"Flooded at {args.scenario_ft:g} ft"),
                       Line2D([], [], color=OLU_EDGE, label=f"{name} OLU")],
              loc="lower left", fontsize=8.5)

    # 2. Block groups + population
    ax = axes[0, 1]
    frame(ax, olu)
    bg.plot(ax=ax, column="pop", cmap="Greys", vmin=0, vmax=max(3000, bg["pop"].max()),
            edgecolor="#777", linewidth=0.4, zorder=1,
            legend=True, legend_kwds={"label": "Residents per block group (ACS 2020–24)",
                                      "orientation": "horizontal", "shrink": 0.6, "pad": 0.02})
    flood.boundary.plot(ax=ax, color=FLOOD_COLOR, linewidth=0.8, zorder=3)
    ax.set_title("2. Census block groups + ACS population", loc="left")
    ax.legend(handles=[Line2D([], [], color=FLOOD_COLOR, label="Flood zone edge")], loc="lower left", fontsize=8.5)

    # 3. Exposed residents per block group
    ax = axes[0, 2]
    frame(ax, olu)
    bounds = [0, 50, 250, 1000, 2000, max(2001, np.ceil(bg["exposed"].max() / 100) * 100)]
    norm = BoundaryNorm(bounds, plt.get_cmap("Oranges").N)
    bg.plot(ax=ax, column="exposed", cmap="Oranges", norm=norm, edgecolor="#999", linewidth=0.4, zorder=1,
            legend=True, legend_kwds={"label": "Exposed residents per block group",
                                      "orientation": "horizontal", "shrink": 0.6, "pad": 0.02})
    ax.set_title("3. Overlap: people counted exposed (area-weighted)", loc="left")
    ax.text(0.02, 0.02, "A block group that is 40% flooded\ncontributes 40% of its residents.",
            transform=ax.transAxes, fontsize=8.5, va="bottom",
            bbox=dict(facecolor="white", edgecolor="#ccc", boxstyle="round,pad=0.3"))

    # 4. Vulnerable groups
    ax = axes[1, 0]
    vals = [people[f"{g}_people"] for g in GROUP_LABELS]
    bars = ax.barh(list(GROUP_LABELS.values())[::-1], vals[::-1],
                   color=[GROUP_COLORS[g] for g in list(GROUP_LABELS)[::-1]])
    ax.bar_label(bars, labels=[f"{v:,.0f}" for v in vals[::-1]], padding=4, fontsize=10)
    ax.set_xlim(0, max(vals) * 1.25)
    ax.set_title("4. Exposed residents in each vulnerable group", loc="left")
    ax.set_xlabel("People (groups overlap, do not add)")
    ax.spines[["top", "right"]].set_visible(False)
    ax.text(0.98, 0.98, "Exposed people in each block group × that block\ngroup's ACS 2020–24 share, summed over the OLU",
            transform=ax.transAxes, ha="right", va="top", fontsize=8.5, color="#555")

    # 5. Roads
    ax = axes[1, 1]
    frame(ax, olu)
    if wet is not None and len(wet):
        wet.plot(ax=ax, color=WET_COLOR, alpha=0.6, zorder=1)
    flood.plot(ax=ax, color="#D6DEE6", zorder=1)
    roads_near.plot(ax=ax, color="#9A9A9A", linewidth=0.4, zorder=2)
    road_hits.plot(ax=ax, color=ROAD_FLOOD, linewidth=1.6, zorder=3)
    ax.set_title("5. TIGER roads", loc="left")
    ax.legend(handles=[Line2D([], [], color="#9A9A9A", label="Roads"),
                       Line2D([], [], color=ROAD_FLOOD, lw=2, label=f"Roads in flood zone ({road_mi:.1f} mi)")],
              loc="lower left", fontsize=8.5)

    # 6. All together
    ax = axes[1, 2]
    frame(ax, olu)
    bg.plot(ax=ax, column="exposed", cmap="Oranges", norm=norm, alpha=0.75, edgecolor="#aaa", linewidth=0.3, zorder=1)
    flood.plot(ax=ax, color=FLOOD_COLOR, alpha=0.35, zorder=2)
    road_hits.plot(ax=ax, color=ROAD_FLOOD, linewidth=1.4, zorder=3)
    ax.set_title("6. All together", loc="left")

    fig.text(0.01, 0.005,
             "Sources: NOAA OCM sea level rise (ocean-connected '_slr_' layers), ACS 2020–24 block groups, "
             "TIGER 2025 roads, SFEI Adaptation Atlas OLUs. Population is spread evenly over each block group's "
             "area, which overcounts where block groups include marsh or industrial land.",
             fontsize=8.5, color="#555")
    plt.tight_layout(rect=(0, 0.02, 1, 0.96))
    out = ex.OUT_DIR / f"overlay_{name.lower().replace(' - ', '_').replace(' ', '_')}_{tag}.png"
    plt.savefig(out, dpi=150, bbox_inches="tight")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
