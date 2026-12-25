"""Topic detection from user queries and retrieved document excerpts."""

from __future__ import annotations

import logging
import re
from typing import Sequence

logger = logging.getLogger(__name__)

DEFAULT_TOPIC_KEYWORDS: dict[str, list[str]] = {
    "math": [
        "algebra", "calculus", "geometry", "trigonometry",
        "equations", "functions", "derivative", "integral",
    ],
    "biology": [
        "cell", "dna", "mitochondria", "respiration",
        "photosynthesis", "genetics", "evolution",
    ],
    "chemistry": [
        "atom", "molecule", "reaction", "acid",
        "base", "periodic table", "moles", "bonding",
    ],
    "physics": [
        "force", "motion", "energy", "thermodynamics",
        "quantum", "relativity", "kinematics", "gravity",
    ],
    "history": [
        "war", "empire", "revolution", "dynasty",
        "treaty", "century", "civilization",
    ],
    "computer_science": [
        "algorithm", "data structure", "database", "network",
        "programming", "variable", "loop",
    ],
}


class TopicService:
    """Detect academic subject topic for adaptive learning-state tracking."""

    def __init__(self, knowledge_base: dict[str, list[str]] | None = None) -> None:
        self.knowledge_base = knowledge_base or DEFAULT_TOPIC_KEYWORDS

    def detect_topic(self, query: str, retrieved_chunks: Sequence[str] | None = None) -> str:
        """Return the highest-scoring topic keyword match or 'general'."""
        text_corpus = (query or "").lower()
        if retrieved_chunks:
            text_corpus += " " + " ".join(chunk.lower()[:300] for chunk in list(retrieved_chunks)[:3])

        scores: dict[str, int] = {}
        for topic, keywords in self.knowledge_base.items():
            scores[topic] = sum(
                len(re.findall(rf"\b{re.escape(keyword)}\b", text_corpus))
                for keyword in keywords
            )

        best_topic = max(scores, key=scores.get)
        if scores[best_topic] > 0:
            logger.info("Detected topic '%s' (score=%d)", best_topic, scores[best_topic])
            return best_topic
        return "general"


_topic_service = TopicService()


def get_topic_service() -> TopicService:
    """Return shared TopicService instance."""
    return _topic_service
