"""FastAPI boundary for a local workspace or a protected hosted workspace."""

from contextlib import asynccontextmanager
import json
import logging
import os
import secrets
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

from tutor import analytics, ingestion, quiz_graph, sessions
from tutor.config import get_settings, update_env_file
from tutor.database import get_db, get_or_create_default_user, init_db
from tutor.rag_graph import stream_tutor_response

HOSTED = bool(os.getenv("RENDER") or os.getenv("ORBIT_API_TOKEN"))
API_TOKEN = os.getenv("ORBIT_API_TOKEN", "")

logger = logging.getLogger(__name__)
Mode = Literal["NORMAL", "TEACHER", "REVISION", "EXAM"]
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=100)]
ModelName = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9._:/+@-]{1,180}$")]
Key = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9._-]{0,512}$")]


@asynccontextmanager
async def lifespan(app):
    if HOSTED and len(API_TOKEN) < 32:
        raise RuntimeError("Set ORBIT_API_TOKEN in the service's secret environment.")
    if os.getenv("RENDER") and not os.getenv("DATABASE_URL"):
        raise RuntimeError("A persistent DATABASE_URL is required on Render.")
    init_db()
    with get_db() as db:
        app.state.user_id = get_or_create_default_user(db).id
    try:
        yield
    finally:
        if get_settings().EMBEDDING_PROVIDER != "database":
            from tutor.vector_store import close_vector_store
            close_vector_store()


app = FastAPI(title="AI Tutor", lifespan=lifespan)
hosts = ["127.0.0.1", "localhost", "testserver"]
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    hosts.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)


@app.middleware("http")
async def protect_workspace(request, call_next):
    if HOSTED and request.url.path not in {"/health", "/docs", "/openapi.json", "/redoc"}:
        provided = request.headers.get("authorization", "").encode()
        if not API_TOKEN or not secrets.compare_digest(provided, f"Bearer {API_TOKEN}".encode()):
            return JSONResponse({"detail": "Authentication required."}, status_code=401)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Never echo a rejected key or other input into an HTTP error.
    fields = ", ".join(str(e["loc"][-1]) for e in exc.errors() if e["loc"])
    return JSONResponse({"detail": f"Check these fields: {fields or 'request'}."}, status_code=422)


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Chat(Payload):
    query: str = Field(min_length=1, max_length=16000)
    session_id: Identifier | None = None
    mode: Mode = "NORMAL"
    selected_doc_ids: list[Identifier] = Field(default_factory=list, max_length=100)


class Edit(Payload):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    is_pinned: bool | None = None
    mode: Mode | None = None
    selected_doc_ids: list[Identifier] | None = Field(default=None, max_length=100)


class Quiz(Payload):
    document_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    num_questions: int = Field(default=5, ge=3, le=10)


class Submission(Payload):
    answers: list[Annotated[int, Field(ge=0, le=3)]] = Field(min_length=1, max_length=30)


class Preferences(Payload):
    LLM_PROVIDER: Literal["auto", "openrouter", "groq"]
    OPENROUTER_MODEL: ModelName
    GROQ_MODEL: ModelName
    EMBEDDING_PROVIDER: Literal["local", "openrouter"]
    VECTOR_SEARCH_TOP_K: int = Field(ge=1, le=50)
    RERANK_TOP_K: int = Field(ge=1, le=20)
    CHAT_MAX_OUTPUT_TOKENS: int = Field(ge=256, le=16384)
    CHUNK_SIZE: int = Field(ge=100, le=4000)
    CHUNK_OVERLAP: int = Field(ge=0, le=1000)
    ENABLE_RERANKING: bool
    ENABLE_QUERY_REWRITE: bool


class SettingsUpdate(Preferences):
    OPENROUTER_API_KEY: Key = ""
    GROQ_API_KEY: Key = ""


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/workspace")
def workspace():
    cfg = get_settings()
    with get_db() as db:
        uid = app.state.user_id
        return {"sessions": sessions.list_chat_sessions(db, uid),
                "documents": ingestion.list_user_documents(db, uid),
                "provider": cfg.active_llm_provider(), "max_mb": cfg.MAX_FILE_SIZE_MB, "hosted": HOSTED}


@app.get("/settings")
def settings():
    cfg = get_settings()
    return {field: getattr(cfg, field) for field in Preferences.model_fields}


@app.put("/settings")
def save_settings(body: SettingsUpdate):
    if HOSTED:
        raise HTTPException(403, "Change hosted settings in the Render dashboard.")
    if body.CHUNK_OVERLAP >= body.CHUNK_SIZE:
        raise HTTPException(422, "Overlap must be smaller than the chunk size.")
    updates = {k: str(v) for k, v in body.model_dump().items() if v != ""}
    update_env_file(updates)
    return {"saved": True}


@app.post("/documents", status_code=201)
def upload(file: UploadFile):
    limit = get_settings().MAX_FILE_SIZE_MB * 1024 * 1024
    if file.size is not None and file.size > limit:
        raise HTTPException(413, "File exceeds the configured upload limit.")
    try:
        with get_db() as db:
            doc = ingestion.save_and_index_document(
                db, app.state.user_id, file.filename or "", file.file.read(limit + 1)
            )
            return {"id": doc.id, "name": doc.name, "pages": doc.page_count}
    except ingestion.DocumentIngestionError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:
        logger.warning("Indexing failed: %s", type(exc).__name__)
        raise HTTPException(502, "Indexing failed. Check the file and embedding settings.") from None


@app.get("/documents/{doc_id}/pages/{page}")
def preview(doc_id: str, page: int):
    with get_db() as db:
        data = ingestion.get_document_page_excerpts(db, app.state.user_id, doc_id, page)
        if not data or page < 1:
            raise HTTPException(404, "Source page unavailable.")
        return data


@app.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    with get_db() as db:
        if not ingestion.delete_user_document(db, app.state.user_id, doc_id):
            raise HTTPException(404, "Document not found.")
    return {"deleted": True}


@app.get("/sessions/{sid}")
def messages(sid: str):
    with get_db() as db:
        if not sessions.get_chat_session(db, app.state.user_id, sid):
            raise HTTPException(404, "Chat not found.")
        return sessions.get_session_messages(db, app.state.user_id, sid)


@app.patch("/sessions/{sid}")
def update_session(sid: str, body: Edit):
    with get_db() as db:
        if not sessions.update_chat_session(db, app.state.user_id, sid, **body.model_dump(exclude_none=True)):
            raise HTTPException(404, "Chat not found.")
    return {"updated": True}


@app.delete("/sessions/{sid}")
def delete_session(sid: str):
    with get_db() as db:
        if not sessions.delete_chat_session(db, app.state.user_id, sid):
            raise HTTPException(404, "Chat not found.")
    return {"deleted": True}


def event(**fields):
    return json.dumps(fields, ensure_ascii=False) + "\n"


@app.post("/chat")
def chat(body: Chat):
    """Stream NDJSON text deltas followed by a persisted session receipt or error."""
    uid, sid = app.state.user_id, body.session_id
    if not get_settings().active_llm_provider():
        raise HTTPException(409, "Add a provider key in Settings to start chatting.")
    with get_db() as db:
        existing = sessions.get_chat_session(db, uid, sid) if sid else None
        if sid and not existing:
            raise HTTPException(404, "Chat not found.")
        history = sessions.get_session_messages(db, uid, sid) if sid else []
        exam, topics, _ = sessions.get_session_adaptive_memory(existing)

    def generate():
        try:
            stream, meta = stream_tutor_response({
                **body.model_dump(), "user_id": uid, "exam_history": exam, "session_topics": topics,
                "conversation_history": [{"role": m["role"], "content": m["content"]} for m in history[-5:]],
            })
            for token in stream:
                yield event(text=token)
            if not meta.get("answer") or meta.get("finish_reason") in {"error", "empty", "config_error"}:
                yield event(error="Reply not saved. Check your provider and try again.")
                return
            with get_db() as db:
                chat_id = sid or sessions.create_chat_session(
                    db, uid, body.query, body.mode, body.selected_doc_ids
                ).id
                sessions.add_chat_message(db, chat_id, "user", body.query, commit=False)
                sessions.add_chat_message(db, chat_id, "assistant", meta["answer"], meta.get("sources"), commit=False)
                sessions.update_chat_session(
                    db, uid, chat_id, mode=body.mode, selected_doc_ids=body.selected_doc_ids,
                    topic=meta.get("detected_topic"), exam_history=meta.get("exam_history"),
                    session_topics=meta.get("session_topics"),
                )
            yield event(session_id=chat_id, **{k: meta.get(k) for k in (
                "sources", "detected_topic", "suggested_mode", "confidence_score", "finish_reason")})
        except Exception as exc:
            logger.warning("Chat interrupted: %s", type(exc).__name__)
            yield event(error="The reply was interrupted. Check retrieval settings and try again.")

    return StreamingResponse(generate(), media_type="application/x-ndjson")


@app.get("/quizzes")
def history():
    with get_db() as db:
        return quiz_graph.list_quiz_history(db, app.state.user_id)


@app.post("/quizzes", status_code=201)
def generate_quiz(body: Quiz):
    if not get_settings().active_llm_provider():
        raise HTTPException(409, "Add a provider key in Settings before creating a quiz.")
    try:
        return quiz_graph.generate_quiz_for_user(app.state.user_id, body.document_ids, body.num_questions)
    except Exception as exc:
        logger.warning("Quiz generation failed: %s", type(exc).__name__)
        raise HTTPException(502, "Could not build a quiz. Check your selected notes and AI provider.") from None


@app.post("/quizzes/{quiz_id}/submit")
def submit(quiz_id: str, body: Submission):
    with get_db() as db:
        try:
            return quiz_graph.submit_quiz_answers(db, app.state.user_id, quiz_id, body.answers)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None


@app.get("/progress")
def progress():
    with get_db() as db:
        uid = app.state.user_id
        return {**analytics.get_progress_summary(db, uid), "activity": analytics.get_recent_activity(db, uid)}
