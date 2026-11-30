from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Worker(SQLModel, table=True):
    id: str = Field(primary_key=True)  # worker_id
    capabilities_json: str = Field(default="{}")
    status: str = Field(default="online", index=True)  # online|offline
    last_seen_at: datetime = Field(default_factory=utcnow, index=True)
    last_job_id: Optional[int] = Field(default=None, foreign_key="job.id")
    version: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
