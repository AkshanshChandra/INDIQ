"""INDIQ Intelligence: Gemini client, controlled tools, read-only access, agent loop, citations and the conversation API.

Gemini is never called: the provider is a ScriptedProvider (or a mocked SDK client). See test_ai_live.py for the
optional tests against the real API.
"""

import json

import httpx
import pytest
from google.genai import errors as gerrors
from google.genai import types as gtypes
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.ai import agent, grounding
from app.ai.gemini_client import GeminiProvider, map_error, set_provider_override
from app.ai.llm import AIError, ScriptedProvider, ToolCall, Turn, TurnDone
from app.ai.readonly import ai_session
from app.ai.tools import ToolContext, execute, trend_stats
from tests.test_economy import nas_ingested  # noqa: F401  (fixture: Karnataka and Kerala state accounts)

pytestmark = pytest.mark.usefixtures("nas_ingested")
CLIENT_A = {"X-INDIQ-Client": "client-a-0123456789abcdefghijkl"}
CLIENT_B = {"X-INDIQ-Client": "client-b-0123456789abcdefghijkl"}


@pytest.fixture(autouse=True)
def _no_override():
    yield
    set_provider_override(None)


def sse(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.strip().split("\n\n"):
        name, _, data = block.partition("\ndata: ")
        out.append((name.removeprefix("event: "), json.loads(data)))
    return out


# ------------------------------------------------------------------ Gemini client
def _api_error(code: int, message: str, status: str) -> gerrors.APIError:
    return gerrors.APIError(code, {"error": {"code": code, "message": message, "status": status}})


@pytest.mark.parametrize(("exc", "code"), [
    (_api_error(400, "API key not valid. Please pass a valid API key.", "INVALID_ARGUMENT"), "ai_auth"),
    (_api_error(403, "Permission denied", "PERMISSION_DENIED"), "ai_auth"),
    (_api_error(429, "You exceeded your current quota", "RESOURCE_EXHAUSTED"), "ai_quota"),
    (_api_error(429, "Too many requests", "RESOURCE_EXHAUSTED"), "ai_rate_limited"),
    (_api_error(404, "models/x is not found", "NOT_FOUND"), "ai_model"),
    (_api_error(402, "Your prepayment credits are depleted.", "RESOURCE_EXHAUSTED"), "ai_quota"),
    (_api_error(503, "overloaded", "UNAVAILABLE"), "ai_unavailable"),
    (httpx.ReadTimeout("timed out"), "ai_timeout"),
    (httpx.ConnectError("refused"), "ai_unavailable"),
])
def test_gemini_errors_map_to_safe_codes(exc, code):
    err = map_error(exc)
    assert err.code == code
    assert "key" not in err.message.lower() or code == "ai_auth"


def _chunk(parts, finish="STOP"):
    return gtypes.GenerateContentResponse(candidates=[gtypes.Candidate(content=gtypes.Content(role="model", parts=parts), finish_reason=finish)],
                                          usage_metadata=gtypes.GenerateContentResponseUsageMetadata(prompt_token_count=11, candidates_token_count=7))


def test_gemini_provider_parses_streamed_text_and_function_calls(monkeypatch):
    p = GeminiProvider("test-key-not-real", "gemini-test", timeout_s=5, retries=1)
    seen = {}

    def fake_stream(*, model, contents, config):
        seen.update(model=model, contents=contents, config=config)
        yield _chunk([gtypes.Part.from_text(text="Checking ")])
        yield _chunk([gtypes.Part(function_call=gtypes.FunctionCall(name="search_regions", args={"query": "Karnataka"}, id="c1"))])

    monkeypatch.setattr(p._client.models, "generate_content_stream", fake_stream)
    events = list(p.stream_turn(system="sys", turns=[Turn("user", "hi")], tools=agent.tool_specs()))
    done = events[-1]
    assert isinstance(done, TurnDone) and done.turn.text == "Checking "
    assert done.turn.calls[0].name == "search_regions" and done.turn.calls[0].args == {"query": "Karnataka"}
    assert done.turn.raw is not None  # replayed as-is next step (keeps thought signatures)
    cfg = seen["config"]
    assert cfg.automatic_function_calling.disable is True  # INDIQ runs tools, never the SDK
    assert {f.name for f in cfg.tools[0].function_declarations} >= {"search_regions", "rank_regions", "compare_regions"}
    assert seen["model"] == "gemini-test" and done.usage["prompt_tokens"] == 11


def test_gemini_structured_output_rejects_malformed_json(monkeypatch):
    p = GeminiProvider("test-key-not-real", "gemini-test")
    monkeypatch.setattr(p._client.models, "generate_content", lambda **kw: gtypes.GenerateContentResponse(
        candidates=[gtypes.Candidate(content=gtypes.Content(role="model", parts=[gtypes.Part.from_text(text="not json")]))]))
    with pytest.raises(AIError) as e:
        p.generate_json(system="s", prompt="p", schema={"type": "object"})
    assert e.value.code == "ai_bad_response"


def test_gemini_safety_stop_is_reported(monkeypatch):
    p = GeminiProvider("test-key-not-real", "gemini-test")
    monkeypatch.setattr(p._client.models, "generate_content_stream", lambda **kw: iter([_chunk([gtypes.Part.from_text(text="x")], finish="SAFETY")]))
    with pytest.raises(AIError) as e:
        list(p.stream_turn(system="s", turns=[Turn("user", "q")], tools=[]))
    assert e.value.code == "ai_blocked"


# ------------------------------------------------------------------ tools and database safety
def run_tool(name, args):
    with ai_session() as db:
        ctx = ToolContext(db)
        return execute(ctx, name, args), ctx


def test_ai_session_is_read_only_with_a_statement_timeout():
    with ai_session() as db:
        assert db.execute(text("SHOW transaction_read_only")).scalar() == "on"
        assert db.execute(text("SHOW statement_timeout")).scalar() not in ("0", None)
        with pytest.raises(DBAPIError) as e:
            db.execute(text("INSERT INTO regions (id, name, level, name_variants, attributes, created_at, updated_at) "
                            "VALUES ('x-evil', 'x', 'state', '{}', '{}', now(), now())"))
        assert "read-only" in str(e.value.orig).lower()


@pytest.mark.parametrize(("name", "args", "fragment"), [
    ("get_time_series", {"region_id": "x'; DROP TABLE regions; --", "indicator_id": "pc_nsdp_current"}, "Invalid region id"),
    ("get_time_series", {"region_id": "in-zz", "indicator_id": "pc_nsdp_current"}, "Unknown region id"),
    ("get_time_series", {"region_id": "in-ka", "indicator_id": "made_up"}, "Unknown indicator"),
    ("get_time_series", {"region_id": "in-ka", "indicator_id": "pc_nsdp_current", "start": "2024", "end": "2020"}, "before"),
    ("get_time_series", {"region_id": "in-ka", "indicator_id": "pc_nsdp_current", "start": "last year"}, "must look like"),
    ("rank_regions", {"indicator_id": "pc_nsdp_current", "level": "district"}, "not published for districts"),
    ("rank_regions", {"indicator_id": "pc_nsdp_current", "level": "state", "sql": "SELECT 1"}, "Unknown argument"),
    ("compare_regions", {"region_ids": ["in-ka"], "indicator_ids": ["pc_nsdp_current"]}, "2 to 8"),
    ("drop_database", {}, "Unknown tool"),
    ("analyse_relationship", {"indicator_x": "pc_nsdp_current", "indicator_y": "gdp_current", "level": "state"}, "at least 6"),
])
def test_tools_validate_model_arguments(name, args, fragment):
    res, _ = run_tool(name, args)
    assert res["ok"] is False and fragment.lower() in res["error"].lower()


def test_time_series_returns_values_growth_and_citation():
    res, ctx = run_tool("get_time_series", {"region_id": "in-ka", "indicator_id": "pc_nsdp_current"})
    assert res["ok"]
    r = res["result"]
    assert [p["value"] for p in r["points"]] == [270000.0, 300000.0]
    assert r["stats"]["change_pct"] == pytest.approx(11.11, abs=0.01) and r["stats"]["cagr_pct"] == pytest.approx(11.11, abs=0.1)
    src = ctx.sources["mospi-state-accounts"]
    assert src["publisher"] and src["source_url"].startswith("http") and "Official estimate" in src["value_kinds"] and src["version_number"] >= 1
    assert ctx.artifacts[0]["type"] == "line" and ctx.artifacts[0]["series"][0]["points"][-1]["value"] == 300000.0
    assert 300000.0 in ctx.numbers


def test_rank_regions_limits_and_reports_coverage():
    res, ctx = run_tool("rank_regions", {"indicator_id": "pc_nsdp_current", "level": "state", "limit": 3, "order": "highest"})
    r = res["result"]
    assert [x["name"] for x in r["results"]] == ["Karnataka", "Kerala"] and r["coverage"]["with_data"] == 2
    assert {a["type"] for a in ctx.artifacts} == {"bar", "map"}
    assert r["summary"]["median"] == 275000.0 and r["summary"]["mean"] == 275000.0
    assert "india_same_period" in r  # national value is a precise field, never only a rounded note


def test_compare_regions_uses_comparability_rules():
    res, ctx = run_tool("compare_regions", {"region_ids": ["in-ka", "in-kl"], "indicator_ids": ["pc_nsdp_current", "gdp_current"]})
    panels = {p["indicator"]["id"]: p for p in res["result"]["panels"]}
    assert panels["pc_nsdp_current"]["status"] in ("ok", "caution")
    assert {x["region"] for x in panels["pc_nsdp_current"]["latest"]} == {"Karnataka", "Kerala"}
    assert any(a["type"] == "table" for a in ctx.artifacts)


def test_missing_data_is_reported_not_invented():
    res, _ = run_tool("get_time_series", {"region_id": "in-kl", "indicator_id": "pc_nsdp_current", "start": "2010", "end": "2012"})
    assert res["ok"] and res["result"]["status"] == "no_data" and "spans" in res["result"]["note"]


def test_trend_statistics():
    from datetime import UTC, datetime

    from app.models import Indicator

    ind = Indicator(id="x", granularity="fiscal_year", unit="₹")
    pts = [{"t": datetime(2011 + k, 4, 1, tzinfo=UTC), "label": str(2011 + k), "value": 100 * 1.1 ** k} for k in range(6)]
    s = trend_stats(ind, pts)
    assert s["cagr_pct"] == pytest.approx(10.0, abs=0.05) and s["change_pct"] == pytest.approx(61.05, abs=0.05) and s["observations"] == 6


# ------------------------------------------------------------------ figure check
def test_figure_check_accepts_roundings_and_flags_invented_numbers():
    known = {300000.0, 5100597.0, 7.9, 11.11}
    assert grounding.check("Per capita income was ₹3,00,000 in 2023-24 and GSDP ₹51.01 lakh crore; growth 7.9%, up 11.1%.", known)["status"] == "verified"
    res = grounding.check("Income rose to ₹4,12,000 in 2023-24.", known)
    assert res["status"] == "unverified" and res["unmatched"] == ["4,12,000"]
    assert grounding.check("Ranked 2nd in 2023-24 (NFHS-5), at 05:00 on 9 Dec.", known)["status"] == "none"  # ordinals, periods, times
    assert grounding.check("Ranked 2nd of 36 states.", known | {36.0})["status"] == "verified"  # counts come from tool coverage
    cleaned, removed = grounding.strip_unverified_sentences("Income was ₹3,00,000. It will reach ₹9,99,999 by 2030. Good.", known)
    assert removed == 1 and "9,99,999" not in cleaned and "3,00,000" in cleaned


# ------------------------------------------------------------------ agent loop
def scripted_answer(final: str) -> ScriptedProvider:
    return ScriptedProvider(
        turns=[Turn("model", "Let me check.", [ToolCall("search_regions", {"query": "Karnataka"}), ToolCall("get_time_series", {"region_id": "in-ka", "indicator_id": "pc_nsdp_current"})]),
               Turn("model", final)],
        json_replies=[{"follow_ups": ["Compare Karnataka with Kerala", "How did per capita income change since 2022-23?", "x"]}])


def test_agent_runs_tools_and_returns_cited_grounded_answer():
    prov = scripted_answer("Karnataka's per capita income was ₹3,00,000 in 2023-24 (official estimate), up 11.1% on 2022-23 (calculated by INDIQ).")
    events = list(agent.run(prov, [], "How rich is Karnataka?"))
    names = [e for e, _ in events]
    assert "reset" in names and names.count("tool") == 4 and names[-1] == "result"
    res = events[-1][1]
    assert res.grounding["status"] == "verified"
    assert res.sources[0]["dataset_id"] == "mospi-state-accounts" and res.artifacts[0]["type"] == "line"
    assert res.follow_ups == ["Compare Karnataka with Kerala", "How did per capita income change since 2022-23?"]  # too-short one dropped
    assert res.entities["regions"]["in-ka"] == "Karnataka"
    tool_turn = prov.calls[1]["turns"][-1]
    assert tool_turn.role == "tool" and tool_turn.results[1].response["points"][-1]["value"] == 300000.0


def test_agent_flags_numbers_the_tools_did_not_return():
    res = list(agent.run(scripted_answer("Karnataka's per capita income was ₹5,55,555."), [], "q"))[-1][1]
    assert res.grounding["status"] == "unverified" and "5,55,555" in res.grounding["unmatched"]


def test_agent_passes_tool_errors_back_to_the_model():
    prov = ScriptedProvider(turns=[Turn("model", "", [ToolCall("get_time_series", {"region_id": "in-ka", "indicator_id": "nope"})]),
                                   Turn("model", "INDIQ does not store that indicator.")], json_replies=[{"follow_ups": []}])
    res = list(agent.run(prov, [], "q"))[-1][1]
    assert res.tool_trace[0]["ok"] is False and "Unknown indicator" in prov.calls[1]["turns"][-1].results[0].response["error"]


def test_agent_forces_an_answer_after_the_step_limit(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "ai_max_tool_steps", 2)
    loop = Turn("model", "", [ToolCall("search_regions", {"query": "Kerala"})])
    prov = ScriptedProvider(turns=[loop, Turn("model", "Answer with what I have.")], json_replies=[{"follow_ups": []}])
    res = list(agent.run(prov, [], "q"))[-1][1]
    assert res.text == "Answer with what I have." and prov.calls[1]["tool_mode"] == "none"


def test_system_prompt_forbids_outside_numbers_and_causal_claims():
    from app.ai.prompts import ANALYST_SYSTEM

    assert "ONLY from INDIQ tool results" in ANALYST_SYSTEM and "Correlation is never causation" in ANALYST_SYSTEM


# ------------------------------------------------------------------ conversation API
def test_ai_status_and_not_configured(client):
    assert client.get("/api/v1/ai/status").json()["enabled"] is False
    r = client.post("/api/v1/ai/chat/stream", json={"message": "Compare Karnataka and Kerala"}, headers=CLIENT_A)
    assert r.status_code == 503 and r.json()["error"]["code"] == "ai_not_configured"


def test_conversation_requires_client_id(client):
    assert client.get("/api/v1/ai/conversations").status_code == 401
    assert client.get("/api/v1/ai/conversations", headers={"X-INDIQ-Client": "short"}).status_code == 401


def test_streamed_chat_saves_answer_sources_and_isolates_owners(client):
    set_provider_override(scripted_answer("Karnataka: ₹3,00,000 in 2023-24 (official estimate)."))
    r = client.post("/api/v1/ai/chat/stream", json={"message": "How rich is Karnataka?"}, headers=CLIENT_A)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = sse(r.text)
    assert events[0][0] == "conversation" and any(e == "delta" for e, _ in events) and events[-1][0] == "done"
    msg = events[-1][1]
    assert msg["sources"][0]["publisher"] and msg["artifacts"][0]["type"] == "line" and msg["grounding"]["status"] == "verified"
    conv_id = events[0][1]["id"]
    detail = client.get(f"/api/v1/ai/conversations/{conv_id}", headers=CLIENT_A).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"] and detail["messages"][1]["sources"]
    assert client.get(f"/api/v1/ai/conversations/{conv_id}", headers=CLIENT_B).status_code == 404
    assert client.delete(f"/api/v1/ai/conversations/{conv_id}", headers=CLIENT_B).status_code == 404
    assert conv_id in [c["id"] for c in client.get("/api/v1/ai/conversations?q=rich", headers=CLIENT_A).json()["items"]]
    assert client.get("/api/v1/ai/conversations", headers=CLIENT_B).json()["total"] == 0

    # follow-up: the model is reminded which regions were discussed
    follow = ScriptedProvider(turns=[Turn("model", "Kerala's figure is not requested; Karnataka remains as above.")], json_replies=[{"follow_ups": []}])
    set_provider_override(follow)
    r2 = client.post("/api/v1/ai/chat/stream", json={"conversation_id": conv_id, "message": "And their agriculture?"}, headers=CLIENT_A)
    assert sse(r2.text)[-1][0] == "done"
    assert "Karnataka: in-ka" in follow.calls[0]["system"]
    assert [t.role for t in follow.calls[0]["turns"]] == ["user", "model", "user"]

    # regenerate replaces the last answer
    set_provider_override(ScriptedProvider(turns=[Turn("model", "Regenerated.")], json_replies=[{"follow_ups": []}]))
    r3 = client.post("/api/v1/ai/chat/stream", json={"conversation_id": conv_id, "regenerate": True}, headers=CLIENT_A)
    assert sse(r3.text)[-1][1]["content"] == "Regenerated."
    msgs = client.get(f"/api/v1/ai/conversations/{conv_id}", headers=CLIENT_A).json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"] and msgs[-1]["content"] == "Regenerated."

    assert client.delete(f"/api/v1/ai/conversations/{conv_id}/messages", headers=CLIENT_A).status_code == 204
    assert client.get(f"/api/v1/ai/conversations/{conv_id}", headers=CLIENT_A).json()["messages"] == []
    assert client.delete(f"/api/v1/ai/conversations/{conv_id}", headers=CLIENT_A).status_code == 204


def test_provider_failure_ends_the_stream_with_an_error_event(client):
    set_provider_override(ScriptedProvider(turns=[AIError("ai_quota", "Quota used up.", status=503)]))
    events = sse(client.post("/api/v1/ai/chat/stream", json={"message": "Anything"}, headers=CLIENT_A).text)
    assert events[-1] == ("error", {"code": "ai_quota", "message": "Quota used up."})
    conv = client.get(f"/api/v1/ai/conversations/{events[0][1]['id']}", headers=CLIENT_A).json()
    assert conv["messages"][-1]["status"] == "error"


def test_non_streaming_chat_returns_json(client):
    set_provider_override(scripted_answer("Karnataka: ₹3,00,000."))
    r = client.post("/api/v1/ai/chat", json={"message": "Karnataka income"}, headers=CLIENT_A)
    assert r.status_code == 200 and r.json()["message"]["content"] == "Karnataka: ₹3,00,000."


def test_message_length_is_validated(client):
    set_provider_override(scripted_answer("x"))
    assert client.post("/api/v1/ai/chat", json={"message": "x"}, headers=CLIENT_A).status_code == 422
    assert client.post("/api/v1/ai/chat", json={"message": "y" * 2001}, headers=CLIENT_A).status_code == 422
