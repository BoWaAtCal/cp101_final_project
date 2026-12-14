"""
Two charts of who loses emergency access between the 1.5 ft King Tide and the
2.5 ft King Tide + El Nino scenario. Built from the access_routing.py outputs,
so no GIS re-run is needed.

    python scripts/make_access_charts.py
    python scripts/make_access_charts.py --tag 1p5_2p5ft_fire8min    # 8-minute sensitivity run

Inputs:
    outputs/access_by_olu_<tag>.csv
    outputs/access_blocks_<tag>.csv

Outputs:
    outputs/access_loss_by_olu_<tag>.png
        People losing fire-station access in each OLU, split into: no road
        route and living inside the 2.5 ft flood zone; no road route but living
        outside it; still reachable but now beyond the time benchmark.
    outputs/access_groups_inside_outside_<tag>.png
        Share of each vulnerable group among people who lose fire-station
        access, inside vs outside the flood zone, against the study-area share.
        Groups overlap, so shares are compared within a group, never summed.

"Inside the flood zone" means the census block's point is inside the 2.5 ft
NOAA polygon (the access analysis's own definition).
"""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
OUT_DIR = REPO / "outputs"

# Reference categorical palette, slots 1-3 (validated: adjacent CVD dE 12.6,
# normal-vision dE 28.1; slots 2-3 are below 3:1 contrast, so every bar is
# value-labelled).
BLUE, ORANGE, YELLOW = "#023047", "#fb8500", "#ffb703"
GRAY = "#8a8a8a"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"

GROUPS = {"age65": "Age 65+", "noveh": "No vehicle",
          "pov150": "Below 150% poverty", "limeng": "Limited English"}
LOSE = ["crosses", "no route"]
MIN_PEOPLE = 100  # OLUs with fewer people losing access are listed in a note


def style(ax):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT2, length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def chart_by_olu(olu, tag, bench):
    d = olu[olu.olu_name != "ALL STUDY AREA"].copy()
    small = d[(d.fire_lose_people > 0) & (d.fire_lose_people < MIN_PEOPLE)]
    d = d[d.fire_lose_people >= MIN_PEOPLE].sort_values("fire_lose_people")
    tot = olu[olu.olu_name == "ALL STUDY AREA"].iloc[0]

    parts = [("fire_no_route_inside_flood", "No route, lives inside flood zone", BLUE),
             ("fire_no_route_outside_flood", "No route, lives outside flood zone", ORANGE),
             ("fire_crosses", f"Still reachable, but now over {bench:g} min", YELLOW)]

    fig, ax = plt.subplots(figsize=(11, 0.48 * len(d) + 2.4))
    y = np.arange(len(d))
    left = np.zeros(len(d))
    gap = d.fire_lose_people.max() * 0.002  # thin surface gap between segments
    for col, label, color in parts:
        v = d[col].to_numpy()
        ax.barh(y, np.maximum(v - gap, 0), left=left, height=0.62, color=color, label=label)
        for yi, (l, w) in enumerate(zip(left, v)):
            if w >= d.fire_lose_people.max() * 0.06:
                ax.text(l + w / 2, yi, f"{w:,.0f}", ha="center", va="center", fontsize=8.5,
                        color="white" if color == BLUE else TEXT)
        left += v
    for yi, (total, pct) in enumerate(zip(d.fire_lose_people, d.fire_lose_pct)):
        ax.text(total + d.fire_lose_people.max() * 0.012, yi,
                f"{total:,.0f}  ({pct:.0f}% of OLU study-area residents)" if pct >= 1 else
                f"{total:,.0f}  (<1% of OLU study-area residents)",
                va="center", fontsize=9, color=TEXT)

    ax.set_yticks(y, d.olu_name, fontsize=10, color=TEXT)
    ax.set_xlim(0, d.fire_lose_people.max() * 1.42)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:,.0f}"))
    ax.set_xlabel("People losing fire-station access", color=TEXT2)
    style(ax)
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncol=3, frameon=False,
              fontsize=9.5, handlelength=1.2, borderaxespad=0.3)
    fig.suptitle(f"Who loses fire-station access, 1.5 ft King Tide → 2.5 ft King Tide + El Niño"
                 f"  ·  {tot.fire_lose_people:,.0f} people Bay-wide",
                 x=0.01, ha="left", fontsize=13, color=TEXT)
    note = (f"\"Losing access\" = within {bench:g} min of a fire station at 1.5 ft, but over {bench:g} min or no "
            f"route at 2.5 ft. Free-flow drive times on the OSM road network; flooded roads closed, bridges kept.")
    if len(small):
        note += "\nAlso losing access (under 100 people): " + ", ".join(
            f"{r.olu_name} {r.fire_lose_people:,.0f}" for r in small.sort_values(
                "fire_lose_people", ascending=False).itertuples()) + "."
    fig.text(0.01, 0.005, note, fontsize=8.5, color=TEXT2, va="bottom")
    fig.tight_layout(rect=(0, 0.06 if len(small) else 0.04, 1, 0.95))
    out = OUT_DIR / f"access_loss_by_olu_{tag}.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out


def chart_groups(blocks, olu, tag, bench):
    b = blocks[~blocks.off_network]
    lose = b[b.fire_cat.isin(LOSE)]
    tot = olu[olu.olu_name == "ALL STUDY AREA"].iloc[0]
    sets = {"inside": lose[lose.in_flood_en], "outside": lose[~lose.in_flood_en]}
    n = {k: v.people.sum() for k, v in sets.items()}
    rows = []
    for g, label in GROUPS.items():
        rows.append({"group": label,
                     "inside": 100 * sets["inside"][f"{g}_people"].sum() / n["inside"],
                     "outside": 100 * sets["outside"][f"{g}_people"].sum() / n["outside"],
                     "study": 100 * tot[f"study_{g}"] / tot.study_people})
    df = pd.DataFrame(rows)

    fig, ax = plt.subplots(figsize=(12, 5.6))
    y = np.arange(len(df))[::-1]
    h = 0.34
    ax.barh(y + h / 2 + 0.01, df.inside, height=h - 0.02, color=BLUE,
            label=f"Lose access, live inside flood zone ({n['inside']:,.0f} people)")
    ax.barh(y - h / 2 - 0.01, df.outside, height=h - 0.02, color=ORANGE,
            label=f"Lose access, live outside flood zone ({n['outside']:,.0f} people)")
    for yi, r in zip(y, df.itertuples()):
        ax.plot([r.study, r.study], [yi - h - 0.06, yi + h + 0.06], color=TEXT, linewidth=2,
                solid_capstyle="round", zorder=4)
        ax.text(r.inside + 0.3, yi + h / 2, f"{r.inside:.1f}%", va="center", fontsize=9.5, color=TEXT)
        ax.text(r.outside + 0.3, yi - h / 2, f"{r.outside:.1f}%", va="center", fontsize=9.5, color=TEXT)
        ax.text(r.study, yi + h + 0.1, f"study area {r.study:.1f}%", ha="center", va="bottom",
                fontsize=8, color=TEXT2)
    ax.plot([], [], color=TEXT, linewidth=2, label="Everyone within ½ mile of the flood (948,733 people)")
    ax.set_yticks(y, df.group, fontsize=10.5, color=TEXT)
    ax.set_xlim(0, max(df[["inside", "outside", "study"]].max()) * 1.18)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.0f}%"))
    ax.set_xlabel("Share of people in the group", color=TEXT2)
    style(ax)
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.06), ncol=3, frameon=False,
              fontsize=9, handlelength=1.2, borderaxespad=0.3)
    fig.suptitle("People cut off inside the flood zone are more often low-income and limited-English",
                 x=0.01, ha="left", fontsize=13, color=TEXT)
    fig.text(0.01, 0.005,
             f"People losing fire-station access ({bench:g}-min benchmark), 1.5 ft → 2.5 ft. Inside/outside = whether "
             "the census block's point is in the 2.5 ft flood zone.\nACS 2020–24 block-group shares applied to block "
             "populations. Groups overlap: compare bars within a group, don't add across groups. "
             "No vehicle and limited English are household shares applied to people.",
             fontsize=8.5, color=TEXT2, va="bottom")
    fig.tight_layout(rect=(0, 0.08, 1, 0.93))
    out = OUT_DIR / f"access_groups_inside_outside_{tag}.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out, df, n


def main():
    p = argparse.ArgumentParser(description="Charts of lost emergency access")
    p.add_argument("--tag", default="1p5_2p5ft_fire4min",
                   help="suffix of the access_routing.py outputs to read")
    args = p.parse_args()
    bench = float(args.tag.split("fire")[-1].replace("min", "")) if "fire" in args.tag else 4

    olu = pd.read_csv(OUT_DIR / f"access_by_olu_{args.tag}.csv")
    blocks = pd.read_csv(OUT_DIR / f"access_blocks_{args.tag}.csv")

    # The block file and the OLU table must agree before anything is drawn.
    lose_blocks = blocks[~blocks.off_network & blocks.fire_cat.isin(LOSE)].people.sum()
    lose_table = olu.loc[olu.olu_name == "ALL STUDY AREA", "fire_lose_people"].iloc[0]
    if abs(lose_blocks - lose_table) > 1:
        raise SystemExit(f"Block file ({lose_blocks:,.0f}) and OLU table ({lose_table:,.0f}) disagree")

    print(f"Wrote {chart_by_olu(olu, args.tag, bench)}")
    out, df, n = chart_groups(blocks, olu, args.tag, bench)
    print(f"Wrote {out}")
    print(df.round(1).to_string(index=False))


if __name__ == "__main__":
    main()
