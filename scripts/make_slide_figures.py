"""
Slide-sized versions of three figures for the "Direct vs. indirect exposure"
slide: large text, no built-in titles or footnotes (the slide headings carry
those), transparent-free white backgrounds.

    python scripts/make_slide_figures.py

Reads outputs/exposure_by_olu_2_5ft.gpkg and the access outputs, so run
exposure_by_olu.py and access_routing.py first.

Outputs (outputs/slides/):
    slide_exposure_map.png         people exposed by OLU at 2.5 ft, map only
    slide_access_by_olu.png        top 6 OLUs by people losing fire-station access
    slide_groups_inside_outside.png  vulnerable-group shares, inside vs outside the flood zone

Colors match the full-size charts: blue = lives inside the flood zone,
orange = lives outside it.
"""

from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import BoundaryNorm
from matplotlib.patches import Patch

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "outputs"
SLIDES = OUT / "slides"
PROCESSED = REPO / "data" / "processed"
TAG = "1p5_2p5ft_fire4min"

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
TEXT, TEXT2, GRID = "#191919", "#555555", "#e6e6e6"
NO_COVERAGE_OLUS = [8, 9, 10, 11, 12, 13]
BINS = [0, 250, 1000, 2500, 5000, 8000, 14000]
GROUPS = {"age65": "Age 65+", "noveh": "No vehicle",
          "pov150": "Below 150%\npoverty", "limeng": "Limited\nEnglish"}

plt.rcParams.update({"font.size": 15, "axes.edgecolor": GRID, "text.color": TEXT,
                     "xtick.color": TEXT2, "ytick.color": TEXT})


def style(ax):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)


def exposure_map():
    olu = gpd.read_file(OUT / "exposure_by_olu_2_5ft.gpkg")
    bg = gpd.read_file(PROCESSED / "svi_bayarea_tracts.gpkg").dissolve()
    no_data = olu["olu_id"].isin(NO_COVERAGE_OLUS)

    fig, ax = plt.subplots(figsize=(8, 9.8))
    bg.plot(ax=ax, color="#f0f0f0", edgecolor="none")
    bins = BINS[:-1] + [max(BINS[-1], olu.people.max())]
    cmap = plt.get_cmap("YlOrRd", len(bins) - 1)
    norm = BoundaryNorm(bins, cmap.N)
    olu[~no_data].plot(ax=ax, column="people", cmap=cmap, norm=norm, edgecolor="#555", lw=0.7)
    olu[no_data].plot(ax=ax, facecolor="white", edgecolor="#999", hatch="///", lw=0.6)

    # Label the top 5; nudge labels off the shoreline so they don't cover it.
    nudge = {"San Rafael": (-14000, 4000), "Napa - Sonoma": (-24000, 6000),
             "Belmont - Redwood": (-19000, -2000), "Stevens": (-6000, -14000),
             "Alameda Creek": (15000, -1000)}
    for r in olu.nlargest(5, "people").itertuples():
        pt = r.geometry.representative_point()
        dx, dy = nudge.get(r.olu_name, (0, 0))
        ax.annotate(f"{r.olu_name}\n{r.people:,.0f}", (pt.x, pt.y), (pt.x + dx, pt.y + dy),
                    fontsize=13, ha="center", va="center", weight="bold",
                    bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#bbb", alpha=0.92),
                    arrowprops=dict(arrowstyle="-", color="#777", lw=1) if (dx or dy) else None)

    x0, y0, x1, y1 = olu.total_bounds
    ax.set_xlim(x0 - 6000, x1 + 6000)
    ax.set_ylim(y0 - 20000, y1 + 3000)
    ax.set_axis_off()
    cb = fig.colorbar(plt.cm.ScalarMappable(cmap=cmap, norm=norm), ax=ax, orientation="horizontal",
                      fraction=0.035, pad=0.01, aspect=30)
    cb.set_ticks(bins, labels=[f"{b:,}" if b < 14000 else f"{b:,.0f}" for b in bins], fontsize=11)
    cb.set_label("People in the 2.5 ft flood zone, by OLU", fontsize=13)
    cb.outline.set_visible(False)
    ax.legend(handles=[Patch(facecolor="white", edgecolor="#999", hatch="///", label="No NOAA data")],
              loc="lower left", fontsize=11, frameon=False)
    return save(fig, "slide_exposure_map.png")


def access_by_olu(top_n=6):
    olu = pd.read_csv(OUT / f"access_by_olu_{TAG}.csv")
    d = olu[olu.olu_name != "ALL STUDY AREA"].nlargest(top_n, "fire_lose_people").iloc[::-1]
    parts = [("fire_no_route_inside_flood", "No route, inside flood zone", BLUE),
             ("fire_no_route_outside_flood", "No route, outside flood zone", ORANGE),
             ("fire_crosses", "Reachable, but over 4 min", AQUA)]
    mx = d.fire_lose_people.max()

    fig, ax = plt.subplots(figsize=(11, 6.2))
    y = np.arange(len(d))
    left = np.zeros(len(d))
    for col, label, color in parts:
        v = d[col].to_numpy()
        ax.barh(y, np.maximum(v - mx * 0.003, 0), left=left, height=0.7, color=color, label=label)
        for yi, (l, w) in enumerate(zip(left, v)):
            if w >= mx * 0.07:
                ax.text(l + w / 2, yi, f"{w:,.0f}", ha="center", va="center", fontsize=13,
                        color="white" if color == BLUE else TEXT)
        left += v
    for yi, t in enumerate(d.fire_lose_people):
        ax.text(t + mx * 0.015, yi, f"{t:,.0f}", va="center", fontsize=15, weight="bold")
    ax.set_yticks(y, d.olu_name, fontsize=15)
    ax.set_xlim(0, mx * 1.13)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:,.0f}"))
    ax.set_xlabel("People losing fire-station access, 1.5 ft → 2.5 ft", color=TEXT2, fontsize=13)
    style(ax)
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncol=3, frameon=False, fontsize=13,
              handlelength=1.1, columnspacing=1.2)
    return save(fig, "slide_access_by_olu.png")


def groups_inside_outside():
    b = pd.read_csv(OUT / f"access_blocks_{TAG}.csv")
    b = b[~b.off_network]
    lose = b[b.fire_cat.isin(["crosses", "no route"])]
    tot = pd.read_csv(OUT / f"access_by_olu_{TAG}.csv").set_index("olu_name").loc["ALL STUDY AREA"]
    ins, out = lose[lose.in_flood_en], lose[~lose.in_flood_en]
    rows = [(label, 100 * ins[f"{g}_people"].sum() / ins.people.sum(),
             100 * out[f"{g}_people"].sum() / out.people.sum(),
             100 * tot[f"study_{g}"] / tot.study_people) for g, label in GROUPS.items()]

    fig, ax = plt.subplots(figsize=(15, 5))
    x = np.arange(len(rows))
    w = 0.36
    for xi, (label, a, o, s) in zip(x, rows):
        ax.bar(xi - w / 2 - 0.01, a, w - 0.02, color=BLUE)
        ax.bar(xi + w / 2 + 0.01, o, w - 0.02, color=ORANGE)
        ax.text(xi - w / 2, a + 0.4, f"{a:.0f}%", ha="center", fontsize=15, weight="bold")
        ax.text(xi + w / 2, o + 0.4, f"{o:.0f}%", ha="center", fontsize=15, weight="bold")
        ax.plot([xi - w - 0.06, xi + w + 0.06], [s, s], color=TEXT, lw=2.5, solid_capstyle="round")
        ax.text(xi + w + 0.09, s, f"area\n{s:.0f}%", va="center", fontsize=11, color=TEXT2,
                linespacing=0.95)
    ax.set_xticks(x, [r[0] for r in rows], fontsize=15)
    ax.set_ylim(0, 24)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(length=0)
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    handles = [Patch(color=BLUE, label=f"Lose access, inside flood zone ({ins.people.sum():,.0f})"),
               Patch(color=ORANGE, label=f"Lose access, outside flood zone ({out.people.sum():,.0f})"),
               plt.Line2D([], [], color=TEXT, lw=2.5, label="Everyone within ½ mile of the flood")]
    ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncol=3, frameon=False,
              fontsize=13, handlelength=1.1)
    return save(fig, "slide_groups_inside_outside.png")


def save(fig, name):
    SLIDES.mkdir(exist_ok=True)
    path = SLIDES / name
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


if __name__ == "__main__":
    for f in (exposure_map, access_by_olu, groups_inside_outside):
        print("Wrote", f())
