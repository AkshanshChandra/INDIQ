"""Structural validation of normalised record frames."""

import pandas as pd

from ingestion.validators.report import ValidationReport

RECORD_COLUMNS = ["indicator_id", "region_id", "station_key", "period_start", "period_end", "granularity", "value", "quality_flag", "attributes"]
# fiscal_year: April-March; agri_year: July-June (PLFS); survey: a survey round such as NFHS-5 (2019-21).
GRANULARITIES = {"hour", "day", "month", "season", "year", "census", "fiscal_year", "agri_year", "survey"}

# Physically plausible bounds per indicator (inclusive). Values outside are rejected.
VALUE_BOUNDS: dict[str, tuple[float, float]] = {
    "aqi": (0, 500),
    "rainfall_monthly": (0, 6000),
    "rainfall_annual": (0, 30000),
    "rainfall_jjas": (0, 25000),
    "population_total": (0, 2e9),
    "households_total": (0, 5e8),
    "population_density": (0, 1e5),
    "sex_ratio": (300, 1500),
    "urban_share": (0, 100),
    "area_km2": (0, 4e6),
}
SUBINDEX_BOUNDS = (0, 500)


def register_bounds(bounds: dict[str, tuple[float, float]]) -> None:
    """Adapters declare plausible bounds for their own indicators."""
    VALUE_BOUNDS.update(bounds)


def bounds_for(indicator_id: str) -> tuple[float, float] | None:
    if indicator_id.endswith("_subindex"):
        return SUBINDEX_BOUNDS
    return VALUE_BOUNDS.get(indicator_id)


def validate_records(df: pd.DataFrame, report: ValidationReport, known_indicators: set[str]) -> pd.DataFrame:
    """Return only valid rows; record every rejection reason in the report."""
    missing_cols = [c for c in RECORD_COLUMNS if c not in df.columns]
    report.check("schema.columns", not missing_cols, f"missing columns: {missing_cols}" if missing_cols else "all required columns present")
    if missing_cols:
        raise ValueError(f"Normalised frame missing columns {missing_cols}")

    df = df.reset_index(drop=True)  # masks below are label-based; duplicate labels would corrupt them
    report.rows_in += len(df)
    keep = pd.Series(True, index=df.index)

    unknown = ~df["indicator_id"].isin(known_indicators)
    report.add_issue("unknown_indicator", int(unknown.sum()), next(iter(df.loc[unknown, "indicator_id"]), None))
    keep &= ~unknown

    bad_gran = ~df["granularity"].isin(GRANULARITIES)
    report.add_issue("invalid_granularity", int(bad_gran.sum()))
    keep &= ~bad_gran

    no_place = df["region_id"].isna() & df["station_key"].isna()
    report.add_issue("no_geographic_reference", int(no_place.sum()))
    keep &= ~no_place

    missing = df["value"].isna()
    report.missing_values += int((missing & keep).sum())

    out_of_range = pd.Series(False, index=df.index)
    for ind, grp in df[~missing].groupby("indicator_id"):
        b = bounds_for(str(ind))
        if b is None:
            continue
        bad = (grp["value"] < b[0]) | (grp["value"] > b[1])
        out_of_range.loc[bad[bad].index] = True
        if bad.any():
            report.add_issue("value_out_of_range", int(bad.sum()), f"{ind}={grp.loc[bad, 'value'].iloc[0]}")
    keep &= ~out_of_range
    report.check("schema.value_bounds", not out_of_range.any(), f"{int(out_of_range.sum())} values outside plausible bounds")

    valid = df[keep]
    report.rows_rejected += int((~keep).sum())
    return valid
