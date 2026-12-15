"""
Makes the map of people exposed by OLU and a bar chart of the top 12 OLUs.
Run exposure_by_olu.py first.

    python scripts/make_exposure_map.py
"""

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm
from matplotlib.patches import Patch
from matplotlib.colors import ListedColormap

from common import GROUP_LABELS

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED = REPO_ROOT / "data" / "processed"
OUT_DIR = REPO_ROOT / "outputs"

# These OLUs (Carquinez + Suisun) fall outside NOAA's SF Bay file: Shown hatched as "no data"
# rather than shaded as zero.
NO_COVERAGE_OLUS = [8, 9, 10, 11, 12, 13]

# Color classes for people exposed.
BINS = [0, 250, 1000, 2500, 5000, 8000, 14000]
LABEL_MIN_PEOPLE = 2000
TOP_N = 12
plt.rcParams["font.size"] = 13
# Four vulnerable groups from ACS 2020-24 block groups (they overlap, so they are drawn side by side, not stacked or added).
GROUP_COLORS = {"age65": "#219ebc", "noveh": "#023047", "pov150": "#ffb703", "limeng": "#fb8500"}
GROUPS = [(g, label, GROUP_COLORS[g]) for g, label in GROUP_LABELS.items()]

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scenario-ft", type=float, default=2.5)
    args = p.parse_args()
    tag = f"{args.scenario_ft:g}ft".replace(".", "_")

    olu = gpd.read_file(OUT_DIR / f"exposure_by_olu_{tag}.gpkg")
    background = gpd.read_file(PROCESSED / "svi_bayarea_tracts.gpkg").dissolve()  # 9-county outline
    no_data = olu["olu_id"].isin(NO_COVERAGE_OLUS)

    fig, ax = plt.subplots(figsize=(8, 9), dpi=150)

    # Map
    background.plot(ax=ax, color="#f2f2f2", edgecolor="none")
    BINS[-1] = max(BINS[-1], olu["people"].max())  # make sure the top class holds the max
    cmap = ListedColormap(["#e0aaff", "#c77dff", "#7b2cbf", "#3c096c", "#240046", "#10002b"])
    norm = BoundaryNorm(BINS, cmap.N)
    olu[~no_data].plot(ax=ax, column="people", cmap=cmap, norm=norm, edgecolor="#444", lw=0.6)
    olu[no_data].plot(ax=ax, facecolor="white", edgecolor="#888", hatch="///", lw=0.6)

    for _, r in olu[olu["people"] >= LABEL_MIN_PEOPLE].iterrows():
        pt = r.geometry.representative_point()
        ax.annotate(f"{r.olu_name}\n{r.people:,.0f}", (pt.x, pt.y), fontsize=8, ha="center",
                    va="center", weight="bold",
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.7))

    x0, y0, x1, y1 = olu.total_bounds
    ax.set_xlim(x0 - 5000, x1 + 5000)
    ax.set_ylim(y0 - 5000, y1 + 5000)
    ax.set_axis_off()
    fig.colorbar(plt.cm.ScalarMappable(cmap=cmap, norm=norm), ax=ax, shrink=0.45, pad=0.01, label="People in the flood zone (area-weighted; manual breaks)")
    ax.legend(handles=[Patch(facecolor="white", edgecolor="#888", hatch="///",
                             label="No NOAA coverage in SF Bay file\n(Suisun / Carquinez, in CA_Delta file)")],
              loc="lower left", fontsize=10)
    ax.set_title(f"People in the {args.scenario_ft:g} ft flood zone by OLU", loc="left", fontsize=14)
    out = OUT_DIR / f"exposure_map_{tag}.png"
    fig.savefig(out, bbox_inches="tight")
    print(f"Wrote {out}")

    # ---- Top OLUs, total exposed with the four vulnerable groups beside it
    fig, bx = plt.subplots(figsize=(8, 9), dpi=150)
    top = olu[~no_data].sort_values("people").tail(TOP_N)
    y = np.arange(len(top))
    h = 0.15
    bx.barh(y, top["people"], height=0.78, color="#eeeeee", label="All exposed people")
    for k, (g, label, color) in enumerate(GROUPS):
        bx.barh(y + (k - 1.5) * h, top[f"{g}_people"], height=h, color=color, label=label)
    bx.set_yticks(y, top["olu_name"])
    for i, r in enumerate(top.itertuples()):
        bx.text(r.people + 150, i, f"{r.people:,.0f}  |  {r.road_mi:.0f} road mi",
                va="center", fontsize=10)
    bx.set_xlim(0, top["people"].max() * 1.75)
    bx.set_xlabel("People exposed (groups overlap)")
    bx.legend(loc="lower right", fontsize=10)
    bx.set_title(f"Top {TOP_N} OLUs by people in the {args.scenario_ft:g} ft flood zone", loc="left", fontsize=14)
    bx.spines[["top", "right"]].set_visible(False)
    out = OUT_DIR / f"exposure_top_olus_{tag}.png"
    fig.savefig(out, bbox_inches="tight")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
