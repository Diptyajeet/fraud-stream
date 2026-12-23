"""Summarise raw CSVs without assuming their schema.

Prints counts only, never cell values, so personal fields are not exposed.

    python -m training.explore data/raw/fraudTrain.csv data/raw/fraudTest.csv
    python -m training.explore ... --time-col NAME --label-col NAME
"""

import argparse
from pathlib import Path

import pandas as pd


def describe_columns(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "dtype": df.dtypes.astype(str),
            "missing": df.isna().sum(),
            "unique": df.nunique(),
        }
    )


def fraud_by_month(
    df: pd.DataFrame, time_col: str, label_col: str, unit: str | None = None
) -> pd.DataFrame:
    month = pd.to_datetime(df[time_col], unit=unit).dt.strftime("%Y-%m")
    out = df.groupby(month)[label_col].agg(rows="size", fraud="sum")
    out["fraud_rate"] = out["fraud"] / out["rows"]
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--time-col")
    parser.add_argument("--time-unit", help='"s" if the time column is Unix seconds')
    parser.add_argument("--label-col")
    args = parser.parse_args()

    for path in args.files:
        df = pd.read_csv(path)
        print(f"\n## {path.name}: {len(df):,} rows, {df.duplicated().sum():,} duplicates")
        print(describe_columns(df).to_string())
        if args.time_col:
            times = pd.to_datetime(df[args.time_col], unit=args.time_unit)
            print(f"\nTime range: {times.min()} to {times.max()}")
        if args.label_col:
            print(f"Fraud rate: {df[args.label_col].mean():.4%}")
        if args.time_col and args.label_col:
            by_month = fraud_by_month(df, args.time_col, args.label_col, args.time_unit)
            print(by_month.to_string())


if __name__ == "__main__":
    main()
