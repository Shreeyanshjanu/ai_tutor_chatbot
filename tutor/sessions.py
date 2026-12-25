"""Chat session and message persistence helpers."""

from __future__ import annotations

import json
import uuid
from typing import Any, Optional

from sqlalchemy.orm import Session

from tutor.models import ChatMessage, ChatSession


def _load_json_list(raw: Optional[str]) -> list[Any]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def create_chat_session(
    db: Session,
    user_id: str,
    title: str,
    mode: str = "NORMAL",
    selected_doc_ids: list[str] | None = None,
) -> ChatSession:
    """Create and persist a new chat session."""
    clean_title = title.strip()
    if len(clean_title) > 50:
        clean_title = clean_title[:50] + "..."

    session = ChatSession(
        id=str(uuid.uuid4()),
        user_id=user_id,
        title=clean_title or "New Chat",
        mode=mode.upper(),
        selected_doc_ids=json.dumps(selected_doc_ids or []),
        exam_history=json.dumps([]),
        session_topics=json.dumps([]),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def list_chat_sessions(db: Session, user_id: str) -> list[dict[str, Any]]:
    """Return all chat sessions for a user ordered by most recently updated."""
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user_id)
        .order_by(ChatSession.updated_at.desc())
        .all()
    )
    return [
        {
            "id": s.id,
            "title": s.title or "Untitled",
            "mode": s.mode or "NORMAL",
            "topic": s.topic,
            "is_pinned": bool(s.is_pinned),
            "selected_doc_ids": _load_json_list(s.selected_doc_ids),
            "time": s.updated_at.strftime("%b %d") if s.updated_at else "Now",
        }
        for s in sessions
    ]


def get_chat_session(db: Session, user_id: str, session_id: str) -> Optional[ChatSession]:
    """Fetch a single chat session owned by the user."""
    if not session_id:
        return None
    return (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.user_id == user_id)
        .first()
    )


def update_chat_session(
    db: Session,
    user_id: str,
    session_id: str,
    *,
    title: Optional[str] = None,
    is_pinned: Optional[bool] = None,
    mode: Optional[str] = None,
    topic: Optional[str] = None,
    selected_doc_ids: Optional[list[str]] = None,
    exam_history: Optional[list[bool]] = None,
    session_topics: Optional[list[str]] = None,
) -> Optional[ChatSession]:
    """Update chat session metadata."""
    session = get_chat_session(db, user_id, session_id)
    if not session:
        return None

    if title is not None:
        session.title = title.strip() or session.title
    if is_pinned is not None:
        session.is_pinned = is_pinned
    if mode is not None:
        session.mode = mode.upper()
    if topic is not None:
        session.topic = topic
    if selected_doc_ids is not None:
        session.selected_doc_ids = json.dumps(selected_doc_ids)
    if exam_history is not None:
        session.exam_history = json.dumps(exam_history)
    if session_topics is not None:
        session.session_topics = json.dumps(session_topics)

    db.commit()
    db.refresh(session)
    return session


def delete_chat_session(db: Session, user_id: str, session_id: str) -> bool:
    """Delete a chat session and its messages."""
    session = get_chat_session(db, user_id, session_id)
    if not session:
        return False
    db.delete(session)
    db.commit()
    return True


def get_session_messages(db: Session, user_id: str, session_id: str) -> list[dict[str, Any]]:
    """Return ordered messages with parsed source citations for a session."""
    session = get_chat_session(db, user_id, session_id)
    if not session:
        return []

    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    formatted: list[dict[str, Any]] = []
    for msg in rows:
        formatted.append(
            {
                "id": msg.id,
                "role": "assistant" if msg.role == "assistant" else "user",
                "content": msg.content,
                "sources": _load_json_list(msg.sources),
            }
        )
    return formatted


def add_chat_message(
    db: Session,
    session_id: str,
    role: str,
    content: str,
    sources: list[dict[str, Any]] | None = None,
    *,
    commit: bool = True,
) -> ChatMessage:
    """Append a user or assistant message to a session."""
    msg = ChatMessage(
        id=str(uuid.uuid4()),
        session_id=session_id,
        role=role,
        content=content,
        sources=json.dumps(sources) if sources else None,
    )
    db.add(msg)
    if commit:
        db.commit()
        db.refresh(msg)
    else:
        db.flush()
    return msg


def get_session_adaptive_memory(session: Optional[ChatSession]) -> tuple[list[bool], list[str], list[str]]:
    """Return (exam_history, session_topics, selected_doc_ids) for a session."""
    if not session:
        return [], [], []
    return (
        [bool(x) for x in _load_json_list(session.exam_history)],
        [str(x) for x in _load_json_list(session.session_topics)],
        [str(x) for x in _load_json_list(session.selected_doc_ids)],
    )
