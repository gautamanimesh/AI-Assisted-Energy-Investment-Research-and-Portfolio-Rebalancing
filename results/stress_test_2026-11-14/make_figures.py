"""Rebuild the report figures of the 2026-11-14 stress test from run/.

    python results/stress_test_2026-11-14/make_figures.py [output_folder]

Writes stress_hedge_ratios.png and stress_cumulative.png (7.4 in wide, report layout)
into a NEW folder (default: figures_rebuilt/ next to this script). Never overwrites.
"""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
RUN = HERE / "run"
WINDOWS = {"oil_crash": ("2014-06-20", "2016-02-11", "Oil crash 2014–16"),
           "covid": ("2020-02-19", "2020-06-30", "COVID 2020"),
           "ukraine_2022": ("2022-02-24", "2022-12-30", "Ukraine 2022")}
COLORS = {"none": "#8b8e88", "static_ols": "#2a78d6", "rolling_ols_126": "#eb6834", "rolling_ols_252": "#1baf7a",
          "ewma_094": "#eda100", "gjr_dcc": "#e87ba4"}
LABELS = {"none": "No hedge", "static_ols": "Static OLS", "rolling_ols_126": "Rolling OLS 126d",
          "rolling_ols_252": "Rolling OLS 252d", "ewma_094": "EWMA 0.94", "gjr_dcc": "GJR-DCC"}
DYN = ["rolling_ols_126", "rolling_ols_252", "ewma_094", "gjr_dcc"]

plt.rcParams.update({"font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8, "legend.fontsize": 7.5,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#e4e3dc",
                     "grid.linewidth": 0.6, "axes.edgecolor": "#9a9a92", "savefig.dpi": 300})


def ny(index):
    return pd.DatetimeIndex(pd.to_datetime(index, utc=True)).tz_convert("America/New_York").tz_localize(None).normalize()


def main(out):
    out.mkdir(parents=True, exist_ok=False)

    fig, axes = plt.subplots(2, 1, figsize=(7.4, 3.6), sharex=True, gridspec_kw={"height_ratios": [1.3, 1]})
    last = list(WINDOWS)[-1]
    for ax, hedge, name in zip(axes, ["USO", "UNG"], ["Oil hedge h (USO)", "Gas hedge h (UNG)"]):
        for start, end, _ in WINDOWS.values():
            ax.axvspan(pd.Timestamp(start), pd.Timestamp(end), color="#e0eeec", zorder=0)
        for method in DYN:
            frame = pd.read_csv(RUN / f"{last}_{method}_target_hedges.csv", index_col=0)
            ax.plot(ny(frame.index), frame[hedge], color=COLORS[method], lw=0.9, label=LABELS[method])
        for window, (start, end, _) in WINDOWS.items():
            static = pd.read_csv(RUN / f"{window}_static_ols_target_hedges.csv", index_col=0)
            ax.plot([pd.Timestamp(start), pd.Timestamp(end)], [static[hedge].iloc[0]] * 2, color=COLORS["static_ols"],
                    lw=1.6, ls=(0, (4, 2)), label=LABELS["static_ols"] if window == "oil_crash" else None)
        ax.axhline(0, color="#9a9a92", lw=0.6)
        ax.set_ylabel(name, fontsize=7)
    axes[0].legend(ncol=5, loc="upper left", frameon=False, bbox_to_anchor=(0, 1.22))
    axes[1].xaxis.set_major_locator(mdates.YearLocator())
    axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.tight_layout()
    fig.savefig(out / "stress_hedge_ratios.png")
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(7.4, 2.5))
    for ax, (window, (_, _, title)) in zip(axes, WINDOWS.items()):
        for method in ["none", "static_ols"] + DYN:
            frame = pd.read_csv(RUN / f"{window}_{method}_returns.csv", index_col=0)
            ax.plot(ny(frame.index), (1 + frame["net_hedged"]).cumprod(), color=COLORS[method],
                    lw=1.6 if method == "none" else 0.9, label=LABELS[method])
        ax.axhline(1, color="#9a9a92", lw=0.6)
        ax.set_title(title)
        months = [1, 7] if window == "oil_crash" else range(1, 13, 2 if window == "ukraine_2022" else 1)
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=months))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
        ax.tick_params(axis="x", labelsize=6.5)
    axes[0].set_ylabel("Growth of $1")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, ncol=6, loc="lower center", frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(out / "stress_cumulative.png")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "figures_rebuilt")
