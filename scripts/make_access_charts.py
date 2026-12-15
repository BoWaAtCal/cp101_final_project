"""
Makes the two access charts from the access_routing.py results:
  1. People losing fire-station access in each OLU
  2. Vulnerable-group shares among people who lose access, inside vs outside the flood
"""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

plt.rcParams["font.size"] = 13

REPO = Path(__file__).resolve().parents[1]
OUT_DIR = REPO / "outputs"

# color palette
BLUE, ORANGE, YELLOW = "#023047", "#fb8500", "#ffb703"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"

GROUPS = {"age65": "Age 65+", "noveh": "No vehicle",
          "pov150": "Below 150% poverty", "limeng": "Limited English"}
LOSE = ["crosses", "no route"]
MIN_PEOPLE = 100  # OLUs with fewer people losing access are left off chart


def style(ax):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT2, length=0)


def chart_by_olu(olu, tag, bench):
    d = olu[olu.olu_name != "ALL STUDY AREA"].copy()
    d = d[d.fire_lose_people >= MIN_PEOPLE].sort_values("fire_lose_people")

    parts = [("fire_no_route_inside_flood", "No route, lives inside flood zone", BLUE),
             ("fire_no_route_outside_flood", "No route, lives outside flood zone", ORANGE),
             ("fire_crosses", f"Still reachable, but now over {bench:g} min", YELLOW)]

    fig, ax = plt.subplots(figsize=(8, 0.5 * len(d) + 1.5))
    y = np.arange(len(d))
    left = np.zeros(len(d))
    gap = d.fire_lose_people.max() * 0.002
    for col, label, color in parts:
        v = d[col].to_numpy()
        ax.barh(y, np.maximum(v - gap, 0), left=left, height=0.62, color=color, label=label)
        for yi, (l, w) in enumerate(zip(left, v)):
            if w >= d.fire_lose_people.max() * 0.06:
                ax.text(l + w / 2, yi, f"{w:,.0f}", ha="center", va="center", fontsize=11,
                        color="white" if color == BLUE else TEXT)
        left += v
    for yi, total in enumerate(d.fire_lose_people):
        ax.text(total + d.fire_lose_people.max() * 0.012, yi, f"{total:,.0f}", va="center", fontsize=11, color=TEXT)

    ax.set_yticks(y, d.olu_name, fontsize=12, color=TEXT)
    ax.set_xlim(0, d.fire_lose_people.max() * 1.12)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:,.0f}"))
    ax.set_xlabel("People losing fire-station access", color=TEXT2)
    style(ax)
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncol=1, frameon=False,
              fontsize=11, handlelength=1.2, borderaxespad=0.3)
    ax.set_title(f"People who lose 4-minute fire-station access when water rises from 1.5 to 2.5 ft", loc="left", fontsize=14, color=TEXT, pad=78)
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

    fig, ax = plt.subplots(figsize=(8, 5))
    y = np.arange(len(df))[::-1]
    h = 0.34
    ax.barh(y + h / 2 + 0.01, df.inside, height=h - 0.02, color=BLUE,
            label=f"Lose access, live inside the flood zone")
    ax.barh(y - h / 2 - 0.01, df.outside, height=h - 0.02, color=ORANGE,
            label=f"Lose access, live outside the flood zone")
    for yi, r in zip(y, df.itertuples()):
        ax.plot([r.study, r.study], [yi - h - 0.06, yi + h + 0.06], color=TEXT, linewidth=2,
                solid_capstyle="round", zorder=4)
        ax.text(r.inside + 0.3, yi + h / 2, f"{r.inside:.1f}%", va="center", fontsize=11, color=TEXT)
        ax.text(r.outside + 0.3, yi - h / 2, f"{r.outside:.1f}%", va="center", fontsize=11, color=TEXT)
    ax.plot([], [], color=TEXT, linewidth=2, label="Everyone near the flood")
    ax.set_yticks(y, df.group, fontsize=12, color=TEXT)
    ax.set_xlim(0, max(df[["inside", "outside", "study"]].max()) * 1.18)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.0f}%"))
    ax.set_xlabel("Share of people in the group (%)", color=TEXT2)
    style(ax)
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.06), ncol=1, frameon=False,
              fontsize=11, handlelength=1.2, borderaxespad=0.3)
    ax.set_title("Vulnerable-group shares among people losing fire-station access", loc="left", fontsize=14, color=TEXT, pad=88)
    fig.tight_layout()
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
