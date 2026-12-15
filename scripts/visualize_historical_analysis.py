"""
Makes the three El Niño charts: past high-water rises, RONI vs. rise,
and this winter's predicted tide peaks. Run run_historical_analysis.py first.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "outputs" / "historical_analysis"

NAVY = "#023047"
BLUE = "#219ebc"
LIGHTBLUE = "#8ecae6"
YELLOW = "#ffb703"
ORANGE = "#fb8500"
GRAY = "#5B6573"
GRID = "#D9DEE5"


def label_bars(axis, decimals=2):
    """Add compact value labels to every bar container on an axis."""
    for container in axis.containers:
        axis.bar_label(
            container,
            fmt=f"%.{decimals}f",
            padding=3,
            fontsize=11,
            color=NAVY,
        )

def save(figure, name):
    """Save a chart into outputs/historical_analysis/ and close it"""
    path = DATA_DIR / name
    figure.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    print(path)

def main():
    events = pd.read_csv(DATA_DIR / "historical_event_summary.csv")
    monthly = pd.read_csv(DATA_DIR / "predicted_monthly_peaks.csv")

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 13,
        "axes.edgecolor": GRID,
        "axes.labelcolor": NAVY,
        "xtick.color": GRAY,
        "ytick.color": GRAY,
    })

    # Chart A: event-level high-water anomalies
    figure, axis = plt.subplots(figsize=(8, 5), constrained_layout=True)
    x = np.arange(len(events))
    width = 0.34
    axis.bar(
        x - width / 2,
        events["p95_anomaly_ft"],
        width,
        color=LIGHTBLUE,
        label="95th-percentile anomaly",
    )
    axis.bar(
        x + width / 2,
        events["max_anomaly_ft"],
        width,
        color=YELLOW,
        label="Maximum anomaly",
    )
    axis.axhline(1.0, color=NAVY, linewidth=1.4, linestyle="--", label="+1-ft assumption")
    axis.set_xticks(x, events["event_winter"])
    axis.set_xlabel("El Niño winter (Nov–Mar)")
    axis.set_ylabel("Anomaly versus matched neutral winter (ft)")
    axis.set_ylim(0, max(1.45, events["max_anomaly_ft"].max() + 0.2))
    axis.legend(frameon=False, loc="upper right", fontsize=11)
    axis.grid(axis="y", color=GRID, linewidth=0.7)
    axis.set_axisbelow(True)
    label_bars(axis)
    save(figure, "el_nino_anomalies.png")

    # Chart B: descriptive RONI relationship
    figure, axis = plt.subplots(figsize=(8, 5), constrained_layout=True)
    axis.scatter(
        events["winter_roni"],
        events["p95_anomaly_ft"],
        s=95,
        color=BLUE,
        edgecolor="white",
        linewidth=1.2,
        zorder=3,
    )
    slope, intercept = np.polyfit(events["winter_roni"], events["p95_anomaly_ft"], 1)
    line_x = np.linspace(events["winter_roni"].min() - 0.02, events["winter_roni"].max() + 0.02, 100)
    axis.plot(line_x, slope * line_x + intercept, color=BLUE, linestyle="--", linewidth=1.4)
    correlation = events["winter_roni"].corr(events["p95_anomaly_ft"])
    for _, row in events.iterrows():
        axis.annotate(
            row["event_winter"],
            (row["winter_roni"], row["p95_anomaly_ft"]),
            xytext=(6, 7),
            textcoords="offset points",
            fontsize=11,
            color=NAVY,
        )
    axis.set_xlabel("Winter RONI (mean of NDJ, DJF, JFM)")
    axis.set_ylabel("95th-percentile anomaly (ft)")
    # axis.set_title(f"B. RONI and high-water anomaly (r={correlation:.2f}, n=3)")
    axis.text(
        0.02,
        0.96,
        "Descriptive only: three similarly strong events do not support a predictive slope.",
        transform=axis.transAxes,
        fontsize=11,
        color=GRAY,
        va="top",
    )
    axis.grid(color=GRID, linewidth=0.7)
    axis.set_axisbelow(True)
    save(figure, "el_nino_roni.png")

    # Chart C: monthly predicted astronomical tide peaks
    figure, axis = plt.subplots(figsize=(8, 5), constrained_layout=True)
    station_colors = {
        "Alameda": BLUE,
        "Redwood City": LIGHTBLUE,
        "Richmond": YELLOW,
        "San Francisco": ORANGE,
    }
    for station, color in station_colors.items():
        axis.plot(
            monthly["Month"],
            monthly[station],
            marker="o",
            markersize=5,
            linewidth=2,
            color=color,
            label=station,
        )
    axis.set_xlabel("Month (2026–27 winter)")
    axis.set_ylabel("Monthly maximum (ft above MHHW)")
    axis.legend(frameon=False, ncol=2, fontsize=11)
    axis.grid(axis="y", color=GRID, linewidth=0.7)
    axis.set_axisbelow(True)
    axis.tick_params(axis="x", rotation=25)

    save(figure, "tide_peaks_2026_27.png")

if __name__ == "__main__":
    main()
