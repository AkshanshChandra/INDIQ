"""Report Studio: planning, generation through the shared tools, PDF output, narrative checks, permissions and retention."""

import io
from datetime import UTC, datetime, timedelta

import pytest
from pypdf import PdfReader

from app.ai.gemini_client import set_provider_override
from app.ai.llm import AIError, ScriptedProvider
from app.core.db import SessionLocal
from app.models import Report, ReportDatasetReference
from app.reports import runner, service, writer
from app.reports.planner import ReportOptions, build_plan
from tests.test_economy import nas_ingested  # noqa: F401

pytestmark = pytest.mark.usefixtures("nas_ingested")
A = {"X-INDIQ-Client": "report-a-0123456789abcdefghijkl"}
B = {"X-INDIQ-Client": "report-b-0123456789abcdefghijkl"}


@pytest.fixture(autouse=True)
def _reset():
    yield
    set_provider_override(None)


def run_queue() -> list[str]:
    out = []
    while (job := runner.claim()) is not None:
        out.append(runner.run_job(*job))
    return out


def pdf_text(content: bytes) -> str:
    return " ".join(" ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(content)).pages).split())


def test_plan_from_natural_language_without_gemini(db):
    p = build_plan(db, ReportOptions(request="Generate a detailed economic report for Karnataka from 2022 to 2024"))
    assert p["interpreter"] == "rules" and p["narrative"] == "data_only"
    assert [r["id"] for r in p["regions"]] == ["in-ka"] and p["depth"] == "detailed" and p["report_type"] == "economic"
    assert (p["start_year"], p["end_year"]) == (2022, 2024)
    ids = [i["id"] for i in p["indicators"]]
    assert "pc_nsdp_current" in ids and "gdp_current" in ids
    assert all(i["status"] in ("available", "partial") for i in p["indicators"])
    assert {s["id"] for s in p["sections"]} >= {"executive_summary", "limitations", "sources"} and p["ready"]


def test_plan_lists_unavailable_data_and_falls_back_to_india(db):
    p = build_plan(db, ReportOptions(request="A report on Atlantis", report_type="economic", indicator_ids=["pc_nsdp_current", "does_not_exist"]))
    assert p["regions"][0]["id"] == "in" and any("No region" in w for w in p["warnings"])
    assert {m["indicator"] for m in p["missing"]} >= {"does_not_exist"}


def test_plan_uses_gemini_interpretation_when_configured(db):
    set_provider_override(ScriptedProvider(json_replies=[{"title": "Kerala and Karnataka compared", "regions": ["Kerala", "Karnataka"], "report_type": "comparison",
                                                          "depth": "summary", "start_year": 2022}]))
    p = build_plan(db, ReportOptions(request="Compare Kerala with Karnataka briefly since 2022"))
    assert p["interpreter"] == "gemini" and p["comparison"] and p["title"] == "Kerala and Karnataka compared"
    assert {r["id"] for r in p["regions"]} == {"in-kl", "in-ka"} and p["depth"] == "summary" and p["start_year"] == 2022


def test_plan_endpoint_validates_options(client):
    assert client.post("/api/v1/reports/plan", json={"request": "x", "report_type": "poem"}, headers=A).status_code == 422
    assert client.post("/api/v1/reports/plan", json={"request": "Karnataka"}).status_code == 401


def test_generate_download_and_permissions(client):
    plan = client.post("/api/v1/reports/plan", json={"request": "Economic report comparing Karnataka and Kerala"}, headers=A).json()
    assert plan["plan"]["comparison"] and plan["plan"]["ready"]
    created = client.post("/api/v1/reports", json={"plan": plan["plan"], "options": {"request": "Economic report comparing Karnataka and Kerala"}}, headers=A)
    assert created.status_code == 202 and created.json()["status"] == "queued"
    rid = created.json()["id"]
    assert client.get(f"/api/v1/reports/{rid}/download", headers=A).status_code == 409  # not ready
    assert run_queue() == ["succeeded"]

    status = client.get(f"/api/v1/reports/{rid}/status", headers=A).json()
    assert status["status"] == "succeeded" and status["downloadable"]
    assert [s["stage"] for s in status["stages"]] == ["queued", "understanding", "identifying_datasets", "retrieving", "analysing", "writing", "charts", "pdf", "ready"]

    r = client.get(f"/api/v1/reports/{rid}/download", headers=A)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:5] == b"%PDF-"
    assert "attachment" in r.headers["content-disposition"] and r.headers["cache-control"].startswith("private")
    reader = PdfReader(io.BytesIO(r.content))
    assert len(reader.pages) >= 4 and reader.metadata.title == plan["plan"]["title"]
    body = pdf_text(r.content)
    for expected in ("Executive summary", "Key indicators", "Sources and references", "Ministry of Statistics", "Karnataka", "Kerala", "₹3,00,000",
                     "Page 2 of", "Data-only (no AI)", "Data limitations"):
        assert expected in body, expected
    assert "Comparison" in body

    with SessionLocal() as db:
        rep = db.get(Report, rid)
        assert rep.page_count == len(reader.pages) and rep.narrative == "data_only" and rep.expires_at > datetime.now(UTC) + timedelta(days=29)
        assert db.query(ReportDatasetReference).filter_by(report_id=rid, dataset_id="mospi-state-accounts").count() == 1

    # other browsers cannot see, download or delete it
    for method, path in (("get", ""), ("get", "/status"), ("get", "/download"), ("delete", "")):
        assert getattr(client, method)(f"/api/v1/reports/{rid}{path}", headers=B).status_code == 404
    assert client.get("/api/v1/reports", headers=B).json()["total"] == 0
    assert rid in [x["id"] for x in client.get("/api/v1/reports", headers=A).json()["items"]]
    assert client.delete(f"/api/v1/reports/{rid}", headers=A).status_code == 204
    assert client.get(f"/api/v1/reports/{rid}", headers=A).status_code == 404


def test_gemini_narrative_is_figure_checked(client):
    narrative = {
        "executive_summary": "Karnataka's per capita income was ₹3,00,000 in 2023-24 (official estimate). It is expected to reach ₹9,00,000 by 2030.",
        "introduction": "This report covers Karnataka.", "regional_overview": "", "comparison": "", "distribution": "",
        "indicator_analysis": [{"indicator_id": "pc_nsdp_current", "text": "Per capita income rose 11.1% between 2022-23 and 2023-24 (calculated by INDIQ)."},
                               {"indicator_id": "invented_indicator", "text": "ignored"}],
        "key_findings": ["Per capita income: ₹3,00,000 in 2023-24.", "Karnataka has 99 million smartphones."],
        "conclusions": "Figures are descriptive.", "limitations": ["Survey estimates carry sampling error."],
    }
    set_provider_override(ScriptedProvider(json_replies=[{"title": "Karnataka economy", "regions": ["Karnataka"], "report_type": "economic", "depth": "summary"},
                                                         narrative]))
    plan = client.post("/api/v1/reports/plan", json={"request": "Short economic report on Karnataka"}, headers=A).json()
    rid = client.post("/api/v1/reports", json={"plan": plan["plan"]}, headers=A).json()["id"]
    assert run_queue() == ["succeeded"]
    body = pdf_text(client.get(f"/api/v1/reports/{rid}/download", headers=A).content)
    assert "₹3,00,000" in body and "9,00,000" not in body and "smartphones" not in body
    assert "sentence(s) were removed" in body and "AI-assisted (Gemini scripted-model)" in body


def test_narrative_falls_back_to_data_only_when_gemini_fails():
    facts = {"title": "t", "scope": "Karnataka", "period": "All", "regions": ["Karnataka"], "comparisons": [], "unavailable": [],
             "indicators": [{"id": "pc_nsdp_current", "name": "Per capita income", "unit": "₹", "value_kind": "Official estimate", "publisher": "MoSPI",
                             "regions": [{"region": "Karnataka", "status": "ok", "latest": {"period": "2023-24", "value": 300000.0},
                                          "first": {"period": "2022-23", "value": 270000.0}, "change_pct": 11.11, "cagr_pct": 11.11}], "distribution": None}]}
    nar, source, removed, reason = writer.write(ScriptedProvider(json_replies=[AIError("ai_quota", "Quota used up.")]), facts, "standard", {300000.0})
    assert source == "data_only" and "Quota used up" in reason
    assert "₹3,00,000 in 2023-24 (official estimate)" in nar["indicator_analysis"][0]["text"]


def test_cancel_queued_report_and_unready_plans(client, db):
    plan = build_plan(db, ReportOptions(request="Economic report for Kerala"))
    r = service.create(db, "owner-cancel", plan, "x")
    service.cancel(db, r)
    assert db.get(Report, r.id).status == "cancelled" and run_queue() == []
    empty = {**plan, "indicators": [], "ready": False}
    with pytest.raises(Exception) as e:
        service.create(db, "owner-cancel", empty, "x")
    assert "no indicators" in str(e.value.detail)


def test_running_report_stops_at_next_stage_when_cancelled(db, monkeypatch):
    plan = build_plan(db, ReportOptions(request="Economic report for Karnataka"))
    r = service.create(db, "owner-cancel-2", plan, "x")
    original = runner._stage

    def cancel_during_retrieval(report_id, stage, detail=None):
        if stage == "retrieving":
            with SessionLocal() as s:
                s.get(Report, report_id).cancel_requested = True
                s.commit()
        original(report_id, stage, detail)

    monkeypatch.setattr(runner, "_stage", cancel_during_retrieval)
    assert run_queue() == ["cancelled"]
    db.expire_all()
    assert db.get(Report, r.id).status == "cancelled" and db.get(Report, r.id).file_name is None


def test_expired_reports_are_purged(client):
    plan = client.post("/api/v1/reports/plan", json={"request": "Economic report for Kerala", "depth": "summary"}, headers=A).json()
    rid = client.post("/api/v1/reports", json={"plan": plan["plan"]}, headers=A).json()["id"]
    run_queue()
    with SessionLocal() as db:
        rep = db.get(Report, rid)
        path = service.file_path(rep)
        assert path is not None and path.exists()
        rep.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
        assert service.purge_expired(db) == 1
    assert not path.exists()
    assert client.get(f"/api/v1/reports/{rid}/download", headers=A).status_code == 410


def test_indian_number_formatting():
    assert writer.indian(5100597) == "51,00,597" and writer.fmt_num(5100597, "₹ crore") == "₹51.01 lakh crore"
    assert writer.fmt_num(347903, "₹") == "₹3,47,903" and writer.fmt_num(7.912, "%") == "7.9%" and writer.fmt_num(0.104, "index") == "0.104"
