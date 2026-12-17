"""Aggregate DRIMS flood losses for one district for calendar year 2026.

Default: Nagaon, January-December 2026 (uses whichever 2026 months exist).

Flow indicators (Bridge, Crop_Area, Roads, ...) are summed over the months.
Population_affected_Total is a stock (the same people are reported again each
month), so the 2026 total uses the PEAK monthly district total instead of a sum.

Output: data/analysis_2026/<district>_losses_<year>.csv
  rows = indicators, columns = each month + "Total <year>"
"""
import argparse
import re

import pandas as pd

from Sources.DRIMS.data.analysis_2026.drims_analysis import DRIMS_DIR, PEAK_VARS, VARIABLES_DIR, load_rc_lookup

INDICATORS = [
    "Bridge",
    "Crop_Area",
    "Embankment breached",
    "Embankments affected",
    "Human_Live_Lost",
    "Population_affected_Total",
    "Relief Camps",
    "Relief Centers",
    "Relief Inmates",
    "Roads",
]

LABELS = {
    "Crop_Area": "Crop_Area (ha)",
    "Embankment breached": "Embankment breached (no. of embankments)",
    "Embankments affected": "Embankments affected (no. of embankments)",
    "Population_affected_Total": "Population_affected_Total (peak)",
}


def load_district_monthly(district: str, object_ids: set) -> pd.DataFrame:
    """Long table of monthly district totals: variable, year, month, value."""
    pattern = re.compile(r"_(\d{4})_(\d{2})\.csv$")
    rows = []
    for var in INDICATORS:
        var_dir = VARIABLES_DIR / var
        if not var_dir.is_dir():
            raise SystemExit(f"Variable folder missing: {var_dir}")
        for csv in sorted(var_dir.glob("*.csv")):
            m = pattern.search(csv.name)
            if not m:
                continue
            df = pd.read_csv(csv)
            value_col = [c for c in df.columns if c != "object_id"][0]
            df = df[df["object_id"].isin(object_ids)]
            rows.append({
                "variable": var,
                "year": int(m.group(1)),
                "month": int(m.group(2)),
                "value": pd.to_numeric(df[value_col], errors="coerce").sum(),
            })
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--district", default="NAGAON")
    parser.add_argument("--year", type=int, default=2026)
    args = parser.parse_args()
    district = args.district.upper()

    lookup = load_rc_lookup()
    ids = set(lookup.loc[lookup["district"].str.upper() == district, "object_id"])
    if not ids:
        raise SystemExit(f"District {district!r} not found. Options: {sorted(lookup['district'].unique())}")
    print(f"{district}: {len(ids)} revenue circles")

    monthly = load_district_monthly(district, ids)
    monthly = monthly[monthly["year"] == args.year]
    if monthly.empty:
        raise SystemExit(f"No data for {args.year}")
    monthly["month_lbl"] = monthly.apply(lambda r: f"{r.year}-{r.month:02d}", axis=1)
    months = sorted(monthly["month_lbl"].unique())
    print(f"Months available for {args.year}: {months}\n")

    # Per month district totals
    table = monthly.pivot_table(index="variable", columns="month_lbl", values="value", aggfunc="sum")
    table = table.reindex(index=INDICATORS, columns=months).fillna(0)

    # Year total: sum flows, peak month for stock variables
    peak = table.index.isin(PEAK_VARS)
    total_name = f"Total {args.year}"
    table[total_name] = table.sum(axis=1)
    table.loc[peak, total_name] = table.loc[peak, months].max(axis=1)

    table = table.rename(index=LABELS)
    table.index.name = "Indicator"

    pd.set_option("display.width", 250)
    pd.set_option("display.float_format", "{:,.2f}".format)
    print(f"=== {district} flood losses, {args.year} ({months[0]} to {months[-1]}) ===")
    print(table.to_string(), "\n")

    out_dir = DRIMS_DIR / "data" / "analysis_2026"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{district.lower()}_losses_{args.year}.csv"
    table.round(2).to_csv(out)
    print(f"CSV written to {out}")


if __name__ == "__main__":
    main()
