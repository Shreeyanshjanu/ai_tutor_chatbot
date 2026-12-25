"""Student answer evaluation using fast heuristics and LangChain structured output."""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from tutor.llm import create_chat_model

logger = logging.getLogger(__name__)


class EvaluationVerdict(BaseModel):
    """Structured answer evaluation result."""

    is_correct: bool = Field(description="Whether the student's core answer is correct.")
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence score from 0.0 to 1.0.")


EVALUATION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are an academic evaluator grading a student's answer. "
            "Focus on core conceptual correctness and ignore minor typos.",
        ),
        (
            "human",
            "Question asked: {question}\nStudent's Answer: {user_answer}\n\n"
            "Did the student answer correctly? Return structured evaluation.",
        ),
    ]
)


class EvaluationService:
    """Evaluates student replies in TEACHER and EXAM modes."""

    @staticmethod
    def _heuristic_evaluate(user_answer: str, expected_answer: str) -> Optional[bool]:
        """Fast exact-match / negation check before LLM fallback."""
        user_clean = user_answer.lower().strip()
        expected_clean = expected_answer.lower().strip()
        if user_clean and user_clean == expected_clean:
            return True

        negations = ["not", "no", "never", "false", "incorrect"]
        user_neg = any(re.search(rf"\b{word}\b", user_clean) for word in negations)
        ctx_neg = any(re.search(rf"\b{word}\b", expected_clean) for word in negations)
        if user_neg != ctx_neg:
            return None
        return None

    def evaluate_answer(self, user_answer: str, question: str, mode: str) -> dict[str, Any]:
        """Evaluate a student response and return is_correct and confidence."""
        if (mode or "").upper() not in {"TEACHER", "EXAM"}:
            return {"is_correct": True, "confidence": 1.0}

        try:
            model = create_chat_model(temperature=0.0, max_tokens=150, streaming=False)
            structured_chain = EVALUATION_PROMPT | model.with_structured_output(EvaluationVerdict)
            verdict = structured_chain.invoke({"question": question, "user_answer": user_answer})
            is_correct = bool(verdict.is_correct)
            confidence = max(0.0, min(1.0, float(verdict.confidence)))
            logger.info("Evaluator: correct=%s confidence=%.2f", is_correct, confidence)
            return {"is_correct": is_correct, "confidence": confidence}
        except Exception as err:
            logger.warning("Structured evaluation failed (%s); defaulting neutral-true.", type(err).__name__)
            return {"is_correct": True, "confidence": 0.5}


_evaluation_service = EvaluationService()


def get_evaluation_service() -> EvaluationService:
    """Return shared EvaluationService instance."""
    return _evaluation_service
