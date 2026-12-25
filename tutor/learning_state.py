"""Adaptive topic confidence tracking and mode-switching recommendations."""

from __future__ import annotations

import logging
import uuid
from typing import Optional

from sqlalchemy.orm import Session

from tutor.models import LearningState

logger = logging.getLogger(__name__)


class LearningStateService:
    """Manage user topic confidence scores, decay, weak topics, and mode triggers."""

    CONFIDENCE_INCREMENT = 0.1
    CONFIDENCE_DECREMENT = 0.15
    MIN_CONFIDENCE = 0.0
    MAX_CONFIDENCE = 1.0
    DECAY_FACTOR = 0.95
    REVISION_THRESHOLD = 0.4
    EXAM_THRESHOLD = 0.7

    def update_confidence(self, db: Session, user_id: str, topic: str, is_correct: bool) -> float:
        """Apply decay and correctness delta to a topic's confidence score."""
        if not user_id or not topic or topic == "general":
            return 0.5

        state = db.query(LearningState).filter(
            LearningState.user_id == user_id,
            LearningState.topic_name == topic,
        ).first()

        if not state:
            state = LearningState(
                id=str(uuid.uuid4()),
                user_id=user_id,
                topic_name=topic,
                confidence_score=0.5,
                mistakes_count=0,
            )
            db.add(state)

        state.confidence_score *= self.DECAY_FACTOR
        if is_correct:
            state.confidence_score += self.CONFIDENCE_INCREMENT
        else:
            state.confidence_score -= self.CONFIDENCE_DECREMENT
            state.mistakes_count += 1

        state.confidence_score = max(
            self.MIN_CONFIDENCE,
            min(self.MAX_CONFIDENCE, state.confidence_score),
        )
        db.commit()
        db.refresh(state)
        logger.info("LearningState[%s/%s] -> %.2f", user_id, topic, state.confidence_score)
        return state.confidence_score

    def get_suggested_mode(self, db: Session, user_id: str, topic: str) -> Optional[str]:
        """Suggest REVISION when confidence < 0.4 or EXAM when confidence > 0.7."""
        if not user_id or not topic or topic == "general":
            return None

        state = db.query(LearningState).filter(
            LearningState.user_id == user_id,
            LearningState.topic_name == topic,
        ).first()
        if not state:
            return None

        if state.confidence_score < self.REVISION_THRESHOLD:
            return "REVISION"
        if state.confidence_score > self.EXAM_THRESHOLD:
            return "EXAM"
        return None

    def get_weak_topics(self, db: Session, user_id: str, limit: int = 3) -> list[str]:
        """Return the lowest-confidence topics for a user."""
        if not user_id:
            return []
        states = (
            db.query(LearningState)
            .filter(LearningState.user_id == user_id)
            .order_by(LearningState.confidence_score.asc())
            .limit(limit)
            .all()
        )
        return [s.topic_name for s in states]

    def get_all_states(self, db: Session, user_id: str) -> list[LearningState]:
        """Return all tracked topic confidence rows ordered weakest-first."""
        if not user_id:
            return []
        return (
            db.query(LearningState)
            .filter(LearningState.user_id == user_id)
            .order_by(LearningState.confidence_score.asc())
            .all()
        )


_learning_state_service = LearningStateService()


def get_learning_state_service() -> LearningStateService:
    """Return shared LearningStateService instance."""
    return _learning_state_service
