from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Take(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    original_filename: str
    source_path: str
    sha256: str = Field(index=True)
    duplicate_of: Optional[int] = Field(default=None, index=True, foreign_key="take.id")
    size_bytes: int
    duration_seconds: Optional[float] = None
    recorded_at: Optional[datetime] = Field(default=None, index=True)
    imported_at: datetime = Field(default_factory=utcnow, index=True)
    mime_type: Optional[str] = None
    transcript_status: str = Field(default="pending", index=True)  # pending|queued|running|done|failed|skipped
    transcript_text: Optional[str] = None
    transcript_segments_json: Optional[str] = None
    transcript_language: Optional[str] = None
    transcript_model: Optional[str] = None
    transcript_error: Optional[str] = None
    notes: Optional[str] = None
