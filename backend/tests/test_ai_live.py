"""Optional checks against the real Gemini API. Skipped unless RUN_LIVE_AI=1 and a key is supplied:

    RUN_LIVE_AI=1 LIVE_GEMINI_API_KEY=... LIVE_GEMINI_MODEL=gemini-3.8-flash pytest tests/test_ai_live.py

They make a few small, paid requests and never run in CI.
"""

import os

import pytest

from app.ai import agent
from app.ai.gemini_client import GeminiProvider
from app.ai.llm import AIError, Turn
from tests.test_economy import nas_ingested  # noqa: F401

pytestmark = pytest.mark.skipif(not (os.environ.get("RUN_LIVE_AI") == "1" and os.environ.get("LIVE_GEMINI_API_KEY")),
                                reason="live Gemini tests are opt-in (RUN_LIVE_AI=1 and LIVE_GEMINI_API_KEY)")


def provider() -> GeminiProvider:
    return GeminiProvider(os.environ["LIVE_GEMINI_API_KEY"], os.environ.get("LIVE_GEMINI_MODEL", "gemini-3.8-flash"), timeout_s=60, retries=2)


def test_live_structured_output():
    data = provider().generate_json(system="Return JSON only.", prompt="Give follow_ups: two short questions about Indian rainfall data.",
                                    schema={"type": "object", "properties": {"follow_ups": {"type": "array", "items": {"type": "string"}}}, "required": ["follow_ups"]})
    assert isinstance(data["follow_ups"], list) and data["follow_ups"]


def test_live_function_calling_end_to_end(nas_ingested):  # noqa: F811
    events = list(agent.run(provider(), [], "What was Karnataka's per capita income in the latest year INDIQ has?"))
    res = events[-1][1]
    assert any(t["name"] in ("get_time_series", "get_region_profile", "rank_regions") for t in res.tool_trace)
    assert res.sources and res.grounding["status"] in ("verified", "none")


def test_live_invalid_key_maps_to_auth_error():
    with pytest.raises(AIError) as e:
        list(GeminiProvider("invalid-key", os.environ.get("LIVE_GEMINI_MODEL", "gemini-3.8-flash"), retries=1).stream_turn(
            system="s", turns=[Turn("user", "hi")], tools=[]))
    assert e.value.code == "ai_auth"
