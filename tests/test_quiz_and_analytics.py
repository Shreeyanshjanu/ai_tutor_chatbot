"""Tests for LangGraph Quiz generation, submission, and analytics aggregation."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from langchain_core.runnables import RunnableLambda
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from tutor import analytics, config, quiz_graph
from tutor.database import get_or_create_default_user, init_db
from tutor.models import Document, DocumentChunk, DocumentStatus


class FakeStructuredQuizModel:
    def with_structured_output(self, schema):
        return RunnableLambda(
            lambda _input: quiz_graph.GeneratedQuizSchema(
                title="Biology Active Recall",
                questions=[
                    quiz_graph.GeneratedQuestionSchema(
                        question="Which organelle generates ATP?",
                        options=["Nucleus", "Mitochondria", "Ribosome", "Golgi"],
                        correctAnswer=1,
                        explanation="Mitochondria generate ATP through cellular respiration.",
                    ),
                    quiz_graph.GeneratedQuestionSchema(
                        question="What molecule stores cellular energy?",
                        options=["ATP", "RNA", "Lipid", "Starch"],
                        correctAnswer=0,
                        explanation="ATP is the primary energy currency of cells.",
                    ),
                ],
            )
        )


def test_quiz_graph_and_analytics(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "quiz_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    config.reload_settings()

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    init_db(target_engine=engine, session_factory=Session)

    @contextmanager
    def _test_get_db():
        with Session() as s:
            yield s

    monkeypatch.setattr(quiz_graph, "get_db", _test_get_db)
    monkeypatch.setattr(quiz_graph, "create_chat_model", lambda **kwargs: FakeStructuredQuizModel())

    try:
        with Session() as db:
            user = get_or_create_default_user(db)
            doc = Document(
                id="doc-quiz-1",
                user_id=user.id,
                name="bio_notes.txt",
                file_path=str(tmp_path / "bio_notes.txt"),
                file_type="txt",
                file_size=120,
                page_count=1,
                status=DocumentStatus.READY,
                embedding_provider="local",
            )
            db.add(doc)
            db.add(
                DocumentChunk(
                    id="chunk-1",
                    document_id=doc.id,
                    content="Mitochondria generate ATP for cellular respiration.",
                    page_number=1,
                    chunk_index=0,
                    token_count=10,
                )
            )
            db.commit()
            user_id = user.id

        generated = quiz_graph.generate_quiz_for_user(user_id=user_id, document_ids=["doc-quiz-1"], num_questions=2)
        assert generated["title"] == "Biology Active Recall"
        assert len(generated["questions"]) == 2

        with Session() as db:
            res = quiz_graph.submit_quiz_answers(db, user_id, generated["quizId"], [1, 0])
            assert res["correctCount"] == 2
            assert res["accuracy"] == 100.0

            summary = analytics.get_progress_summary(db, user_id)
            assert summary["overall_accuracy"] == "100%"
            assert summary["quizzes_completed"] == 1
            assert summary["confident_topics"] == 0
            assert summary["accuracy_trend"] == [100.0]

            activity = analytics.get_recent_activity(db, user_id)
            assert len(activity["quizzes"]) == 1
    finally:
        engine.dispose()
        config.reload_settings()
