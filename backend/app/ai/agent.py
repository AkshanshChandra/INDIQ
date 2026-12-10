"""The analyst agent: a bounded tool-use loop over the controlled data tools.

Each step streams one model turn. If the model requests tools, INDIQ validates and runs them (read-only) and sends the
results back; when the model answers without tool calls, the answer is checked against the data the tools returned
(figure check), follow-up questions are requested as structured output, and the result is returned with the charts,
tables, maps and sources the tools produced.

``run`` is a generator of ``(event, data)`` pairs so the API can stream progress; the last event is ``("result", AgentResult)``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from app.ai import grounding
from app.ai.llm import AIError, LLMProvider, TextDelta, ToolResult, ToolSpec, Turn, TurnDone
from app.ai.prompts import ANALYST_SYSTEM, FOLLOWUP_PROMPT, FOLLOWUP_SCHEMA, FOLLOWUP_SYSTEM
from app.ai.readonly import ai_session
from app.ai.tools import BY_NAME, TOOLS, ToolContext, execute
from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger("ai.agent")
MAX_RESULT_CHARS = 24_000
MAX_ARTIFACTS = 10


@dataclass
class AgentResult:
    text: str
    artifacts: list[dict] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    tool_trace: list[dict] = field(default_factory=list)
    follow_ups: list[str] = field(default_factory=list)
    grounding: dict = field(default_factory=dict)
    usage: dict = field(default_factory=dict)
    entities: dict = field(default_factory=dict)


def tool_specs() -> list[ToolSpec]:
    return [ToolSpec(t.name, t.description, t.parameters) for t in TOOLS]


def _compact(payload: dict) -> dict:
    """Keep tool results within a sensible size for the model by trimming long lists."""
    raw = json.dumps(payload, default=str)
    if len(raw) <= MAX_RESULT_CHARS:
        return json.loads(raw)
    data = json.loads(raw)

    def trim(x: Any, n: int) -> Any:
        if isinstance(x, list):
            return [trim(v, n) for v in x[:n]] + ([f"... {len(x) - n} more items omitted"] if len(x) > n else [])
        if isinstance(x, dict):
            return {k: trim(v, n) for k, v in x.items()}
        return x

    for n in (25, 12, 6):
        data = trim(data, n)
        if len(json.dumps(data)) <= MAX_RESULT_CHARS:
            break
    return data


def _memory_note(entities: dict, summary: str | None) -> str:
    parts = []
    if summary:
        parts.append(f"Summary of earlier turns: {summary}")
    regions = entities.get("regions") or {}
    if regions:
        parts.append("Regions already discussed (name: id): " + "; ".join(f"{v}: {k}" for k, v in list(regions.items())[-12:]))
    inds = entities.get("indicators") or {}
    if inds:
        parts.append("Indicators already used (id: name): " + "; ".join(f"{k}: {v}" for k, v in list(inds.items())[-12:]))
    return ("\n\nConversation memory (use it to resolve follow-up questions):\n" + "\n".join(parts)) if parts else ""


def run(provider: LLMProvider, history: list[Turn], question: str, *, entities: dict | None = None, summary: str | None = None) -> Iterator[tuple[str, Any]]:
    settings = get_settings()
    max_steps = max(2, settings.ai_max_tool_steps)
    system = ANALYST_SYSTEM + _memory_note(entities or {}, summary)
    specs = tool_specs()
    turns: list[Turn] = [*history, Turn("user", question)]
    trace: list[dict] = []
    usage = {"prompt_tokens": 0, "output_tokens": 0, "model_turns": 0}
    final_text = ""
    with ai_session() as db:
        ctx = ToolContext(db)
        for step in range(max_steps):
            mode = "auto" if step < max_steps - 1 else "none"  # last step: answer with what has been retrieved
            done: TurnDone | None = None
            for ev in provider.stream_turn(system=system, turns=turns, tools=specs, tool_mode=mode):
                if isinstance(ev, TextDelta):
                    yield "delta", {"text": ev.text}
                elif isinstance(ev, TurnDone):
                    done = ev
            if done is None:
                raise AIError("ai_bad_response", "The AI returned an empty turn.", retryable=True)
            usage["model_turns"] += 1
            usage["prompt_tokens"] += done.usage.get("prompt_tokens", 0)
            usage["output_tokens"] += done.usage.get("output_tokens", 0)
            turns.append(done.turn)
            if not done.turn.calls:
                final_text = done.turn.text.strip()
                break
            if done.turn.text.strip():
                yield "reset", {}  # text written before a tool call is a preamble, not the answer
            results = []
            for call in done.turn.calls[:6]:
                label = BY_NAME[call.name].label if call.name in BY_NAME else call.name
                yield "tool", {"name": call.name, "label": label, "state": "running", "args": call.args}
                res = execute(ctx, call.name, call.args)
                entry = {"name": call.name, "args": call.args, "ok": res["ok"]}
                if not res["ok"]:
                    entry["error"] = res["error"]
                trace.append(entry)
                yield "tool", {"name": call.name, "label": label, "state": "done" if res["ok"] else "error", "error": res.get("error")}
                results.append(ToolResult(call.name, _compact(res["result"]) if res["ok"] else {"error": res["error"]}, call.id))
            turns.append(Turn("tool", results=results))
        if not final_text:
            raise AIError("ai_no_answer", "The analyst could not produce an answer for this question. Try rephrasing it.", status=502)
        known = set(ctx.numbers)
        ctx.track(question)
        known |= ctx.numbers
        check = grounding.check(final_text, known)
        artifacts = ctx.artifacts[:MAX_ARTIFACTS]
        sources = list(ctx.sources.values())
        entities_out = ctx.entities
    follow = _follow_ups(provider, question, final_text, [t["name"] for t in trace])
    yield "result", AgentResult(final_text, artifacts, sources, trace, follow, check, usage, entities_out)


def _follow_ups(provider: LLMProvider, question: str, answer: str, tools: list[str]) -> list[str]:
    try:
        data = provider.generate_json(system=FOLLOWUP_SYSTEM, prompt=FOLLOWUP_PROMPT.format(question=question[:500], answer=answer[:1500],
                                                                                            tools=", ".join(sorted(set(tools))) or "none"),
                                      schema=FOLLOWUP_SCHEMA, temperature=0.4)
    except AIError as exc:
        log.info("ai.followups_skipped", code=exc.code)
        return []
    items = data.get("follow_ups") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    return [s.strip()[:120] for s in items if isinstance(s, str) and 8 <= len(s.strip()) <= 160][:3]
