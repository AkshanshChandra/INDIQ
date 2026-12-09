"""MoSPI eSankhyiki API adapters: National Accounts (NAS), PLFS, ASI and NFHS.

The Ministry of Statistics and Programme Implementation publishes these through a public REST API at
https://api.mospi.gov.in (documented by MoSPI's own OpenAPI files in github.com/nso-india/esankhyiki-mcp).
No key is needed. Pages hold at most 200 records. Each product uses its own state codes, so INDIQ maps states
by their published name, never by code.

Every fetched page set is archived as one JSON artefact (request parameters + rows), so a version can be
re-processed and its checksum tells whether the source changed.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime

import pandas as pd

from app.services.economy_catalogue import AGRI_SUBINDUSTRIES, ASI_SOURCE, INDUSTRIES, MOSPI_API, NAS_SOURCE, NFHS_SOURCE, PLFS_SOURCE
from ingestion.base import IngestionContext, RawArtefact
from ingestion.http import FetchError, fetch_bytes
from ingestion.sources.economy_common import (
    SURVEY_ROUNDS,
    EconomyAdapter,
    agricultural_year,
    apply_territory_rule,
    calendar_year,
    econ_region_id,
    fiscal_year,
    to_float,
)
from ingestion.validators.report import ValidationReport

PAGE_SIZE = 200
MAX_PAGES = 400

SOURCE = {
    "id": "mospi-esankhyiki",
    "name": "MoSPI eSankhyiki API",
    "provider": "Ministry of Statistics and Programme Implementation (MoSPI), Government of India",
    "homepage_url": "https://esankhyiki.mospi.gov.in/",
    "access_method": "api",
    "requires_credentials": False,
    "terms_notes": "Official statistics published by MoSPI for public use with attribution (Government Open Data Licence – India).",
}
LICENCE = {"license_name": "Government Open Data License – India", "license_url": "https://data.gov.in/government-open-data-license-india"}


def fetch_mospi(path: str, params: dict) -> list[dict]:
    """All rows of a MoSPI API query, following pagination. Raises FetchError on an API error message."""
    rows: list[dict] = []
    page = 1
    while page <= MAX_PAGES:
        res = fetch_bytes(f"{MOSPI_API}/api/{path}", params={**params, "limit": PAGE_SIZE, "page": page, "Format": "JSON"})
        body = json.loads(res.content)
        if "data" not in body:
            raise FetchError(f"MoSPI API error for {path}: {body.get('message') or body.get('error') or body}")
        data = body["data"] or []
        rows.extend(data)
        meta = body.get("meta_data") or {}
        if page >= int(meta.get("totalPages") or 1) or not data:
            break
        page += 1
    return rows


def artefact(name: str, request: dict, rows: list[dict], url: str) -> RawArtefact:
    content = json.dumps({"request": request, "rows": rows}, sort_keys=True, ensure_ascii=False).encode()
    return RawArtefact(name, content, hashlib.sha256(content).hexdigest(), url)


def rows_of(raw: list[RawArtefact], prefix: str) -> list[dict]:
    out: list[dict] = []
    for a in raw:
        if a.name.startswith(prefix):
            out.extend(json.loads(a.content)["rows"])
    return out


def record(ind: str, rid: str, start: datetime, end: datetime, gran: str, value: float | None, **attrs) -> dict:
    return {"indicator_id": ind, "region_id": rid, "station_key": None, "period_start": start, "period_end": end, "granularity": gran,
            "value": value, "quality_flag": "ok" if value is not None else "missing", "attributes": {k: v for k, v in attrs.items() if v is not None}}


def _ind(dataset: str, id_: str, name: str, short: str, unit: str, key: str, *, category: str, desc: str, method: str, levels: list[str],
         gran: str, ref: str, kind: str, agg: str = "sum", higher: str = "neutral", price: str | None = None, base: str | None = None,
         breakdown: dict | None = None, table: str | None = None, order: int = 0) -> dict:
    return {"id": id_, "dataset_id": dataset, "name": name, "short_name": short, "description": desc, "unit": unit, "comparability_key": key,
            "granularity": gran, "aggregation": agg, "higher_is": higher, "geographic_levels": levels, "methodology": method, "sort_order": order,
            "category_id": category, "price_basis": price, "base_year": base, "value_kind": kind, "reference_period": ref,
            "breakdown": breakdown or {}, "source_table": table}


# =============================================================================== National Accounts
NAS_STATE_DS = "mospi-state-accounts"
NAS_NATIONAL_DS = "mospi-national-accounts"
REVISION_RANK = {"first advance estimates": 1, "second advance estimates": 2, "provisional estimates": 3, "first revised estimates": 4,
                 "second revised estimates": 5, "third revised estimates": 6, "additional revision": 6.5, "final estimates": 7}

_NAS_METHOD = ("Estimates compiled by State Directorates of Economics and Statistics and MoSPI under the 2011-12 base-year series, as published "
               "in the MoSPI National Accounts API. The latest years are advance or provisional estimates and are revised in later releases.")
_PERF, _IND, _AGR = "econ-performance", "econ-industry", "econ-agriculture"


def _nas_indicators() -> list[dict]:
    S, N = NAS_STATE_DS, NAS_NATIONAL_DS
    both = ["country", "state"]
    common = {"gran": "fiscal_year", "ref": "fiscal_year", "kind": "official_estimate", "base": "2011-12"}
    out = [
        _ind(S, "gdp_current", "Gross domestic product (GSDP for states), current prices", "GDP / GSDP", "₹ crore", "gdp_inr_crore_current_b2011",
             category=_PERF, desc="Gross State Domestic Product for states and UTs; Gross Domestic Product for India. Current prices.",
             method=_NAS_METHOD, levels=both, price="current", table="NAS indicator 23 (states), 5 (India)", order=0, **common),
        _ind(S, "gdp_constant", "Gross domestic product (GSDP for states), constant 2011-12 prices", "Real GDP / GSDP", "₹ crore", "gdp_inr_crore_constant_b2011",
             category=_PERF, desc="GSDP / GDP at constant 2011-12 prices.", method=_NAS_METHOD, levels=both, price="constant", table="NAS indicator 23 / 5", order=1, **common),
        _ind(S, "gdp_growth_real", "Real GDP / GSDP growth", "Real growth", "%", "gdp_growth_real_b2011", category=_PERF, agg="mean", higher="better",
             desc="Year-on-year growth of GSDP (GDP for India) at constant 2011-12 prices, as published by MoSPI.", method=_NAS_METHOD, levels=both,
             price="constant", table="NAS indicator 26 (states), 22 (India)", order=2, **common),
        _ind(S, "gdp_growth_nominal", "Nominal GDP / GSDP growth", "Nominal growth", "%", "gdp_growth_nominal_b2011", category=_PERF, agg="mean",
             desc="Year-on-year growth of GSDP (GDP for India) at current prices, as published by MoSPI.", method=_NAS_METHOD, levels=both,
             price="current", table="NAS indicator 26 / 22", order=3, **common),
        _ind(S, "nsdp_current", "Net state domestic product, current prices", "NSDP", "₹ crore", "nsdp_inr_crore_current_b2011", category=_PERF,
             desc="GSDP less consumption of fixed capital.", method=_NAS_METHOD, levels=["state"], price="current", table="NAS indicator 24", order=4, **common),
        _ind(S, "nsdp_constant", "Net state domestic product, constant 2011-12 prices", "Real NSDP", "₹ crore", "nsdp_inr_crore_constant_b2011", category=_PERF,
             desc="NSDP at constant 2011-12 prices.", method=_NAS_METHOD, levels=["state"], price="constant", table="NAS indicator 24", order=5, **common),
        _ind(S, "pc_nsdp_current", "Per capita income (per capita NSDP), current prices", "Per capita income", "₹", "pc_nsdp_inr_current_b2011",
             category=_PERF, agg="mean", higher="better", desc="Net State Domestic Product divided by the state's projected mid-year population.",
             method=_NAS_METHOD + " Population denominators are the states' own projections.", levels=["state"], price="current", table="NAS indicator 25",
             order=6, **common),
        _ind(S, "pc_nsdp_constant", "Per capita income (per capita NSDP), constant 2011-12 prices", "Real per capita income", "₹", "pc_nsdp_inr_constant_b2011",
             category=_PERF, agg="mean", higher="better", desc="Per capita NSDP at constant 2011-12 prices.", method=_NAS_METHOD, levels=["state"],
             price="constant", table="NAS indicator 25", order=7, **common),
        _ind(S, "gva_total_current", "Gross value added (GSVA for states), current prices", "GVA / GSVA", "₹ crore", "gva_inr_crore_current_b2011",
             category=_PERF, desc="Gross value added at basic prices: GSVA for states and UTs, GVA for India.",
             method=_NAS_METHOD + " The state API publishes GSVA in ₹ lakh; INDIQ divides by 100 to report ₹ crore.", levels=both, price="current",
             table="NAS indicator 29 (states), 1 (India)", order=8, **common),
    ]
    for i, (_, slug, label, group) in enumerate(INDUSTRIES):
        cat = _AGR if slug == "agriculture" else _IND if group == "secondary" or slug == "mining" else _PERF
        out.append(_ind(S, f"gva_{slug}_current", f"GVA: {label}, current prices", label.split(",")[0], "₹ crore", f"gva_{slug}_inr_crore_current_b2011",
                        category=cat, desc=f"Gross value added by {label.lower()} at current prices.", method=_NAS_METHOD, levels=both, price="current",
                        breakdown={"industry": slug, "sector": group}, table="NAS indicator 29 / 1, by industry", order=20 + i, **common))
    for i, (_, slug, label) in enumerate(AGRI_SUBINDUSTRIES):
        out.append(_ind(S, f"gva_agri_{slug}_current", f"GVA: {label}, current prices", label, "₹ crore", f"gva_agri_{slug}_inr_crore_current_b2011",
                        category=_AGR, desc=f"Gross value added by {label.lower()} (part of agriculture, livestock, forestry and fishing), current prices.",
                        method=_NAS_METHOD, levels=both, price="current", breakdown={"industry": "agriculture", "subindustry": slug},
                        table="NAS indicator 29 / 1, by sub-industry", order=40 + i, **common))
    for i, (g, label) in enumerate([("primary", "Primary"), ("secondary", "Secondary"), ("tertiary", "Tertiary")]):
        members = ", ".join(lbl for _, s, lbl, grp in INDUSTRIES if grp == g)
        out.append(_ind(S, f"share_{g}", f"{label} sector share of GVA", f"{label} share", "%", f"share_{g}_gva_current_b2011", category=_PERF, agg="mean",
                        desc=f"{label} sector ({members}) as a percentage of total GVA at current prices.",
                        method=("Derived by INDIQ: sum of the sector's industries divided by total GSVA (GVA for India), current prices. Computed only when every "
                                "industry and the total are reported for that region and year and the industries add up to the total within 0.5%."),
                        levels=both, price="current", gran="fiscal_year", ref="fiscal_year", kind="derived", base="2011-12",
                        breakdown={"sector": g}, table="Derived from NAS indicator 29 / 1", order=50 + i))
    # New national series, base 2022-23 (not comparable with the 2011-12 state series).
    nb = {"gran": "fiscal_year", "ref": "fiscal_year", "kind": "official_estimate", "base": "2022-23"}
    m22 = "National Accounts Statistics, new series with base year 2022-23 (released 27 February 2026), as published in the MoSPI API."
    out += [
        _ind(N, "gdp_current_b2022", "GDP, current prices (base 2022-23)", "GDP (new series)", "₹ crore", "gdp_inr_crore_current_b2022", category=_PERF,
             desc="Gross Domestic Product of India, new series.", method=m22, levels=["country"], price="current", table="NAS indicator 5, base 2022-23", order=60, **nb),
        _ind(N, "gdp_constant_b2022", "GDP, constant 2022-23 prices", "Real GDP (new series)", "₹ crore", "gdp_inr_crore_constant_b2022", category=_PERF,
             desc="Gross Domestic Product of India at constant 2022-23 prices.", method=m22, levels=["country"], price="constant", table="NAS indicator 5, base 2022-23",
             order=61, **nb),
        _ind(N, "gdp_growth_real_b2022", "Real GDP growth (base 2022-23)", "Real growth (new series)", "%", "gdp_growth_real_b2022", category=_PERF, agg="mean",
             higher="better", desc="Growth of real GDP, new series.", method=m22, levels=["country"], price="constant", table="NAS indicator 22, base 2022-23", order=62, **nb),
    ]
    return out


def _norm(s: str | None) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


# Exact MoSPI industry labels (normalised). State and national tables use slightly different wording.
_INDUSTRY_BY_NAME = {
    "agriculturelivestockforestryandfishing": "agriculture", "miningandquarrying": "mining", "manufacturing": "manufacturing",
    "electricitygaswatersupplyotherutilityservices": "utilities", "construction": "construction", "traderepairhotelsandrestaurants": "trade_hotels",
    "transportstoragecommunicationservicesrelatedtobroadcasting": "transport_comm", "financialservices": "financial",
    "realestateownershipofdwellingprofessionalservices": "real_estate", "otherservices": "other_services", "publicadministration": "public_admin",
    "publicadministrationanddefence": "public_admin", "totalgrossvalueadded": "total", "totalgrossstatevalueadded": "total",
}
# Aggregates of the industries above, published in the national table; skipped so nothing is counted twice.
_INDUSTRY_AGGREGATES = {"financialrealestateprofessionalservices", "publicadministrationdefenceotherservices",
                        "tradehotelstransportcommunicationservicesrelatedtobroadcasting"}
_SUB_BY_NAME = {"crops": "crops", "livestock": "livestock", "forestry": "forestry", "fishing": "fishing"}


def industry_slug(name: str | None) -> str | None:
    """MoSPI industry label -> INDIQ slug ('total' for the total row); None for aggregates and unknown labels."""
    return _INDUSTRY_BY_NAME.get(_norm(name))


class MospiNasAdapter(EconomyAdapter):
    id = "mospi-nas"
    schedule = {"day": 2, "hour": 5, "minute": 30}  # monthly check; state releases are irregular
    source = SOURCE
    bounds = {"gdp_growth_real": (-60, 80), "gdp_growth_nominal": (-60, 90), "gdp_growth_real_b2022": (-30, 30),
              **{f"share_{g}": (0, 100) for g in ("primary", "secondary", "tertiary")}, "pc_nsdp_current": (1000, 5e6), "pc_nsdp_constant": (1000, 5e6)}
    datasets = [
        {"id": NAS_STATE_DS, "title": "State domestic product and value added by industry — MoSPI National Accounts (base 2011-12)",
         "summary": "GSDP, NSDP, per capita income, growth and GSVA by industry for states and UTs, with India's GDP and GVA on the same base for comparison.",
         "description": ("State and UT estimates of Gross and Net State Domestic Product, per capita NSDP, published growth rates and Gross State Value Added "
                         "by industry, from MoSPI's National Accounts Statistics API (base year 2011-12). All-India GDP and GVA by industry on the same "
                         "base are stored at country level so states can be compared with India. INDIQ derives primary, secondary and tertiary shares."),
         "category": "economy", "tags": ["gdp", "gsdp", "nsdp", "per capita income", "gsva", "growth", "sectors", "national accounts"],
         "provider": SOURCE["provider"], "source_url": NAS_SOURCE, **LICENCE,
         "attribution": "Source: Ministry of Statistics and Programme Implementation, National Accounts Statistics (eSankhyiki), base year 2011-12.",
         "citation": "MoSPI (2026). State-wise estimates of GSDP, NSDP and GSVA, base year 2011-12. eSankhyiki API, api.mospi.gov.in.",
         "update_frequency": "annual", "expected_update_days": 400, "geographic_levels": ["country", "state"], "source_format": "JSON (REST API)",
         "export_formats": ["csv", "json"], "methodology": _NAS_METHOD,
         "caveats": ["Base year 2011-12. India's national accounts moved to base 2022-23 in February 2026; state estimates on the new base are not yet in the API.",
                     "Latest years are advance or provisional estimates and will be revised; each value records its revision stage where MoSPI publishes it.",
                     "Assam, Haryana, Nagaland and Ladakh publish GSVA but no GSDP rows in the API.",
                     "Jammu & Kashmir figures for years without a separate Ladakh figure are filed under the former state (including Ladakh).",
                     "GSVA in the state API is in ₹ lakh; INDIQ converts to ₹ crore."],
         "schema_fields": [{"name": "region", "type": "string", "description": "State/UT or India"}, {"name": "period", "type": "string", "description": "Fiscal year (April–March)"},
                           {"name": "value", "type": "number", "description": "₹ crore, ₹ or % depending on the indicator"},
                           {"name": "revision", "type": "string", "description": "Revision stage (national rows)"}],
         "integration_status": "integrated"},
        {"id": NAS_NATIONAL_DS, "title": "India GDP, new series (base 2022-23) — MoSPI National Accounts",
         "summary": "India's GDP at current and constant prices and real growth on the new 2022-23 base, latest revision of each year.",
         "description": "All-India GDP and real growth from MoSPI's new national accounts series (base year 2022-23), released on 27 February 2026.",
         "category": "economy", "tags": ["gdp", "national accounts", "growth", "new series"], "provider": SOURCE["provider"], "source_url": NAS_SOURCE, **LICENCE,
         "attribution": "Source: Ministry of Statistics and Programme Implementation, National Accounts Statistics (eSankhyiki), base year 2022-23.",
         "citation": "MoSPI (2026). National Accounts Statistics, base year 2022-23. eSankhyiki API.", "update_frequency": "annual", "expected_update_days": 400,
         "geographic_levels": ["country"], "source_format": "JSON (REST API)", "export_formats": ["csv", "json"],
         "methodology": "Latest available revision of each year is kept (e.g. Provisional Estimates replace Advance Estimates).",
         "caveats": ["Not comparable with the 2011-12 base state series."], "schema_fields": [], "integration_status": "integrated"},
    ]
    indicators = _nas_indicators()

    STATE_CODES = ",".join(f"{i:02d}" for i in range(1, 38))

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        base = {"series": "Current", "frequency_code": "Annually"}
        reqs = [(f"state-{code}", {**base, "base_year": "2011-12", "indicator_code": code, "state_code": self.STATE_CODES}) for code in (23, 24, 25, 26, 29)]
        reqs += [(f"national-{code}", {**base, "base_year": "2011-12", "indicator_code": code}) for code in (1, 5, 22)]
        reqs += [(f"new-{code}", {**base, "base_year": "2022-23", "indicator_code": code}) for code in (5, 22)]
        out = []
        for name, params in reqs:
            rows = fetch_mospi("nas/getNASData", params)
            ctx.log("info", "mospi.fetched", request=name, rows=len(rows))
            out.append(artefact(f"{name}.json", params, rows, f"{MOSPI_API}/api/nas/getNASData"))
        return out

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        state_recs = nas_state_records(raw, report)
        national = nas_national_records(raw, report)
        new = [r for r in national if r["indicator_id"].endswith("_b2022")]
        old = [r for r in national if not r["indicator_id"].endswith("_b2022")]
        recs = state_recs + old
        recs += sector_shares(recs, report)
        return {NAS_STATE_DS: pd.DataFrame(recs), NAS_NATIONAL_DS: pd.DataFrame(new)}


def _ladakh_periods(rows: list[dict]) -> set[str]:
    return {r["year"] for r in rows if econ_region_id(r.get("state")) == "in-la" and (to_float(r.get("current_price")) is not None or to_float(r.get("value")) is not None)}


def nas_state_records(raw: list[RawArtefact], report: ValidationReport) -> list[dict]:
    recs: list[dict] = []
    simple = {23: ("gdp_current", "gdp_constant", 1), 24: ("nsdp_current", "nsdp_constant", 1), 25: ("pc_nsdp_current", "pc_nsdp_constant", 1),
              26: ("gdp_growth_nominal", "gdp_growth_real", 1)}
    # Years in which MoSPI reports Ladakh separately in any state table: J&K figures for those years are for the UT.
    ladakh = set().union(*(_ladakh_periods(rows_of(raw, f"state-{code}.")) for code in (23, 24, 25, 26, 29)))
    for code, (cur_id, const_id, scale) in simple.items():
        for r in rows_of(raw, f"state-{code}."):
            recs += _nas_pair(r, cur_id, const_id, scale, report, ladakh)
    rows = rows_of(raw, "state-29.")
    for r in rows:
        if r.get("subindustry"):
            sub = next((v for k, v in _SUB_BY_NAME.items() if _norm(r["subindustry"]).startswith(k)), None)
            if sub is None or industry_slug(r.get("industry")) != "agriculture":
                continue
            recs += _nas_pair(r, f"gva_agri_{sub}_current", None, 0.01, report, ladakh)
            continue
        slug = industry_slug(r.get("industry"))
        if slug is None:
            if _norm(r.get("industry")) not in _INDUSTRY_AGGREGATES:
                report.add_issue("unknown_industry", example=r.get("industry"))
            continue
        recs += _nas_pair(r, f"gva_{slug}_current", None, 0.01, report, ladakh)  # ₹ lakh -> ₹ crore
    return recs


def _nas_pair(r: dict, cur_id: str | None, const_id: str | None, scale: float, report: ValidationReport, ladakh: set[str],
              revision: str | None = None) -> list[dict]:
    period = fiscal_year(r.get("year", ""))
    rid = econ_region_id(r.get("state")) if r.get("state") else "in"
    if period is None:
        report.add_issue("invalid_period", example=str(r.get("year")))
        return []
    if rid is None:
        report.unmatched_regions += 1
        report.add_issue("unmapped_state", example=str(r.get("state")))
        return []
    rid, note = apply_territory_rule(rid, period[0], r.get("year") in ladakh)
    out = []
    for ind, raw_v in ((cur_id, r.get("current_price")), (const_id, r.get("constant_price"))):
        if ind is None:
            continue
        v = to_float(raw_v)
        if v is None:
            continue  # not yet released for this year: no row rather than a fabricated gap
        out.append(record(ind, rid, *period, "fiscal_year", round(v * scale, 2), period_label=r["year"], revision=revision or r.get("revision"),
                          base_year=r.get("base_year"), territory_note=note, source_unit=r.get("unit")))
    return out


def nas_national_records(raw: list[RawArtefact], report: ValidationReport) -> list[dict]:
    """All-India rows: keep the most advanced revision of each year (and industry)."""
    recs: list[dict] = []
    specs = [("national-5.", "gdp_current", "gdp_constant", None), ("national-22.", None, "gdp_growth_real", None),
             ("national-1.", "gva", None, None), ("new-5.", "gdp_current_b2022", "gdp_constant_b2022", None), ("new-22.", None, "gdp_growth_real_b2022", None)]
    for prefix, cur_id, const_id, _ in specs:
        best: dict[tuple, dict] = {}
        for r in rows_of(raw, prefix):
            if r.get("quarter") or r.get("institutional_sector"):
                continue
            key = (r.get("year"), r.get("industry"), r.get("subindustry"))
            rank = REVISION_RANK.get(str(r.get("revision") or "").strip().lower())
            if rank is None:
                report.add_issue("unknown_revision", example=str(r.get("revision")))
                rank = 0
            if key not in best or rank > best[key][0]:
                best[key] = (rank, r)
        for _rank, r in best.values():
            if cur_id == "gva":
                if r.get("subindustry"):
                    sub = next((v for k, v in _SUB_BY_NAME.items() if _norm(r["subindustry"]).startswith(k)), None)
                    if sub and industry_slug(r.get("industry")) == "agriculture":
                        recs += _nas_pair({**r, "state": None}, f"gva_agri_{sub}_current", None, 1, report, set(), r.get("revision"))
                    continue
                slug = industry_slug(r.get("industry"))
                if slug is None:
                    if _norm(r.get("industry")) not in _INDUSTRY_AGGREGATES:
                        report.add_issue("unknown_industry", example=r.get("industry"))
                    continue
                recs += _nas_pair({**r, "state": None}, f"gva_{slug}_current", None, 1, report, set(), r.get("revision"))
            else:
                recs += _nas_pair({**r, "state": None}, cur_id, const_id, 1, report, set(), r.get("revision"))
    return recs


def sector_shares(recs: list[dict], report: ValidationReport, tolerance: float = 0.005) -> list[dict]:
    """Primary/secondary/tertiary shares of GVA, only where every industry and the total are present and consistent."""
    groups = {g: [s for _, s, _, gg in INDUSTRIES if gg == g] for g in ("primary", "secondary", "tertiary")}
    by_key: dict[tuple, dict[str, dict]] = defaultdict(dict)
    for r in recs:
        if r["indicator_id"].startswith("gva_") and r["indicator_id"].endswith("_current") and not r["indicator_id"].startswith("gva_agri_"):
            slug = r["indicator_id"][4:-8]
            by_key[(r["region_id"], r["period_start"])][slug] = r
    out = []
    for (rid, start), parts in by_key.items():
        total = parts.get("total")
        industries = [s for _, s, _, _ in INDUSTRIES]
        if total is None or total["value"] in (None, 0) or any(s not in parts or parts[s]["value"] is None for s in industries):
            report.add_issue("sector_share_incomplete", example=f"{rid} {total['attributes'].get('period_label') if total else start:}")
            continue
        summed = sum(parts[s]["value"] for s in industries)
        if abs(summed - total["value"]) > tolerance * total["value"]:
            report.add_issue("sector_sum_mismatch", example=f"{rid} {total['attributes'].get('period_label')}: industries {summed:,.0f} vs total {total['value']:,.0f}")
            continue
        for g, members in groups.items():
            share = 100 * sum(parts[s]["value"] for s in members) / total["value"]
            out.append(record(f"share_{g}", rid, start, total["period_end"], "fiscal_year", round(share, 2), period_label=total["attributes"].get("period_label"),
                              revision=total["attributes"].get("revision"), territory_note=total["attributes"].get("territory_note"), derived_from="gva by industry / gva total"))
    report.check("derive.sector_shares", True, f"{len(out) // 3} region-years with complete industry detail")
    return out


# =============================================================================== PLFS
PLFS_DS = "mospi-plfs-state"
_PLFS_CODES = {1: "lfpr", 2: "wpr", 3: "ur"}
_PLFS_API = {v: k for k, v in _PLFS_CODES.items()}
_PLFS_LABEL = {"lfpr": ("Labour force participation rate", "LFPR", "better"), "wpr": ("Worker population ratio", "WPR", "better"),
               "ur": ("Unemployment rate", "Unemployment", "worse")}
_SECTOR = {"rural": "rural", "urban": "urban", "rural + urban": "total"}
_PLFS_METHOD = ("Periodic Labour Force Survey (MoSPI), usual status (principal + subsidiary activity), persons aged 15 years and above. "
                "Rates are survey estimates with sampling error, which is larger for small states and UTs.")


def _plfs_indicators() -> list[dict]:
    out = []
    i = 0
    for m, (label, short, higher) in _PLFS_LABEL.items():
        for sector in ("total", "rural", "urban"):
            sid = f"plfs_{m}" + ("" if sector == "total" else f"_{sector}")
            sfx = "" if sector == "total" else f", {sector}"
            out.append(_ind(PLFS_DS, sid, f"{label}{sfx} (PLFS, calendar year)", short + ("" if sector == "total" else f" ({sector})"), "%", f"plfs_{m}_ps_ss_15plus_cy",
                            category="econ-employment", agg="mean", higher=higher, desc=f"{label}{sfx}, persons 15+, usual status (PS+SS), calendar year.",
                            method=_PLFS_METHOD, levels=["country", "state"], gran="year", ref="calendar_year", kind="survey_estimate",
                            breakdown={"sector": sector, "gender": "person"}, table=f"PLFS annual indicator {_PLFS_API[m]}", order=i))
            i += 1
        out.append(_ind(PLFS_DS, f"plfs_{m}_ay", f"{label} (PLFS, July–June year)", f"{short} (Jul–Jun)", "%", f"plfs_{m}_ps_ss_15plus_ay",
                        category="econ-employment", agg="mean", higher=higher, desc=f"{label}, persons 15+, usual status, agricultural year July–June.",
                        method=_PLFS_METHOD + " Agricultural-year estimates (PLFS annual reports 2017-18 to 2023-24).", levels=["country", "state"],
                        gran="agri_year", ref="agricultural_year", kind="survey_estimate", breakdown={"sector": "total", "gender": "person"},
                        table="PLFS annual report", order=20 + i))
    out.append(_ind(PLFS_DS, "plfs_lfpr_female", "Female labour force participation rate (PLFS, calendar year)", "Female LFPR", "%", "plfs_lfpr_female_ps_ss_15plus_cy",
                    category="econ-employment", agg="mean", higher="better", desc="LFPR of women aged 15+, usual status, rural + urban, calendar year.",
                    method=_PLFS_METHOD, levels=["country", "state"], gran="year", ref="calendar_year", kind="survey_estimate",
                    breakdown={"sector": "total", "gender": "female"}, table="PLFS annual indicator 1", order=40))
    return out


def plfs_records(rows: list[dict], measure: str, report: ValidationReport, *, mode: str = "cy") -> list[dict]:
    """Rows for persons 15+, usual status (PS+SS), without religion/caste/education breakdown.

    mode ``cy``: calendar year, stored by sector (total/rural/urban); ``ay``: July–June year, total only;
    ``female``: calendar-year female LFPR, total only.
    """
    gender = "female" if mode == "female" else "person"
    keep = []
    for r in rows:
        if str(r.get("AgeGroup") or "").strip().lower() != "15 years and above":
            continue
        if str(r.get("weekly_status") or "").upper() != "PS+SS" or str(r.get("gender") or "").lower() != gender:
            continue
        if any(str(r.get(k) or "all").strip().lower() != "all" for k in ("religion", "socialGroup", "General_Education")):
            continue
        keep.append(r)
    ladakh = {r["year"] for r in keep if econ_region_id(r.get("state")) == "in-la"}
    out, seen = [], set()
    for r in keep:
        sector = _SECTOR.get(str(r.get("sector") or "").strip().lower())
        if sector is None or (mode != "cy" and sector != "total"):
            continue
        ind = {"cy": f"plfs_{measure}" + ("" if sector == "total" else f"_{sector}"), "ay": f"plfs_{measure}_ay", "female": "plfs_lfpr_female"}[mode]
        period = agricultural_year(r["year"]) if mode == "ay" else calendar_year(r["year"])
        rid = econ_region_id(r.get("state"))
        if period is None or rid is None:
            report.unmatched_regions += rid is None
            report.add_issue("unmapped_state" if rid is None else "invalid_period", example=str(r.get("state") if rid is None else r.get("year")))
            continue
        rid, note = apply_territory_rule(rid, period[0], r["year"] in ladakh)
        v = to_float(r.get("value"))
        if v is None or (ind, rid, r["year"]) in seen:
            continue
        seen.add((ind, rid, r["year"]))
        out.append(record(ind, rid, *period, "agri_year" if mode == "ay" else "year", v, period_label=str(r["year"]).replace("PLFS ", ""), territory_note=note,
                          weekly_status="PS+SS", age="15+", gender=gender))
    return out


class MospiPlfsAdapter(EconomyAdapter):
    id = "mospi-plfs"
    schedule = {"day": 3, "hour": 5, "minute": 30}
    source = SOURCE
    bounds = {i["id"]: (0, 100) for i in _plfs_indicators()}
    datasets = [{
        "id": PLFS_DS, "title": "Labour force, employment and unemployment by state — Periodic Labour Force Survey",
        "summary": "LFPR, worker population ratio and unemployment rate for India and each state/UT, rural and urban, from MoSPI's PLFS.",
        "description": ("Annual estimates from the Periodic Labour Force Survey (MoSPI): labour force participation rate, worker population ratio and "
                        "unemployment rate for persons aged 15 and above, by usual status (principal + subsidiary). Calendar-year estimates (2022 onwards) "
                        "are stored by rural, urban and combined sector; July–June agricultural-year estimates (2017-18 to 2023-24) are stored as separate indicators."),
        "category": "economy", "tags": ["employment", "unemployment", "labour force", "plfs", "rural", "urban"], "provider": SOURCE["provider"],
        "source_url": PLFS_SOURCE, **LICENCE, "attribution": "Source: Periodic Labour Force Survey, Ministry of Statistics and Programme Implementation (eSankhyiki).",
        "citation": "MoSPI. Periodic Labour Force Survey, annual estimates. eSankhyiki API, api.mospi.gov.in.", "update_frequency": "annual", "expected_update_days": 420,
        "geographic_levels": ["country", "state"], "source_format": "JSON (REST API)", "export_formats": ["csv", "json"], "methodology": _PLFS_METHOD,
        "caveats": ["Survey estimates: small states and UTs have wide confidence intervals that MoSPI does not publish in the API.",
                    "Calendar-year and July–June estimates are different reference periods and are not merged.",
                    "No district-level estimates are published."],
        "schema_fields": [], "integration_status": "integrated",
    }]
    indicators = _plfs_indicators()

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        # The API needs one year per request ("all" returns nothing for these tables); the year list comes from MoSPI's filter endpoint.
        res = fetch_bytes(f"{MOSPI_API}/api/plfs/getFilterByIndicatorId", params={"indicator_code": 1, "frequency_code": 1})
        years = [y["year"] for y in json.loads(res.content)["data"]["year"]]
        cal = sorted(y for y in years if str(y).startswith("PLFS "))
        agri = sorted(y for y in years if re.fullmatch(r"\d{4}-\d{2}", str(y)))
        ctx.log("info", "plfs.years", calendar=cal, agricultural=agri)
        out = []
        base = {"frequency_code": 1, "gender_code": 3, "age_code": 1, "weekly_status_code": 1}
        for code, m in _PLFS_CODES.items():
            for kind, yrs, extra in (("cy", cal, {"year_type_code": 2}), ("ay", agri, {"year_type_code": 1})):
                rows: list[dict] = []
                for y in yrs:
                    rows += fetch_mospi("plfs/getData", {**base, **extra, "indicator_code": code, "year": y})
                ctx.log("info", "mospi.fetched", request=f"{kind}-{m}", rows=len(rows))
                out.append(artefact(f"{kind}-{m}.json", {**base, **extra, "indicator_code": code, "years": yrs}, rows, f"{MOSPI_API}/api/plfs/getData"))
        rows = []
        for y in cal:
            rows += fetch_mospi("plfs/getData", {**base, "gender_code": 2, "sector_code": 3, "year_type_code": 2, "indicator_code": 1, "year": y})
        out.append(artefact("female-lfpr.json", {**base, "gender_code": 2, "sector_code": 3, "indicator_code": 1, "years": cal}, rows, f"{MOSPI_API}/api/plfs/getData"))
        return out

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        recs = []
        for m in _PLFS_CODES.values():
            recs += plfs_records(rows_of(raw, f"cy-{m}."), m, report, mode="cy")
            recs += plfs_records(rows_of(raw, f"ay-{m}."), m, report, mode="ay")
        recs += plfs_records(rows_of(raw, "female-lfpr."), "lfpr", report, mode="female")
        return {PLFS_DS: pd.DataFrame(recs)}


# =============================================================================== ASI
ASI_DS = "mospi-asi-state"
_ASI = [  # (api code, id, name, short, unit, scale to unit, higher_is, category)
    (1, "asi_factories", "Registered factories (ASI)", "Factories", "factories", 1, "neutral", "econ-industry"),
    (32, "asi_workers", "Workers in registered factories (ASI)", "Factory workers", "persons", 1, "neutral", "econ-industry"),
    (31, "asi_persons_engaged", "Persons engaged in registered factories (ASI)", "Persons engaged", "persons", 1, "neutral", "econ-employment"),
    (15, "asi_output", "Total output of registered factories (ASI)", "Factory output", "₹ crore", 0.01, "neutral", "econ-industry"),
    (19, "asi_gva", "Gross value added by registered factories (ASI)", "Factory GVA", "₹ crore", 0.01, "neutral", "econ-industry"),
    (3, "asi_fixed_capital", "Fixed capital of registered factories (ASI)", "Fixed capital", "₹ crore", 0.01, "neutral", "econ-industry"),
]
_ASI_METHOD = ("Annual Survey of Industries (MoSPI): factories registered under the Factories Act 1948 (sections 2m(i) and 2m(ii)), "
               "census sector fully enumerated and the rest sampled. All industries (NIC-2008, all-industry total row), rural + urban. "
               "Monetary values are published in ₹ lakh; INDIQ divides by 100 to report ₹ crore.")


class MospiAsiAdapter(EconomyAdapter):
    id = "mospi-asi"
    schedule = {"day": 4, "hour": 5, "minute": 30}
    source = SOURCE
    datasets = [{
        "id": ASI_DS, "title": "Registered factories, employment, output and value added by state — Annual Survey of Industries",
        "summary": "Number of factories, workers, persons engaged, output, GVA and fixed capital of registered factories for India and each state/UT.",
        "description": ("State-wise results of the Annual Survey of Industries (MoSPI) for all industries combined, NIC-2008 classification, "
                        "from 2008-09. ASI covers the organised (registered) manufacturing sector only."),
        "category": "economy", "tags": ["industry", "factories", "manufacturing", "employment", "asi"], "provider": SOURCE["provider"], "source_url": ASI_SOURCE,
        **LICENCE, "attribution": "Source: Annual Survey of Industries, Ministry of Statistics and Programme Implementation (eSankhyiki).",
        "citation": "MoSPI. Annual Survey of Industries, state-wise results (NIC-2008). eSankhyiki API.", "update_frequency": "annual", "expected_update_days": 420,
        "geographic_levels": ["country", "state"], "source_format": "JSON (REST API)", "export_formats": ["csv", "json"], "methodology": _ASI_METHOD,
        "caveats": ["Registered factories only: MSMEs and informal units are not covered.", "ASI value added is not comparable with GSVA manufacturing from the national accounts."],
        "schema_fields": [], "integration_status": "integrated",
    }]
    indicators = [
        _ind(ASI_DS, iid, name, short, unit, f"{iid}_{unit.replace(' ', '_')}", category=cat, agg="sum", higher=hi,
             desc=f"{name}; all industries, rural + urban, NIC-2008.", method=_ASI_METHOD, levels=["country", "state"], gran="fiscal_year",
             ref="fiscal_year", kind="survey_estimate", price="current" if unit.startswith("₹") else None, table=f"ASI indicator {code}", order=k)
        for k, (code, iid, name, short, unit, _s, hi, cat) in enumerate(_ASI)
    ]

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        out = []
        for code, iid, *_ in _ASI:
            params = {"classification_year": "2008", "sector_code": "Combined", "indicator_code": code, "nic_type": "2-digit", "nic_code": "99999"}
            rows = fetch_mospi("asi/getASIData", params)
            ctx.log("info", "mospi.fetched", request=iid, rows=len(rows))
            out.append(artefact(f"{iid}.json", params, rows, f"{MOSPI_API}/api/asi/getASIData"))
        return out

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        recs = []
        for _code, iid, _n, _s, _u, scale, *_ in _ASI:
            rows = [r for r in rows_of(raw, f"{iid}.") if str(r.get("nic_code")) == "99999"]
            ladakh = {r["year"] for r in rows if econ_region_id(r.get("state")) == "in-la"}
            seen = set()
            for r in rows:
                period = fiscal_year(r.get("year", ""))
                rid = econ_region_id(r.get("state"))
                if period is None or rid is None:
                    report.unmatched_regions += rid is None
                    report.add_issue("unmapped_state" if rid is None else "invalid_period", example=str(r.get("state")))
                    continue
                if (rid, r["year"]) in seen:  # the total row is repeated for each nic_type
                    continue
                seen.add((rid, r["year"]))
                rid, note = apply_territory_rule(rid, period[0], r["year"] in ladakh)
                v = to_float(r.get("value"))
                if v is None:
                    continue
                recs.append(record(iid, rid, *period, "fiscal_year", round(v * scale, 2), period_label=r["year"], territory_note=note, source_unit=r.get("unit")))
        return {ASI_DS: pd.DataFrame(recs)}


# =============================================================================== NFHS
NFHS_DS = "mospi-nfhs-state"
_NFHS = [  # (api indicator_code, sub_indicator prefix, id, name, short, higher_is, category)
    (1, "population living in households with electricity", "nfhs_hh_electricity", "Population in households with electricity", "Electricity access", "better", "econ-infrastructure"),
    (1, "population living in households with an improved drinking-water source", "nfhs_improved_water", "Population with an improved drinking-water source",
     "Improved water", "better", "econ-infrastructure"),
    (1, "population living in households that use an improved sanitation facility", "nfhs_improved_sanitation", "Population using improved sanitation",
     "Improved sanitation", "better", "econ-infrastructure"),
    (1, "households using clean fuel for cooking", "nfhs_clean_fuel", "Households using clean cooking fuel", "Clean cooking fuel", "better", "econ-infrastructure"),
    (1, "households with any usual member covered under a health insurance", "nfhs_health_insurance", "Households with health insurance or financing coverage",
     "Health insurance", "better", "econ-living"),
    (1, "female population age 6 years and above who ever attended school", "nfhs_female_schooling", "Females aged 6+ who ever attended school",
     "Female schooling", "better", "econ-living"),
    (2, "women (age 15-49) who are literate", "nfhs_literacy_women", "Women aged 15–49 who are literate", "Women's literacy", "better", "econ-living"),
    (2, "men (age 15-49) who are literate", "nfhs_literacy_men", "Men aged 15–49 who are literate", "Men's literacy", "better", "econ-living"),
    (2, "women (age 15-49) who have ever used the internet", "nfhs_internet_women", "Women aged 15–49 who have ever used the internet", "Internet use (women)", "better",
     "econ-infrastructure"),
    (2, "men (age 15-49) who have ever used the internet", "nfhs_internet_men", "Men aged 15–49 who have ever used the internet", "Internet use (men)", "better",
     "econ-infrastructure"),
]
_NFHS_METHOD = ("National Family Health Survey (MoHFW, conducted by IIPS), state fact-sheet indicators as published in the MoSPI eSankhyiki API. "
                "Household survey estimates for rural + urban combined; definitions follow the NFHS fact sheets (e.g. 'improved' sources per WHO/UNICEF JMP).")


def _match_sub(text: str) -> tuple | None:
    t = " ".join(str(text).lower().split())
    return next((spec for spec in _NFHS if t.startswith(spec[1])), None)


def nfhs_records(rows: list[dict], report: ValidationReport) -> list[dict]:
    ladakh = {r.get("survey") for r in rows if econ_region_id(r.get("state")) == "in-la"}
    out, seen = [], set()
    for r in rows:
        if "combined" not in str(r.get("sector") or "").lower() and str(r.get("sector") or "").lower() not in ("total",):
            continue
        spec = _match_sub(r.get("sub_indicator", ""))
        survey = str(r.get("survey") or "").lower()
        if spec is None or survey not in SURVEY_ROUNDS:
            continue
        rid = econ_region_id(r.get("state"))
        if rid is None:
            report.unmatched_regions += 1
            report.add_issue("unmapped_state", example=str(r.get("state")))
            continue
        start, end, label = SURVEY_ROUNDS[survey]
        rid, note = apply_territory_rule(rid, start, survey in ladakh)
        key = (spec[2], rid, survey)
        if key in seen:
            continue
        seen.add(key)
        v = to_float(r.get("value"))
        if v is None:
            continue
        out.append(record(spec[2], rid, start, end, "survey", v, period_label=label, survey=survey.upper(), territory_note=note))
    return out


class MospiNfhsAdapter(EconomyAdapter):
    id = "mospi-nfhs"
    source = SOURCE
    bounds = {s[2]: (0, 100) for s in _NFHS}
    datasets = [{
        "id": NFHS_DS, "title": "Household amenities, literacy and internet use by state — National Family Health Survey 4 and 5",
        "summary": "Electricity, drinking water, sanitation, clean cooking fuel, health insurance, literacy and internet use for India and each state/UT.",
        "description": ("State fact-sheet indicators from NFHS-4 (2015-16) and NFHS-5 (2019-21), as published in MoSPI's eSankhyiki API. "
                        "Rural + urban combined."),
        "category": "economy", "tags": ["living standards", "electricity", "sanitation", "water", "literacy", "internet", "nfhs"],
        "provider": "Ministry of Health and Family Welfare / IIPS (via MoSPI eSankhyiki)", "source_url": NFHS_SOURCE, **LICENCE,
        "attribution": "Source: National Family Health Survey (NFHS-4, NFHS-5), MoHFW and IIPS; via MoSPI eSankhyiki.",
        "citation": "IIPS and ICF. National Family Health Survey (NFHS-4 2015-16, NFHS-5 2019-21), India and state fact sheets.", "update_frequency": "static",
        "expected_update_days": None, "geographic_levels": ["country", "state"], "source_format": "JSON (REST API)", "export_formats": ["csv", "json"],
        "methodology": _NFHS_METHOD,
        "caveats": ["Survey estimates with sampling error.", "NFHS-4 Jammu & Kashmir includes Ladakh and is filed under the former state.",
                    "NFHS district fact sheets are published as PDFs and are not integrated."],
        "schema_fields": [], "integration_status": "integrated",
    }]
    indicators = [
        _ind(NFHS_DS, sid, name, short, "%", f"{sid}_pct", category=cat, agg="mean", higher=hi, desc=f"{name} (%), rural + urban.", method=_NFHS_METHOD,
             levels=["country", "state"], gran="survey", ref="survey_round", kind="survey_estimate", table=f"NFHS fact sheet (eSankhyiki indicator {code})", order=k)
        for k, (code, _p, sid, name, short, hi, cat) in enumerate(_NFHS)
    ]

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        out = []
        for code in sorted({s[0] for s in _NFHS}):
            params = {"indicator_code": code}
            rows = fetch_mospi("nfhs/getNfhsRecords", params)
            ctx.log("info", "mospi.fetched", request=f"nfhs-{code}", rows=len(rows))
            out.append(artefact(f"nfhs-{code}.json", params, rows, f"{MOSPI_API}/api/nfhs/getNfhsRecords"))
        return out

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        rows = rows_of(raw, "nfhs-")
        return {NFHS_DS: pd.DataFrame(nfhs_records(rows, report))}


