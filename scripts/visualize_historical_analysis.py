"""
Makes the El Niño chart of past high-water rises. Run run_historical_analysis.py first.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "outputs" / "historical_analysis"

NAVY = "#023047"
YELLOW = "#ffb703"
GRAY = "#5B6573"
GRID = "#D9DEE5"
BLACK = "#191919"

def label_bars(axis, decimals=2):
    """Add compact value labels to every bar container on an axis."""
    for container in axis.containers:
        axis.bar_label(
            container,
            fmt=f"%.{decimals}f",
            padding=3,
            fontsize=11,
            color=NAVY,
            bbox=dict(facecolor="white", edgecolor="none", pad=1),
        )

def save(figure, name):
    """Save a chart into outputs/historical_analysis/ and close it"""
    path = DATA_DIR / name
    figure.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    print(path)

def main():
    events = pd.read_csv(DATA_DIR / "historical_event_summary.csv")

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 13,
        "axes.edgecolor": GRID,
        "axes.labelcolor": BLACK,
        "xtick.color": GRAY,
        "ytick.color": GRAY,
    })

    # Event-level high-water anomalies
    figure, axis = plt.subplots(figsize=(8, 5), constrained_layout=True)
    x = np.arange(len(events))
    width = 0.34
    axis.axhline(1.0, color=GRAY, linewidth=1.4, linestyle="--", label="+1 ft El Niño boost used in our scenario")
    axis.bar(
        x - width / 2,
        events["p95_anomaly_ft"],
        width,
        color=NAVY,
        label="95th-percentile anomaly",
    )
    axis.bar(
        x + width / 2,
        events["max_anomaly_ft"],
        width,
        color=YELLOW,
        label="Maximum anomaly",
    )
    axis.set_xticks(x, events["event_winter"])
    axis.set_xlabel("El Niño winter (Nov–Mar)")
    axis.set_ylabel("Anomaly versus matched neutral winter (ft)")
    axis.set_ylim(0, max(1.45, events["max_anomaly_ft"].max() + 0.2))
    axis.set_title("Most past El Niño rises stayed below our +1 ft", loc="left", fontsize=15, color=BLACK, fontweight="bold",
    )
    axis.legend(frameon=False, loc="upper right", fontsize=11)
    label_bars(axis)
    save(figure, "el_nino_anomalies.png")

if __name__ == "__main__":
    main()
