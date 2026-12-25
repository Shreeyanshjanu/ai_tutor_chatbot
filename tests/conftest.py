"""Exercise the real FastAPI routes using isolated SQLite, Qdrant and model doubles."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

import api
from tests.test_ingestion_and_rag import DummyEmbeddingService, FakeStreamingChatModel
from tests.test_quiz_and_analytics import FakeStructuredQuizModel
from tutor import config, database, ingestion, quiz_graph, rag_graph, vector_store


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("QDRANT_URL", "local")
    monkeypatch.setenv("QDRANT_PATH", str(tmp_path / "index"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "offline-only-sentinel")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    monkeypatch.setattr(config, "_cached_settings", None)
    monkeypatch.setattr(config, "_cached_env_mtime", None)
    config.reload_settings()
    engine = database.build_engine()
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    for module in (ingestion, rag_graph, vector_store):
        monkeypatch.setattr(module, "get_embedding_service", DummyEmbeddingService)
    monkeypatch.setattr(rag_graph, "create_chat_model", lambda **kw: FakeStreamingChatModel())
    monkeypatch.setattr(quiz_graph, "create_chat_model", lambda **kw: FakeStructuredQuizModel())
    try:
        with TestClient(api.app) as client:
            yield client
    finally:
        engine.dispose()
