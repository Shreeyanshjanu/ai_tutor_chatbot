"""LangGraph pipeline for Active Recall Quiz generation, submission, and history."""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any, Optional, TypedDict

from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from tutor.database import get_db
from tutor.llm import create_chat_model
from tutor.models import Document, DocumentChunk, DocumentStatus, Quiz, QuizQuestion, QuizResult

logger = logging.getLogger(__name__)


class GeneratedQuestionSchema(BaseModel):
    question: str = Field(description="Clear, unambiguous multiple-choice question.")
    options: list[str] = Field(description="Exactly 4 answer choices.")
    correctAnswer: int = Field(ge=0, le=3, description="Zero-based index of the single correct option.")
    explanation: str = Field(default="", description="Brief explanation of why the answer is correct.")


class GeneratedQuizSchema(BaseModel):
    title: str = Field(description="Concise quiz title.")
    questions: list[GeneratedQuestionSchema]


class QuizGraphState(TypedDict, total=False):
    user_id: str
    document_ids: list[str]
    num_questions: int
    sample_chunks: list[dict[str, str]]
    quiz_title: str
    questions: list[dict[str, Any]]
    quiz_id: str
    error: Optional[str]


QUIZ_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are an expert educator creating active-recall multiple-choice quiz questions from study notes.",
        ),
        (
            "human",
            "Based on the following study material, generate {num_questions} multiple-choice questions.\n\n"
            "Study Material:\n{content}\n\n"
            "Requirements:\n"
            "1. Test understanding of key concepts.\n"
            "2. Provide exactly 4 options per question.\n"
            "3. Include exactly ONE correct answer index (0-3).\n"
            "4. Cover diverse concepts from the excerpts and include a short explanation for each.",
        ),
    ]
)


def _sample_document_chunks_node(state: QuizGraphState) -> dict[str, Any]:
    """Select representative document chunks across the chosen documents."""
    user_id = state["user_id"]
    requested_ids = list(state.get("document_ids") or [])
    num_questions = max(1, int(state.get("num_questions") or 5))

    with get_db() as db:
        query = db.query(Document).filter(
            Document.user_id == user_id,
            Document.status == DocumentStatus.READY,
        )
        if requested_ids:
            query = query.filter(Document.id.in_(requested_ids))
        docs = query.all()

        if requested_ids and len(docs) != len(set(requested_ids)):
            return {"error": "One or more selected documents are unavailable or not ready yet."}
        if not docs:
            return {"error": "No ready documents available. Upload and index a document first."}

        samples: list[dict[str, str]] = []
        per_doc_limit = max(3, (num_questions * 2) // len(docs) + 1)
        for doc in docs:
            chunks = (
                db.query(DocumentChunk)
                .filter(DocumentChunk.document_id == doc.id)
                .order_by(DocumentChunk.chunk_index.asc())
                .all()
            )
            if not chunks:
                continue
            step = max(1, len(chunks) // per_doc_limit)
            chosen = chunks[::step][:per_doc_limit]
            for chunk in chosen:
                samples.append({"document_name": doc.name, "content": chunk.content[:600]})

    if not samples:
        return {"error": "No indexed text found in the selected documents."}
    return {"sample_chunks": samples, "document_ids": [d.id for d in docs], "error": None}


def _route_after_sample(state: QuizGraphState) -> str:
    return "done" if state.get("error") else "generate"


def _normalize_questions(raw_questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in raw_questions:
        opts = list(item.get("options") or [])
        while len(opts) < 4:
            opts.append("None of the above")
        opts = [str(o) for o in opts[:4]]
        ans = item.get("correctAnswer", 0)
        if not isinstance(ans, int) or ans < 0 or ans >= 4:
            ans = 0
        normalized.append(
            {
                "question": str(item.get("question", "")).strip(),
                "options": opts,
                "correctAnswer": ans,
                "explanation": str(item.get("explanation", "")).strip(),
            }
        )
    return [q for q in normalized if q["question"]]


def _generate_questions_node(state: QuizGraphState) -> dict[str, Any]:
    """Generate quiz title and MCQs via LangChain structured output (with JSON fallback)."""
    samples = state.get("sample_chunks") or []
    num_questions = max(1, int(state.get("num_questions") or 5))
    content_str = "\n\n---\n\n".join(
        f"[From {item['document_name']}]\n{item['content']}" for item in samples
    )

    model = create_chat_model(temperature=0.7, max_tokens=2500, streaming=False)
    try:
        structured = QUIZ_PROMPT | model.with_structured_output(GeneratedQuizSchema)
        quiz_obj = structured.invoke({"num_questions": num_questions, "content": content_str})
        questions = _normalize_questions([q.model_dump() for q in quiz_obj.questions])
        if questions:
            return {"quiz_title": quiz_obj.title or "Study Quiz", "questions": questions}
    except Exception as err:
        logger.warning("Using quiz JSON fallback (%s)", type(err).__name__)

    fallback_prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "You are an expert educator. Respond with valid JSON ONLY—no markdown code fences."),
            (
                "human",
                "Generate {num_questions} MCQs from this study material as JSON:\n"
                "{{\"title\": \"...\", \"questions\": [{{\"question\": \"...\", \"options\": [\"A\",\"B\",\"C\",\"D\"], \"correctAnswer\": 0, \"explanation\": \"...\"}}]}}\n\n"
                "Study Material:\n{content}",
            ),
        ]
    )
    resp = (fallback_prompt | model).invoke({"num_questions": num_questions, "content": content_str})
    raw_text = (resp.content if isinstance(resp.content, str) else "").strip()
    if raw_text.startswith("```"):
        parts = raw_text.split("```")
        raw_text = parts[1] if len(parts) > 1 else raw_text
        if raw_text.startswith("json"):
            raw_text = raw_text[4:]
    parsed = json.loads(raw_text.strip())
    questions = _normalize_questions(parsed.get("questions", []))
    if not questions:
        raise ValueError("The model returned zero valid quiz questions.")
    return {"quiz_title": parsed.get("title") or "Study Quiz", "questions": questions}


def _persist_quiz_node(state: QuizGraphState) -> dict[str, Any]:
    """Save generated quiz and questions to SQLite and return persisted IDs."""
    quiz_id = str(uuid.uuid4())
    questions = state.get("questions") or []
    persisted_questions: list[dict[str, Any]] = []

    with get_db() as db:
        quiz = Quiz(
            id=quiz_id,
            user_id=state["user_id"],
            title=state.get("quiz_title") or "Study Quiz",
            document_ids=json.dumps(state.get("document_ids") or []),
            total_questions=len(questions),
        )
        db.add(quiz)

        for q in questions:
            q_id = str(uuid.uuid4())
            db.add(
                QuizQuestion(
                    id=q_id,
                    quiz_id=quiz_id,
                    question_text=q["question"],
                    options=json.dumps(q["options"]),
                    correct_answer=q["correctAnswer"],
                    explanation=q.get("explanation", ""),
                )
            )
            persisted_questions.append({"id": q_id, **q})

        db.commit()

    return {"quiz_id": quiz_id, "questions": persisted_questions}


def build_quiz_graph():
    """Compile and return the LangGraph StateGraph for Quiz generation."""
    builder = StateGraph(QuizGraphState)
    builder.add_node("sample_chunks", _sample_document_chunks_node)
    builder.add_node("generate_questions", _generate_questions_node)
    builder.add_node("persist_quiz", _persist_quiz_node)

    builder.add_edge(START, "sample_chunks")
    builder.add_conditional_edges(
        "sample_chunks",
        _route_after_sample,
        {"done": END, "generate": "generate_questions"},
    )
    builder.add_edge("generate_questions", "persist_quiz")
    builder.add_edge("persist_quiz", END)
    return builder.compile()


_quiz_graph = build_quiz_graph()


def generate_quiz_for_user(user_id: str, document_ids: list[str] | None = None, num_questions: int = 5) -> dict[str, Any]:
    """Run the LangGraph quiz pipeline and return quizId, title, and questions."""
    final_state = _quiz_graph.invoke(
        {
            "user_id": user_id,
            "document_ids": document_ids or [],
            "num_questions": num_questions,
        }
    )
    if final_state.get("error"):
        raise ValueError(final_state["error"])
    return {
        "quizId": final_state["quiz_id"],
        "title": final_state["quiz_title"],
        "questions": final_state["questions"],
    }


def submit_quiz_answers(db: Session, user_id: str, quiz_id: str, answers: list[int]) -> dict[str, Any]:
    """Grade submitted answers and persist QuizResult."""
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id, Quiz.user_id == user_id).first()
    if not quiz:
        raise ValueError("Quiz not found.")

    questions = (
        db.query(QuizQuestion)
        .filter(QuizQuestion.quiz_id == quiz_id)
        .order_by(QuizQuestion.created_at.asc())
        .all()
    )
    if len(questions) != len(answers):
        raise ValueError("Number of answers doesn't match questions.")

    correct_count = 0
    incorrect_count = 0
    details: list[dict[str, Any]] = []
    for idx, q in enumerate(questions):
        selected = answers[idx]
        is_correct = selected == q.correct_answer
        if is_correct:
            correct_count += 1
        else:
            incorrect_count += 1
        details.append(
            {
                "question_id": q.id,
                "selected": selected,
                "correct": q.correct_answer,
                "is_correct": is_correct,
            }
        )

    accuracy = (correct_count / len(questions)) * 100.0 if questions else 0.0
    result = QuizResult(
        id=str(uuid.uuid4()),
        quiz_id=quiz_id,
        user_id=user_id,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        accuracy=accuracy,
        answers=json.dumps(details),
    )
    db.add(result)
    db.commit()

    return {
        "correctCount": correct_count,
        "incorrectCount": incorrect_count,
        "accuracy": accuracy,
        "totalQuestions": len(questions),
    }


def list_quiz_history(db: Session, user_id: str) -> list[dict[str, Any]]:
    """Return completed quiz attempts for the user."""
    results = (
        db.query(QuizResult)
        .filter(QuizResult.user_id == user_id)
        .order_by(QuizResult.completed_at.desc())
        .all()
    )
    rows: list[dict[str, Any]] = []
    for res in results:
        quiz = db.query(Quiz).filter(Quiz.id == res.quiz_id).first()
        rows.append(
            {
                "id": res.id,
                "quizId": res.quiz_id,
                "title": quiz.title if quiz else "Study Quiz",
                "accuracy": round(res.accuracy, 1),
                "correctCount": res.correct_count,
                "totalQuestions": res.correct_count + res.incorrect_count,
                "completedAt": res.completed_at.strftime("%Y-%m-%d %H:%M") if res.completed_at else "Unknown",
            }
        )
    return rows
