"""Document parsing, LangChain chunking, indexing, listing, and deletion."""

from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from langchain_core.documents import Document as LCDocument
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy.orm import Session

from tutor.config import get_settings
from tutor.embeddings import get_embedding_service
from tutor.models import Document, DocumentChunk, DocumentStatus

logger = logging.getLogger(__name__)
_pdf_lock = Lock()
ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}


class DocumentIngestionError(ValueError):
    """Raised when an uploaded file fails validation or parsing."""


def _parse_pdf(file_path: str) -> list[dict[str, Any]]:
    """Parse PDF file page-by-page using PyMuPDF including extracted tables."""
    import pymupdf

    with _pdf_lock:
        doc = pymupdf.open(file_path)
        pages: list[dict[str, Any]] = []
        try:
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text() or ""
                tables = page.find_tables()
                if tables:
                    for table in tables:
                        table_rows = table.extract()
                        formatted = "\n".join(
                            " | ".join(str(cell) if cell else "" for cell in row)
                            for row in table_rows
                        )
                        text += f"\n\n[Table]\n{formatted}\n[/Table]\n"
                pages.append({"page_number": page_num + 1, "content": text.strip()})
        finally:
            doc.close()
    return pages


def _parse_docx(file_path: str) -> list[dict[str, Any]]:
    """Parse DOCX file into approximate page segments."""
    from docx import Document as DocxDocument

    doc = DocxDocument(file_path)
    pages: list[dict[str, Any]] = []
    current_lines: list[str] = []
    current_chars = 0
    page_num = 1

    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            current_lines.append(text)
            current_chars += len(text)
        if current_chars >= 3000:
            pages.append({"page_number": page_num, "content": "\n".join(current_lines).strip()})
            current_lines = []
            current_chars = 0
            page_num += 1

    if current_lines:
        pages.append({"page_number": page_num, "content": "\n".join(current_lines).strip()})
    return pages


def _parse_txt(file_path: str) -> list[dict[str, Any]]:
    """Parse UTF-8 plain text file into ~3000-char pages."""
    content = Path(file_path).read_text(encoding="utf-8", errors="replace")
    page_size = 3000
    pages: list[dict[str, Any]] = []
    for idx, offset in enumerate(range(0, len(content), page_size), start=1):
        chunk = content[offset : offset + page_size].strip()
        if chunk:
            pages.append({"page_number": idx, "content": chunk})
    return pages


def parse_document_pages(file_path: str, file_type: str) -> list[dict[str, Any]]:
    """Extract page-level text from PDF, DOCX, or TXT."""
    parsers = {"pdf": _parse_pdf, "docx": _parse_docx, "txt": _parse_txt}
    parser = parsers.get(file_type.lower())
    if not parser:
        raise DocumentIngestionError(f"Unsupported file type: {file_type}")
    return parser(file_path)


def chunk_pages(pages: list[dict[str, Any]], chunk_size: int, chunk_overlap: int) -> list[tuple[int, str]]:
    """Split page text into overlapping chunks using LangChain's RecursiveCharacterTextSplitter."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
    )
    output: list[tuple[int, str]] = []
    for page in pages:
        content = (page.get("content") or "").strip()
        if not content:
            continue
        for chunk in splitter.split_text(content):
            cleaned = chunk.strip()
            if cleaned:
                output.append((int(page["page_number"]), cleaned))
    return output


def delete_document_vectors(document_id: str, provider: str) -> None:
    """Remove all vectors belonging to a document from its Qdrant collection."""
    if provider == "database":
        return
    from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue
    from tutor.vector_store import collection_for_provider, vector_store
    collection = collection_for_provider(provider)
    with vector_store() as client:
        if client.collection_exists(collection):
            client.delete(
                collection_name=collection,
                points_selector=FilterSelector(
                    filter=Filter(
                        must=[
                            FieldCondition(
                                key="metadata.document_id",
                                match=MatchValue(value=document_id),
                            )
                        ]
                    )
                ),
                wait=True,
            )


def save_and_index_document(db: Session, user_id: str, filename: str, file_bytes: bytes) -> Document:
    """Validate, store, parse, chunk, and vector-index an uploaded document."""
    cfg = get_settings()
    if cfg.EMBEDDING_PROVIDER == "openrouter" and not cfg.OPENROUTER_API_KEY.strip():
        raise DocumentIngestionError("OpenRouter embeddings require OPENROUTER_API_KEY.")

    file_type = Path(filename or "").suffix.lower().lstrip(".")
    if file_type not in ALLOWED_EXTENSIONS:
        raise DocumentIngestionError("Only PDF, DOCX, and TXT files are allowed.")

    max_bytes = cfg.MAX_FILE_SIZE_MB * 1024 * 1024
    if not file_bytes:
        raise DocumentIngestionError("The uploaded file is empty.")
    if len(file_bytes) > max_bytes:
        raise DocumentIngestionError(f"Files must be under {cfg.MAX_FILE_SIZE_MB} MB.")

    os.makedirs(cfg.UPLOAD_DIR, exist_ok=True)
    document_id = str(uuid.uuid4())
    dest_path = Path(cfg.UPLOAD_DIR) / f"{document_id}.{file_type}"
    dest_path.write_bytes(file_bytes)

    provider = cfg.EMBEDDING_PROVIDER
    doc = Document(
        id=document_id,
        user_id=user_id,
        name=filename,
        file_path=str(dest_path),
        file_type=file_type,
        file_size=len(file_bytes),
        status=DocumentStatus.PROCESSING,
        embedding_provider=provider,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    wrote_vectors = False
    try:
        pages = parse_document_pages(str(dest_path), file_type)
        chunks = chunk_pages(pages, chunk_size=cfg.CHUNK_SIZE, chunk_overlap=cfg.CHUNK_OVERLAP)
        if not chunks:
            raise DocumentIngestionError("This file contains no extractable text.")

        if provider == "database":
            db.add_all([
                DocumentChunk(id=str(uuid.uuid4()), document_id=document_id, content=content.replace("\x00", ""),
                              page_number=page, chunk_index=idx, token_count=max(1, len(content) // 4))
                for idx, (page, content) in enumerate(chunks)
            ])
            doc.page_count = len(pages)
            doc.status = DocumentStatus.READY
            db.commit()
            db.refresh(doc)
            return doc

        from tutor.vector_store import build_langchain_qdrant, collection_for_provider, ensure_collection, vector_store
        embedder = get_embedding_service()
        sample_dim = len(embedder.embed_query(chunks[0][1][:200], provider))
        collection = collection_for_provider(provider)

        batch_size = 64
        for offset in range(0, len(chunks), batch_size):
            batch = chunks[offset : offset + batch_size]
            lc_docs: list[LCDocument] = []
            chunk_ids: list[str] = []

            for idx, (page_num, content) in enumerate(batch):
                chunk_id = str(uuid.uuid4())
                chunk_ids.append(chunk_id)
                db.add(
                    DocumentChunk(
                        id=chunk_id,
                        document_id=document_id,
                        content=content,
                        page_number=page_num,
                        chunk_index=offset + idx,
                        token_count=max(1, len(content) // 4),
                        embedding_id=chunk_id,
                    )
                )
                lc_docs.append(
                    LCDocument(
                        page_content=content,
                        metadata={
                            "document_id": document_id,
                            "document_name": filename,
                            "page_number": page_num,
                            "chunk_index": offset + idx,
                        },
                    )
                )

            with vector_store() as client:
                if offset == 0:
                    ensure_collection(client, collection, sample_dim)
                qdrant_vs = build_langchain_qdrant(client, provider)
                qdrant_vs.add_documents(documents=lc_docs, ids=chunk_ids)
                wrote_vectors = True

        doc.page_count = len(pages)
        doc.status = DocumentStatus.READY
        db.commit()
        db.refresh(doc)
        return doc
    except Exception:
        db.rollback()
        if wrote_vectors:
            try:
                delete_document_vectors(document_id, provider)
            except Exception:
                logger.exception("Failed cleaning vectors for %s", document_id)
        persisted = db.get(Document, document_id)
        if persisted:
            persisted.status = DocumentStatus.FAILED
            db.commit()
        raise
    finally:
        if provider == "database":
            dest_path.unlink(missing_ok=True)


def format_relative_time(dt: datetime | None) -> str:
    """Format a timestamp into a human-friendly relative string."""
    if not dt:
        return "Just now"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    diff = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
    if diff < 60:
        return "Just now"
    if diff < 3600:
        return f"{int(diff / 60)} min ago"
    if diff < 86400:
        return f"{int(diff / 3600)} hours ago"
    return f"{int(diff / 86400)} days ago"


def list_user_documents(db: Session, user_id: str) -> list[dict[str, Any]]:
    """Return formatted metadata for all documents belonging to a user."""
    docs = (
        db.query(Document)
        .filter(Document.user_id == user_id)
        .order_by(Document.created_at.desc())
        .all()
    )
    items: list[dict[str, Any]] = []
    for doc in docs:
        size_bytes = doc.file_size or 0
        if size_bytes < 1024 * 1024:
            size_str = f"{size_bytes / 1024:.1f} KB"
        else:
            size_str = f"{size_bytes / (1024 * 1024):.1f} MB"
        items.append(
            {
                "id": doc.id,
                "name": doc.name,
                "type": doc.file_type,
                "size": size_str,
                "status": doc.status.value,
                "pages": doc.page_count or 0,
                "embedding_provider": doc.embedding_provider,
                "date_added": format_relative_time(doc.created_at),
            }
        )
    return items


def get_document_page_excerpts(db: Session, user_id: str, doc_id: str, page_number: int) -> dict[str, Any] | None:
    """Fetch document details and indexed chunks for a specific page (used for citation previews)."""
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user_id).first()
    if not doc:
        return None
    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == doc_id, DocumentChunk.page_number == page_number)
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )
    return {
        "doc_name": doc.name,
        "page": page_number,
        "content": "\n\n".join(c.content for c in chunks) if chunks else "No indexed text stored for this page.",
    }


def delete_user_document(db: Session, user_id: str, doc_id: str) -> bool:
    """Delete document vectors, database record, and uploaded file."""
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user_id).first()
    if not doc:
        return False
    delete_document_vectors(doc_id, doc.embedding_provider)
    file_path = Path(doc.file_path)
    db.delete(doc)
    db.commit()
    try:
        file_path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not delete file %s", file_path)
    return True
