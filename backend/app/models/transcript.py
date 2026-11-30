from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TranscriptSegment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    take_id: int = Field(index=True, foreign_key="take.id")
    job_id: Optional[int] = Field(default=None, index=True, foreign_key="job.id")
    idx: int = Field(index=True)
    start_seconds: Optional[float] = None
    end_seconds: Optional[float] = None
    text: str
    created_at: datetime = Field(default_factory=utcnow, index=True)
