"""INDIQ Intelligence API: AI data analyst conversations.

Every endpoint needs the ``X-INDIQ-Client`` header (a random id the web app keeps per browser); data is scoped to it.
Answers stream as Server-Sent Events from ``POST /ai/chat/stream``; ``POST /ai/chat`` returns the same result as JSON.
"""

import json

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import conversation_service as cs
from app.ai.llm import AIError
from app.ai.tools import TOOLS
from app.core.config import get_settings
from app.core.db import get_db

router = APIRouter(prefix="/ai", tags=["intelligence"])


class ChatIn(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=32)
    message: str = Field(default="", max_length=2000)
    regenerate: bool = False


class ConversationIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)


def _prepare(body: ChatIn, owner: str, request: Request) -> tuple[str, int, str]:
    cs.enforce_limit("chat", owner, request, get_settings().ai_messages_per_hour, 3600)
    return cs.prepare_chat(owner, body.conversation_id, body.message, body.regenerate)  # AIError -> JSON error via the app handler


@router.get("/status", summary="Whether the AI analyst is available, and which model and tools it uses")
def status() -> dict:
    s = get_settings()
    return {"enabled": s.ai_enabled, "provider": "gemini", "model": s.gemini_model if s.ai_enabled else None,
            "tools": [{"name": t.name, "description": t.description} for t in TOOLS],
            "limits": {"messages_per_hour": s.ai_messages_per_hour, "reports_per_day": s.reports_per_day}}


@router.post("/chat/stream", summary="Ask a question; the answer streams as Server-Sent Events")
def chat_stream(body: ChatIn, request: Request, owner: str = Depends(cs.owner_key)) -> StreamingResponse:
    conv_id, msg_id, question = _prepare(body, owner, request)
    return StreamingResponse(cs.chat_events(owner, conv_id, msg_id, question), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.post("/chat", summary="Ask a question and wait for the complete answer (JSON)")
def chat(body: ChatIn, request: Request, owner: str = Depends(cs.owner_key)) -> dict:
    conv_id, msg_id, question = _prepare(body, owner, request)
    final, error = None, None
    for chunk in cs.chat_events(owner, conv_id, msg_id, question):
        event, _, data = chunk.partition("\ndata: ")
        name = event.removeprefix("event: ")
        if name == "done":
            final = json.loads(data)
        elif name == "error":
            error = json.loads(data)
    if error:
        raise AIError(error["code"], error["message"], status=503)
    return {"conversation_id": conv_id, "message": final}


@router.get("/conversations", summary="Your conversations, newest first")
def conversations(q: str | None = Query(default=None, max_length=80), page: int = Query(1, ge=1, le=1000), page_size: int = Query(30, ge=1, le=100),
                  owner: str = Depends(cs.owner_key), db: Session = Depends(get_db)) -> dict:
    return {**cs.list_conversations(db, owner, q, (page - 1) * page_size, page_size), "page": page, "page_size": page_size}


@router.post("/conversations", status_code=201, summary="Start an empty conversation")
def new_conversation(body: ConversationIn, owner: str = Depends(cs.owner_key), db: Session = Depends(get_db)) -> dict:
    conv = cs.create_conversation(db, owner, body.title)
    db.commit()
    return cs.conversation_out(conv)


@router.get("/conversations/{conversation_id}", summary="A conversation with its messages, charts and sources")
def conversation(conversation_id: str, owner: str = Depends(cs.owner_key), db: Session = Depends(get_db)) -> dict:
    return cs.conversation_detail(db, cs.get_owned(db, owner, conversation_id))


@router.delete("/conversations/{conversation_id}", status_code=204, summary="Delete a conversation")
def delete_conversation(conversation_id: str, owner: str = Depends(cs.owner_key), db: Session = Depends(get_db)) -> None:
    cs.delete_conversation(db, cs.get_owned(db, owner, conversation_id))


@router.delete("/conversations/{conversation_id}/messages", status_code=204, summary="Clear a conversation's messages")
def clear_conversation(conversation_id: str, owner: str = Depends(cs.owner_key), db: Session = Depends(get_db)) -> None:
    cs.clear_conversation(db, cs.get_owned(db, owner, conversation_id))
