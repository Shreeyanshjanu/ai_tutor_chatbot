"""Tests for document ingestion, chunking, Qdrant vector retrieval, and LangGraph tutor flow."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessageChunk
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from tutor import config, ingestion, rag_graph, vector_store
from tutor.database import get_or_create_default_user, init_db


class DummyEmbeddings(Embeddings):
    """Deterministic lightweight embeddings for offline unit/integration tests."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        lower = text.lower()
        return [
            float(lower.count("mitochondria") + lower.count("atp") + 0.1),
            float(lower.count("cs101") + lower.count("algorithms") + 0.1),
            float(lower.count("photosynthesis") + lower.count("chloroplast") + 0.1),
            float(len(lower) % 17 + 1) / 20.0,
        ]


class DummyEmbeddingService:
    def __init__(self) -> None:
        self._emb = DummyEmbeddings()

    def get_embeddings(self, provider: str = "local") -> Embeddings:
        return self._emb

    def embed_query(self, text: str, provider: str = "local") -> list[float]:
        return self._emb.embed_query(text)


class FakeStreamingChatModel:
    """Fake LangChain chat model supporting .stream() and .invoke()."""

    def __init__(self, reply_text: str = "Mitochondria produce ATP during cellular respiration.") -> None:
        self.reply_text = reply_text

    def stream(self, messages):
        words = self.reply_text.split(" ")
        for idx, word in enumerate(words):
            suffix = " " if idx < len(words) - 1 else ""
            meta = {"finish_reason": "stop"} if idx == len(words) - 1 else {}
            yield AIMessageChunk(content=word + suffix, response_metadata=meta)


def test_ingestion_retrieval_and_langgraph_stream(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "test.db"
    qdrant_dir = tmp_path / "qdrant"
    upload_dir = tmp_path / "uploads"

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("QDRANT_URL", "local")
    monkeypatch.setenv("QDRANT_PATH", str(qdrant_dir))
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    config.reload_settings()
    vector_store.close_vector_store()

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    init_db(target_engine=engine, session_factory=Session)

    @contextmanager
    def _test_get_db():
        with Session() as s:
            yield s

    monkeypatch.setattr(ingestion, "get_embedding_service", lambda: DummyEmbeddingService())
    monkeypatch.setattr(rag_graph, "get_embedding_service", lambda: DummyEmbeddingService())
    monkeypatch.setattr(vector_store, "get_embedding_service", lambda: DummyEmbeddingService())
    monkeypatch.setattr(rag_graph, "get_db", _test_get_db)
    monkeypatch.setattr(rag_graph, "create_chat_model", lambda **kwargs: FakeStreamingChatModel())

    sample_text = (
        "Term 1 Courses:\n"
        "CS101 Introduction to Algorithms and Data Structures.\n\n"
        "Biology Notes:\n"
        "Mitochondria generate most of the cell's supply of ATP during cellular respiration."
    ).encode("utf-8")

    try:
        with Session() as db:
            user = get_or_create_default_user(db)
            doc = ingestion.save_and_index_document(db, user.id, "study_notes.txt", sample_text)
            assert doc.status.value == "ready"
            assert doc.page_count == 1

            # Verify exact course lookup works
            exact_hits = rag_graph._lookup_courses("Tell me about CS101", {"id": doc.id, "name": doc.name})
            assert len(exact_hits) == 1
            assert "CS101" in exact_hits[0]["content"]

            # Verify page excerpt helper for citation preview
            preview = ingestion.get_document_page_excerpts(db, user.id, doc.id, 1)
            assert preview is not None
            assert "Mitochondria" in preview["content"]

            user_id = user.id
            doc_id = doc.id

        # Execute LangGraph streaming pipeline
        token_stream, result_meta = rag_graph.stream_tutor_response(
            {
                "user_id": user_id,
                "session_id": "sess-1",
                "query": "How do mitochondria make ATP?",
                "mode": "TEACHER",
                "selected_doc_ids": [doc_id],
                "conversation_history": [],
                "exam_history": [],
                "session_topics": [],
            }
        )
        streamed = "".join(token_stream)
        assert "Mitochondria produce ATP" in streamed
        assert result_meta["detected_topic"] == "biology"
        assert len(result_meta["sources"]) >= 1
        assert result_meta["sources"][0]["docId"] == doc_id
        assert result_meta["finish_reason"] == "stop"
    finally:
        vector_store.close_vector_store()
        engine.dispose()
        config.reload_settings()
