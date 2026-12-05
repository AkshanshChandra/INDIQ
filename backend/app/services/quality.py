"""CivicPulse data-quality score (0-100).

A transparent heuristic computed from CivicPulse's own validation results.
It is NOT an official rating by any government body or data publisher.

Components (weights are renormalised when a component does not apply):
  completeness  30%  1 - share of ingested rows with a missing value
  validity      20%  rows passing schema/temporal/geographic checks / rows received
  uniqueness    10%  1 - share of duplicate rows in the latest batch
  timeliness    20%  age of newest observation vs the publisher's update cadence
  geo_match     20%  share of source rows linked to a CivicPulse region
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dataset, DatasetVersion

WEIGHTS = {"completeness": 0.30, "validity": 0.20, "uniqueness": 0.10, "timeliness": 0.20, "geo_match": 0.20}
LABELS = {
    "completeness": "Completeness",
    "validity": "Validity",
    "uniqueness": "Uniqueness",
    "timeliness": "Timeliness",
    "geo_match": "Geographic match",
}
DISCLAIMER = "CivicPulse heuristic computed from its own validation checks. Not an official rating by any government body or data publisher."


def timeliness_score(age_days: float, expected_days: float) -> float:
    """1.0 up to 1.5x the expected cadence, then linear decay to 0 at 10x."""
    lo, hi = expected_days * 1.5, expected_days * 10
    if age_days <= lo:
        return 1.0
    if age_days >= hi:
        return 0.0
    return 1 - (age_days - lo) / (hi - lo)


def _span(days: float) -> str:
    if days < 1:
        hours = days * 24
        return f"{hours:.0f} hour{'s' if round(hours) != 1 else ''}" if hours >= 1 else f"{days * 1440:.0f} min"
    return f"{days:.0f} day{'s' if round(days) != 1 else ''}"


def grade(score: float) -> str:
    return "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D"


def score_components(validation: dict, expected_days: float | None, last_update: datetime | None, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    rows_in = validation.get("rows_in") or 0
    rows_valid = validation.get("rows_valid") or 0
    rejected = validation.get("rows_rejected") or 0
    comps: dict[str, dict] = {}
    if rows_in:
        comps["completeness"] = {"value": max(0.0, 1 - (validation.get("missing_values", 0) / rows_in)),
                                 "detail": f"{validation.get('missing_values', 0):,} of {rows_in:,} rows have no value"}
        comps["validity"] = {"value": rows_valid / max(rows_valid + rejected, 1), "detail": f"{rejected:,} rows rejected by validators"}
        comps["uniqueness"] = {"value": max(0.0, 1 - validation.get("duplicates", 0) / rows_in),
                               "detail": f"{validation.get('duplicates', 0):,} duplicate rows dropped"}
        unmatched = validation.get("unmatched_regions", 0)
        comps["geo_match"] = {"value": max(0.0, 1 - unmatched / rows_in), "detail": f"{unmatched:,} source rows could not be linked to a region"}
    if expected_days and last_update:
        age = (now - last_update).total_seconds() / 86400
        comps["timeliness"] = {"value": timeliness_score(age, expected_days),
                               "detail": f"newest observation is {_span(age)} old; publisher updates every {_span(expected_days)}"}
    if not comps:
        return {"score": None, "grade": None, "components": [], "disclaimer": DISCLAIMER}
    total_w = sum(WEIGHTS[k] for k in comps)
    score = 100 * sum(WEIGHTS[k] * c["value"] for k, c in comps.items()) / total_w
    return {
        "score": round(score, 1),
        "grade": grade(score),
        "components": [
            {"key": k, "label": LABELS[k], "value": round(c["value"] * 100, 1), "weight": round(WEIGHTS[k] / total_w, 3), "detail": c["detail"]}
            for k, c in comps.items()
        ],
        "not_applicable": [LABELS[k] for k in WEIGHTS if k not in comps],
        "disclaimer": DISCLAIMER,
    }


def compute_quality(db: Session, ds: Dataset) -> dict:
    latest = db.scalar(select(DatasetVersion).where(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version_number.desc()).limit(1))
    validation = (latest.validation if latest else {}) or {}
    return score_components(validation, ds.expected_update_days, ds.last_source_update_at)
