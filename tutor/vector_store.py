"""Thread-safe Qdrant client and LangChain QdrantVectorStore integration."""

from __future__ import annotations

from contextlib import contextmanager, nullcontext
from threading import RLock
from typing import Iterator

from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse
from qdrant_client.models import Distance, VectorParams

from tutor.config import get_settings
from tutor.embeddings import get_embedding_service

_client: QdrantClient | None = None
_client_key: tuple[str, str, str | None] | None = None
_lock = RLock()


@contextmanager
def vector_store() -> Iterator[QdrantClient]:
    """Yield the shared QdrantClient, serializing access for embedded local mode."""
    global _client, _client_key
    cfg = get_settings()
    embedded = cfg.QDRANT_URL == "local"
    desired_key = (cfg.QDRANT_URL, cfg.QDRANT_PATH, cfg.QDRANT_API_KEY)

    with _lock:
        if _client is not None and _client_key != desired_key:
            _client.close()
            _client = None
        if _client is None:
            if embedded:
                _client = QdrantClient(path=cfg.QDRANT_PATH, force_disable_check_same_thread=True)
            else:
                _client = QdrantClient(url=cfg.QDRANT_URL, api_key=cfg.QDRANT_API_KEY)
            _client_key = desired_key
        client = _client

    with _lock if embedded else nullcontext():
        yield client


def collection_for_provider(provider: str) -> str:
    """Return the Qdrant collection name isolated by embedding model/provider."""
    cfg = get_settings()
    if provider == "openrouter":
        return f"{cfg.QDRANT_COLLECTION_NAME}_openai_3_small_512"
    return cfg.QDRANT_COLLECTION_NAME


def ensure_collection(client: QdrantClient, collection: str, dimensions: int) -> None:
    """Create the Qdrant collection if it does not already exist."""
    if client.collection_exists(collection):
        return
    try:
        client.create_collection(
            collection_name=collection,
            vectors_config=VectorParams(size=dimensions, distance=Distance.COSINE),
        )
    except UnexpectedResponse as err:
        if err.status_code != 409 or not client.collection_exists(collection):
            raise


def build_langchain_qdrant(client: QdrantClient, provider: str) -> QdrantVectorStore:
    """Create a LangChain QdrantVectorStore bound to an active QdrantClient."""
    embeddings = get_embedding_service().get_embeddings(provider)
    return QdrantVectorStore(
        client=client,
        collection_name=collection_for_provider(provider),
        embedding=embeddings,
        content_payload_key="page_content",
        metadata_payload_key="metadata",
        validate_embeddings=False,
        validate_collection_config=False,
    )


def close_vector_store() -> None:
    """Close the shared QdrantClient safely."""
    global _client, _client_key
    with _lock:
        if _client is not None:
            _client.close()
            _client = None
            _client_key = None
