"""User analytics, quiz history, and recent activity queries."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from tutor.models import ChatMessage, ChatSession, LearningState, Quiz, QuizResult


def get_progress_summary(db: Session, user_id: str) -> dict[str, Any]:
    """Compute overall accuracy, trend, weak topics, topic states, and mastery counts."""
    results = (
        db.query(QuizResult)
        .filter(QuizResult.user_id == user_id)
        .order_by(QuizResult.completed_at.asc())
        .all()
    )

    if results:
        total_correct = sum(r.correct_count for r in results)
        total_questions = sum(r.correct_count + r.incorrect_count for r in results)
        overall_accuracy = (total_correct / total_questions * 100.0) if total_questions > 0 else 0.0
    else:
        overall_accuracy = 0.0

    accuracy_trend = [round(r.accuracy, 1) for r in results[-7:]]

    weak_topics: list[dict[str, Any]] = []
    incorrect_results = (
        db.query(QuizResult)
        .filter(QuizResult.user_id == user_id, QuizResult.accuracy < 80)
        .order_by(QuizResult.completed_at.desc())
        .limit(3)
        .all()
    )
    for res in incorrect_results:
        quiz = db.query(Quiz).filter(Quiz.id == res.quiz_id).first()
        if quiz:
            weak_topics.append({"topic": quiz.title or "Study Quiz", "score": round(res.accuracy, 1)})

    topic_states = (
        db.query(LearningState)
        .filter(LearningState.user_id == user_id)
        .order_by(LearningState.confidence_score.asc())
        .all()
    )

    return {
        "overall_accuracy": f"{round(overall_accuracy)}%",
        "overall_accuracy_value": round(overall_accuracy, 1),
        "quizzes_completed": len(results),
        "confident_topics": sum(s.confidence_score >= 0.8 for s in topic_states),
        "accuracy_trend": accuracy_trend,
        "weak_topics": weak_topics,
        "topic_states": [
            {
                "topic": state.topic_name,
                "confidence": round(state.confidence_score * 100, 1),
                "mistakes": state.mistakes_count,
                "last_interaction": state.last_interaction.strftime("%b %d %H:%M")
                if state.last_interaction
                else "Now",
            }
            for state in topic_states
        ],
    }


def get_recent_activity(db: Session, user_id: str) -> dict[str, list[dict[str, Any]]]:
    """Return recent chat messages and recent quiz completions."""
    recent_chats = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.session_id.in_(
                db.query(ChatSession.id).filter(ChatSession.user_id == user_id)
            )
        )
        .order_by(ChatMessage.created_at.desc())
        .limit(10)
        .all()
    )

    recent_quizzes = (
        db.query(QuizResult)
        .filter(QuizResult.user_id == user_id)
        .order_by(QuizResult.completed_at.desc())
        .limit(5)
        .all()
    )

    quiz_rows = []
    for res in recent_quizzes:
        quiz = db.query(Quiz).filter(Quiz.id == res.quiz_id).first()
        quiz_rows.append(
            {
                "id": res.id,
                "quiz_id": res.quiz_id,
                "title": quiz.title if quiz else "Study Quiz",
                "accuracy": round(res.accuracy, 1),
                "correct": res.correct_count,
                "total": res.correct_count + res.incorrect_count,
                "time": res.completed_at.strftime("%b %d, %H:%M") if res.completed_at else "Now",
            }
        )

    return {
        "chats": [
            {
                "id": msg.id,
                "role": msg.role,
                "preview": msg.content[:100] + "..." if len(msg.content) > 100 else msg.content,
                "time": msg.created_at.strftime("%b %d, %H:%M") if msg.created_at else "Now",
            }
            for msg in recent_chats
        ],
        "quizzes": quiz_rows,
    }
