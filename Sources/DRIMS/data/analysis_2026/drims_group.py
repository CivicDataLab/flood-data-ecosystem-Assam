"""Group DRIMS district-level cumulative losses into loss categories.

Input : data/analysis_<year>/cumulative_by_district_<year>.csv  (from drims_analysis.py)
Output: data/analysis_<year>/grouped_losses_by_district_<year>.csv
        (one column per group: Infrastructure, Socio-economic, Life losses)

Groups
  Infrastructure losses : Bridge, Embankment breached, Embankments affected, Roads
  Socio-economic losses : Crop_Area
  Life losses           : Population_affected_Total (PEAK month, not summed),
                          Relief Camps, Human_Live_Lost

Population_affected_Total is a stock (the same people are reported again each
month), so summing months over-counts. drims_analysis.py already stores it as
the highest monthly value per district in the cumulative CSV.

Each group total is the raw sum of its indicators (no normalisation).
Only the group totals are written.

--districts limits the output to the named districts (case-insensitive).
"""
import argparse
from pathlib import Path

import pandas as pd

from Sources.DRIMS.data.analysis_2026.drims_analysis import DRIMS_DIR

GROUPS = {
    "Infrastructure losses": ["Bridge", "Embankment breached", "Embankments affected", "Roads"],
    "Socio-economic losses": ["Crop_Area"],
    "Life losses": ["Population_affected_Total", "Relief Camps", "Human_Live_Lost"],
}
def minmax(col: pd.Series) -> pd.Series:
    """Scale a column to 0-1 across districts (all-zero column stays 0)."""
    rng = col.max() - col.min()
    return (col - col.min()) / rng if rng else col * 0.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--districts", nargs="*", help="only keep these districts")
    args = parser.parse_args()
    year = args.year

    analysis_dir = DRIMS_DIR / "data" / f"analysis_{year}"
    cum = pd.read_csv(analysis_dir / f"cumulative_by_district_{year}.csv", index_col="district")

    # Group total = raw sum of its indicators (no normalisation)
    grouped = pd.DataFrame(index=cum.index)
    for group, cols in GROUPS.items():
        missing = [c for c in cols if c not in cum.columns]
        if missing:
            raise SystemExit(f"{group}: columns missing from cumulative CSV: {missing}")
        grouped[group] = cum[cols].fillna(0).sum(axis=1)

    if args.districts:
        wanted = [d.upper() for d in args.districts]
        grouped.index = grouped.index.str.upper()
        absent = [d for d in wanted if d not in grouped.index]
        if absent:
            print(f"Warning: not found in data: {absent}")
        grouped = grouped.reindex([d for d in wanted if d in grouped.index])

    grouped = grouped.sort_values("Life losses", ascending=False).round(2)

    pd.set_option("display.width", 250)
    print(f"=== Grouped losses by district (raw sums), {year} ===")
    print(grouped.to_string(), "\n")

    suffix = "_selected" if args.districts else ""
    out = analysis_dir / f"grouped_losses_by_district_{year}{suffix}.csv"
    grouped.to_csv(out)
    print(f"CSV written to {out}")

    plot_groups(grouped, analysis_dir / "charts", year, suffix)


def plot_groups(grouped: pd.DataFrame, out_dir: Path, year: int, suffix: str = ""):
    """One horizontal bar chart per loss group, districts sorted high to low."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    BAR, INK, MUTED, GRID, SURFACE = "#2a78d6", "#0b0b0b", "#898781", "#e6e5e1", "#fcfcfb"
    out_dir.mkdir(parents=True, exist_ok=True)

    for group in grouped.columns:
        s = grouped[group].sort_values()  # ascending so the largest bar is on top
        fig, ax = plt.subplots(figsize=(8, 0.32 * len(s) + 1.4), facecolor=SURFACE)
        ax.set_facecolor(SURFACE)
        ax.barh(s.index, s.values, color=BAR, height=0.7)

        # Label only the top 5 values to keep it readable
        for i, (name, v) in enumerate(s.items()):
            if i >= len(s) - 5:
                ax.text(v + s.max() * 0.01, i, f"{v:,.0f}", va="center", fontsize=8, color=INK)

        ax.set_xlim(0, (s.max() or 1) * 1.12)
        ax.set_xlabel("Total (raw sum of indicators)", color=MUTED, fontsize=9)
        ax.set_title(f"{group} by district, {year}", loc="left", color=INK, fontsize=12)
        ax.tick_params(colors=MUTED, labelsize=8, length=0)
        for lbl in ax.get_yticklabels():
            lbl.set_color(INK)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ax.spines.values():
            side.set_visible(False)

        fig.tight_layout()
        path = out_dir / f"{group.split()[0].lower().replace('-', '_')}_losses_{year}{suffix}.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        print(f"Chart written to {path}")


if __name__ == "__main__":
    main()
