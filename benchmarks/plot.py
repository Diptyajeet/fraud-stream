"""Draw the plots from the saved results.

    python -m benchmarks.plot
"""

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import LogLocator, NullLocator

from benchmarks.analyse import waiting

RESULTS = Path("benchmarks/results")
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
COLORS = {"p50_ms": "#257de0", "p95_ms": "#f47230", "p99_ms": "#00b894"}
plt.rcParams |= {
    "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED, "axes.edgecolor": GRID,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "axes.axisbelow": True,
    "legend.frameon": False,
}


def milliseconds(value, _=None) -> str:
    return f"{value:,.0f} ms" if value < 1000 else f"{value / 1000:,.3g} s"


def draw_latency(summary: dict, path: Path) -> None:
    runs = pd.DataFrame(summary["runs"])
    middle = runs.groupby("rate")[list(COLORS)].median()
    best = summary["max_sustained_per_second"]
    fig, ax = plt.subplots(figsize=(8, 4.8))
    for name, color in COLORS.items():
        ax.plot(middle.index, middle[name], color=color, lw=2, marker="o", ms=8,
                mec="white", mew=2, label=name.removesuffix("_ms"))
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
    ax.yaxis.set_major_formatter(milliseconds)
    ax.yaxis.set_minor_locator(NullLocator())
    low, high = middle.min().min(), middle.max().max()
    ax.set_ylim(low / 1.6, high * 2.2)
    ax.grid(axis="x", visible=False)
    ax.set_xticks(middle.index, [f"{r:,}" for r in middle.index])
    ax.set_xlabel("Transactions sent per second")
    if best and best < middle.index.max():
        ax.axvline(best, color=MUTED, lw=1.5, dashes=(6, 4), zorder=1)
        left = best > middle.index.max() / 2  # write on the side with more room
        ax.annotate(f"Highest rate that\nkept up: {best:,}", (best, 1), (-6 if left else 6, -4),
                    color=MUTED, xycoords=("data", "axes fraction"),
                    textcoords="offset points", ha="right" if left else "left", va="top")
    fig.legend(*ax.get_legend_handles_labels(), loc="upper right", ncols=3,
               bbox_to_anchor=(0.98, 0.95))
    fig.suptitle("Time from sending a transaction to saving its score", x=0.02, ha="left",
                 weight="bold")
    fig.text(0.02, 0.89, f"Median of repeats ({summary['settings']['repeats']} per rate), log scale. "
             "Simulated data, one laptop.", color=MUTED)
    fig.tight_layout(rect=(0, 0, 1, 0.88))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def draw_waiting(summary: dict, timings: pd.DataFrame, path: Path) -> None:
    rates, seconds = summary["settings"]["rates"], summary["settings"]["seconds"]
    columns = min(3, len(rates))
    lines = math.ceil(len(rates) / columns)
    fig, axes = plt.subplots(lines, columns, figsize=(9, 1.2 + 2.4 * lines), sharex=True,
                             sharey=True, squeeze=False)
    runs = {r["run"]: r for r in summary["runs"]}
    for ax, rate in zip(axes.flat, rates):
        mine = [r for r in runs.values() if r["rate"] == rate]
        for run in mine:
            line = waiting(timings[timings["run"] == run["run"]], seconds)
            ax.plot(line["second"], line["waiting"], color=COLORS["p50_ms"], lw=2, alpha=0.7)
        kept = sum(r["sustained"] for r in mine)
        ax.set_title(f"{rate:,} per second: kept up in {kept} of {len(mine)}", fontsize=10,
                     loc="left", color=INK)
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
    for ax in axes.flat[len(rates):]:
        ax.set_visible(False)
    for ax in axes[-1]:
        ax.set_xlabel("Seconds")
    fig.suptitle("Transactions waiting: sent but not yet saved", x=0.02, ha="left", weight="bold")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def draw(results: Path = RESULTS) -> None:
    summary = json.loads((results / "summary.json").read_text())
    draw_latency(summary, results / "latency.png")
    draw_waiting(summary, pd.read_csv(results / "timings.csv.gz"), results / "waiting.png")
    print(f"plots saved in {results}")


if __name__ == "__main__":
    draw()
