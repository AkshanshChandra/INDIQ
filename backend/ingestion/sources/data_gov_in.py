"""Open Government Data Platform India (data.gov.in) — catalogue connector.

The OGD API requires a personal API key (free registration at data.gov.in). With
DATA_GOV_IN_API_KEY set, this adapter fetches metadata for the configured resources
and registers them in the CivicPulse catalogue as discoverable datasets
(integration_status = 'catalogued'), with their field schema and record counts.
Records stay at the source; dedicated adapters normalise the datasets CivicPulse
analyses itself.

Without a key the source is listed with status 'needs_credentials'.
NOTE: the response format follows the published OGD API documentation; it has been
exercised against mocked responses only, as no key was available during development.
"""

from datetime import UTC, datetime

import pandas as pd

from app.core.config import Settings
from app.models import Dataset
from ingestion.base import BaseAdapter, IngestionContext, RawArtefact
from ingestion.http import fetch_bytes
from ingestion.validators.report import ValidationReport

API_ROOT = "https://api.data.gov.in/resource/"

# Resources registered by default (id -> CivicPulse category). Verified to exist on data.gov.in.
DEFAULT_RESOURCES = {
    "3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69": "air-quality",  # Real time Air Quality Index from various locations (CPCB)
}


def parse_ogd_metadata(payload: dict) -> dict:
    """Extract catalogue metadata from an OGD API resource response."""
    if payload.get("status") not in (None, "ok"):
        raise ValueError(f"OGD API error: {payload.get('message') or payload.get('error')}")
    updated = payload.get("updated_date") or payload.get("updated")
    try:
        updated_at = datetime.fromisoformat(str(updated).replace("Z", "+00:00")) if updated else None
    except ValueError:
        updated_at = None
    if updated_at and updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=UTC)
    orgs = payload.get("org") or []
    return {
        "title": payload.get("title") or "Untitled resource",
        "description": payload.get("desc") or payload.get("title") or "",
        "provider": ", ".join(orgs) if isinstance(orgs, list) else str(orgs),
        "sectors": payload.get("sector") or [],
        "total": int(payload.get("total") or 0),
        "fields": [{"name": f.get("id") or f.get("name"), "type": f.get("type", "string"), "description": f.get("name", "")} for f in payload.get("field", [])],
        "updated_at": updated_at,
    }


class DataGovInAdapter(BaseAdapter):
    id = "data-gov-in"
    schedule = {"day_of_week": "mon", "hour": 4, "minute": 0}
    source = {
        "id": "data-gov-in",
        "name": "Open Government Data (OGD) Platform India",
        "provider": "National Informatics Centre, Ministry of Electronics and IT",
        "homepage_url": "https://data.gov.in/",
        "access_method": "api",
        "requires_credentials": True,
        "terms_notes": "Datasets are published under the Government Open Data License – India. API access requires a free personal API key.",
    }
    datasets: list[dict] = []

    def availability(self, settings: Settings) -> tuple[str, str | None]:
        if not settings.data_gov_in_api_key:
            return "needs_credentials", "Set DATA_GOV_IN_API_KEY (free registration at https://data.gov.in/) to enable this connector."
        return "active", None

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        resources = ctx.params.get("resources") or list(DEFAULT_RESOURCES)
        out = []
        for rid in resources:
            res = fetch_bytes(f"{API_ROOT}{rid}", params={"api-key": ctx.settings.data_gov_in_api_key, "format": "json", "limit": 1})
            out.append(RawArtefact(f"{rid}.json", res.content, res.sha256, f"{API_ROOT}{rid}"))
        return out

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        import json

        for art in raw:
            rid = art.name.removesuffix(".json")
            meta = parse_ogd_metadata(json.loads(art.content))
            ds_id = f"ogd-{rid[:8]}"
            ds = ctx.db.get(Dataset, ds_id) or Dataset(id=ds_id)
            ds.source_id = self.source["id"]
            ds.title, ds.summary = meta["title"], meta["description"][:280] or meta["title"]
            ds.description = meta["description"] or meta["title"]
            ds.category = DEFAULT_RESOURCES.get(rid, "other")
            ds.tags = [s.lower() for s in meta["sectors"]][:8]
            ds.provider = meta["provider"] or "data.gov.in"
            ds.source_url = f"https://data.gov.in/resource/{rid}"
            ds.license_name = "Government Open Data License – India"
            ds.license_url = "https://data.gov.in/government-open-data-license-india"
            ds.attribution = f"Source: {ds.provider}, via data.gov.in"
            ds.update_frequency, ds.expected_update_days = "unknown", None
            ds.geographic_levels, ds.source_format, ds.export_formats = [], "API (JSON/CSV/XML)", []
            ds.schema_fields, ds.caveats = meta["fields"], ["Catalogued only: records are served by data.gov.in, not stored in CivicPulse."]
            ds.integration_status, ds.record_count = "catalogued", meta["total"]
            ds.last_source_update_at, ds.last_ingested_at = meta["updated_at"], datetime.now(UTC)
            ctx.db.merge(ds)
            report.rows_in += 1
            report.rows_valid += 1
            ctx.log("info", "ogd.catalogued", resource=rid, total=meta["total"])
        return {}
