from collections.abc import Generator
from sqlmodel import Session, SQLModel, create_engine

from app.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, echo=False, connect_args=connect_args)

FTS_SQL = """
CREATE VIRTUAL TABLE IF NOT EXISTS take_transcript_fts USING fts5(
    take_id UNINDEXED,
    title,
    transcript_text
);
"""


def _ensure_take_columns() -> None:
    # Lightweight SQLite migration for scaffold phase; replace with Alembic migrations later.
    wanted = {
        "transcript_segments_json": "TEXT",
        "transcript_language": "VARCHAR",
        "transcript_model": "VARCHAR",
        "duplicate_of": "INTEGER",
    }
    with engine.begin() as conn:
        rows = conn.exec_driver_sql("PRAGMA table_info(take)").fetchall()
        existing = {r[1] for r in rows}
        for col, typ in wanted.items():
            if col not in existing:
                conn.exec_driver_sql(f"ALTER TABLE take ADD COLUMN {col} {typ}")


def _ensure_job_columns() -> None:
    # Lightweight SQLite migration for scaffold phase; replace with Alembic migrations later.
    wanted = {
        "progress": "REAL",
        "logs_json": "TEXT",
    }
    with engine.begin() as conn:
        rows = conn.exec_driver_sql("PRAGMA table_info(job)").fetchall()
        existing = {r[1] for r in rows}
        for col, typ in wanted.items():
            if col not in existing:
                conn.exec_driver_sql(f"ALTER TABLE job ADD COLUMN {col} {typ}")
        if "progress" not in existing:
            conn.exec_driver_sql("UPDATE job SET progress = 0 WHERE progress IS NULL")


def _ensure_canon_fact_columns() -> None:
    # Lightweight SQLite migration for scaffold phase; replace with Alembic migrations later.
    wanted = {
        "source_take_id": "INTEGER",
        "source_segment_id": "INTEGER",
        "rationale": "TEXT",
    }
    with engine.begin() as conn:
        rows = conn.exec_driver_sql("PRAGMA table_info(canonfact)").fetchall()
        existing = {r[1] for r in rows}
        for col, typ in wanted.items():
            if col not in existing:
                conn.exec_driver_sql(f"ALTER TABLE canonfact ADD COLUMN {col} {typ}")


def _allow_duplicate_hashes() -> None:
    # Byte-identical uploads now get their own take row with duplicate_of set,
    # so the sha256 index must not be unique.
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP INDEX IF EXISTS ix_take_sha256")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_take_sha256 ON take(sha256)")


def init_db() -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.audio_dir.mkdir(parents=True, exist_ok=True)
    SQLModel.metadata.create_all(engine)
    _ensure_take_columns()
    _allow_duplicate_hashes()
    _ensure_job_columns()
    _ensure_canon_fact_columns()
    with engine.begin() as conn:
        conn.exec_driver_sql(FTS_SQL)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
