"""Google Gemini provider, using the official ``google-genai`` SDK.

* The API key is read from settings only (``GEMINI_API_KEY``); it is never logged, returned or sent to the browser.
* The model is configurable (``GEMINI_MODEL``) and must support function calling and structured output.
* Timeouts and retries use the SDK's own ``HttpOptions`` / ``HttpRetryOptions`` (408, 429 and 5xx are retried with
  exponential back-off); errors are mapped to ``AIError`` codes (auth, quota, rate_limited, timeout, unavailable...).
* Tools are declared from JSON schema and executed by INDIQ, never by the SDK: automatic function calling is
  disabled, so the model can only *request* a tool; the tool layer validates and runs it.
* Within one request, model turns are replayed as the SDK returned them (``Content`` objects), which preserves
  Gemini thought signatures across tool calls.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from functools import lru_cache
from typing import Any

from app.ai.llm import NOT_CONFIGURED, AIError, Event, TextDelta, ToolCall, ToolSpec, Turn, TurnDone
from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger("ai.gemini")
RETRY_STATUS = [408, 429, 500, 502, 503, 504]


def map_error(exc: Exception) -> AIError:
    """Translate SDK/transport exceptions into AIError without leaking request details or keys."""
    from google.genai import errors

    if isinstance(exc, AIError):
        return exc
    if isinstance(exc, errors.APIError):
        code = int(getattr(exc, "code", 0) or 0)
        msg = (getattr(exc, "message", None) or "").lower()
        status = (getattr(exc, "status", None) or "").upper()
        if code in (401, 403) or "api key" in msg or status in ("UNAUTHENTICATED", "PERMISSION_DENIED"):
            return AIError("ai_auth", "The Gemini API rejected the server's credentials. Check GEMINI_API_KEY.", status=503)
        if code == 402 or "credits" in msg or "prepay" in msg:
            log.error("gemini.billing", detail="The Gemini project has no prepaid credits or billing; add them in Google AI Studio.")
            return AIError("ai_quota", "The AI service is unavailable right now (usage credits are used up). Please try again later.", status=503)
        if code == 429 or status == "RESOURCE_EXHAUSTED":
            if "quota" in msg or "billing" in msg:
                return AIError("ai_quota", "The Gemini API quota for this server is used up. Try again later.", status=503)
            return AIError("ai_rate_limited", "The AI service is busy. Please try again in a minute.", retryable=True, status=503)
        if code == 404:
            return AIError("ai_model", "The configured Gemini model is not available. Check GEMINI_MODEL.", status=503)
        if code == 400:
            if "safety" in msg or "blocked" in msg:
                return AIError("ai_blocked", "The request was declined by the AI provider's safety filters.", status=422)
            return AIError("ai_bad_request", "The AI provider rejected the request.", status=502)
        if code >= 500:
            return AIError("ai_unavailable", "The AI service is temporarily unavailable.", retryable=True, status=503)
        return AIError("ai_error", f"AI provider error ({code}).", status=502)
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return AIError("ai_timeout", "The AI service took too long to respond.", retryable=True, status=504)
    if "connect" in name or "network" in name or "transport" in name:
        return AIError("ai_unavailable", "Could not reach the AI service.", retryable=True, status=503)
    return AIError("ai_error", "Unexpected error while calling the AI service.", status=502)


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_s: float = 60.0, retries: int = 3) -> None:
        from google import genai
        from google.genai import types

        self.model = model
        self._types = types
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout_s * 1000),  # milliseconds
                retry_options=types.HttpRetryOptions(attempts=max(1, retries), initial_delay=1.0, max_delay=20.0, http_status_codes=RETRY_STATUS),
            ),
        )

    # ------------------------------------------------------------ conversion
    def _contents(self, turns: list[Turn]) -> list[Any]:
        t = self._types
        out = []
        for turn in turns:
            if turn.role == "model" and turn.raw is not None:
                out.append(turn.raw)
            elif turn.role == "model":
                parts = ([t.Part.from_text(text=turn.text)] if turn.text else []) + [
                    t.Part(function_call=t.FunctionCall(name=c.name, args=c.args, id=c.id)) for c in turn.calls]
                out.append(t.Content(role="model", parts=parts or [t.Part.from_text(text="")]))
            elif turn.role == "tool":
                out.append(t.Content(role="user", parts=[t.Part.from_function_response(name=r.name, response=r.response, id=r.id) for r in turn.results]))
            else:
                out.append(t.Content(role="user", parts=[t.Part.from_text(text=turn.text)]))
        return out

    def _config(self, system: str, tools: list[ToolSpec], tool_mode: str, temperature: float, **extra: Any) -> Any:
        t = self._types
        cfg: dict[str, Any] = {"system_instruction": system, "temperature": temperature,
                               "automatic_function_calling": t.AutomaticFunctionCallingConfig(disable=True), **extra}
        if tools:
            cfg["tools"] = [t.Tool(function_declarations=[
                t.FunctionDeclaration(name=s.name, description=s.description, parameters_json_schema=s.parameters) for s in tools])]
            mode = {"auto": t.FunctionCallingConfigMode.AUTO, "any": t.FunctionCallingConfigMode.ANY, "none": t.FunctionCallingConfigMode.NONE}[tool_mode]
            cfg["tool_config"] = t.ToolConfig(function_calling_config=t.FunctionCallingConfig(mode=mode))
        return t.GenerateContentConfig(**cfg)

    # ------------------------------------------------------------ calls
    def stream_turn(self, *, system: str, turns: list[Turn], tools: list[ToolSpec], tool_mode: str = "auto", temperature: float = 0.2) -> Iterator[Event]:
        t = self._types
        try:
            stream = self._client.models.generate_content_stream(model=self.model, contents=self._contents(turns),
                                                                 config=self._config(system, tools, tool_mode, temperature))
            parts: list[Any] = []
            text: list[str] = []
            calls: list[ToolCall] = []
            usage: dict[str, int] = {}
            finish = None
            for chunk in stream:
                if chunk.usage_metadata:
                    um = chunk.usage_metadata
                    usage = {"prompt_tokens": um.prompt_token_count or 0, "output_tokens": um.candidates_token_count or 0,
                             "thought_tokens": um.thoughts_token_count or 0}
                cand = (chunk.candidates or [None])[0]
                if cand is None:
                    continue
                if cand.finish_reason:
                    finish = str(cand.finish_reason)
                for part in (cand.content.parts if cand.content and cand.content.parts else []):
                    parts.append(part)
                    if part.function_call:
                        fc = part.function_call
                        calls.append(ToolCall(name=fc.name or "", args=dict(fc.args or {}), id=fc.id))
                    elif part.text and not part.thought:
                        text.append(part.text)
                        yield TextDelta(part.text)
        except Exception as exc:  # noqa: BLE001 - mapped below
            err = map_error(exc)
            log.warning("gemini.error", code=err.code, model=self.model, error_type=type(exc).__name__)
            raise err from None
        if finish and "SAFETY" in finish.upper():
            raise AIError("ai_blocked", "The AI provider's safety filters stopped this answer.", status=422)
        raw = t.Content(role="model", parts=parts) if parts else None
        log.info("gemini.turn", model=self.model, tool_calls=[c.name for c in calls], **usage)
        yield TurnDone(Turn("model", "".join(text), calls, raw=raw), usage, finish)

    def generate_json(self, *, system: str, prompt: str, schema: dict[str, Any], temperature: float = 0.2) -> dict[str, Any]:
        try:
            resp = self._client.models.generate_content(
                model=self.model, contents=prompt,
                config=self._config(system, [], "auto", temperature, response_mime_type="application/json", response_json_schema=schema))
        except Exception as exc:  # noqa: BLE001
            err = map_error(exc)
            log.warning("gemini.error", code=err.code, model=self.model, error_type=type(exc).__name__)
            raise err from None
        raw = resp.text or ""
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise AIError("ai_bad_response", "The AI returned malformed structured output.", retryable=True) from exc
        if not isinstance(data, dict):
            raise AIError("ai_bad_response", "The AI returned an unexpected structure.", retryable=True)
        return data


_override: Any = None


def set_provider_override(provider: Any) -> None:
    """Tests (and only tests) inject a ScriptedProvider here."""
    global _override
    _override = provider


@lru_cache
def _gemini(api_key: str, model: str, timeout: float, retries: int) -> GeminiProvider:
    return GeminiProvider(api_key, model, timeout, retries)


def get_provider(required: bool = True) -> Any:
    """The configured provider, or None (required=False) / NOT_CONFIGURED (required=True) when no key is set."""
    if _override is not None:
        return _override
    s = get_settings()
    if not s.ai_enabled:
        if required:
            raise NOT_CONFIGURED
        return None
    return _gemini(s.gemini_api_key, s.gemini_model, s.gemini_timeout_seconds, s.gemini_max_retries)
