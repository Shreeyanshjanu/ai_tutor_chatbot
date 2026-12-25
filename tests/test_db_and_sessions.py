"""Tests for database initialization, default workspace user, sessions, and learning state."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from tutor.database import get_or_create_default_user, init_db
from tutor.learning_state import LearningStateService
from tutor.models import User
from tutor.sessions import (
    add_chat_message,
    create_chat_session,
    delete_chat_session,
    get_chat_session,
    get_session_adaptive_memory,
    get_session_messages,
    list_chat_sessions,
    update_chat_session,
)
from tutor.topic_service import TopicService


def _make_test_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    init_db(target_engine=engine, session_factory=Session)
    return Session


def test_default_user_creation_and_preservation():
    Session = _make_test_session()
    with Session() as db:
        default_user = get_or_create_default_user(db)
        assert default_user.id == "local-student"
        same_user = get_or_create_default_user(db)
        assert same_user.id == default_user.id

    Session2 = _make_test_session()
    with Session2() as db:
        existing = User(id="legacy-user", email="legacy@example.com", name="Legacy", hashed_password="")
        db.add(existing)
        db.commit()
        resolved = get_or_create_default_user(db)
        assert resolved.id == "legacy-user"


def test_chat_sessions_and_learning_state():
    Session = _make_test_session()
    with Session() as db:
        user = get_or_create_default_user(db)
        chat = create_chat_session(db, user.id, "Cell Respiration Study", mode="TEACHER", selected_doc_ids=["doc-1"])
        add_chat_message(db, chat.id, "user", "Explain glycolysis")
        add_chat_message(db, chat.id, "assistant", "Glycolysis breaks glucose.", sources=[{"docId": "doc-1", "docName": "bio.pdf", "page": 3}])

        sessions = list_chat_sessions(db, user.id)
        assert len(sessions) == 1
        assert sessions[0]["selected_doc_ids"] == ["doc-1"]

        messages = get_session_messages(db, user.id, chat.id)
        assert len(messages) == 2
        assert messages[1]["sources"][0]["page"] == 3

        update_chat_session(db, user.id, chat.id, is_pinned=True, exam_history=[True, False], session_topics=["biology"])
        fetched = list_chat_sessions(db, user.id)[0]
        assert fetched["is_pinned"] is True

        session_obj = get_chat_session(db, user.id, chat.id)
        exam_hist, topics, doc_ids = get_session_adaptive_memory(session_obj)
        assert exam_hist == [True, False]
        assert topics == ["biology"]
        assert doc_ids == ["doc-1"]

        assert delete_chat_session(db, user.id, chat.id) is True
        assert list_chat_sessions(db, user.id) == []

        topic = TopicService().detect_topic("Explain mitochondria respiration")
        assert topic == "biology"

        ls = LearningStateService()
        score = ls.update_confidence(db, user.id, "biology", is_correct=False)
        assert score < 0.5
        assert ls.get_suggested_mode(db, user.id, "biology") == "REVISION"
