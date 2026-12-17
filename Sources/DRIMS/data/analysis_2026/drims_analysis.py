import argparse
import json
import re
from pathlib import Path

import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
DRIMS_DIR = SCRIPT_DIR.parent
REPO_ROOT = DRIMS_DIR.parent.parent
VARIABLES_DIR = DRIMS_DIR / "data" / "variables"
RC_GEOJSON = REPO_ROOT / "Maps" / "Geojson" / "assam_rc_2024-11.geojson"

# Stock variables: the same people are reported again every month, so summing
# months over-counts. For these the PEAK monthly value is used instead of the sum
# (per revenue circle, per district and state-wide).
PEAK_VARS = ["Population_affected_Total"]


def load_rc_lookup() -> pd.DataFrame:
    """object_id -> district / revenue circle name."""
    with open(RC_GEOJSON) as f:
        features = json.load(f)["features"]
    rows = [
        {
            "object_id": ft["properties"]["object_id"],
            "district": ft["properties"]["dtname"],
            "revenue_circle": ft["properties"]["revenue_ci"],
        }
        for ft in features
    ]
    return pd.DataFrame(rows).drop_duplicates("object_id")


def load_year(year: int) -> pd.DataFrame:
    """Long table: object_id, variable, month, value for every CSV of `year`."""
    pattern = re.compile(rf"_{year}_(\d{{2}})\.csv$")
    frames = []
    for var_dir in sorted(p for p in VARIABLES_DIR.iterdir() if p.is_dir()):
        if var_dir.name.startswith("."):
            continue
        for csv in sorted(var_dir.glob(f"*_{year}_*.csv")):
            m = pattern.search(csv.name)
            if not m:
                continue
            df = pd.read_csv(csv)
            value_col = [c for c in df.columns if c != "object_id"][0]
            frames.append(
                pd.DataFrame(
                    {
                        "object_id": df["object_id"],
                        "variable": var_dir.name,
                        "month": int(m.group(1)),
                        "value": pd.to_numeric(df[value_col], errors="coerce"),
                    }
                )
            )
    if not frames:
        raise SystemExit(f"No CSVs found for {year} in {VARIABLES_DIR}")
    return pd.concat(frames, ignore_index=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2026)
    args = parser.parse_args()
    year = args.year

    long = load_year(year)
    lookup = load_rc_lookup()

    months = sorted(int(m) for m in long["month"].unique())
    print(f"Year {year}: months found {months}")
    print(f"Categories with data: {sorted(long['variable'].unique())}\n")

    long = long.merge(lookup, on="object_id", how="left")
    missing = long.loc[long["district"].isna(), "object_id"].nunique()
    if missing:
        print(f"WARNING: {missing} object_ids not in RC geojson -> 'UNKNOWN'")
        long["district"] = long["district"].fillna("UNKNOWN")

    def combine(keys):
        """Sum months for flow variables; peak of monthly totals for PEAK_VARS."""
        monthly_tot = long.groupby(keys + ["variable", "month"])["value"].sum().reset_index()
        peak_mask = monthly_tot["variable"].isin(PEAK_VARS)
        summed = monthly_tot[~peak_mask].groupby(keys + ["variable"])["value"].sum()
        peaked = monthly_tot[peak_mask].groupby(keys + ["variable"])["value"].max()
        return pd.concat([summed, peaked])

    # 1. Per revenue circle per category (sum over months; peak for PEAK_VARS)
    rc_cum = (
        combine(["object_id"]).unstack("variable").fillna(0).reset_index()
    )
    rc_cum = lookup.merge(rc_cum, on="object_id", how="right")
    rc_cum["district"] = rc_cum["district"].fillna("UNKNOWN")

    categories = [c for c in rc_cum.columns
                  if c not in ("object_id", "district", "revenue_circle")]

    # 2. Per district per category (peak of monthly district totals for PEAK_VARS,
    #    not the sum of revenue-circle peaks, which may fall in different months)
    district_cum = (
        combine(["district"]).unstack("variable").fillna(0)[categories]
        .sort_values(
            "Population_affected_Total" if "Population_affected_Total" in categories
            else categories[0],
            ascending=False,
        )
    )

    # 4. Month-by-month state totals (to see how the year built up)
    monthly = long.pivot_table(index="month", columns="variable",
                               values="value", aggfunc="sum").fillna(0)

    # 3. State-wide total per category (peak monthly state total for PEAK_VARS)
    state_total = district_cum.sum()
    for var in PEAK_VARS:
        if var in monthly.columns:
            state_total[var] = monthly[var].max()
    state_total = state_total.rename(f"Assam total {year}")

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 50)
    pd.set_option("display.float_format", "{:,.1f}".format)

    print(f"=== State-wide cumulative losses & damages, {year} ===")
    print(state_total.to_string(), "\n")
    print(f"=== Monthly state totals, {year} ===")
    print(monthly, "\n")
    print(f"=== Cumulative losses & damages by district, {year} ===")
    print(district_cum, "\n")

    out_dir = DRIMS_DIR / "data" / f"analysis_{year}"
    out_dir.mkdir(parents=True, exist_ok=True)
    rc_cum.to_csv(out_dir / f"cumulative_by_revenue_circle_{year}.csv", index=False)
    district_cum.to_csv(out_dir / f"cumulative_by_district_{year}.csv")
    state_total.to_csv(out_dir / f"cumulative_state_total_{year}.csv")
    monthly.to_csv(out_dir / f"monthly_state_totals_{year}.csv")
    print(f"CSVs written to {out_dir}")


if __name__ == "__main__":
    main()
