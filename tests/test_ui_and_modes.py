"""Tests for adaptive tutor modes, exam difficulty streak, sequential retrieval, and UI imports."""

from __future__ import annotations

import importlib
from contextlib import contextmanager
from pathlib import Path

from langchain_core.messages import AIMessageChunk
from langchain_core.runnables import RunnableLambda
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from tutor import config, evaluation, ingestion, rag_graph, vector_store
from tutor.database import get_or_create_default_user, init_db
from tests.test_ingestion_and_rag import DummyEmbeddingService


class CapturingStreamingModel:
    def __init__(self, captured_messages: list) -> None:
        self.captured_messages = captured_messages

    def stream(self, messages):
        self.captured_messages.append(messages)
        yield AIMessageChunk(content="Adaptive reply.", response_metadata={"finish_reason": "stop"})


class FakeEvalModel:
    def __init__(self, is_correct: bool) -> None:
        self.is_correct = is_correct

    def with_structured_output(self, schema):
        return RunnableLambda(
            lambda _input: evaluation.EvaluationVerdict(is_correct=self.is_correct, confidence=0.95)
        )


def test_ui_modules_import_cleanly():
    for module_name in (
        "app",
        "ui.chat",
        "ui.dashboard",
        "ui.documents",
        "ui.progress",
        "ui.quiz",
        "ui.settings",
        "ui.theme",
    ):
        mod = importlib.import_module(module_name)
        assert mod is not None


def test_adaptive_exam_streak_and_normal_no_docs(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "modes.db"
    qdrant_dir = tmp_path / "qdrant"
    upload_dir = tmp_path / "uploads"

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("QDRANT_URL", "local")
    monkeypatch.setenv("QDRANT_PATH", str(qdrant_dir))
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-test-key")
    config.reload_settings()
    vector_store.close_vector_store()

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    init_db(target_engine=engine, session_factory=Session)

    @contextmanager
    def _test_get_db():
        with Session() as s:
            yield s

    captured: list = []
    monkeypatch.setattr(ingestion, "get_embedding_service", lambda: DummyEmbeddingService())
    monkeypatch.setattr(rag_graph, "get_embedding_service", lambda: DummyEmbeddingService())
    monkeypatch.setattr(vector_store, "get_embedding_service", lambda: DummyEmbeddingService())
    monkeypatch.setattr(rag_graph, "get_db", _test_get_db)
    monkeypatch.setattr(rag_graph, "create_chat_model", lambda **kwargs: CapturingStreamingModel(captured))
    monkeypatch.setattr(evaluation, "create_chat_model", lambda **kwargs: FakeEvalModel(is_correct=True))

    try:
        with Session() as db:
            user = get_or_create_default_user(db)
            doc = ingestion.save_and_index_document(
                db,
                user.id,
                "biology.txt",
                b"Mitochondria produce ATP through oxidative phosphorylation during cellular respiration.",
            )
            user_id = user.id
            doc_id = doc.id

        stream_no_docs, meta_no_docs = rag_graph.stream_tutor_response(
            {
                "user_id": user_id,
                "session_id": "s-norm",
                "query": "Help me plan my study day",
                "mode": "NORMAL",
                "selected_doc_ids": [],
                "conversation_history": [],
                "exam_history": [],
                "session_topics": [],
            }
        )
        assert "Adaptive reply." in "".join(stream_no_docs)
        assert meta_no_docs["sources"] == []

        stream_exam, meta_exam = rag_graph.stream_tutor_response(
            {
                "user_id": user_id,
                "session_id": "s-exam",
                "query": "Mitochondria make ATP via oxidative phosphorylation.",
                "mode": "EXAM",
                "selected_doc_ids": [doc_id],
                "conversation_history": [{"role": "assistant", "content": "How does a cell make ATP?"}],
                "exam_history": [True, True],
                "session_topics": [],
            }
        )
        assert "Adaptive reply." in "".join(stream_exam)
        assert meta_exam["exam_history"] == [True, True, True]
        assert meta_exam["confidence_score"] is not None
        assert "Difficulty: increase" in captured[-1][0].content

        stream_seq, meta_seq = rag_graph.stream_tutor_response(
            {
                "user_id": user_id,
                "session_id": "s-seq",
                "query": "Go through this page by page",
                "mode": "REVISION",
                "selected_doc_ids": [doc_id],
                "conversation_history": [],
                "exam_history": [],
                "session_topics": [],
            }
        )
        assert "Adaptive reply." in "".join(stream_seq)
        assert len(meta_seq["sources"]) >= 1
    finally:
        vector_store.close_vector_store()
        engine.dispose()
        config.reload_settings()


def test_streamlit_apptest_navigation(service, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from ui import client

    monkeypatch.setattr(client, "client", lambda: service)
    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=20)
    at.run()
    assert not at.exception
    for page in ("Documents", "Chat", "Quizzes", "Progress", "Settings", "Dashboard"):
        at.button(key=f"nav_{page}").click().run()
        assert at.session_state["current_page"] == page
        assert not at.exception, f"Streamlit exception on page {page}: {at.exception}"
    at.button(key="action_revision").click().run()
    assert at.session_state["chat_mode"] == "REVISION"
    assert not at.exception
