"""LangGraph-powered Adaptive RAG Tutor pipeline with real-time token streaming."""

from __future__ import annotations

import logging
import re
from itertools import zip_longest
from typing import Any, Iterator, Optional, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from sqlalchemy import func, literal_column, or_

from tutor.config import get_settings
from tutor.database import get_db
from tutor.embeddings import get_embedding_service
from tutor.evaluation import get_evaluation_service
from tutor.learning_state import get_learning_state_service
from tutor.llm import LLMConfigurationError, create_chat_model
from tutor.models import Document, DocumentChunk, DocumentStatus
from tutor.prompts import NORMAL_DOCUMENT_PROMPT, get_prompt_for_mode
from tutor.topic_service import get_topic_service

logger = logging.getLogger(__name__)

NO_SEARCHABLE_EXCERPTS = (
    "The document is selected, but I could not retrieve any indexed excerpts. "
    "Try uploading it again from Documents."
)

SEQUENTIAL_KEYWORDS = (
    "page by page",
    "step by step",
    "from start",
    "from beginning",
    "go through",
)


class TutorGraphState(TypedDict, total=False):
    """State passed across all nodes of the Adaptive RAG Tutor LangGraph."""

    user_id: str
    session_id: str
    query: str
    mode: str
    selected_doc_ids: list[str]
    conversation_history: list[dict[str, str]]
    exam_history: list[bool]
    session_topics: list[str]

    documents: list[dict[str, Any]]
    has_documents: bool
    rewritten_query: str
    use_sequential: bool
    retrieved_chunks: list[dict[str, Any]]
    reranked_chunks: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    context_text: str
    detected_topic: Optional[str]
    weak_topics: list[str]
    suggested_mode: Optional[str]
    confidence_score: Optional[float]
    exam_state_prompt: str
    lc_messages: list[BaseMessage]
    direct_response: Optional[str]
    answer: str
    finish_reason: str


def _lookup_courses(query: str, document: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep exact course identifiers and term rows together during lookup."""
    codes = set(re.findall(r"\b[A-Z]{2,8}\d{3,5}\b", query.upper()))
    terms = re.findall(r"\b(?:sem(?:ester)?|term)\s*[-:]?\s*(\d{1,2})\b", query, re.I)
    if not (codes or terms) or len(codes) + len(terms) > 10:
        return []

    keys = sorted(codes) + [f"{label} {n}" for n in terms for label in ("Term", "Semester", "Sem")]
    pattern = re.compile(r"\b(?:" + "|".join(map(re.escape, keys)) + r")\b", re.I)

    with get_db() as db:
        scoped = db.query(DocumentChunk).filter(DocumentChunk.document_id == document["id"])
        matches = (
            scoped.filter(or_(*(DocumentChunk.content.ilike(f"%{key}%") for key in keys)))
            .order_by(DocumentChunk.chunk_index)
            .limit(100)
            .all()
        )
        hits = [row for row in matches if pattern.search(row.content)]
        if not hits or not codes.issubset({m.upper() for row in hits for m in pattern.findall(row.content)}):
            return []

        indices = {row.chunk_index + offset for row in hits[:10] for offset in (0, 1)}
        rows = scoped.filter(DocumentChunk.chunk_index.in_(indices)).order_by(DocumentChunk.chunk_index).all()
        pages: dict[int, dict[str, Any]] = {}
        for row in rows:
            key = row.page_number
            if key not in pages and row not in hits:
                continue
            if key not in pages:
                pages[key] = {
                    "id": row.id,
                    "doc_id": document["id"],
                    "doc_name": document["name"],
                    "page": key,
                    "score": 1.0,
                    "content": "",
                    "exact": True,
                }
            pages[key]["content"] += row.content + "\n"
        return list(pages.values())[:5]


def _search_vectors(query: str, provider: str, document_ids: list[str], top_k: int) -> list[dict[str, Any]]:
    """Run vector similarity search via LangChain QdrantVectorStore."""
    from qdrant_client.models import FieldCondition, Filter, MatchAny
    from tutor.vector_store import build_langchain_qdrant, collection_for_provider, vector_store
    if not document_ids:
        return []
    collection = collection_for_provider(provider)
    doc_filter = Filter(
        must=[FieldCondition(key="metadata.document_id", match=MatchAny(any=document_ids))]
    )
    with vector_store() as client:
        if not client.collection_exists(collection):
            return []
        qdrant_vs = build_langchain_qdrant(client, provider)
        results = qdrant_vs.similarity_search_with_score(query, k=top_k, filter=doc_filter)

    formatted: list[dict[str, Any]] = []
    for doc, score in results:
        meta = doc.metadata or {}
        formatted.append(
            {
                "id": meta.get("_id", ""),
                "content": doc.page_content,
                "page": meta.get("page_number", 0),
                "doc_id": meta.get("document_id", ""),
                "doc_name": meta.get("document_name", ""),
                "score": float(score),
            }
        )
    return formatted


def _search_sequential(provider: str, document_ids: list[str], start_page: int = 1, pages_to_fetch: int = 2) -> list[dict[str, Any]]:
    """Fetch initial pages sequentially from Qdrant for step-by-step walkthrough requests."""
    from qdrant_client.models import FieldCondition, Filter, MatchAny, Range
    from tutor.vector_store import collection_for_provider, vector_store
    if not document_ids:
        return []
    collection = collection_for_provider(provider)
    page_filter = Filter(
        must=[
            FieldCondition(key="metadata.document_id", match=MatchAny(any=document_ids)),
            FieldCondition(
                key="metadata.page_number",
                range=Range(gte=start_page, lt=start_page + pages_to_fetch),
            ),
        ]
    )
    with vector_store() as client:
        if not client.collection_exists(collection):
            return []
        records, _ = client.scroll(collection_name=collection, scroll_filter=page_filter, limit=100)

    hits: list[dict[str, Any]] = []
    for record in records:
        payload = record.payload or {}
        meta = payload.get("metadata") or {}
        hits.append(
            {
                "id": str(record.id),
                "content": payload.get("page_content", ""),
                "page": meta.get("page_number", 0),
                "doc_id": meta.get("document_id", ""),
                "doc_name": meta.get("document_name", ""),
                "score": 1.0,
            }
        )
    return sorted(hits, key=lambda h: h["page"])


def _resolve_documents_node(state: TutorGraphState) -> dict[str, Any]:
    """Resolve user documents applicable to the current query and mode."""
    selected_ids = list(dict.fromkeys(state.get("selected_doc_ids") or []))
    user_id = state["user_id"]
    mode = (state.get("mode") or "NORMAL").upper()

    with get_db() as db:
        if selected_ids:
            docs = (
                db.query(Document)
                .filter(Document.id.in_(selected_ids), Document.user_id == user_id)
                .all()
            )
            if len(docs) != len(selected_ids):
                return {
                    "documents": [],
                    "has_documents": False,
                    "direct_response": "A selected document is unavailable. Remove it and try again.",
                }
            if any(d.status == DocumentStatus.FAILED for d in docs):
                return {
                    "documents": [],
                    "has_documents": False,
                    "direct_response": "A selected document failed to index. Remove it or upload it again.",
                }
            if any(d.status != DocumentStatus.READY for d in docs):
                return {
                    "documents": [],
                    "has_documents": False,
                    "direct_response": "A selected document is still indexing. Wait until it is Ready in Documents.",
                }
        elif mode != "NORMAL":
            docs = (
                db.query(Document)
                .filter(Document.user_id == user_id, Document.status == DocumentStatus.READY)
                .all()
            )
        else:
            docs = []

        resolved = [
            {"id": d.id, "name": d.name, "embedding_provider": d.embedding_provider}
            for d in docs
        ]
    return {"documents": resolved, "has_documents": bool(resolved), "direct_response": None}


def _route_after_documents(state: TutorGraphState) -> str:
    if state.get("direct_response"):
        return "done"
    if not state.get("has_documents"):
        return "no_context"
    return "rag"


def _build_no_context_prompt_node(state: TutorGraphState) -> dict[str, Any]:
    """Prepare LangChain messages when no documents are selected or needed."""
    mode = (state.get("mode") or "NORMAL").upper()
    system_prompt = (
        get_prompt_for_mode(mode)
        + "\n\nIf the user asks an academic question, politely inform them that no documents are available "
        "and suggest they upload one to get started."
    )
    messages: list[BaseMessage] = [SystemMessage(content=system_prompt)]
    for msg in (state.get("conversation_history") or [])[-5:]:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        else:
            messages.append(AIMessage(content=msg["content"]))
    messages.append(HumanMessage(content=state["query"]))
    return {"lc_messages": messages, "sources": []}


def _rewrite_query_node(state: TutorGraphState) -> dict[str, Any]:
    """Rewrite follow-up queries to be standalone using conversation context."""
    cfg = get_settings()
    query = state["query"]
    history = state.get("conversation_history") or []
    if not history:
        return {"rewritten_query": query}

    if not cfg.ENABLE_QUERY_REWRITE:
        last_question = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        if last_question and len(query.split()) <= 6:
            return {"rewritten_query": f"{query} (previous question: {last_question[:300]})"}
        return {"rewritten_query": query}

    context_lines = "\n".join(f"{m['role']}: {m['content']}" for m in history[-5:])
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are a query rewriter. Rewrite follow-up questions to be standalone and specific, "
                "without referring to previous conversation.",
            ),
            (
                "human",
                "Conversation:\n{context}\n\nFollow-up: {query}\n\nStandalone question:",
            ),
        ]
    )
    try:
        model = create_chat_model(temperature=0.3, max_tokens=100, streaming=False)
        res = (prompt | model).invoke({"context": context_lines, "query": query})
        rewritten = (res.content if isinstance(res.content, str) else "").strip()
        return {"rewritten_query": rewritten or query}
    except Exception as err:
        logger.warning("Query rewrite failed (%s); using raw query.", type(err).__name__)
        return {"rewritten_query": query}


def _database_passages(query, document_ids, top_k, sequential):
    """Rank persisted passages without loading a transformer into a small web worker."""
    with get_db() as db:
        rows = db.query(DocumentChunk, Document.name).join(Document).filter(
            DocumentChunk.document_id.in_(document_ids)
        )
        if sequential:
            rows = rows.filter(DocumentChunk.page_number <= 2)
        elif db.get_bind().dialect.name == "postgresql":
            lang = literal_column("'english'::regconfig")
            vector = func.to_tsvector(lang, DocumentChunk.content)
            terms = list(dict.fromkeys(re.findall(r"\w+", query)))[:40]
            search = func.websearch_to_tsquery(lang, " OR ".join(terms))
            rows = rows.order_by(func.ts_rank_cd(vector, search).desc())
        else:
            words = list(dict.fromkeys(re.findall(r"\w+", query.lower())))[:16]
            if words:
                rows = rows.order_by(sum(func.sign(func.instr(func.lower(DocumentChunk.content), w))
                                         for w in words).desc())
        hits = rows.order_by(DocumentChunk.chunk_index, DocumentChunk.id).limit(100 if sequential else top_k)
        return [{"id": chunk.id, "doc_id": chunk.document_id, "doc_name": name,
                 "page": chunk.page_number, "content": chunk.content, "score": 1.0}
                for chunk, name in hits]


def _retrieve_context_node(state: TutorGraphState) -> dict[str, Any]:
    """Retrieve relevant chunks via sequential scroll, exact course lookup, or Qdrant vector search."""
    cfg = get_settings()
    query = state["query"]
    rewritten_query = state.get("rewritten_query") or query
    documents = state.get("documents") or []
    use_sequential = any(k in query.lower() for k in SEQUENTIAL_KEYWORDS)

    if not use_sequential and len(documents) == 1:
        exact = _lookup_courses(rewritten_query, documents[0])
        if exact:
            return {"retrieved_chunks": exact, "use_sequential": False}

    groups: dict[str, list[str]] = {}
    for doc in documents:
        groups.setdefault(doc["embedding_provider"], []).append(doc["id"])

    ranked_groups: list[list[dict[str, Any]]] = []
    for provider, doc_ids in groups.items():
        if provider == "database":
            ranked_groups.append(_database_passages(rewritten_query, doc_ids, cfg.VECTOR_SEARCH_TOP_K, use_sequential))
        elif use_sequential:
            ranked_groups.append(_search_sequential(provider, doc_ids))
        else:
            ranked_groups.append(
                _search_vectors(rewritten_query, provider, doc_ids, top_k=cfg.VECTOR_SEARCH_TOP_K)
            )

    if use_sequential:
        merged = sorted((hit for grp in ranked_groups for hit in grp), key=lambda h: h["page"])[:100]
    else:
        merged = [hit for grp in zip_longest(*ranked_groups) for hit in grp if hit is not None]

    if not merged:
        return {
            "retrieved_chunks": [],
            "use_sequential": use_sequential,
            "direct_response": NO_SEARCHABLE_EXCERPTS,
            "sources": [],
        }
    return {"retrieved_chunks": merged, "use_sequential": use_sequential}


def _route_after_retrieval(state: TutorGraphState) -> str:
    if state.get("direct_response"):
        return "done"
    return "rerank"


def _rerank_and_format_node(state: TutorGraphState) -> dict[str, Any]:
    """Optionally cross-encoder rerank results and build context text + source citations."""
    cfg = get_settings()
    results = list(state.get("retrieved_chunks") or [])
    use_sequential = bool(state.get("use_sequential"))
    rewritten_query = state.get("rewritten_query") or state["query"]
    top_k = cfg.RERANK_TOP_K

    if not use_sequential and not (results and results[0].get("exact")):
        if cfg.ENABLE_RERANKING and len(results) >= 2:
            try:
                embedder = get_embedding_service()
                pairs = [[rewritten_query, r["content"]] for r in results]
                scores = embedder.rerank_pairs(pairs)
                for i, r in enumerate(results):
                    r["rerank_score"] = scores[i]
                results = sorted(results, key=lambda x: x["rerank_score"], reverse=True)[:top_k]
            except Exception as err:
                logger.warning("Reranking skipped (%s)", type(err).__name__)
                results = results[:top_k]
        else:
            results = results[:top_k]

    doc_map = {d["id"]: d["name"] for d in (state.get("documents") or [])}
    context_blocks: list[str] = []
    sources: list[dict[str, Any]] = []
    seen_sources: set[tuple[str, int]] = set()
    for hit in results:
        doc_name = hit.get("doc_name") or doc_map.get(hit["doc_id"], "Document")
        context_blocks.append(f"[{doc_name}, Page {hit['page']}] {hit['content']}")
        key = (str(hit["doc_id"]), int(hit["page"]))
        if key not in seen_sources:
            seen_sources.add(key)
            sources.append({"page": hit["page"], "docId": hit["doc_id"], "docName": doc_name})

    return {
        "reranked_chunks": results,
        "context_text": "\n\n---\n\n".join(context_blocks),
        "sources": sources,
    }


def _adapt_learning_state_node(state: TutorGraphState) -> dict[str, Any]:
    """Detect topic, evaluate prior student answers in Teacher/Exam modes, and update confidence."""
    mode = (state.get("mode") or "NORMAL").upper()
    query = state["query"]
    user_id = state["user_id"]
    chunks = [c["content"] for c in (state.get("reranked_chunks") or [])]

    detected_topic = get_topic_service().detect_topic(query, chunks)
    session_topics = list(state.get("session_topics") or [])
    if detected_topic and detected_topic not in session_topics:
        session_topics.append(detected_topic)
        if len(session_topics) > 5:
            session_topics.pop(0)

    weak_topics: list[str] = []
    suggested_mode: Optional[str] = None
    confidence_score: Optional[float] = None
    exam_history = list(state.get("exam_history") or [])
    exam_state_prompt = ""

    ls = get_learning_state_service()
    with get_db() as db:
        suggested_mode = ls.get_suggested_mode(db, user_id, detected_topic)
        if mode in {"REVISION", "EXAM"}:
            weak_topics = ls.get_weak_topics(db, user_id, limit=3)

        history = state.get("conversation_history") or []
        if mode in {"TEACHER", "EXAM"} and history:
            last_msg = history[-1]
            eval_res = get_evaluation_service().evaluate_answer(query, last_msg.get("content", ""), mode)
            confidence_score = ls.update_confidence(db, user_id, detected_topic, eval_res["is_correct"])

            if mode == "EXAM":
                exam_history.append(bool(eval_res["is_correct"]))
                if len(exam_history) > 3:
                    exam_history.pop(0)
                if len(exam_history) == 3 and all(exam_history):
                    exam_state_prompt = "\nDifficulty: increase (user passed last 3 questions)"
                elif len(exam_history) == 3 and not any(exam_history):
                    exam_state_prompt = f"\nFocus Topic: {detected_topic}\nDifficulty: decrease (user failed last 3 questions)"
                else:
                    exam_state_prompt = "\nDifficulty: maintain"

    return {
        "detected_topic": detected_topic,
        "session_topics": session_topics,
        "weak_topics": weak_topics,
        "suggested_mode": suggested_mode,
        "confidence_score": confidence_score,
        "exam_history": exam_history,
        "exam_state_prompt": exam_state_prompt,
    }


def _build_rag_prompt_node(state: TutorGraphState) -> dict[str, Any]:
    """Assemble LangChain system, conversation history, and grounded RAG user prompt."""
    mode = (state.get("mode") or "NORMAL").upper()
    system_prompt = NORMAL_DOCUMENT_PROMPT if mode == "NORMAL" else get_prompt_for_mode(mode)

    if state.get("use_sequential"):
        system_prompt += "\nStay within the scope of the document. You may simplify or rephrase, but do not introduce unrelated concepts."
    if state.get("exam_state_prompt"):
        system_prompt += f"\n\n## Exam State Memory{state['exam_state_prompt']}"
    if state.get("suggested_mode"):
        system_prompt += (
            f"\n\nThe system recommends switching to [{state['suggested_mode']}]. "
            "Integrate a smooth, natural-language invitation to switch to this mode at the end of your response."
        )
    if state.get("session_topics"):
        system_prompt += f"\n\nSession Topics Studied:\n{', '.join(state['session_topics'])}"

    weak_topics = state.get("weak_topics") or []
    weak_text = (
        f"\n\nUser's Weak Topics:\n{', '.join(weak_topics)}\n"
        "(Use weak topics only if they are relevant to the current question.)"
        if weak_topics
        else ""
    )

    user_prompt = (
        f"Context from documents:\n{state.get('context_text', '')}{weak_text}\n\n"
        f"Question: {state['query']}\n\nAnswer:"
    )

    messages: list[BaseMessage] = [SystemMessage(content=system_prompt)]
    for msg in (state.get("conversation_history") or [])[-5:]:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        else:
            messages.append(AIMessage(content=msg["content"]))
    messages.append(HumanMessage(content=user_prompt))
    return {"lc_messages": messages}


def _generate_answer_node(state: TutorGraphState) -> dict[str, Any]:
    """Stream answer tokens via LangChain model and emit custom stream chunks for Streamlit."""
    writer = get_stream_writer()
    messages = state.get("lc_messages") or []
    chunks: list[str] = []
    finish_reason = "stop"

    try:
        model = create_chat_model(temperature=0.7, streaming=True)
        for chunk in model.stream(messages):
            token = chunk.content if isinstance(chunk.content, str) else ""
            if token:
                chunks.append(token)
                writer({"type": "text", "content": token})
            meta = getattr(chunk, "response_metadata", None) or {}
            if meta.get("finish_reason"):
                finish_reason = str(meta["finish_reason"])
    except LLMConfigurationError as err:
        msg = str(err)
        writer({"type": "text", "content": msg})
        return {"answer": msg, "finish_reason": "config_error"}
    except Exception as err:
        logger.warning("Tutor generation failed: %s", type(err).__name__)
        err_text = str(err)
        provider = get_settings().active_llm_provider() or "LLM"
        if "401" in err_text or "Authentication" in err_text or "auth" in err_text.lower():
            msg = (
                f"Authentication failed for **{provider}**. Check the API key in Settings."
            )
        else:
            msg = "The tutor could not complete this reply. Verify your API key and network, then try again."
        if not chunks:
            writer({"type": "text", "content": msg})
            return {"answer": msg, "finish_reason": "error"}
        finish_reason = "error"

    full_text = "".join(chunks)
    if not full_text:
        full_text = "I could not generate a response. Please try asking again."
        writer({"type": "text", "content": full_text})
        finish_reason = "empty"

    return {"answer": full_text, "finish_reason": finish_reason}


def build_tutor_graph():
    """Compile and return the LangGraph StateGraph for the Adaptive RAG Tutor."""
    builder = StateGraph(TutorGraphState)
    builder.add_node("resolve_documents", _resolve_documents_node)
    builder.add_node("build_no_context_prompt", _build_no_context_prompt_node)
    builder.add_node("rewrite_query", _rewrite_query_node)
    builder.add_node("retrieve_context", _retrieve_context_node)
    builder.add_node("rerank_and_format", _rerank_and_format_node)
    builder.add_node("adapt_learning_state", _adapt_learning_state_node)
    builder.add_node("build_rag_prompt", _build_rag_prompt_node)
    builder.add_node("generate_answer", _generate_answer_node)

    builder.add_edge(START, "resolve_documents")
    builder.add_conditional_edges(
        "resolve_documents",
        _route_after_documents,
        {
            "done": END,
            "no_context": "build_no_context_prompt",
            "rag": "rewrite_query",
        },
    )
    builder.add_edge("build_no_context_prompt", "generate_answer")
    builder.add_edge("rewrite_query", "retrieve_context")
    builder.add_conditional_edges(
        "retrieve_context",
        _route_after_retrieval,
        {
            "done": END,
            "rerank": "rerank_and_format",
        },
    )
    builder.add_edge("rerank_and_format", "adapt_learning_state")
    builder.add_edge("adapt_learning_state", "build_rag_prompt")
    builder.add_edge("build_rag_prompt", "generate_answer")
    builder.add_edge("generate_answer", END)
    return builder.compile()


_tutor_graph = build_tutor_graph()


def get_tutor_graph():
    """Return the compiled Adaptive RAG Tutor LangGraph."""
    return _tutor_graph


def stream_tutor_response(initial_state: TutorGraphState) -> tuple[Iterator[str], dict[str, Any]]:
    """
    Execute the Adaptive RAG Tutor LangGraph with live token streaming.

    Returns (token_iterator, result_state_dict). After token_iterator exhausts,
    result_state_dict holds sources, topic, confidence_score, suggested_mode,
    exam_history, session_topics, answer, and finish_reason.
    """
    result_meta: dict[str, Any] = {
        "answer": "",
        "sources": [],
        "detected_topic": None,
        "suggested_mode": None,
        "confidence_score": None,
        "exam_history": list(initial_state.get("exam_history") or []),
        "session_topics": list(initial_state.get("session_topics") or []),
        "finish_reason": "stop",
    }

    def _token_stream() -> Iterator[str]:
        emitted_any = False
        for mode, payload in _tutor_graph.stream(initial_state, stream_mode=["custom", "updates"]):
            if mode == "custom" and isinstance(payload, dict) and payload.get("type") == "text":
                emitted_any = True
                yield str(payload.get("content", ""))
            elif mode == "updates" and isinstance(payload, dict):
                for node_output in payload.values():
                    if not isinstance(node_output, dict):
                        continue
                    for key in (
                        "sources",
                        "detected_topic",
                        "suggested_mode",
                        "confidence_score",
                        "exam_history",
                        "session_topics",
                        "answer",
                        "finish_reason",
                    ):
                        if key in node_output:
                            result_meta[key] = node_output[key]
                    if node_output.get("direct_response") and not emitted_any:
                        direct = str(node_output["direct_response"])
                        result_meta["answer"] = direct
                        emitted_any = True
                        yield direct

    return _token_stream(), result_meta
