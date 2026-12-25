"""LangChain embedding providers and CrossEncoder reranker."""

from __future__ import annotations

import logging
from threading import Lock
from typing import TYPE_CHECKING, List, Optional

from langchain_core.embeddings import Embeddings

from tutor.config import get_settings

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Thread-safe singleton providing LangChain embeddings and cross-encoder reranking."""

    _instance: Optional["EmbeddingService"] = None
    _local_embeddings: Optional[Embeddings] = None
    _openrouter_embeddings: Optional[Embeddings] = None
    _openrouter_key_snapshot: str = ""
    _local_model_snapshot: str = ""
    _reranker: Optional["CrossEncoder"] = None
    _embed_lock = Lock()
    _reranker_lock = Lock()

    def __new__(cls) -> "EmbeddingService":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def get_embeddings(self, provider: str = "local") -> Embeddings:
        """Return a LangChain Embeddings instance for the requested provider."""
        cfg = get_settings()
        if provider == "openrouter":
            api_key = cfg.OPENROUTER_API_KEY.strip()
            if not api_key:
                raise RuntimeError("OpenRouter embeddings require OPENROUTER_API_KEY.")
            with self._embed_lock:
                if self._openrouter_embeddings is None or self._openrouter_key_snapshot != api_key:
                    from langchain_openai import OpenAIEmbeddings

                    self._openrouter_embeddings = OpenAIEmbeddings(
                        model="openai/text-embedding-3-small",
                        dimensions=512,
                        api_key=api_key,
                        base_url="https://openrouter.ai/api/v1",
                        check_embedding_ctx_length=False,
                        chunk_size=64,
                        request_timeout=20.0,
                        max_retries=1,
                    )
                    self._openrouter_key_snapshot = api_key
                return self._openrouter_embeddings

        with self._embed_lock:
            if self._local_embeddings is None or self._local_model_snapshot != cfg.EMBEDDING_MODEL:
                from langchain_huggingface import HuggingFaceEmbeddings

                self._local_embeddings = HuggingFaceEmbeddings(
                    model_name=cfg.EMBEDDING_MODEL,
                    encode_kwargs={"normalize_embeddings": False},
                )
                self._local_model_snapshot = cfg.EMBEDDING_MODEL
            return self._local_embeddings

    def embed_query(self, text: str, provider: str = "local") -> List[float]:
        """Generate an embedding vector for a query string."""
        return self.get_embeddings(provider).embed_query(text)

    def embed_documents(self, texts: List[str], provider: str = "local") -> List[List[float]]:
        """Generate embedding vectors for a batch of document chunks."""
        return self.get_embeddings(provider).embed_documents(texts)

    def _get_reranker(self) -> "CrossEncoder":
        cfg = get_settings()
        if self._reranker is None:
            with self._reranker_lock:
                if self._reranker is None:
                    from sentence_transformers import CrossEncoder

                    self._reranker = CrossEncoder(cfg.RERANK_MODEL, local_files_only=True)
        return self._reranker

    def rerank_pairs(self, pairs: List[List[str]]) -> List[float]:
        """Score query-chunk pairs using a local cross-encoder."""
        model = self._get_reranker()
        scores = model.predict(pairs)
        return [float(score) for score in scores]


def get_embedding_service() -> EmbeddingService:
    """Return the singleton EmbeddingService instance."""
    return EmbeddingService()
