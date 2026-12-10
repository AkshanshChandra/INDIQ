"""Conversations: ownership, history, memory, persistence and the streamed chat flow."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from fastapi import Header, HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.ai import agent
from app.ai.gemini_client import get_provider
from app.ai.llm import AIError, Turn
from app.ai.prompts import SUMMARY_PROMPT, SUMMARY_SCHEMA, SUMMARY_SYSTEM
from app.core.cache import get_cache
from app.core.db import SessionLocal
from app.core.logging import get_logger
from app.models import AIConversation, AIMessage, AIMessageSource

log = get_logger("ai.conversations")
CLIENT_RE = re.compile(r"[A-Za-z0-9_-]{22,64}")
HISTORY_MESSAGES = 10
SUMMARISE_AFTER = 16


# ------------------------------------------------------------------ identity and limits
def owner_key(x_indiq_client: str | None = Header(default=None, alias="X-INDIQ-Client")) -> str:
    """The browser's random client id, hashed. Conversations and reports are only visible to the same browser."""
    if not x_indiq_client or not CLIENT_RE.fullmatch(x_indiq_client):
        raise HTTPException(401, "Missing or invalid X-INDIQ-Client header (a random id the INDIQ web app creates per browser).")
    return hashlib.sha256(f"indiq-client:{x_indiq_client}".encode()).hexdigest()


def enforce_limit(kind: str, owner: str, request: Request, limit: int, window_s: int) -> None:
    if limit <= 0:
        return
    window = int(time.time() // window_s)
    ip = request.client.host if request.client else "unknown"
    cache = get_cache()
    for who in (f"o:{owner[:16]}", f"ip:{ip}"):
        n = cache.incr_window(f"ailim:{kind}:{who}:{window}", window_s)
        if n > limit * (3 if who.startswith("ip:") else 1):  # an IP may hold a few browsers (offices, households)
            raise HTTPException(429, f"Limit reached ({limit} per {'hour' if window_s == 3600 else 'day'}). Please try again later.")


# ------------------------------------------------------------------ serialisation
def conversation_out(c: AIConversation) -> dict:
    return {"id": c.id, "title": c.title, "created_at": c.created_at, "updated_at": c.updated_at, "message_count": c.message_count}


def message_out(m: AIMessage, sources: list[AIMessageSource] | None = None) -> dict:
    return {
        "id": m.id, "role": m.role, "content": m.content, "status": m.status, "error": m.error, "created_at": m.created_at, "model": m.model,
        "artifacts": m.artifacts or [], "follow_ups": m.follow_ups or [], "grounding": m.grounding or {},
        "tools": [{"name": t.get("name"), "ok": t.get("ok"), "error": t.get("error")} for t in (m.tool_trace or [])],
        "sources": [source_out(s) for s in (sources or [])],
    }


def source_out(s: AIMessageSource) -> dict:
    return {"dataset_id": s.dataset_id, "dataset_title": s.dataset_title, "publisher": s.publisher, "source_url": s.source_url,
            "license_name": s.license_name, "indicator_ids": s.indicator_ids, "region_ids": s.region_ids, "periods": s.periods,
            "value_kinds": s.value_kinds, "coverage": s.coverage, "last_updated": s.last_updated, "version_number": s.version_number}


# ------------------------------------------------------------------ queries (always owner-scoped)
def get_owned(db: Session, owner: str, conversation_id: str) -> AIConversation:
    conv = db.get(AIConversation, conversation_id) if re.fullmatch(r"[A-Za-z0-9_-]{8,32}", conversation_id or "") else None
    if conv is None or conv.owner_key != owner:
        raise HTTPException(404, "Conversation not found")
    return conv


def list_conversations(db: Session, owner: str, q: str | None, offset: int, limit: int) -> dict:
    stmt = select(AIConversation).where(AIConversation.owner_key == owner)
    if q:
        like = f"%{q.strip()[:80]}%"
        stmt = stmt.where(AIConversation.title.ilike(like) | AIConversation.id.in_(
            select(AIMessage.conversation_id).where(AIMessage.content.ilike(like))))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AIConversation.updated_at.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "items": [conversation_out(c) for c in rows]}


def conversation_detail(db: Session, conv: AIConversation) -> dict:
    msgs = db.scalars(select(AIMessage).where(AIMessage.conversation_id == conv.id).order_by(AIMessage.id)).all()
    srcs: dict[int, list[AIMessageSource]] = {}
    if msgs:
        for s in db.scalars(select(AIMessageSource).where(AIMessageSource.message_id.in_([m.id for m in msgs]))):
            srcs.setdefault(s.message_id, []).append(s)
    return {**conversation_out(conv), "messages": [message_out(m, srcs.get(m.id)) for m in msgs]}


def create_conversation(db: Session, owner: str, title: str | None = None) -> AIConversation:
    conv = AIConversation(id=secrets.token_urlsafe(12), owner_key=owner, title=(title or "New conversation").strip()[:200] or "New conversation",
                          context={})
    db.add(conv)
    db.flush()
    return conv


def delete_conversation(db: Session, conv: AIConversation) -> None:
    db.delete(conv)
    db.commit()


def clear_conversation(db: Session, conv: AIConversation) -> None:
    db.execute(delete(AIMessage).where(AIMessage.conversation_id == conv.id))
    conv.message_count, conv.summary, conv.context = 0, None, {}
    conv.updated_at = datetime.now(UTC)
    db.commit()


# ------------------------------------------------------------------ chat
def _history(db: Session, conv: AIConversation, before_id: int) -> list[Turn]:
    msgs = db.scalars(select(AIMessage).where(AIMessage.conversation_id == conv.id, AIMessage.id < before_id, AIMessage.status == "complete")
                      .order_by(AIMessage.id.desc()).limit(HISTORY_MESSAGES)).all()
    return [Turn("user" if m.role == "user" else "model", m.content) for m in reversed(msgs) if m.content]


def _maybe_summarise(conv_id: str) -> None:
    """Condense turns that have fallen out of the history window into conv.summary (best effort)."""
    with SessionLocal() as db:
        conv = db.get(AIConversation, conv_id)
        if conv is None or conv.message_count <= SUMMARISE_AFTER:
            return
        msgs = db.scalars(select(AIMessage).where(AIMessage.conversation_id == conv.id, AIMessage.status == "complete").order_by(AIMessage.id)).all()
        older = msgs[:-HISTORY_MESSAGES]
        through = (conv.context or {}).get("summarised_through", 0)
        if not older or older[-1].id <= through:
            return
        turns = "\n".join(f"{m.role.upper()}: {m.content[:800]}" for m in older[-12:])
        try:
            data = get_provider().generate_json(system=SUMMARY_SYSTEM, prompt=SUMMARY_PROMPT.format(turns=(conv.summary or "") + "\n" + turns), schema=SUMMARY_SCHEMA)
        except AIError as exc:
            log.info("ai.summary_skipped", code=exc.code)
            return
        if isinstance(data.get("summary"), str):
            conv.summary = data["summary"][:2000]
            conv.context = {**(conv.context or {}), "summarised_through": older[-1].id}
            db.commit()


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def prepare_chat(owner: str, conversation_id: str | None, message: str, regenerate: bool) -> tuple[str, int, str]:
    """Validate and persist the user turn before streaming starts (errors here are plain HTTP errors)."""
    provider = get_provider()  # raises ai_not_configured before anything is stored
    del provider
    with SessionLocal() as db:
        conv = get_owned(db, owner, conversation_id) if conversation_id else None
        if regenerate:
            if conv is None:
                raise HTTPException(400, "regenerate needs a conversation_id")
            last_user = db.scalars(select(AIMessage).where(AIMessage.conversation_id == conv.id, AIMessage.role == "user").order_by(AIMessage.id.desc())).first()
            if last_user is None:
                raise HTTPException(400, "Nothing to regenerate")
            removed = db.execute(delete(AIMessage).where(AIMessage.conversation_id == conv.id, AIMessage.id > last_user.id, AIMessage.role == "assistant"))
            conv.message_count = max(0, conv.message_count - (removed.rowcount or 0))
            db.commit()
            return conv.id, last_user.id, last_user.content
        text = (message or "").strip()
        if not 2 <= len(text) <= 2000:
            raise HTTPException(422, "Messages must be 2 to 2,000 characters.")
        if conv is None:
            conv = create_conversation(db, owner, text[:80] + ("…" if len(text) > 80 else ""))
        elif conv.message_count == 0:
            conv.title = text[:80] + ("…" if len(text) > 80 else "")
        user = AIMessage(conversation_id=conv.id, role="user", content=text)
        db.add(user)
        conv.message_count += 1
        conv.updated_at = datetime.now(UTC)
        db.commit()
        return conv.id, user.id, text


def chat_events(owner: str, conv_id: str, user_msg_id: int, question: str) -> Iterator[str]:
    """Run the agent and stream Server-Sent Events; the assistant message is saved before the final event."""
    with SessionLocal() as db:
        conv = get_owned(db, owner, conv_id)
        history = _history(db, conv, user_msg_id)
        entities, summary = dict((conv.context or {}).get("entities") or {}), conv.summary
        yield _sse("conversation", conversation_out(conv))
    provider = get_provider()
    try:
        for event, data in agent.run(provider, history, question, entities=entities, summary=summary):
            if event != "result":
                yield _sse(event, data)
                continue
            msg = _save_answer(conv_id, data, provider.model)
            yield _sse("done", msg)
    except AIError as exc:
        log.warning("ai.chat_failed", code=exc.code)
        _save_error(conv_id, exc)
        yield _sse("error", {"code": exc.code, "message": exc.message})
    except Exception as exc:  # noqa: BLE001 - the stream must end with an event, not a broken connection
        log.error("ai.chat_crashed", error_type=type(exc).__name__)
        _save_error(conv_id, AIError("ai_error", "Something went wrong while answering."))
        yield _sse("error", {"code": "ai_error", "message": "Something went wrong while answering. Please try again."})
    _maybe_summarise(conv_id)


def _save_answer(conv_id: str, res: agent.AgentResult, model: str) -> dict:
    with SessionLocal() as db:
        conv = db.get(AIConversation, conv_id)
        m = AIMessage(conversation_id=conv_id, role="assistant", content=res.text, artifacts=res.artifacts, follow_ups=res.follow_ups,
                      tool_trace=res.tool_trace, grounding=res.grounding, model=model, usage=res.usage)
        db.add(m)
        db.flush()
        srcs = []
        for s in res.sources:
            row = AIMessageSource(message_id=m.id, dataset_id=s["dataset_id"], dataset_title=s["dataset_title"][:240], publisher=s["publisher"][:200],
                                  source_url=s.get("source_url"), license_name=s.get("license_name"), indicator_ids=s["indicator_ids"][:40],
                                  region_ids=s["region_ids"][:40], periods=[p[:48] for p in s["periods"]][:40], value_kinds=s["value_kinds"][:10],
                                  coverage=s.get("coverage"), last_updated=datetime.fromisoformat(s["last_updated"]) if s.get("last_updated") else None,
                                  version_number=s.get("version_number"))
            db.add(row)
            srcs.append(row)
        ctx = dict(conv.context or {})
        ents = ctx.get("entities") or {}
        for key in ("regions", "indicators"):
            ents[key] = {**(ents.get(key) or {}), **(res.entities.get(key) or {})}
            ents[key] = dict(list(ents[key].items())[-20:])
        ctx["entities"] = ents
        conv.context = ctx
        conv.message_count += 1
        conv.updated_at = datetime.now(UTC)
        db.commit()
        return message_out(m, srcs)


def _save_error(conv_id: str, exc: AIError) -> None:
    with SessionLocal() as db:
        conv = db.get(AIConversation, conv_id)
        if conv is None:
            return
        db.add(AIMessage(conversation_id=conv_id, role="assistant", content="", status="error", error=f"{exc.code}: {exc.message}"))
        conv.message_count += 1
        db.commit()
