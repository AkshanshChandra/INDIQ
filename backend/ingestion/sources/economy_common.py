"""Shared helpers for the economic indicator adapters (MoSPI, NITI Aayog).

* State-name resolution that refuses pre-merger units instead of silently mapping them to a successor.
* Reference-period helpers (fiscal year, agricultural year, calendar year, survey round).
* Territory rule for Jammu & Kashmir / Ladakh (reorganised 31 October 2019).
* Indicator categories are written by every economy adapter so navigation works whichever runs first.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models import IndicatorCategory
from app.services.economy_catalogue import CATEGORIES
from ingestion.base import BaseAdapter
from ingestion.regions import canonical_state, slugify, state_region_id
from ingestion.validators.schema import register_bounds

FORMER_JK = "in-2011-jk"  # Jammu and Kashmir (2011): the former state including Ladakh (created by the Census adapter)
JK_REORG = datetime(2019, 10, 31, tzinfo=UTC)

# Spellings seen in MoSPI APIs that the general alias table does not cover.
_EXTRA_ALIASES = {"chattisgarh": "chhattisgarh", "dadra and nagar havelli and daman and diu": "dadra and nagar haveli and daman and diu",
                  "andaman nicobar": "andaman and nicobar islands", "nct of delhi": "delhi"}
# Units that existed separately before the 26 January 2020 merger. Their values describe part of today's UT,
# so they are never mapped to the merged region.
_PRE_MERGER = {"dadra and nagar haveli", "daman and diu"}
_NATIONAL = {"all india", "india", "all-india", "total"}


def econ_region_id(name: str | None) -> str | None:
    """Current state/UT region id for a published name, 'in' for all-India, None if it cannot be mapped safely."""
    if not name:
        return None
    key = slugify(str(name)).replace("-", " ").strip()
    if key in _NATIONAL or key.startswith("all india"):
        return "in"
    if key in _PRE_MERGER:
        return None
    key = _EXTRA_ALIASES.get(key, key)
    canon = canonical_state(key)
    return state_region_id(canon) if canon else None


def fiscal_year(label: str) -> tuple[datetime, datetime] | None:
    """'2023-24' -> (1 Apr 2023, 1 Apr 2024)."""
    m = re.match(r"^(\d{4})-(\d{2})$", str(label).strip())
    if not m:
        return None
    y = int(m.group(1))
    return datetime(y, 4, 1, tzinfo=UTC), datetime(y + 1, 4, 1, tzinfo=UTC)


def agricultural_year(label: str) -> tuple[datetime, datetime] | None:
    """PLFS 'agriculture year' '2023-24' -> (1 Jul 2023, 1 Jul 2024)."""
    m = re.match(r"^(\d{4})-(\d{2})$", str(label).strip())
    if not m:
        return None
    y = int(m.group(1))
    return datetime(y, 7, 1, tzinfo=UTC), datetime(y + 1, 7, 1, tzinfo=UTC)


def calendar_year(label: str) -> tuple[datetime, datetime] | None:
    """'PLFS 2025' or '2025' -> (1 Jan 2025, 1 Jan 2026)."""
    m = re.search(r"(\d{4})$", str(label).strip())
    if not m:
        return None
    y = int(m.group(1))
    return datetime(y, 1, 1, tzinfo=UTC), datetime(y + 1, 1, 1, tzinfo=UTC)


# NFHS rounds: fieldwork windows as published in the NFHS reports.
SURVEY_ROUNDS = {
    "nfhs-4": (datetime(2015, 1, 1, tzinfo=UTC), datetime(2017, 1, 1, tzinfo=UTC), "NFHS-4 (2015-16)"),
    "nfhs-5": (datetime(2019, 6, 1, tzinfo=UTC), datetime(2021, 5, 1, tzinfo=UTC), "NFHS-5 (2019-21)"),
}


def to_float(raw) -> float | None:  # noqa: ANN001
    if raw is None:
        return None
    s = str(raw).strip().replace(",", "")
    if s in {"", "-", "NA", "na", "N.A.", "*", "null"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def apply_territory_rule(rid: str | None, period_start: datetime, ladakh_reported: bool) -> tuple[str | None, str | None]:
    """Jammu & Kashmir figures that cannot be the UT alone are filed under the former state.

    A J&K value is attributed to today's UT only when the same source reports Ladakh separately for that period
    (some sources recompute earlier rounds on today's boundaries). Otherwise it describes, or may describe, the former
    state including Ladakh, and goes to ``in-2011-jk`` with a note. Nothing is apportioned.
    """
    if rid != "in-jk" or ladakh_reported:
        return rid, None
    if period_start < JK_REORG:
        return FORMER_JK, "Period before the 31 October 2019 reorganisation: figure is for the former state of Jammu and Kashmir, including Ladakh."
    return FORMER_JK, ("The source publishes no separate Ladakh figure for this period, so this Jammu and Kashmir figure may include Ladakh. "
                       "INDIQ files it under the former state rather than the UT.")


class EconomyAdapter(BaseAdapter):
    """Base for economy adapters: writes indicator categories before the catalogue entries that reference them."""

    bounds: dict[str, tuple[float, float]] = {}

    def __init__(self) -> None:
        if self.bounds:
            register_bounds(self.bounds)

    def ensure_catalogue(self, db: Session) -> None:
        ensure_categories(db)
        super().ensure_catalogue(db)


def ensure_categories(db: Session) -> None:
    for i, c in enumerate(CATEGORIES):
        row = db.get(IndicatorCategory, c["id"]) or IndicatorCategory(id=c["id"])
        row.module, row.name, row.description, row.sort_order = "economy", c["name"], c["description"], i
        db.merge(row)
    db.flush()
