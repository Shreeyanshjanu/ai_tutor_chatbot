"""Database engine, session context manager, and schema initialization."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from tutor.config import get_settings
from tutor.models import Base, Document, DocumentStatus, User

DEFAULT_USER_ID = "local-student"


def build_engine(database_url: str | None = None):
    """Create a SQLAlchemy engine with SQLite foreign-key enforcement when applicable."""
    cfg = get_settings()
    url = database_url or cfg.DATABASE_URL
    is_sqlite = url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    options = {} if is_sqlite else {"pool_size": 3, "max_overflow": 2, "pool_recycle": 300}
    eng = create_engine(url, echo=cfg.DEBUG, pool_pre_ping=True, connect_args=connect_args, **options)
    if eng.dialect.name == "postgresql":
        @event.listens_for(eng, "connect")
        def _private_schema(connection, _record):
            # Keep study records out of the public Supabase Data API schema.
            with connection.cursor() as cursor:
                cursor.execute("SET search_path TO orbit")
            connection.commit()
    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return eng


engine = build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_column(connection, table_name: str, column_name: str, ddl_fragment: str) -> None:
    cols = inspect(connection).get_columns(table_name)
    if not any(col["name"] == column_name for col in cols):
        connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {ddl_fragment}"))


def init_db(target_engine=None, session_factory=None) -> None:
    """Create tables, apply additive column migrations, and recover interrupted jobs."""
    eng = target_engine or engine
    factory = session_factory or SessionLocal
    if eng.dialect.name == "postgresql" and not inspect(eng).has_schema("orbit"):
        with eng.begin() as connection:
            connection.execute(text("CREATE SCHEMA IF NOT EXISTS orbit"))
    Base.metadata.create_all(bind=eng)
    with eng.begin() as connection:
        _ensure_column(connection, "documents", "embedding_provider", "embedding_provider VARCHAR DEFAULT 'local' NOT NULL")
        _ensure_column(connection, "chat_sessions", "mode", "mode VARCHAR DEFAULT 'NORMAL'")
        _ensure_column(connection, "chat_sessions", "topic", "topic VARCHAR")
        _ensure_column(connection, "chat_sessions", "is_pinned", "is_pinned BOOLEAN DEFAULT 0")
        _ensure_column(connection, "chat_sessions", "selected_doc_ids", "selected_doc_ids TEXT")
        _ensure_column(connection, "chat_sessions", "exam_history", "exam_history TEXT")
        _ensure_column(connection, "chat_sessions", "session_topics", "session_topics TEXT")

    with factory.begin() as db:
        db.query(Document).filter(
            Document.status.in_([DocumentStatus.PENDING, DocumentStatus.PROCESSING])
        ).update({Document.status: DocumentStatus.FAILED})


def get_or_create_default_user(db: Session) -> User:
    """Return the existing workspace user or create the default single-user record."""
    user = db.query(User).order_by(User.created_at.asc()).first()
    if user:
        return user

    user = User(
        id=DEFAULT_USER_ID,
        email="local@adaptive-tutor.local",
        name="Student",
        hashed_password="",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
