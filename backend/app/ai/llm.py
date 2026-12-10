"""Provider-neutral language-model interface.

The analyst agent and Report Studio talk to an ``LLMProvider``; ``gemini_client.GeminiProvider`` is the production
implementation and ``ScriptedProvider`` drives tests without network calls. Swapping providers means writing one
class that converts ``Turn`` objects to and from the provider's wire format.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol


class AIError(Exception):
    """A provider failure, mapped to a small set of codes the API and UI understand."""

    def __init__(self, code: str, message: str, *, retryable: bool = False, status: int = 502) -> None:
        super().__init__(message)
        self.code, self.message, self.retryable, self.status = code, message, retryable, status


NOT_CONFIGURED = AIError("ai_not_configured", "INDIQ Intelligence is not configured on this server (no Gemini API key).", status=503)


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]
    id: str | None = None


@dataclass
class ToolResult:
    name: str
    response: dict[str, Any]
    id: str | None = None


@dataclass
class Turn:
    """One conversation turn. ``raw`` keeps the provider's own form of a model turn (e.g. Gemini thought
    signatures) so multi-step tool use can be replayed exactly within one request."""

    role: Literal["user", "model", "tool"]
    text: str = ""
    calls: list[ToolCall] = field(default_factory=list)
    results: list[ToolResult] = field(default_factory=list)
    raw: Any = None


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema


@dataclass
class TextDelta:
    text: str


@dataclass
class TurnDone:
    """End of one model turn: the complete turn (with any tool calls) and token usage."""

    turn: Turn
    usage: dict[str, int] = field(default_factory=dict)
    finish_reason: str | None = None


Event = TextDelta | TurnDone


class LLMProvider(Protocol):
    name: str
    model: str

    def stream_turn(self, *, system: str, turns: list[Turn], tools: list[ToolSpec], tool_mode: str = "auto",
                    temperature: float = 0.2) -> Iterator[Event]:
        """Stream one model turn. Text arrives as ``TextDelta``; the turn ends with exactly one ``TurnDone``."""
        ...

    def generate_json(self, *, system: str, prompt: str, schema: dict[str, Any], temperature: float = 0.2) -> dict[str, Any]:
        """One structured-output call returning JSON that matches ``schema`` (validated by the caller)."""
        ...


class ScriptedProvider:
    """Deterministic provider for tests: replays scripted turns and JSON replies, and records what it was sent."""

    name = "scripted"

    def __init__(self, turns: list[Turn | AIError] | None = None, json_replies: list[dict | AIError] | None = None, model: str = "scripted-model") -> None:
        self.model = model
        self._turns = list(turns or [])
        self._json = list(json_replies or [])
        self.calls: list[dict[str, Any]] = []

    def stream_turn(self, *, system: str, turns: list[Turn], tools: list[ToolSpec], tool_mode: str = "auto", temperature: float = 0.2) -> Iterator[Event]:
        self.calls.append({"kind": "turn", "system": system, "turns": list(turns), "tools": [t.name for t in tools], "tool_mode": tool_mode})
        if not self._turns:
            raise AIError("bad_response", "Scripted provider has no more turns.")
        nxt = self._turns.pop(0)
        if isinstance(nxt, AIError):
            raise nxt
        for k in range(0, len(nxt.text), 24):
            yield TextDelta(nxt.text[k:k + 24])
        yield TurnDone(Turn("model", nxt.text, list(nxt.calls)), {"prompt_tokens": 10, "output_tokens": 5})

    def generate_json(self, *, system: str, prompt: str, schema: dict[str, Any], temperature: float = 0.2) -> dict[str, Any]:
        self.calls.append({"kind": "json", "system": system, "prompt": prompt})
        if not self._json:
            raise AIError("bad_response", "Scripted provider has no more JSON replies.")
        nxt = self._json.pop(0)
        if isinstance(nxt, AIError):
            raise nxt
        return nxt
