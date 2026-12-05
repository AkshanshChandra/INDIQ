"""Temporal validation: parseable, ordered, not implausibly in the future."""

from datetime import UTC, datetime, timedelta

import pandas as pd

from ingestion.validators.report import ValidationReport


def validate_periods(df: pd.DataFrame, report: ValidationReport, *, future_tolerance: timedelta = timedelta(hours=6), stale_after: timedelta | None = None) -> pd.DataFrame:
    df = df.reset_index(drop=True)
    start = pd.to_datetime(df["period_start"], utc=True, errors="coerce")
    end = pd.to_datetime(df["period_end"], utc=True, errors="coerce")
    unparseable = start.isna() | end.isna()
    report.add_issue("unparseable_period", int(unparseable.sum()))

    reversed_ = (end < start) & ~unparseable
    report.add_issue("period_end_before_start", int(reversed_.sum()))

    now = datetime.now(UTC)
    future = (start > pd.Timestamp(now + future_tolerance)) & ~unparseable
    report.add_issue("period_in_future", int(future.sum()))

    keep = ~(unparseable | reversed_ | future)
    report.check("temporal.periods", bool(keep.all()), f"{int((~keep).sum())} rows with invalid periods")
    out = df[keep].copy()
    out["period_start"] = start[keep]
    out["period_end"] = end[keep]

    if stale_after is not None and len(out):
        stale = out["period_start"] < pd.Timestamp(now - stale_after)
        if stale.any():
            out.loc[stale, "quality_flag"] = "stale"
            report.add_issue("stale_observation", int(stale.sum()))
    report.rows_rejected += int((~keep).sum())
    return out
